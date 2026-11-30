# BRUTO · sistema de pedidos

App de pedidos para **BRUTO Food & Grill**, la cantina de un complejo de canchas de pádel en Mendoza. El cliente escanea un QR, pide desde el celu y elige:

- **Comer acá** (en el código `comer_adentro`): en el checkout elige "Estoy en frente de:" una de las canchas de Configuración y los chicos de la cantina se lo llevan
- **Take away**: alguien de afuera pide y retira en la cantina
- **Delivery**: NO lo hacemos nosotros. Es un botón por cada app de delivery prendida en Configuración (PedidosYa, Rappi...). Si no hay ninguna prendida, el botón no aparece. Esos pedidos no entran a nuestro sistema

Hay un solo QR para todo el complejo (`?donde=` ya no se usa). Take away puede tener un % de descuento (Configuración); el mostrador tiene descuento a mano

Pago con Mercado Pago (Checkout Pro) o efectivo. Es para un solo local.

No hay papel: el recibo le llega al cliente por WhatsApp. Por ahora es semi automático: en el panel la cantina toca **Mandar recibo** y se abre WhatsApp con el chat del cliente y el texto ya escrito (wa.me); solo aprieta enviar. Más adelante se pasa a la API de WhatsApp Business (el texto sale de la misma función, `app/services/recibo.py`)

## Stack

- **Backend** (`backend/`): FastAPI + SQLAlchemy 2 + PostgreSQL 16 + Alembic. Ya está hecho y probado
- **Frontend** (`frontend/`): React + Vite + Tailwind. Mobile first: la tienda se usa casi siempre desde el celu
- **Agente de impresión** (`print-agent/`, a futuro): script Python que corre en la PC de la cantina e imprime las comandas con `python-escpos`. **Por ahora no hay ticketera**: "Usar ticketera" (Configuración) está apagado y la cocina trabaja con la pantalla `/cocina` en una tablet

## Cómo levantar todo (Windows, PowerShell)

```powershell
cd C:\Users\veraa\bruto-app
docker compose up -d                      # Postgres en el puerto 5433
cd backend
.\venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --port 8001 # API en http://localhost:8001/docs
```

Puertos: el **5432 y el 8000 los usa otro proyecto** (ecommerce) en esta compu. BRUTO usa **5433** (Postgres) y **8001** (API). El front va en el **5173** (Vite).

Scripts útiles (en `backend`, con el venv activado):
- `python -m scripts.seed` carga la carta de BRUTO y crea el admin (no duplica si ya está)
- `python -m scripts.escuchar_panel` muestra en la terminal los pedidos en tiempo real
- `python -m scripts.config_inicial` deja la config real de Renzo: take away -10%, turnos lunes a sábado de 20:00 a 00:30 (domingo cerrado), ticketera apagada, PedidosYa y Rappi apagadas sin link, veggie prendida a $0 y Cancha 1 a 12 prendidas. Se puede correr dos veces (no duplica; la segunda dice "No cambié nada"). Ojo: si Renzo ya cambió alguna de esas cosas desde el panel, la vuelve a dejar así
- `python -m scripts.crear_admin` crea el admin pidiendo mail, nombre y contraseña por consola (o le cambia la contraseña si el mail ya existe). La contraseña nunca va por argumento

### Deploy

Está todo paso a paso en **`DEPLOY.md`**: Neon (Postgres), Render (backend, `render.yaml`) y Cloudflare Pages (front), con `brutofood.com.ar` y `api.brutofood.com.ar` (a confirmar). Las migraciones corren solas al arrancar en Render (`alembic upgrade head && uvicorn ... --workers 1`). **Un solo worker siempre** (las salas de WebSocket están en memoria). `crear_admin`, `seed` y `config_inicial` se corren desde tu compu con `$env:DATABASE_URL` apuntando a Neon (Render gratis no tiene consola). En producción `ENTORNO=produccion`: sin `/docs`, con HSTS, y no arranca si `JWT_SECRET` tiene menos de 32 caracteres o es el de ejemplo. Todas las variables están en `backend/.env.example`

### Instalable (PWA)

El panel y la cocina se instalan con "Agregar a pantalla de inicio" **estando en esa pantalla**: hay tres manifests (`manifest.webmanifest` tienda, `panel.webmanifest`, `cocina.webmanifest`, en `frontend/public/`) y el link cambia según la ruta (`lib/instalable.js`). Panel y cocina abren a pantalla completa. El service worker (`public/sw.js`, solo en el build) cachea solo `/assets` e íconos: nunca la API

## Reglas para trabajar en este repo

- Hablame en español argentino, informal. Los comentarios del código también, cortos y que no suenen a robot
- Trabajamos **paso a paso**: hacé una parte, mostrame cómo probarla y esperá que te confirme antes de seguir
- Cuando cambies un archivo, mostrame **el archivo completo**, no diffs sueltos
- Los comandos que me pases son para **PowerShell**, no bash (nada de `touch`, `mkdir -p` ni `{a,b}`)
- Nunca subas el `.env` ni pegues tokens o contraseñas en el código
- El precio SIEMPRE lo calcula el backend. El front muestra precios pero nunca los manda como verdad
- Antes de cambiar algo del backend que ya funciona, avisame y explicame por qué

## Backend: lo que ya existe

Modelos en `backend/app/models/`: `Categoria`, `Producto`, `GrupoOpciones` (tipo `unica` o `multiple`, `obligatorio`, `max_selecciones`), `Opcion` (`precio_extra`, `cantidad_max` donde None = ilimitado), `Pedido` (con `codigo` largo, `codigo_corto` de 8 para el link del recibo, `subtotal`, descuento, `total` y `recibo_enviado_at`: cuándo se tocó "Mandar recibo", no si llegó), `PedidoItem`, `PedidoItemOpcion`, `Usuario` (roles `admin`, `cantina`, `cocina`, `impresora`), `Cliente` (historial por teléfono, base para puntos; cuentan los pedidos pagados con teléfono, también los del mostrador), y de configuración: `Configuracion`, `Turno`, `Ubicacion`, `AppDelivery`.

Estados de un pedido: `pendiente_pago` (MP sin confirmar, la cocina no lo ve) → `recibido` → `en_preparacion` → `listo` → `entregado`. También `cancelado`. La numeración (#001, #002...) se reinicia todos los días a las 6 AM, porque la cantina cierra pasada la medianoche.

### Rutas públicas (el celu del cliente, sin login)
- `GET /api/tienda/menu` → categorías con productos, grupos y opciones. Los productos con `disponible: false` se muestran apagados (ej: Pepperoni "Próximamente")
- `GET /api/tienda/estado` → abierto/pausado, mensaje (ej. "Ahora estamos cerrados. Abrimos hoy a las 20:00"), `cierra_a`, `apps_delivery` (prendidas), `ubicaciones` (prendidas), `mercadopago` (false = sin credenciales, solo efectivo) y `descuento_takeaway_pct`
- `POST /api/tienda/pedidos` → crea el pedido. Body: `modo`, `ubicacion_id` (obligatoria si es comer adentro, de la tabla `ubicaciones`), `nombre`, `apellido`, `telefono` (se guarda normalizado a 10 dígitos), `metodo_pago`, `notas`, `items[]` con `producto_id`, `cantidad`, `nota` y `opciones[]` (`opcion_id`, `cantidad`). Cualquier campo `descuento*` se rechaza. Devuelve el pedido con su `codigo`, `numero`, `subtotal`, descuento y `total`
- `GET /api/tienda/pedidos/{codigo}` → estado del pedido para la pantalla de seguimiento
- `GET /api/tienda/r/{codigo_corto}` → lo mismo, por el código de 8 del link del recibo (`/r/:codigoCorto` en el front, que pasa a `/pedido/:codigo`). 10 códigos que no existen por IP cada 15 min y da 429
- `POST /api/pagos/{codigo}/preferencia` → devuelve `link_pago` de Mercado Pago
- `POST /api/pagos/{codigo}/verificar` → le pregunta a MP si se pagó. El celu lo llama al volver de MP
- `WS /ws/pedido/{codigo}` → el celu recibe `{evento, pedido}` cada vez que cambia su pedido. Mandar `"ping"` cada 25 s (responde `"pong"`)

### Rutas del panel (con login)
- `POST /api/auth/login` → formulario `username` (email) + `password`. Devuelve `access_token` y `usuario`
- `GET /api/auth/yo` → usuario logueado
- `GET/POST/PATCH /api/auth/usuarios` → solo admin
- `GET /api/panel/pedidos` → activos de la jornada **y los que quedaron sin cerrar de jornadas anteriores** (`?todos=true` trae también entregados y cancelados de hoy). Cada pedido trae `jornada` y `de_dias_anteriores` (van en la franja roja "Quedaron de días anteriores" del panel y la cocina)
- `GET /api/panel/resumen` → `pedidos` y `vendido` (solo hoy), `efectivo_a_cobrar` (incluye lo de días anteriores), `esperando_pago_mp` (sin los de más de 2 hs) y `de_dias_anteriores`
- `GET /api/panel/clientes` (`?buscar=&orden=total|pedidos|ultimo|nombre`) y `GET /api/panel/clientes/csv` → solo admin, la pestaña Clientes. El CSV va con `;` y BOM para Excel
- `PATCH /api/panel/pedidos/{id}/estado` → `{"estado": "..."}`. La cocina solo puede pasar a `en_preparacion` y `listo`
- `POST /api/panel/pedidos/{id}/cobrar` → marca cobrado un pedido en efectivo
- `POST /api/panel/pedidos/{id}/reimprimir` → vacía `impreso_at` para que la ticketera lo saque de nuevo. Con la ticketera apagada da 400
- `GET /api/panel/ajustes` → `{usar_ticketera, frontend_url}` (cantina, cocina y admin). `frontend_url` lo usa el QR de las canchas (`/panel/qr`, solo admin)
- `GET /api/salud` → `{"ok": true, "base": "ok"}` o 503 si no llega a la base (health check de Render)
- `WS /ws/panel?token=...` → recibe `pedido_nuevo` y `pedido_actualizado` con el pedido completo
- `GET /api/panel/pedidos/{id}/recibo-whatsapp` → `{texto, link_recibo, telefono, link_whatsapp}` (cantina y admin). El wa.me va a 549 + los 10 dígitos. 400 si no está pagado, está cancelado o no tiene teléfono. No cambia nada
- `POST /api/panel/pedidos/{id}/recibo-enviado` → anota `recibo_enviado_at` (que se tocó el botón) y avisa `pedido_actualizado`
- `POST /api/panel/mostrador` → venta en la caja, con `descuento` opcional (`{tipo: monto|porcentaje, valor, motivo}`) y `telefono` opcional (misma validación que la tienda; si viene, suma a `clientes` y se le puede mandar el recibo)
- Configuración (admin): `PUT /api/config/turnos` (la semana entera), `POST/PATCH /api/config/ubicaciones`, `PUT /api/config/ubicaciones/orden`, `POST/PATCH/DELETE /api/config/delivery`, `PUT /api/config/delivery/orden`, `PATCH /api/config` (mensajes, pausa, `descuento_takeaway_pct`, `usar_ticketera`)

Todas las rutas del panel van con `Authorization: Bearer <token>`. El token dura 12 hs.

## Diseño

Las maquetas de referencia están en `docs/`:
- `docs/BRUTO-pantallas.html`: todas las pantallas (tienda en el celu, panel de la cantina, cocina, comanda impresa, precios). Abrilo en el navegador antes de armar cualquier pantalla
- `docs/intro-bruto.html`: la animación de bienvenida (la pala le pega a la pelota y sale la llama con BRUTO)

Marca (del manual de marca):
- Colores: naranja `#F05C2B`, negro y blanco. Todo en fondo oscuro
- Tipografías de la marca: Bradley (títulos) y Made Tommy (textos). Mientras no tengamos los archivos, usar **Bebas Neue** para títulos y **Poppins** para textos, de Google Fonts
- Logo: la llama (isotipo) y la palabra BRUTO (logotipo) se pueden usar por separado. Están en `frontend/src/assets/` (`llama.png`, `bruto-blanco.png`)

## Pendiente con el cliente

- Ticketera: por ahora no hay. Si compran una: marca, conexión y ancho de papel
- Nombres reales de las canchas (arrancan "Cancha 1" a "Cancha 12", se cambian en Configuración)
- Links de PedidosYa y Rappi (están cargadas apagadas y sin link)
- Ya confirmado (está en `scripts/config_inicial.py`): take away -10%, lunes a sábado 20:00 a 00:30, domingo cerrado, veggie a $0
- Cuenta de Mercado Pago de producción
- WhatsApp: con qué celular manda los recibos la cantina (hoy, con wa.me, sale del WhatsApp que esté abierto en ese celu o compu). Más adelante, el número para la API de WhatsApp Business
- Fotos de productos en producción: hoy van al disco del backend y Render lo borra en cada deploy y cada vez que se duerme. Hay que elegir dónde guardarlas (Cloudinary, R2 o la base) antes de que Renzo cargue fotos
- Confirmar el dominio (`brutofood.com.ar` / `api.brutofood.com.ar`)
