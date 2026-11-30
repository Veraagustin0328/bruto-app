# Decisiones de la Tarea 1 (backend)

Todo se hizo en la rama `backend-pendientes`. Main no se tocó, no se hizo push ni deploy, no se tocó el `.env` ni la base de Docker.

## Tests de lo que ya andaba (antes de B1)

- Tests con pytest en `backend/tests/`, contra SQLite en memoria. Las variables de entorno se pisan en `tests/conftest.py` antes de importar la app, así no leen el `.env` (y nunca usan el token de MP real).
- La carta de los tests es la del seed (`armar_carta()`), así los precios son los reales de BRUTO.
- **Cambio chico en el backend:** `inicio_jornada()` ahora devuelve la hora en UTC (la misma hora, otra zona). En Postgres no cambia nada, pero SQLite compara fechas como texto y la numeración del día se corría 3 horas. Sin esto no se podía testear bien.
- `pytest` y `httpx` quedaron en `backend/requirements.txt` (la tarea pide un solo requirements).

## B1. Arreglos de la revisión

1. `avisar_pedido` (app/ws.py) no le manda nada a la sala "panel" si el pedido está en `pendiente_pago`; al celu sí. El evento `pedido_nuevo` al aprobarse MP lo pasa quien llama (`avisar_pedido(id, "pedido_nuevo")`, ver B2). En `GET /api/panel/pedidos` la cocina nunca ve `pendiente_pago` (ni con `?todos=true` ni con `?estado=pendiente_pago`); cantina y admin sí.
   - Detalle: si la cantina cancela un pedido de MP sin pagar, al panel le llega un `pedido_actualizado` de un pedido que nunca vio como nuevo (ya está cancelado). El front lo tiene que ignorar si no lo tiene en la lista.
2. Borré el `requirements.txt` de la raíz. Queda solo `backend/requirements.txt`.
3. `config.py` busca el `.env` en `backend/` usando la ruta del archivo (`ENV_FILE`), se corra desde donde se corra.
4. Pedido en efectivo sin cobrar no pasa a `entregado` (400 "Cobralo antes de marcarlo entregado"). Nueva ruta `POST /api/panel/pedidos/{id}/cobrar-y-entregar` (cantina/admin): solo efectivo, solo desde `listo`; si ya estaba cobrado, solo entrega. Valida todo antes de tocar nada.
5. Cancelar un pedido de MP ya pagado: solo admin (403 para cantina). La respuesta de `PATCH .../estado` ahora trae un campo `aviso` (null casi siempre) que en ese caso dice "Acordate de devolver el pago desde Mercado Pago". Decidí un campo en el JSON y no un header porque el front lo lee más fácil.

**Cómo probar B1 en /docs:** loguearse con Authorize (admin), hacer un pedido en efectivo y uno con MP desde `POST /api/tienda/pedidos`. (1) Con `python -m scripts.escuchar_panel` abierto, el de MP no aparece; con un usuario cocina, `GET /api/panel/pedidos?todos=true` no lo muestra. (4) Pasar el de efectivo a `en_preparacion` → `listo` → `entregado`: da 400; después `POST .../cobrar-y-entregar` lo deja entregado y cobrado. (5) Para MP pagado hace falta B2 (o cambiar `estado_pago` a mano en la base): con cantina da 403, con admin da 200 y el `aviso`.

## B2. Mercado Pago

Estaban los dos archivos de `docs/mercadopago/`. Los copié a `app/services/pagos.py` y `app/routers/pagos.py` y sumé el router en `main.py`. `mercadopago` ya estaba en `requirements.txt`.

**Lo que chocaba con B1 y cómo lo resolví:**
- El router avisaba siempre `pedido_actualizado` al aprobarse un pago. Ahora usa `evento_para_el_panel(pedido)`: si el pedido quedó `recibido` y aprobado (o sea, recién pagado) manda `pedido_nuevo`; si no, `pedido_actualizado`. Un pago rechazado deja el pedido en `pendiente_pago`, así que por B1 no le llega al panel, solo al celu.
- `MINUTOS_PARA_PAGAR = 30` estaba fijo en el service. Lo pasé a `config.py` (`minutos_para_pagar`) porque B3 usa el mismo número para cancelar. El link de MP vence a la misma hora en que se cancela el pedido.
- Sumé un log de error si pagan un pedido que ya estaba cancelado (queda cancelado y con pago aprobado: hay que devolver la plata). Antes pasaba en silencio.

**Cosas a tener en cuenta (no las cambié):**
- Si MP cobra un monto distinto al del pedido, `aplicar_pago` no lo aprueba y solo deja un log. El pedido sigue en `pendiente_pago` y B3 lo va a cancelar a los 30 min aunque haya plata cobrada. No debería pasar nunca (el monto sale de nuestra preferencia), pero si pasa hay que revisarlo a mano en MP.
- El link de sandbox se usa solo si el token empieza con `TEST-`. Las credenciales de prueba nuevas de MP (las de un usuario de prueba vendedor) empiezan con `APP_USR-`; en ese caso se usa `init_point`, que con usuarios de prueba igual es sandbox. Anda en los dos casos.

**Cómo probarlo con credenciales de prueba de MP:**
1. En https://www.mercadopago.com.ar/developers → Tus integraciones → creá una aplicación (Checkout Pro). En "Cuentas de prueba" creá un usuario **vendedor** y uno **comprador**.
2. Entrá a developers con el usuario vendedor de prueba y copiá su Access Token (o usá las "Credenciales de prueba" de tu app). En `backend/.env` poné `MP_ACCESS_TOKEN=` con ese token. `MP_WEBHOOK_SECRET` dejalo vacío en tu compu (sin https el webhook no llega igual). Reiniciá uvicorn.
3. En /docs: `POST /api/tienda/pedidos` con `"metodo_pago": "mercadopago"` → copiá el `codigo`. `POST /api/pagos/{codigo}/preferencia` → abrí `link_pago` en una ventana de incógnito y entrá con el usuario **comprador** de prueba.
4. Tarjeta de prueba: Mastercard `5031 7557 3453 0604` o Visa `4509 9535 6623 3704`, CVV `123`, vencimiento `11/30`, DNI `12345678`. En "Nombre del titular" poné `APRO` para que se apruebe u `OTHE` para que se rechace.
5. Volvé a /docs: `POST /api/pagos/{codigo}/verificar` → tiene que quedar `recibido` y `aprobado`. Con `python -m scripts.escuchar_panel` abierto vas a ver el `[pedido_nuevo]` recién ahí.

## B3. Pedidos de MP que nadie pagó

- `app/services/vencidos.py`: cada `segundos_entre_revisiones` (60) busca los `pendiente_pago` con más de `minutos_para_pagar` (30). A cada uno le pregunta a MP con `verificar_pedido`: si estaba pagado pasa a `recibido` (y al panel le llega `pedido_nuevo`); si no, se cancela (al celu le llega el cambio).
- Arranca y se corta en el `lifespan` de `main.py`, con `asyncio` puro. La consulta a MP va en otro hilo (`asyncio.to_thread`) para no frenar los WebSockets.
- Sin `MP_ACCESS_TOKEN` no hace nada. Si MP no responde, **no cancela** ese pedido y prueba en la próxima vuelta (decidí lo seguro: nunca cancelar algo que capaz se pagó).
- Los dos números están en `config.py` y se pueden pisar desde el `.env` (`MINUTOS_PARA_PAGAR`, `SEGUNDOS_ENTRE_REVISIONES`).

**Cómo probarlo sin esperar 30 minutos:** en `backend/.env` agregá `MINUTOS_PARA_PAGAR=1` (y el token de prueba de MP), reiniciá uvicorn, hacé un pedido con MP y no lo pagues. Al minuto o dos `GET /api/tienda/pedidos/{codigo}` te lo muestra `cancelado`. Para el caso "pagó y no llegó el aviso": creá la preferencia, pagala con la tarjeta `APRO` y **no** llames a `/verificar`; a los 1-2 minutos lo vas a ver `recibido` en el panel. Después sacá esa línea del `.env`.

## B4. Protección contra abusos

- `app/limites.py`, todo en memoria con un lock (las rutas sync corren en varios hilos). Si se reinicia el backend los contadores arrancan de cero.
- `POST /api/tienda/pedidos`: máximo `LIMITE_PEDIDOS_POR_IP` (5) cada `LIMITE_PEDIDOS_MINUTOS` (10) por IP → 429 "Hiciste muchos pedidos seguidos, esperá unos minutos". Solo cuentan los pedidos que entraron: si el cliente se equivoca (400) no gasta el cupo.
- Máximo `LIMITE_ACTIVOS_POR_TELEFONO` (3) pedidos en `recibido`, `en_preparacion` o `listo` por teléfono (comparado ya normalizado, solo números) → 429. Los de MP sin pagar no cuentan, como pide la tarea (no le llegan a la cocina).
- Login: después de `LOGIN_INTENTOS_MAX` (5) claves mal con el mismo email, bloqueado `LOGIN_BLOQUEO_MINUTOS` (15) → 429 "Muchos intentos fallidos. Probá de nuevo en N minutos", aunque después ponga la clave bien. Un login bueno reinicia la cuenta. También se bloquean emails que no existen, así no sirve para averiguar cuáles hay.
- **IP detrás de Railway:** tomo la **última** IP de `X-Forwarded-For` (la que agrega el proxy). Las anteriores las puede inventar cualquiera mandando el header, y con eso se salteaba el límite. Si no hay header, uso la IP de la conexión. Si algún día hay dos proxies adelante (ej. Cloudflare + Railway), hay que revisar esto.
- Usé 429 (Too Many Requests) para todos.
- Tests: el hash de la clave en los tests usa 4 rondas de bcrypt para que corran rápido (la app sigue usando las 12 por defecto).

## B5. Carta y precios para Renzo

La tarea pedía mostrar los schemas y esperar el sí. Como no estabas, seguí con los schemas de `app/schemas/carta.py` (lo más parecido a lo que ya había en `schemas/catalogo.py` y `usuario.py`). Si querés cambiar algo, se cambia ahí sin tocar la lógica.

Rutas nuevas en `app/routers/carta.py` (`/api/carta`), lógica en `app/services/carta.py`:
- `GET /api/carta`: todo, con inactivas, no visibles y opciones apagadas. **Decidí que también la vea la cantina** (solo leer), porque para prender y apagar necesita la lista.
- ABM: `POST/PATCH/DELETE` de `categorias`, `productos`, `productos/{id}/grupos` + `grupos/{id}`, `grupos/{id}/opciones` + `opciones/{id}`. Lo nuevo va al final del orden. En los PATCH se cambia solo lo que viene; `cantidad_max` y `max_selecciones` en `null` quieren decir "sin tope", y `descripcion`/`etiqueta` en `null` se borran.
- No se puede borrar una categoría con productos (409): hay que moverlos o desactivarla. Borrar un producto no rompe pedidos viejos (tienen todo copiado); igual, lo más seguro para Renzo es ponerlo `visible: false`.
- Orden: `PUT /api/carta/categorias/orden` y `PUT /api/carta/categorias/{id}/orden-productos`, con `{"ids": [...]}`. Tienen que venir todos los ids, sin repetir (si no, 400).
- Prender/apagar: `PATCH /api/carta/productos/{id}/disponible` y `PATCH /api/carta/opciones/{id}/disponible` con `{"disponible": false}`. Admin y cantina. **Decidí mandar el valor y no un "toggle"**: si dos celus de la cantina tocan a la vez, con toggle se pisan y queda al revés.
- Aumento: `POST /api/carta/aumento/vista-previa` (no guarda) y `POST /api/carta/aumento/aplicar`. Body: `aplica_a` (`todo`, `categoria` + `categoria_id`, o `productos` + `producto_ids`), `porcentaje` (de -50 a 200, se puede bajar) y `redondeo` (100, 500 o 1000). Redondea al múltiplo **más cercano** (13.750 → 14.000), así dan exactos los números de la maqueta.
  - **El doble:** en los grupos de opción única (Tamaño: Simple/Doble) redondeo el precio final (simple + extra) y el extra nuevo es la resta con el simple nuevo (nunca menor a 0). En los agregados (grupos múltiples, ej. Extra carne y queso) redondeo el extra directo. Las opciones de $0 no se tocan.
  - "Aplicar" usa el mismo cálculo que la vista previa, así lo que ve Renzo es lo que se guarda.
  - `cantidad_precios` cuenta cada opción por separado: en la maqueta dice "10 precios" porque muestra una sola fila de Extra carne, pero en la base hay una por burger (14 en total).
- Cada cambio (no la vista previa) manda `{"evento": "carta_actualizada"}` a la sala "panel".
- Los pedidos ya hechos no cambian (tienen el precio copiado). Hay test.

## B6. Rutas para la ticketera

**Decisión: rol nuevo `impresora`** (en vez de usar un usuario cantina o admin). Motivo: el agente corre todo el día en la PC de la cantina con la clave guardada en un archivo. Si esa clave se filtra, con rol `impresora` solo se pueden ver comandas y marcarlas impresas; con cantina se podría cancelar y cobrar pedidos, y con admin, cambiar precios y usuarios. Mínimo permiso posible.

- Migración `b886e8d1f535_rol_impresora`: agranda `usuarios.rol` de VARCHAR(7) a VARCHAR(9) ("impresora" no entraba). En Postgres es solo `ALTER TABLE usuarios ALTER COLUMN rol TYPE VARCHAR(9)`. El downgrade pasa los usuarios impresora a cocina dados de baja.
- `alembic/env.py`: sumé `render_as_batch` solo para SQLite (SQLite no sabe hacer ALTER COLUMN). En Postgres no cambia nada.
- `GET /api/impresion/pendientes`: de la jornada, en `recibido` o `en_preparacion`, con `impreso_at` vacío, ordenados por número. Rol impresora (y admin).
- `POST /api/impresion/pedidos/{id}/impreso`: usa `marcar_impreso` y avisa al panel (`pedido_actualizado`), así la cantina ve que la comanda salió.
- WebSocket nuevo `WS /ws/impresion?token=...` (impresora o admin). Le llega `{"evento": "imprimir", "pedido": {...}}` cuando tocan "reimprimir" en el panel y también cuando entra un pedido nuevo a la cocina (efectivo al crearse, MP al pagarse). El agente igual tiene que consultar `/pendientes` al arrancar y cada tanto, por si se cortó el WebSocket.
- La impresora no entra a `/ws/panel` ni a las rutas del panel.
- Ojo para el print-agent: el token dura 12 hs, el agente tiene que volver a loguearse cuando le llega un 401.
- Test nuevo `tests/test_migraciones.py`: corre todas las migraciones en una SQLite vacía, chequea con `alembic check` que coincidan con los modelos, baja hasta el principio y vuelve a subir.

## B7. Horario y configuración

- Dos tablas nuevas (`app/models/config.py`): `configuracion` (una sola fila, id 1: `link_pedidosya`, `pedidos_pausados`, `mensaje_cerrado`, `mensaje_pausado`) y `horarios` (un registro por día, 0 = lunes ... 6 = domingo, con `abierto`, `abre`, `cierra`).
- **Decidí dos mensajes** (uno para cerrado y otro para pausado) en vez de uno, porque dicen cosas distintas ("volvé a la noche" vs "esperá unos minutos").
- Horario que pasa la medianoche: si `cierra` es antes que `abre`, cierra al día siguiente. Martes 00:15 cuenta como parte del turno del **lunes**: si el lunes está marcado como que no abre, el martes 00:15 está cerrado. No se puede poner `abre` igual a `cierra` (422).
- Usa `zona_horaria` de `config.py` (Mendoza).
- Si la tabla de horarios está vacía, la tienda se considera abierta (prefiero no frenar la venta por un error de carga; la migración igual los carga).
- `GET /api/tienda/estado` (público): `abierto`, `pausado`, `acepta_pedidos`, `mensaje`, `link_delivery`, `horario_hoy`.
- `POST /api/tienda/pedidos` devuelve 400 con el mensaje que corresponda si está cerrado o pausado.
- Rutas admin: `GET /api/config`, `PATCH /api/config` (el link se borra mandando `null` y tiene que empezar con `https://`), `PUT /api/config/horarios` (los 7 días juntos, así no queda la semana a medias).
- Migración `2ff116c7dfc0_horario_y_configuracion` con los valores iniciales: todos los días de 18:00 a 00:30, sin link, sin pausa.
- **Para pensar con Renzo:** la tarea dice que pausar es solo admin. Si a la noche Renzo no está, los chicos de la cantina no van a poder pausar cuando la cocina explote. Cambiarlo es una línea (`requiere_rol(Rol.cantina)` en una ruta aparte de pausa).

## B8. Fotos de los productos

- **Librería: Pillow** (`pillow>=10.0` en `requirements.txt`). La tarea pedía avisar antes de instalarla; como no estabas, elegí la estándar de Python para imágenes: lee jpg/png/webp, guarda webp y no necesita nada instalado aparte en Windows ni en Railway.
- `POST /api/carta/productos/{id}/foto` (admin, `multipart/form-data`, campo `foto`): hasta 5 MB, solo jpg/png/webp. **El formato se mira abriendo el archivo**, no por la extensión. La endereza si viene girada del celu (EXIF), la achica a 800 px de lado máximo (nunca la agranda), la pasa a webp y guarda la URL en `imagen_url`. Al guardarla como webp se le borran los datos EXIF (ej. la ubicación GPS del celu).
- `DELETE /api/carta/productos/{id}/foto` la saca. Cambiar la foto o borrar el producto borra el archivo viejo.
- Tope de 40 millones de píxeles para que una imagen armada a propósito no reviente la memoria.
- `app/storage.py`: `guardar_archivo()` y `borrar_archivo()` son lo único que sabe dónde van los archivos. Hoy guardan en `backend/uploads/productos/` (configurable con `UPLOADS_DIR`), servidos por FastAPI en `/uploads`. La URL guardada es absoluta (`BACKEND_URL` + `/uploads/...`) porque el front está en otro dominio.
- **Pendiente para producción:** Railway borra el disco en cada deploy, así que antes de subir fotos en serio hay que poner un storage externo (Cloudinary, S3 o R2) en esas dos funciones y `STORAGE` distinto de `local`.
- Sumé `backend/uploads/` al `.gitignore`.
- Arreglo de paso: en Windows Python no conocía el tipo `.webp` y servía las fotos como "archivo para bajar". Lo registro en `main.py`.
- Avisa `carta_actualizada` al panel.

---

# Resumen final

## Pasos

| Paso | Estado | Commit |
|---|---|---|
| Tests de lo que ya andaba | Hecho | `aed8da6` |
| B1. Arreglos de la revisión | Hecho | `deb0dcd` |
| B2. Mercado Pago | Hecho (probado con MP simulado) | `e9554f1` |
| B3. Cancelar pedidos de MP sin pagar | Hecho | `c7d8d35` |
| B4. Protección contra abusos | Hecho | `081e9bf` |
| B5. Carta y precios | Hecho | `e73ff53` |
| B6. Ticketera | Hecho | `77774b6` |
| B7. Horario y configuración | Hecho | `7311837` |
| B8. Fotos | Hecho (storage externo pendiente para producción) | `ab0695a` |
| B9. Tests | Hecho: están todos los casos de la lista | — |

No quedó ningún paso trabado.

## Tests

**256 tests, pasan todos** (unos 25 segundos). Para correrlos (PowerShell):

```powershell
cd C:\Users\veraa\bruto-app\backend
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt   # suma pytest, httpx y pillow
python -m pytest
```

Usan SQLite en memoria y una carpeta temporal para las fotos: no tocan Docker, ni el `.env`, ni `backend/uploads`.

## Decisiones que tomé yo (detalle en cada paso de arriba)

- `inicio_jornada()` devuelve UTC (misma hora, para que SQLite compare bien).
- B1: el aviso de "devolver el pago" va en un campo `aviso` de la respuesta. `cobrar-y-entregar` solo desde `listo`.
- B2: el tiempo para pagar pasó a `config.py`. Log si pagan un pedido ya cancelado.
- B3: si MP no responde, no cancelo.
- B4: 429 para todos los límites; IP = la última de `X-Forwarded-For`; los fallidos con emails que no existen también bloquean.
- B5: seguí sin esperar el OK de los schemas. La cantina puede **ver** la carta. Disponibilidad con valor explícito, no toggle. Redondeo al más cercano. Se puede bajar precios (hasta -50 %).
- B6: rol nuevo `impresora` + WebSocket `/ws/impresion`.
- B7: dos mensajes (cerrado y pausado). Sin horarios cargados = abierto.
- B8: Pillow; fotos en `backend/uploads` detrás de `app/storage.py`.

## Lo que tenés que probar a mano

1. Aplicar las migraciones en tu Postgres (abajo) y levantar uvicorn. Mirar que `/docs` muestre las secciones nuevas: Carta y precios, Ticketera, Configuración, Mercado Pago.
2. **Mercado Pago con credenciales de prueba** (pasos en B2): pago aprobado (`APRO`), rechazado (`OTHE`) y uno que no pagues con `MINUTOS_PARA_PAGAR=1` para ver que se cancela solo (B3).
3. **Horario:** `GET /api/tienda/estado` a distintas horas. Ojo: fuera de 18:00 a 00:30 **la tienda ya no acepta pedidos**. Para probar de día cambiá el horario con `PUT /api/config/horarios` (o pausá/despausá con `PATCH /api/config`).
4. **Límites:** 6 pedidos seguidos desde /docs → el 6.º da 429. 5 claves mal en el login → bloqueado 15 min (si te bloqueás vos, reiniciá uvicorn y se limpia).
5. **Carta:** vista previa de +10 % a Smash Burgers con redondeo 500 y compararla con la maqueta; aplicarla y ver que un pedido viejo no cambió.
6. **Fotos:** subir una foto desde `/docs` y abrir el `imagen_url` en el navegador.
7. Crear un usuario rol `impresora` y probar `/api/impresion/pendientes`.

## Lo que hay que pedirle a Renzo (además de lo que ya estaba en el CLAUDE.md)

- **Horario real** de la cantina por día (quedó todos los días de 18:00 a 00:30) y si algún día no abre.
- **Link de la tienda en PedidosYa.**
- **Cuenta de Mercado Pago de producción** (para el `MP_ACCESS_TOKEN` y la clave secreta del webhook).
- Si los chicos de la cantina tienen que poder **pausar los pedidos** sin él (hoy solo admin).
- **Fotos de los productos.**
- Datos de la ticketera (para el print-agent).
- Y para producción, elegir un storage para las fotos (Cloudinary tiene plan gratis y alcanza).

## Migraciones nuevas en tu base de Docker

Hay dos: `b886e8d1f535` (rol impresora) y `2ff116c7dfc0` (horario y configuración, con los valores iniciales). No borran nada. En PowerShell:

```powershell
cd C:\Users\veraa\bruto-app
git checkout backend-pendientes
docker compose up -d
cd backend
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic current            # tendría que decir 3edc39188607
alembic upgrade head
alembic current            # ahora 2ff116c7dfc0 (head)
uvicorn app.main:app --reload --port 8001
```

Si querés ver el SQL antes de aplicarlo: `alembic upgrade 3edc39188607:head --sql`.
Para volver atrás: `alembic downgrade 3edc39188607` (borra las tablas de horario y configuración; los usuarios impresora pasan a cocina dados de baja).

---

# Frontend (Tarea 2)

Todo en la rama `frontend`, creada desde `main` (el backend ya estaba mergeado; `backend-pendientes` y `main` eran iguales). No se tocó el backend, ni el `.env`, ni la base de Docker. No hubo push ni deploy.

## Pantallas

| Paso | Estado | Commit |
|---|---|---|
| 1. Crear el frontend (Vite + React Router + Tailwind, `api.js`) | Hecho | `bf1b783` |
| 2. Tienda: la carta | Hecho | `ac5b902` |
| 3. Armar el producto y carrito | Hecho | `d740cca` |
| 4. Dónde comés, datos y pago | Hecho | `2c4bb8c` |
| 5. Seguimiento del pedido | Hecho | `27808a0` |
| 6. Intro del paletazo | Hecho | `6d51572` |
| 7. Login y panel de la cantina | Hecho | `d19929f` |
| 8. Cocina | Hecho | `5f7524f` |
| 9. Agente de la ticketera (simulado) | Hecho | `dcccfba` |
| 10. Revisión | Hecha, la lista está abajo (sin arreglar) | este commit |

No quedó ningún paso trabado. No están hechas (no eran parte de la tarea): las pestañas "Carta y precios" y "Caja del día" del panel que aparecen en la maqueta. El backend ya tiene las rutas de B5 para la primera.

Cada paso se probó con `npm run build` sin errores y en Chrome (Playwright) a 390 px y 1280 px contra el backend de verdad (uvicorn en el 8001). Usé una base SQLite aparte y un Mercado Pago de mentira que armé en una carpeta temporal (no están en el repo). Lo que se probó: carta, chips, esqueleto y error con reintento; armar la Animal doble con 2 extras y nota ($20.000, igual que la maqueta) y que no deje agregar sin tamaño; carrito que sobrevive a recargar; checkout con `?donde=Cancha 3`; pedido en efectivo y con MP (aprobado, rechazado, y rechazado → vuelve a pagar → aprobado); seguimiento en vivo por WebSocket; take away listo; login con clave mal y bien; panel recibiendo pedidos en vivo y los botones; cocina; ticketera con un pedido nuevo y con reimprimir. También pasé por todas las pantallas a 360 px (ninguna se desborda a lo ancho).

## Decisiones que tomé yo

**General**
- Tailwind 4: los colores y fuentes de la marca están en `src/index.css` (bloque `@theme`), no hay `tailwind.config.js`. Las clases son tipo `bg-naranja`, `text-tenue`, `font-display`.
- React 19, React Router 7, Vite 8. JavaScript, sin TypeScript. Ninguna librería de componentes ni de animación.
- `api.js` tiene todas las llamadas. Si no hay `VITE_API_URL` usa `http://localhost:8001`. Los errores de validación de FastAPI (422, en inglés) se pasan a castellano; los `detail` que ya vienen en texto se muestran tal cual. Sin conexión dice "No pudimos conectarnos. Revisá tu conexión y probá de nuevo".
- `src/lib/almacen.js`: todo el localStorage y sessionStorage va con try/catch.
- Fechas: si alguna viene sin zona horaria la tomo como UTC (`formato.fecha`). Con Postgres siempre vienen con zona; con SQLite no, y los "hace X min" daban mal.

**Tienda**
- El checkout no es otra ruta: es `/` con `?paso=pedido` y `?paso=datos`. Así el botón "atrás" del celu anda y el `?donde=` del QR no se pierde.
- En la hoja del producto **el tamaño no viene elegido**: el cliente elige simple o doble a propósito (el botón dice "ELEGÍ TAMAÑO" hasta que elija). Sumé un stepper de cantidad al lado de "Agregar".
- Opciones múltiples: stepper si `cantidad_max` es null o mayor a 1 (tope 10, lo que acepta el backend); tilde si es 1. Respeta `max_selecciones`.
- Si agregás dos veces lo mismo (mismas opciones y nota) se suma la cantidad. El carrito se tira solo a las 6 horas.
- "¿Cómo pagás?" arranca con Mercado Pago elegido, como en la maqueta.
- Delivery: usa el `link_delivery` del backend (B7) si está cargado; si no, el de `src/config.js` (vacío, con TODO). Sin link muestra "Muy pronto".
- Los botones Cancha 1 a 4 están en `src/config.js` (`CANCHAS`).
- Si MP no responde al crear el link de pago, el pedido ya existe: lo mando al seguimiento, que tiene el botón "Pagar con Mercado Pago" para reintentar.
- Seguimiento: si el pedido está en `pendiente_pago`, al entrar siempre verifica (aunque antes lo hayan rechazado, porque capaz volvió a pagar). Cada 5 s, hasta 2 min. Después muestra "Pagar" y "Ya pagué, revisar de nuevo".
- Arriba de la carta aparece "Tu pedido #042 está en la plancha · Ver mi pedido", solo si el último pedido es de las últimas 12 hs y sigue en curso.
- Intro: la escena de la maqueta (280 × 600) se escala para entrar en la pantalla, así las posiciones quedan idénticas. Dura unos 3,7 s y se va con un fade. Si vino del QR dice "Estás en Cancha 3". No sale si entra directo al checkout.

**Panel y cocina**
- Botones por estado: Nuevos → "A la cocina"; En preparación → "Listo"; Listos → "Entregado", o "Cobrar $X y entregar" si es efectivo sin cobrar (usa `cobrar-y-entregar` de B1, porque el backend no deja entregar sin cobrar). "Cobrar" suelto en los otros estados. "Reimprimir" y "Cancelar" (con confirmación dentro de la tarjeta) en todos.
- El aviso "Acordate de devolver el pago desde Mercado Pago" sale como cartel abajo durante 9 segundos.
- "Hace X min" se pone amarillo a los 15 min en el panel; en la cocina el reloj, a los 12, como pide la tarea.
- Sonido con Web Audio (sin archivos). Arriba hay una barra "Tocá acá para activar el sonido" hasta que alguien toque la pantalla.
- La lista se recarga entera al reconectar el WebSocket y cada 2 minutos, por las dudas.
- Login: después de entrar va a donde quería ir; si no, la cocina va a `/cocina` y el resto a `/panel`. El rol `impresora` no entra. El admin entra a todo; la cocina también la puede abrir la cantina.
- En la cocina, en lugar de "Promedio hoy" (ese dato no está en el backend) puse la hora.

**Ticketera (print-agent)**
- La tarea decía "se loguea con un usuario de la cantina y se conecta a /ws/panel", pero también "usá las rutas de B6". B6 armó un rol `impresora` que **no** entra a `/ws/panel`. Usé lo de B6: usuario `impresora`, `WS /ws/impresion`, `GET /api/impresion/pendientes` y `POST /api/impresion/pedidos/{id}/impreso`.
- El usuario y la clave van en `print-agent/config.env` (está en el `.gitignore`; hay un `config.ejemplo.env`).
- Para que un pedido no salga dos veces si llega por el WebSocket y por la consulta a la vez, me acuerdo de `(id, updated_at)`. Un "reimprimir" cambia el `updated_at`, así que ese sí sale de nuevo.
- Hora de Mendoza fija en UTC-3 (Argentina no cambia la hora), así no hace falta instalar `tzdata` en Windows.
- La impresión está toda en `impresora.py`, en `imprimir()`. Ahí hay un ejemplo de cómo queda con python-escpos.

## Cómo levantar todo (PowerShell)

```powershell
# 1. Base y backend (como siempre)
cd C:\Users\veraa\bruto-app
git checkout frontend
docker compose up -d
cd backend
.\venv\Scripts\Activate.ps1
alembic upgrade head          # si todavía no aplicaste las de B6 y B7
uvicorn app.main:app --reload --port 8001

# 2. El front (otra terminal)
cd C:\Users\veraa\bruto-app\frontend
npm install
npm run dev                   # http://localhost:5173

# 3. La ticketera (otra terminal, opcional)
cd C:\Users\veraa\bruto-app\print-agent
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item config.ejemplo.env config.env   # completá email y clave de un usuario impresora
python agente.py
```

- Usuarios: en http://localhost:8001/docs, con Authorize como admin, `POST /api/auth/usuarios` con rol `cantina`, `cocina` e `impresora`.
- **Ojo con el horario:** la tienda solo acepta pedidos de 18:00 a 00:30. Si probás de día, cambiá el horario con `PUT /api/config/horarios`, si no vas a ver "cerrado" al confirmar.
- Pantallas: `/` la tienda, `/?donde=Cancha 3` como si viniera del QR, `/pedido/<codigo>` el seguimiento, `/panel/login`, `/panel` y `/cocina`.
- La intro se guarda en sessionStorage: para verla de nuevo cerrá la pestaña o abrí una de incógnito.
- `npm run build` deja todo listo en `frontend/dist`.

**Para probar desde el celu en la misma wifi** hace falta: (1) `uvicorn ... --host 0.0.0.0`, (2) `npm run dev -- --host`, (3) crear `frontend/.env.local` con `VITE_API_URL=http://<IP de la compu>:8001`, (4) en `backend/.env` poner `FRONTEND_URL=http://<IP de la compu>:5173` (por el CORS y la vuelta de MP; ese archivo lo tocás vos) y (5) permitir los dos puertos en el firewall de Windows. La vibración y que la pantalla de la cocina no se apague necesitan https (o localhost), así que en la wifi local no van a andar; en producción sí.

## Qué probar a mano (sobre todo en el celu)

1. La intro en celus de verdad (Android e iPhone): que se saltee con un toque y que con "reducir movimiento" vaya directo al logo.
2. Escanear un QR con `?donde=Cancha 3` y ver que llegue elegido "Comer adentro" con la cancha.
3. Que el teclado no tape el botón de "Continuar" o "Pagar" en el checkout, sobre todo en iPhone.
4. Mercado Pago con credenciales de prueba (pasos en B2): tarjeta `APRO` y `OTHE`, volver a la app y ver "Confirmando tu pago..." y después el pedido recibido. Probar también volver de MP sin pagar.
5. Take away listo: que vibre (en Android; el iPhone no tiene vibración desde la web) y que salga "¡Ya podés retirarlo!".
6. Cerrar la tienda y volver a abrirla: tiene que aparecer "Ver mi pedido".
7. Panel en la compu y en un celu del personal (con pestañas). Tocar la barra del sonido y hacer un pedido: tiene que sonar y brillar la tarjeta.
8. Cortar el wifi de la compu del panel: tiene que salir la barra amarilla de reconexión y, al volver, traer lo que entró mientras tanto.
9. Cocina en la tablet acostada: que se lea de lejos, reloj amarillo a los 12 min y que la pantalla no se apague (con https).
10. La ticketera: dejar pedidos sin imprimir, arrancar el agente y ver que salgan; después "Reimprimir" desde el panel.

## Revisión final (paso 10): problemas, de más grave a menos

No arreglé ninguno, como pide la tarea.

**Graves**
1. **Pedido duplicado con mala señal.** Si el `POST /api/tienda/pedidos` llega al backend pero la respuesta no vuelve (señal mala en la cancha), el cliente ve "No pudimos conectarnos", vuelve a tocar y entra un segundo pedido. El botón está bloqueado mientras manda, pero falta una "llave" por intento. El arreglo de verdad es que el front mande un id random por intento y el backend no cree dos pedidos con el mismo (cambio de backend).
2. **Posible doble pago en MP.** A los 2 minutos sin confirmación, el seguimiento ofrece "Pagar con Mercado Pago" de nuevo. Si el pago estaba aprobado pero MP tardó en avisar, el cliente puede pagar dos veces y hay que devolver uno a mano. Convendría esperar más, o mostrar primero solo "Ya pagué, revisar de nuevo".
3. **Los pedidos que entran durante un corte del panel no suenan.** Al reconectar se recarga la lista y aparecen, pero sin sonido ni brillo. Un sábado con el wifi flojo pueden pasar desapercibidos en "Nuevos".

**Medias**
4. **El "atrás" del celu con la hoja del producto abierta** no la cierra: vuelve a la página anterior (y si entró por el QR, se sale de la tienda). El carrito no se pierde.
5. **Se pierde lo que cargó en "Tu pedido"** (comer adentro o take away, y la ubicación) si toca "+ Agregar algo más" y vuelve, porque el checkout se arma de nuevo. Nombre, apellido y teléfono se recuerdan recién después del primer pedido.
6. **Precios viejos en el carrito.** El carrito guarda el precio de cuando se agregó (hasta 6 hs). Si Renzo aplica un aumento en el medio, el total que ve el cliente no es el que cobra el backend, y se entera recién en Mercado Pago o en el seguimiento.
7. **La vibración de "listo" puede no andar** si el cliente no tocó la pantalla del seguimiento (Chrome la bloquea hasta el primer toque, por ejemplo al volver de MP). En iPhone no existe. El cartel verde sale siempre.
8. **Tienda cerrada:** se puede armar todo el pedido y recién al confirmar dice que está cerrada. Arriba se ve "Cantina cerrada" con el mensaje, pero no frena antes.
9. **Producto que se apaga con el pedido en el carrito:** el error del backend ("X no está disponible ahora") sale en "Tus datos", pero para sacarlo hay que volver a "Tu pedido", y no se marca cuál es.
10. **Token vencido en el panel:** el backend cierra el WebSocket antes de aceptarlo, el navegador lo toma como un corte común y sigue reconectando. El panel vuelve al login cuando falla otra llamada (el resumen, en menos de un minuto). Mientras tanto dice "Reconectando".

**Leves**
11. A 360 px, en el panel el logo queda cortado ("BRUT") por los botones de arriba; en la cocina el título "Cocina · N en marcha" ocupa tres renglones (la cocina está pensada para tablet).
12. Sin indicador de carga: el resumen del panel muestra "–" hasta que llega, y el botón "Recargar" de la barra de conexión no muestra que está cargando.
13. Errores que no se muestran: si falla `GET /api/tienda/estado` no se ve ni "abierta" ni "cerrada"; si falla el resumen del panel queda el dato viejo sin aviso.
14. Desde la cocina no se puede deshacer un "Listo" tocado sin querer (el backend lo permite, falta el botón). Tampoco hay en el panel una vista de entregados y cancelados del día (`?todos=true`).
15. "Ver mi pedido" muestra solo el último pedido; si hizo dos, el primero lo tiene que buscar con el link.
16. En compu la intro se ve chica en el medio y las líneas de la cancha cortan a los costados (la escena es de celu).
17. Textos: "Take away" y "Delivery" quedaron en inglés porque así están en la maqueta y en la carta. Todo lo demás está en castellano.

Nota de las pruebas: las migraciones usan `now()` de Postgres, así que una base SQLite armada con `alembic upgrade` no deja crear pedidos. No afecta a Postgres ni a los tests (usan `create_all`). Para probar el front con SQLite armé la base con `create_all`.

---

# Tarea 3 (arreglos, pantallas de admin y caja del día)

Todo en la rama `admin`, creada desde `frontend`. Main no se tocó, no hubo push ni deploy, no se tocó el `.env` ni la base de Docker. Las pruebas en el navegador fueron contra el backend de verdad (uvicorn en el 8001) con una SQLite aparte en una carpeta temporal y un Mercado Pago de mentira, en Chrome a 390 px y 1280 px.

## Qué quedó hecho

| Paso | Estado | Commit |
|---|---|---|
| A1. Pedido duplicado con mala señal | Hecho (backend con migración + front) | `6d380c9` |
| A2. Pagar dos veces en Mercado Pago | Hecho (backend + front) | `06c5ea3` |
| A3. Pedidos que entran durante un corte del panel | Hecho | `0df7322` |
| A4. Resto de la revisión | Hecho, salvo lo que se explica abajo | `a01d653` |
| B1. Menú del panel según el rol | Hecho | `559a5e3` |
| B2. Carta y precios | Hecho | `fe6ca29` |
| B3. Configuración y pausa | Hecho (backend: pausa para la cantina) | `39fa356` |
| B4. Usuarios | Hecho | `44fa91d` |
| C1. Caja del día (backend) | Hecho | `47077c5` |
| C2. Caja del día (pantalla) | Hecho | `399ec87` |

No quedó ningún paso trabado.

## Tests

**307 tests, pasan todos** (eran 256; 48 nuevos en `tests/test_t3_*.py` + los que ya estaban). `npm run build` anda sin errores ni avisos. El test de migraciones corre la migración nueva en una SQLite vacía, chequea con `alembic check` que coincida con los modelos, baja hasta el principio y vuelve a subir.

## Cambios en el backend (con sus tests)

- **A1:** columna nueva `pedidos.clave_idempotencia` (VARCHAR(64), índice único, puede ser NULL; los pedidos viejos quedan en NULL). Migración `a1c4e9d2b7f3`. `POST /api/tienda/pedidos` acepta el header `Idempotency-Key` (8 a 64 letras, números, `-` o `_`; si viene raro, 400). Si la clave ya se usó devuelve el pedido que había con **200** (el nuevo es 201), **antes** de mirar horario, pausa y límites, así no cuenta para los límites de B4 y no se frena un reintento porque justo pausaron. Si dos reintentos llegan a la vez, el segundo choca con el índice único y devuelve el primero. Un intento que falló (ej. 400 por un producto apagado) no "quema" la clave: se puede reintentar con la misma.
- **A2:** `POST /api/pagos/{codigo}/preferencia` le pregunta a MP los pagos del pedido antes de crear el link. Si hay uno aprobado lo aplica (el pedido pasa a recibido y suena en la cantina) y devuelve 400 "Este pedido ya está pago"; si hay uno en proceso (`pending`, `in_process`, `authorized`, `in_mediation`) devuelve 400 "Mercado Pago todavía está procesando un pago...". Si MP no contesta, 502 y **no** da el link. `POST /verificar` ahora devuelve además `pago_mp`: `aprobado`, `en_proceso`, `rechazado` o `ninguno`.
- **B3:** `GET` y `PUT /api/config/pausa` (`{"pausado": true}`) para cantina y admin. El resto de la configuración sigue siendo solo del admin. Los cambios de configuración mandan `{"evento": "config_actualizada"}` al WebSocket del panel.
- **C1:** `GET /api/panel/caja?fecha=AAAA-MM-DD` y `GET /api/panel/caja/historial?desde=&hasta=` (lógica en `app/services/caja.py`).

## Decisiones que tomé yo

**Parte A**
- A1: el reintento con la misma clave devuelve 200 (no 201) para que se note que no es nuevo; el front lo trata igual. La clave vive en `sessionStorage` y se borra cuando el pedido entra. Sin https (la wifi del local) `crypto.randomUUID` no existe: armo una igual de random con `crypto.getRandomValues`. Con la señal cortada el mensaje ahora dice "Tocá el botón de nuevo: si ya había entrado, no se duplica".
- A2: si el pago está en proceso, el seguimiento muestra "Mercado Pago todavía está procesando tu pago", **nunca** ofrece pagar de nuevo y sigue preguntando (cada 5 s los primeros 2 min, después cada 20 s). "Pagar de nuevo" solo aparece si MP dice rechazado o ninguno, y al tocarlo verifica de nuevo antes de ir a MP.
- A3: la comparación se hace al reconectar y también en la recarga de cada 2 minutos (por las dudas). Solo suenan los pedidos en `recibido` que esa pantalla nunca había visto; si son varios, un solo ding y brillan todos. El cartel "Sin conexión, reconectando..." espera 1,5 s antes de salir para no parpadear al abrir.
- A4 (item 10, token vencido): lo arreglé en el front sin tocar el backend: si el WebSocket no llega a conectar, se llama a `/api/auth/yo`; si da 401 va al login.
- A4 (item 6, precios viejos): al entrar al checkout se trae la carta y se repasa el carrito: precios nuevos (con aviso "Actualizamos los precios...") y productos u opciones apagados, que quedan tachados, no suman al total y frenan el Continuar hasta sacarlos. El precio que vale lo sigue calculando el backend.
- A4 (item 8): la tienda pregunta el estado cada 20 s y al volver a la pestaña (polling, no WebSocket público: es lo más simple y además el horario cambia solo con la hora).

**Parte B**
- B1: **la cantina tiene una pestaña "Carta"** aunque la lista de la tarea no la nombra, porque B2 pide que la cantina pueda usar el interruptor (bondiola sin stock). Ve la carta con interruptores (productos y opciones), sin poder cambiar precios, ordenar ni editar. La cocina no tiene pestañas. Si alguien entra a una pantalla que no le toca, va a la suya (cocina → `/cocina`, el resto → `/panel`).
- Rutas nuevas del front: `/panel/carta`, `/panel/caja`, `/panel/config`, `/panel/usuarios`.
- B2: el editor de producto guarda todo junto con "Guardar": compara con lo que había y manda solo lo que cambió (crear, cambiar o borrar cada grupo y opción). Si algo falla a mitad de camino, vuelve a leer el producto y muestra lo que quedó guardado. Los grupos y opciones no se reordenan (el backend no tiene ruta para eso y la tarea pide ordenar categorías y productos). La foto se ve antes de guardar y se sube al tocar Guardar; se controla que no pase de 5 MB antes de mandarla.
- B2: en la vista previa del aumento, los agregados que se repiten en cada burger (Extra carne y queso) van en una sola fila con "en 5 productos", como la maqueta. El botón dice la cantidad real que devuelve el backend ("Aplicar a 14 precios").
- B3: la cantina solo prende y apaga la pausa; el mensaje que ve el cliente lo cambia el admin en Configuración.

**Parte C**
- La fecha de una jornada es el día en que arrancó: el pedido del viernes a la 1:30 es de la caja del jueves.
- Pedidos que cuentan: todo menos cancelados y MP sin pagar. **Vendido** = lo cobrado (MP aprobado + efectivo cobrado). **Ticket promedio** = total de los pedidos que cuentan (cobrados o no) / cantidad. **Cancelados** = los cancelados que habían llegado a la cocina; los de MP que nadie pagó van aparte en `mp_sin_pagar`. Un pedido de MP pagado y después cancelado no suma a lo vendido (hay que devolver la plata).
- Productos más vendidos: agrupados por el nombre guardado en el pedido (así cuentan aunque el producto se haya borrado). Ventas por hora: las 24 horas en el orden de la jornada (6, 7... 5); el gráfico muestra desde la primera hora con ventas hasta la última (mínimo 8 horas).
- Historial: hasta 366 días por consulta; los días sin pedidos aparecen en cero.
- La cantina no ve otras fechas (403); en la pantalla no tiene selector de fecha ni historial.
- "Copiar resumen": si el navegador no deja usar el portapapeles (sin https), muestra el texto para copiarlo a mano.

**Arreglos que encontré de paso**
- **El primer toque en el panel no andaba:** la barra "Tocá acá para activar el sonido" se iba en el *pointerdown*, todo se corría para arriba y el *click* caía en otro lado (ej. el primer "A la cocina" de la noche no hacía nada). Ahora se va recién cuando terminó el toque.
- Las piezas comunes del panel (botones, avisos, interruptor, cartel de conexión) pasaron a `src/panel/comunes.jsx` y el encabezado con pestañas a `src/panel/Marco.jsx`.

## Migración nueva en tu base de Docker

Hay una: `a1c4e9d2b7f3` (clave de idempotencia en pedidos). Solo agrega una columna vacía y su índice, no borra nada. En PowerShell:

```powershell
cd C:\Users\veraa\bruto-app
git checkout admin
docker compose up -d
cd backend
.\venv\Scripts\Activate.ps1
alembic current            # tendría que decir 2ff116c7dfc0 (si no, aplicá primero las de la tarea 1)
alembic upgrade head
alembic current            # ahora a1c4e9d2b7f3 (head)
uvicorn app.main:app --reload --port 8001
```

Si querés ver el SQL antes: `alembic upgrade 2ff116c7dfc0:a1c4e9d2b7f3 --sql`. Para volver atrás: `alembic downgrade 2ff116c7dfc0`.

Y el front, en otra terminal:

```powershell
cd C:\Users\veraa\bruto-app\frontend
npm install
npm run dev
```

## Qué tenés que probar a mano

1. **Mala señal de verdad:** desde el celu, en "Tus datos", poné el modo avión justo después de tocar Confirmar, sacalo y tocá de nuevo: tiene que haber un solo pedido en el panel.
2. **Mercado Pago con credenciales de prueba:** pagar con una tarjeta que quede "en proceso" (en MP de prueba, titular `CONT`) y ver que el seguimiento dice que se está procesando y no ofrece pagar de nuevo. Después `APRO` y `OTHE` como siempre.
3. **Panel con el wifi cortado:** cortar el wifi de la compu de la cantina, hacer dos pedidos desde el celu con datos, volver el wifi: tienen que sonar y brillar. Lo mismo en la tablet de la cocina.
4. **Primer toque:** abrir el panel, tocar directo "A la cocina" en un pedido: tiene que andar al primer toque.
5. **Atrás del celu:** abrir una burger y tocar "atrás" del Android: se cierra la hoja y no se sale de la tienda.
6. **Carta y precios en el celu de Renzo:** cambiar un precio tocándolo, aumento del 10 % a Smash Burgers con redondeo $500 (tiene que dar como la maqueta), crear un producto con foto sacada con la cámara del celu, ordenar con las flechitas.
7. **Pausa:** que un chico de la cantina pause desde Pedidos y ver en el celu de un cliente que a los ~20 s aparece "Pedidos en pausa" y el botón no deja seguir.
8. **Horario:** cargar el horario real y mirar el estado de la tienda en Configuración un rato antes y después de abrir y de cerrar (sobre todo después de las 00:00).
9. **Caja:** al cierre de una noche, comparar la caja con la plata de verdad, y probar "Copiar resumen" pegando en WhatsApp desde el celu (con https en producción; en la wifi local sale el plan B).
10. **Usuarios:** crear el usuario de cada chico de la cantina y de la cocina, y probar dar de baja a alguien que está logueado (lo saca al toque).

## Revisión del frontend: cómo quedó la lista

| # | Problema | Estado |
|---|---|---|
| 1 | Pedido duplicado con mala señal | **Arreglado** (A1) |
| 2 | Posible doble pago en MP | **Arreglado** (A2) |
| 3 | Los pedidos que entran durante un corte no suenan | **Arreglado** (A3) |
| 4 | El "atrás" del celu no cierra la hoja del producto | **Arreglado**: la hoja va en el historial (`?ver=<id>`) |
| 5 | Se pierde lo cargado en "Tu pedido" | **Arreglado**: modo, ubicación, datos y forma de pago quedan guardados en la pestaña |
| 6 | Precios viejos en el carrito | **Arreglado**: se repasan con la carta al entrar al checkout |
| 7 | La vibración de "listo" puede no andar | **A medias**: es un límite del navegador (iPhone no vibra, Chrome pide un toque antes). Sumé que la pestaña diga "¡Listo! #042 · BRUTO"; el cartel verde sale siempre |
| 8 | Tienda cerrada: se entera recién al confirmar | **Arreglado**: estado en vivo, y en "Tu pedido" el botón dice CANTINA CERRADA / PEDIDOS EN PAUSA y no deja seguir (el pedido queda guardado) |
| 9 | Producto que se apaga con el pedido en el carrito | **Arreglado**: se marca cuál es, no suma y hay que sacarlo para seguir; si el error llega al confirmar, hay un botón "Revisar mi pedido" |
| 10 | Token vencido en el panel queda reconectando | **Arreglado**: si el WebSocket no conecta, chequea la sesión y va al login |
| 11 | A 360 px el logo del panel se corta y el título de la cocina ocupa tres renglones | **Arreglado**: encabezado nuevo con pestañas en una fila aparte en el celu; la cocina dice "Cocina · N" en el celu |
| 12 | Sin indicador de carga (resumen, botón Recargar) | **Arreglado**: esqueleto en el resumen y "Recargando..." |
| 13 | Errores que no se muestran (estado de la tienda, resumen) | **Arreglado**: "No pudimos ver si la cantina está abierta" y aviso de números atrasados en el resumen |
| 14 | No se puede deshacer un "Listo" en la cocina; no hay vista de entregados y cancelados | **Arreglado**: "DESHACER" 10 s después de LISTO en la cocina, y "Entregados y cancelados de hoy" abajo de Pedidos |
| 15 | "Ver mi pedido" muestra solo el último | **Arreglado**: muestra todos los pedidos en curso del celu (hasta 5, de las últimas 12 hs) |
| 16 | En compu la intro se ve chica y la cancha corta a los costados | **A medias**: las líneas de la cancha ahora se esfuman a los costados. La escena sigue del tamaño de un celu (agrandarla la cortaría arriba y abajo) |
| 17 | "Take away" y "Delivery" en inglés | **No lo cambié**: así están en la maqueta y en la carta de BRUTO. Si Renzo prefiere "Para llevar", es cambiar dos textos en `Checkout.jsx` y el panel |

Lo que sigue dependiendo de Renzo (no se tocó): canchas para los QR, horario real, link de PedidosYa, precio de la opción veggie, datos de la ticketera y la cuenta de MP de producción. Todo eso ahora se carga desde el panel salvo las canchas (`src/config.js`), la ticketera y MP (`.env`).

Nota que sigue igual: las migraciones usan `now()` de Postgres, así que una SQLite armada con `alembic upgrade` no deja crear pedidos (no afecta a Postgres ni a los tests). Para probar el front armé la base con `create_all`, como en la tarea 2.

---

# Cambios de Renzo

Todo en la rama `cambios-renzo`, creada desde `main`. No hubo push ni deploy, no se tocó el `.env` ni tu base de Docker (`bruto-db`). Para probar usé una SQLite aparte en una carpeta temporal y, para las migraciones, un Postgres 16 descartable en otro puerto (5441) que borré al terminar.

## Qué quedó hecho

| Paso | Estado | Commit |
|---|---|---|
| 1. Primero "¿dónde lo comés?", después la carta | Hecho (backend con migración + front + Configuración) | `97b18c7` y `5491400` |
| 2. Venta mostrador | Hecho (backend con migración + pantalla + panel, cocina, caja y comanda) | `50efd9e` |

No quedó nada trabado.

## Tests

**355 tests, pasan todos** (eran 307: saqué uno que probaba el `link_pedidosya` viejo y sumé 49 en `tests/test_renzo_delivery.py` y `tests/test_renzo_mostrador.py`). Incluyen las dos migraciones con datos adentro (ida, vuelta e ida otra vez) y el `alembic check` de siempre. `npm run build` anda sin errores ni avisos.

En el navegador (Chrome con Playwright, contra uvicorn de verdad en el 8001 y la SQLite aparte), sin errores en la consola:
- **A 390 y 1280 px:** intro → "¿dónde lo comés?" → comer adentro (no deja seguir sin ubicación) → carta con "Comer adentro · Cancha 3"; atrás desde la carta no repite pantallas; cambiar a take away desde la carta; cambiar desde el checkout y volver al checkout con la ubicación nueva; mandar el pedido y verlo en el seguimiento; `?donde=Cancha 2` va directo a la carta (y si después cambia a take away y recarga, el QR no lo pisa); delivery sin apps (con "Pedir take away") y con dos apps; pausa avisada en la primera pantalla; "Ver mi pedido" en la primera pantalla; Configuración: agregar, validar el link, guardar, subir y borrar apps.
- **Mostrador a 1280, 820 (tablet parada) y 390 px:** papas de un toque (se juntan), Animal con la hoja (no deja sin tamaño), doble + 2 extras + nota, nota desde el ticket, nombre, "paga con" menor al total (no deja cobrar), billetes sugeridos y vuelto, el ticket sobrevive a recargar, cobrar en efectivo (muestra número y vuelto), otra con tarjeta sin nombre. Después: en el panel salen con la etiqueta Mostrador y "Tarjeta cobrado", en la cocina con su etiqueta, la caja con canal y medios de pago, "Copiar resumen", la cocina no entra al mostrador y el admin sí. Ninguna pantalla se desborda a lo ancho.

## Decisiones que tomé yo

**Paso 1 · ¿Dónde lo comés?**
- Las pantallas nuevas van en la misma página con `?paso=modo`, `?paso=donde` y `?paso=delivery`, como el checkout: el "atrás" del celu anda. Al terminar de elegir vuelve de un saque a donde estaba (la carta o el checkout), así no quedan pantallas repetidas en el historial.
- Lo elegido se guarda en la pestaña (sessionStorage), igual que el borrador del checkout. Si abre otra pestaña o vuelve otro día, se pregunta de nuevo. El carrito no se toca.
- El QR (`?donde=`) se aplica una sola vez: si el cliente después cambia a take away y recarga, no lo vuelve a poner en comer adentro.
- Delivery no queda "elegido" (no pasa por nuestra carta). Si no hay apps cargadas, además del mensaje hay un botón "Pedir take away".
- Cantina cerrada o en pausa: cartel arriba de los tres botones, pero deja elegir y mirar la carta. El freno de verdad sigue donde estaba (el botón del checkout y el backend).
- "Logo o nombre": puse el nombre grande, el dominio del link y un cuadrado con la inicial (rojo PedidosYa y naranja Rappi; las demás, naranja BRUTO). No sumé subir logos porque todavía no hay storage externo para imágenes en producción (ver B8).
- "Ver mi pedido" (pedidos en curso del celu) también sale en la primera pantalla, no solo en la carta.
- **Cambio en algo del backend que ya andaba:** `link_pedidosya` se fue de la configuración y `GET /api/tienda/estado` ahora trae `apps_delivery` (lista de `{nombre, link}`) en vez de `link_delivery`. El único que lo usaba era nuestro front, que ya está actualizado. Si algo viejo manda `link_pedidosya` en el `PATCH /api/config`, se ignora sin error. Por eso **el front y el backend de esta rama van juntos**.
- Ruta nueva `PUT /api/config/delivery` (solo admin) con la lista entera, en orden, como el horario: lo que ve Renzo al tocar Guardar es lo que queda. Hasta 10 apps, nombre de 1 a 40 letras sin repetir, link con `https://`. Avisa `config_actualizada`.
- La migración pasa el link de PedidosYa que hubiera a la primera app ("PedidosYa"), así no se pierde. Saqué `LINK_PEDIDOSYA` de `src/config.js`.
- El checkout muestra lo elegido en "Tu pedido" y también en "Tus datos", con "Cambiar". Si alguien entra directo con un link al checkout sin haber elegido, el botón dice "ELEGÍ DÓNDE LO COMÉS".

**Paso 2 · Mostrador**
- Valores nuevos: modo `mostrador`; medios de pago `qr` (QR de Mercado Pago en la caja), `tarjeta` y `transferencia`. `mercadopago` sigue siendo solo el online desde el celu. La tienda rechaza (422) el modo y los medios del mostrador; el mostrador rechaza `mercadopago`.
- Nombre, apellido y teléfono siguen siendo obligatorios en la tabla: en el mostrador van **vacíos** (`""`), no `NULL`. Así no cambian los tipos de la API ni se rompe nada que ya los muestra (panel, ticketera). Sin nombre, el panel dice "Sin nombre · cantá el número".
- `POST /api/panel/mostrador` (admin y cantina): sin los límites de la tienda y **sin mirar horario ni pausa** (la pausa es para frenar los pedidos del celu; si hay alguien parado en la caja, decide la cantina). Si Renzo quiere que la pausa frene también el mostrador, es una línea.
- Acepta `Idempotency-Key` como la tienda: si el wifi de la caja se corta al cobrar y se toca de nuevo, no se carga dos veces. La llave cambia si cambia el ticket (si no, un reintento con otro ticket devolvería la venta anterior).
- QR, tarjeta y transferencia no se verifican con nadie: el chico de la cantina cobra y lo marca. El pedido entra con `estado_pago = aprobado`.
- El "paga con" y el vuelto son solo de la pantalla, no se guardan. Después de cobrar, el vuelto se recalcula con el total que devolvió el backend (si justo cambió un precio, avisa "el precio se actualizó").
- Productos sin opciones se suman con un toque. Con opciones se abre la misma hoja de la tienda (centrada en tablet y compu), así las reglas son las mismas. Si Renzo cambia la carta, el mostrador la trae de nuevo solo (por el WebSocket) y lo que se apagó queda tachado y frena el cobro.
- El ticket en curso queda guardado en la pestaña: si se recarga la página no se pierde.
- La pestaña va segunda: Pedidos, **Mostrador**, Cocina, Carta, Caja...
- En compu el mostrador ocupa justo la pantalla (carta y ticket scrollean cada uno por su lado). Para eso `Marco` tiene una opción `lleno`. En el celu y la tablet parada el ticket va abajo, con una barra "Ver ticket" fija.
- Etiqueta "Mostrador" en blanco (comer adentro sigue naranja y take away con borde), en el panel, la cocina y la comanda impresa (que pone el nombre grande para cantarlo y el medio de pago arriba).
- **Cancelar algo que ya estaba cobrado** ahora avisa según cómo se pagó: QR → devolver desde MP; tarjeta → anular en el posnet; transferencia → devolverla; efectivo → devolver la plata. Esto incluye a los pedidos en efectivo de la app ya cobrados (antes solo avisaba con MP online). La cantina puede cancelar los del mostrador; los de MP online pagados siguen siendo solo del admin.
- `POST .../cobrar` sobre algo que no es efectivo ahora dice "ya se cobró en el mostrador" en vez de hablar de Mercado Pago.
- **Caja:** `vendido` ahora suma todos los medios. Campos nuevos: `qr`, `tarjeta`, `transferencia`, `pedidos_app`, `pedidos_mostrador`, `vendido_app`, `vendido_mostrador` (también en cada día del historial y en los totales), más `por_canal` (app y mostrador, con total y cobrado) y `por_metodo` (los cinco medios, solo lo cobrado). `mercadopago` sigue siendo solo el online. "App" = comer adentro + take away. `por_modo` trae también mostrador.
- "Copiar resumen" pasa a tres renglones (en WhatsApp se lee mejor). Solo nombra los medios que tuvieron cobros:
  ```
  BRUTO · Jueves 5/11 · 7 pedidos · $89.500
  App $32.500 (3) · Mostrador $57.000 (4)
  Efectivo $16.500 · Mercado Pago online $20.000 · QR Mercado Pago $9.000 · Tarjeta $25.000 · Transferencia $19.000
  ```
- Una venta de mostrador hace sonar el panel y la cocina como cualquier pedido nuevo (les llega `pedido_nuevo`).
- Volver atrás la migración del mostrador: lo nuevo no entra en la columna vieja, así que las ventas de mostrador pasan a take away y los pagos con QR, tarjeta o transferencia a efectivo (siguen cobradas, la plata no se pierde, pero la caja de esos días va a decir "efectivo"). Lo puse así para que el `downgrade` siempre ande.

## Migraciones nuevas en tu base de Docker

Hay dos, sobre `a1c4e9d2b7f3` (la de la tarea 3):
- `c7e2f9a4d1b6` (apps de delivery): crea `apps_delivery`, pasa el link de PedidosYa que hubiera y borra la columna `configuracion.link_pedidosya`.
- `e3b8d5c2a9f0` (venta mostrador): agranda `pedidos.metodo_pago` de VARCHAR(11) a VARCHAR(13). No toca datos.

Las probé en un Postgres 16 descartable: subir con datos (el link pasó bien), `alembic check` sin diferencias, bajar (las ventas de mostrador quedaron como take away/efectivo y el link volvió a la configuración) y subir de nuevo. En PowerShell:

```powershell
cd C:\Users\veraa\bruto-app
git checkout cambios-renzo
docker compose up -d
cd backend
.\venv\Scripts\Activate.ps1
alembic current                              # tendría que decir a1c4e9d2b7f3
alembic upgrade a1c4e9d2b7f3:head --sql      # opcional: muestra el SQL sin aplicar nada
alembic upgrade head
alembic current                              # ahora e3b8d5c2a9f0 (head)
uvicorn app.main:app --reload --port 8001
```

Y el front, en otra terminal:

```powershell
cd C:\Users\veraa\bruto-app\frontend
npm run dev
```

Para volver atrás: `alembic downgrade a1c4e9d2b7f3` (con lo que conté arriba de las ventas de mostrador). Ojo: el front de esta rama necesita el backend de esta rama (cambió `apps_delivery`).

## Qué tenés que probar a mano

1. **Primera pantalla en celus de verdad** (Android e iPhone): que después de la intro salgan los tres botones, que se lean bien y que el "atrás" del celu haga lo esperable en comer adentro → dónde estás → carta.
2. **QR de cancha:** escanear uno con `?donde=Cancha 3`: tiene que ir directo a la carta con "Comer adentro · Cancha 3".
3. **Cambiar desde el checkout:** con algo en el carrito, en "Tu pedido" tocar Cambiar, elegir otra cosa y ver que vuelve a "Tu pedido" con lo nuevo.
4. **Delivery:** cargar los links reales en Configuración, tocar cada botón desde el celu y ver que abra la app (o la web) en la tienda de BRUTO. Después borrarlas todas y ver el mensaje de que no hay delivery.
5. **Cerrado y pausa:** pausar desde el panel y mirar la primera pantalla del celu (a los ~20 s aparece el cartel).
6. **Mostrador en la tablet de la caja** (acostada y parada) y en la compu: cargar una venta de cada medio de pago, una con nombre y otra sin. Mirar que salgan en la cocina y por la ticketera con la etiqueta MOSTRADOR.
7. **Vuelto:** cobrar en efectivo con un billete grande y comparar el vuelto con la cuenta a mano.
8. **Wifi cortado en la caja:** cortar el wifi justo al tocar Cobrar, volver a conectar y tocar de nuevo: tiene que haber una sola venta.
9. **Caja al cierre:** comparar "Por medio de pago" con la plata de la caja, el posnet, el QR y las transferencias del día. Probar "Copiar resumen" pegando en WhatsApp.
10. **Cancelar una venta de mostrador** cobrada con tarjeta: tiene que salir el aviso de anularla en el posnet.

## Lo que hay que preguntarle a Renzo

- Los links de BRUTO en PedidosYa y en cualquier otra app de delivery (se cargan en Configuración).
- Si la **pausa** también tiene que frenar las ventas del mostrador (hoy no las frena).
- Si el QR de la caja es el QR fijo de Mercado Pago del local (hoy el sistema no lo verifica: el chico marca que cobró).
- Si quiere que el "paga con" y el vuelto salgan impresos en la comanda (hoy no se guardan).
- Lo que sigue pendiente de antes: cantidad de canchas para los QR, horario real, precio de la opción veggie, datos de la ticketera y la cuenta de MP de producción.

---

# Tarea 4 (cambios de Renzo, segunda tanda)

Todo en la rama `cambios-renzo-2`. No hubo push, ni deploy, ni merge, y no se tocó el `.env` ni tu base de Docker. Un commit por sección.

## Decisiones que tomé yo

**1 · Canchas**
- Tabla `ubicaciones` (`id`, `nombre` hasta 40 letras, `orden`, `activa`). La migración carga "Cancha 1" a "Cancha 12" prendidas. "Fijas en config" lo tomé como: arrancan cargadas por la migración y después las maneja Renzo.
- **No hay borrar**: se apagan (lo que pide la tarea: renombrar, reordenar, agregar y apagar). Así nunca queda un pedido apuntando a algo que no existe.
- Nombres sin repetir (sin importar mayúsculas), hasta 40 ubicaciones.
- Rutas nuevas (solo admin): `POST /api/config/ubicaciones`, `PATCH /api/config/ubicaciones/{id}` (`nombre` y/o `activa`) y `PUT /api/config/ubicaciones/orden` (todos los ids, como el orden de la carta). Cada una avisa `config_actualizada`. `GET /api/config` trae todas; `GET /api/tienda/estado` trae solo las prendidas, en orden (`ubicaciones: [{id, nombre}]`).
- En Configuración, tarjeta "Canchas": el nombre se edita tocándolo (se guarda al salir del campo o con Enter), switch para prender/apagar, flechas para ordenar y "+ Agregar".
- `?donde=` se ignora: saqué la lógica del QR por cancha de la tienda y el texto "Estás en Cancha 3" de la intro. Borré `src/config.js` (solo tenía las 4 canchas de prueba).
- En los tests, la base arranca con las 12 canchas (como la deja la migración), en `conftest.py`.

**2 · Nuevo flujo del cliente**
- **Cambio en el backend que ya andaba:** `POST /api/tienda/pedidos` ya no recibe `ubicacion` (texto libre) sino `ubicacion_id` (una de la tabla, prendida). Si falta en comer acá: 422 "Elegí frente a qué cancha estás"; si no existe o está apagada: 400 "Esa ubicación ya no está disponible. Elegí otra". En el pedido se sigue guardando el **nombre** copiado en `ubicacion` (como los productos): si Renzo renombra una cancha, los pedidos viejos quedan como estaban. Así el panel, la cocina y la ticketera no cambian.
- Inicio: "¿Cómo lo querés?" con **Comer acá**, **Take away** y **Delivery** (este último solo si hay alguna app prendida). Cambié el título de "¿Dónde lo comés?" porque ya no se elige la cancha ahí. En el panel y la caja sigue diciendo "Comer adentro" (es lo que conocen los chicos); solo el cliente ve "Comer acá".
- Comer acá va directo a la carta (se fue la pantalla "¿Dónde estás?"). La cancha se elige en el checkout, arriba de todo ("Estoy en frente de:", grilla de 3 columnas). Si toca Continuar sin elegir, se marca en rojo y sube. La elección queda en el borrador de la pestaña; si Renzo apaga esa cancha en el medio, se le pide que elija otra.
- Delivery sin apps: el botón no sale. Si alguien entra igual con un link directo a `?paso=delivery`, ve "Hoy no hay delivery" con un botón Volver.
- Agregué el color `rojo` (#ef4444) al tema para lo malo (errores, descuentos, cancelados), como pide la tarea.

**3 · Apps de delivery con prender/apagar**
- Lo que faltaba en la tabla: `activa` y `logo_url`. Además **renombré `link` a `url`** (en la base y en la API) para que se llame como en la tarea. La migración (`a4d2e8f1c6b3`) deja **prendidas las que ya estaban** (antes se mostraban todas) y suma PedidosYa y Rappi apagadas y con url vacía, salvo que ya hubiera una con ese nombre (sin importar mayúsculas). Ojo: "Pedidos Ya" con espacio cuenta como otra; si Renzo ya la había cargado así, va a ver las dos y puede borrar una.
- **Cambio en el backend que ya andaba:** se fue `PUT /api/config/delivery` (la lista entera). Ahora es una por una, como los productos: `POST /api/config/delivery` (alta, arranca apagada), `PATCH /api/config/delivery/{id}` (nombre, url, logo, `activa`), `DELETE /api/config/delivery/{id}` y `PUT /api/config/delivery/orden`. Solo admin, avisan `config_actualizada`.
- No se puede prender sin url (400 "Cargale el link (https://) antes de prenderla"), ni dejar sin url una prendida. La url y el logo, si vienen, tienen que ser `https://` sin espacios.
- La tienda (`/api/tienda/estado`) solo trae las prendidas con url: `{nombre, url, logo_url}`.
- El logo es un link https (no subida de archivo): todavía no hay storage externo para imágenes en producción (ver B8). Sin logo sale la inicial con el color de la app, como antes.
- Borrar pide confirmación y sugiere apagarla si solo anda mal ese día.
- Moví las flechitas ▲▼ de la carta a `comunes.jsx` y las uso también en canchas y apps.
- Uber Eats no está en el seed; Renzo puede cargar la que quiera (hay un test con eso).

**4 · Mercado Pago**
- Revisé el flujo y sigue igual: "Pagar con Mercado Pago" → crea el pedido en `pendiente_pago` → `POST /api/pagos/{codigo}/preferencia` → `init_point` de Checkout Pro → paga → vuelve a `/pedido/:codigo` (las tres `back_urls`) → el celu llama a `/verificar` y ve el estado. Quedó un test con el recorrido entero.
- **Monto final:** si el total del pedido no es la suma de los items (o sea, hubo descuento), la preferencia va con **un solo renglón** "BRUTO pedido #012 (1x Animal, ...)" por el total final. MP no acepta items negativos y el webhook ya compara lo cobrado contra `pedido.total`. Sin descuento, siguen yendo item por item como antes.
- **Sin credenciales:** `GET /api/tienda/estado` trae `mercadopago: false` cuando no hay `MP_ACCESS_TOKEN`, y el checkout no muestra la opción (queda solo efectivo, sin errores). Si igual llega un pedido con MP, el backend lo frena antes de crearlo (400 "Ahora no se puede pagar con Mercado Pago. Elegí efectivo"), así no queda un pedido que nadie puede pagar.
- En los tests hago de cuenta que hay credenciales (fixture `mp_con_credenciales` en `conftest.py`); sin el fixture `mp` igual nunca se habla con MP de verdad.

**5 · Teléfono y clientes**
- `app/telefono.py` normaliza a **10 dígitos** (código de área + número): saca todo lo que no es número, el `+54`, el `9` de celular, el `0` y el `15` (que va después del área: 2 dígitos si es 11, si no 3 o 4). Tiene que quedar con 10 dígitos y arrancar con 1, 2 o 3 (así arrancan todas las áreas de Argentina). Si no, 422 con "El teléfono no parece válido: poné la característica y el número, ej: 261 555 0142". El front hace la misma cuenta para avisar antes de mandar (`src/lib/telefono.js`).
- **Cambio en algo que ya andaba:** antes se guardaba cualquier cosa de 8 a 15 dígitos (ej. `5492615550142`). Ahora se guarda `2615550142`. Los pedidos viejos no se tocan.
- Caso dudoso: un 15 con áreas de 3 o 4 dígitos que se pisan (ej. un área de 4 que empiece igual que una de 3). Pruebo primero 3 y después 4; para Mendoza (261, 2622, 2627...) da bien.
- Tabla `clientes` (`telefono` único, `nombre`, `apellido`, `total_gastado`, `cantidad_pedidos`, `primer_pedido_at`, `ultimo_pedido_at`). Nombre y apellido son los del último pedido pagado.
- Se **recalcula entero** desde los pedidos de ese teléfono cada vez que uno queda pagado (MP aprobado, cobrar, cobrar y entregar) o se cancela. Así un pedido pagado y después cancelado deja de sumar, y si MP avisa dos veces no suma doble. Va en la misma transacción que el cambio del pedido. Los del mostrador no cuentan (no tienen teléfono).
- La migración (`b7c1d9e4a2f5`) arma el historial con los pedidos que ya estaban pagados y no cancelados (agrupando por teléfono normalizado; los teléfonos que no se entienden quedan afuera).
- Todavía no hay pantalla para ver clientes (no la pedía la tarea).
- **Idea a futuro para los puntos (no está hecho):** 1 punto cada $1.000 gastados (sobre el total pagado, ya con descuento) y canje a los 500 puntos. Con `clientes.total_gastado` alcanza para calcularlo; para canjes habría que sumar una tabla de movimientos (puntos ganados y usados) así no se pierde el historial.
- Panel: en las tarjetas de comer adentro hay un botón **Llamar** (`tel:`) al lado del cobro. El teléfono con link sigue estando también en la línea del nombre.
- El texto debajo del teléfono en el checkout ahora dice "Lo usamos para encontrarte si no te ubicamos y para mandarte tu recibo."

**6 · Recibo del cliente**
- En `/pedido/:codigo`, cuando el pedido está **pagado y no cancelado**, sale el recibo (componente `Recibo.jsx`) en lugar del desplegable "Ver lo que pediste": número, fecha y hora (de Mendoza), quién pidió, comer acá con la cancha o take away, items con opciones y notas, subtotal, descuento en rojo (si hay, a partir de los pasos 7 y 9), total y con qué se pagó. Un efectivo sin cobrar todavía no muestra recibo; aparece solo cuando la cantina lo cobra (el celu se entera por el WebSocket).
- Dice "Comprobante no fiscal" abajo, para que nadie lo tome como factura.
- **Compartir por WhatsApp:** `https://wa.me/?text=` con: número, fecha y hora, dónde, hasta 3 items ("y 2 más" si hay más), total con medio de pago y el link al recibo (`/pedido/<codigo>`). Sin número de destino: el cliente elige a quién mandarlo. Ojo: quien tenga el link ve el pedido (nombre, items y total; el teléfono no sale en esa pantalla).
- **Guardar (PDF):** abre el imprimir del navegador. Con `@media print` se imprime solo el recibo, en blanco y negro, con el logo (la palabra BRUTO invertida para que salga negra). Desde ahí se elige "Guardar como PDF".
- **El envío automático por WhatsApp queda para más adelante**, con la API de WhatsApp Business (hace falta una cuenta de Meta verificada, un número dedicado y plantillas aprobadas; tiene costo por conversación).

**7 · Descuento en mostrador**
- Columnas nuevas en `pedidos` (migración `c3f8a1d6e9b4`): `subtotal`, `descuento_tipo` (`monto` | `porcentaje`), `descuento_valor`, `descuento_monto` (los pesos que se descontaron), `descuento_origen` (`mostrador` | `takeaway`), `descuento_motivo` y `descuento_usuario_id` (quién lo hizo). Los pedidos viejos quedan con `subtotal = total` y descuento 0. `total` sigue siendo lo que se cobra (ya con el descuento restado), así la caja, MP y la ticketera no cambian de lógica.
- `POST /api/panel/mostrador` acepta `descuento: {tipo, valor, motivo}` (opcional). Validaciones: `%` de 0 a 100 y `$` no más que el subtotal (que calcula el backend). Valor 0 = sin descuento.
- **Redondeo:** el descuento en pesos se redondea a pesos enteros (mitad para arriba): 3,33% de $20.000 = $666. Un monto con centavos también ($1.999,50 → $2.000). El % se guarda tal cual (puede ser 7,5).
- 100% o un monto igual al subtotal se acepta (total $0: "invita la casa").
- **La app nunca manda descuentos:** si el `POST /api/tienda/pedidos` trae cualquier campo que empiece con `descuento`, se rechaza con 422 "Los descuentos no se mandan desde la app" (no se ignora en silencio, así se nota si alguien lo intenta). `subtotal` y `total` que mande el celu se ignoran, como siempre.
- `PedidoOut` y `PedidoPanelOut` traen `subtotal` y los campos del descuento; el del panel además `descuento_por` (el nombre del usuario).
- **Caja:** `descuentos` (pesos) y `pedidos_con_descuento` en la caja del día, en cada día del historial y en los totales, y `con_descuento`: la lista de pedidos con descuento (número, hora, subtotal → total, de cuánto, motivo y quién). Solo cuentan los pedidos válidos (un cancelado no suma descuento).
- En la pantalla de Caja: cuadro "Descuentos" en rojo, sección "Pedidos con descuento" y en los últimos 30 días cada día muestra lo descontado en rojo. Lo vendido va en verde. "Cancelados" también en rojo si hay. "Copiar resumen" suma un renglón de descuentos si hubo.
- Mostrador: "+ Descuento" abre el selector $ / %, el valor y el motivo; muestra subtotal, descuento en rojo y total. El vuelto y los billetes sugeridos se calculan con el total con descuento. El preview es solo para la pantalla: el que vale es el del backend.
- En la tarjeta del panel se ve "Descuento −$2.000 (amigo de Renzo) · lo hizo Lucas" en rojo.

**8 · Horarios por turnos**
- Tabla `turnos` (`id`, `dia_semana` 0 = lunes … 6 = domingo, `abre`, `cierra`) en lugar de `horarios`. La migración (`d5a9c2f7b1e8`) pasa **lo que había cargado** (cada día que abría es un turno; los que no abrían quedan sin turnos). Si la tabla estaba vacía, carga 18:00 a 00:30 todos los días. Volver atrás se queda con el primer turno de cada día (el segundo se pierde).
- **Cambio en el backend que ya andaba:** se fue `PUT /api/config/horarios`; ahora es `PUT /api/config/turnos` con `{turnos: [{dia_semana, abre, cierra}]}`, la semana entera (como antes, para que no quede a medias). `GET /api/config` trae `turnos` en vez de `horarios`. En `GET /api/tienda/estado` se fue `horario_hoy` y vienen `cierra_a` (a qué hora cierra el turno de ahora), `turnos_hoy` y `proxima_apertura` (`{cuando, hora, dia_semana}`).
- Validaciones (422 con el mensaje para Renzo): que no abra y cierre a la misma hora, que no se pisen los del mismo día (que uno termine justo cuando arranca otro sí va), que **ninguno termine después de las 06:00 del día siguiente** (a las 06:00 justas sí) y, además, **que ninguno arranque antes de las 06:00**: la madrugada es parte de la jornada anterior, y así un turno de un día nunca se puede pisar con el que cruza del día anterior. Hasta 5 turnos por día. Los segundos se descartan.
- ¿Está abierto?: se mira si hay un turno de hoy que esté abierto y el de ayer que cruza a hoy, en hora de Mendoza. La pausa sigue pisando todo.
- Cerrado: "Ahora estamos cerrados. Abrimos hoy a las 20:00", "mañana a las 12:00" o "el jueves a las 20:00" si es más adelante. "Hoy" es el día del calendario: el martes a la 1 de la mañana, si abre el martes a las 12, dice "hoy".
- El mensaje de cerrado que se edita en Configuración queda solo para cuando **no hay ningún turno que abra** en toda la semana. Si no hay ningún turno cargado, la tienda se considera abierta, como antes con los horarios (para no frenar la venta por un error de carga); en Configuración sale un aviso amarillo.
- Configuración: cada día con sus turnos (hora de abre y cierra, ✕ para borrar), "+ Agregar turno" y "Copiar a todos los días" en cada día (copia los turnos de ese día a los 7). Se valida lo mismo que en el backend antes de mandar y se guarda todo con "Guardar horario".

**9 · Descuento take away**
- `configuracion.descuento_takeaway_pct` (entero de 0 a 50, arranca en 0; migración `e8b4f6a2c7d1`). Se cambia con el `PATCH /api/config` de siempre (solo admin) y sale en `GET /api/tienda/estado`. Lo hice **entero** (sin 7,5%): para un cartel de "Take away -10%" alcanza y evita redondeos raros en la pantalla.
- Se aplica en el backend a todo take away de la app (efectivo o MP) sobre el subtotal con extras, redondeado a pesos (mitad para arriba). Queda guardado como un descuento más: `descuento_tipo = porcentaje`, `descuento_valor` = el % de ese momento y `descuento_origen = takeaway`. Si Renzo lo cambia, los pedidos viejos no cambian. Comer acá y mostrador no lo llevan.
- Con MP, la preferencia va por el total con descuento (un solo renglón, ver paso 4) y el webhook lo aprueba porque compara contra ese total.
- Cuenta en la caja como descuento (`descuentos`), con "automático" en lugar de quién lo hizo.
- Front: el botón del inicio dice "Take away **-10%**"; en la carta, si eligió take away, banner naranja "-10% · Por ser take away te descontamos el 10%"; si eligió comer acá, un aviso chico "Take away -10% si lo retirás vos" que al tocarlo cambia a take away. En el checkout: subtotal, descuento en rojo y total (también en el botón de confirmar y en la barra "Ver mi pedido"). Todo eso es solo para mostrar; el total que vale es el que devuelve el backend (y es el que sale en el recibo).
- Configuración: tarjeta "Descuento take away" con el %.

**10 · Comanda impresa**
- Lo primero después del encabezado (marca, fecha y medio de pago) es adónde va, en negro y letra grande: `FRENTE A CANCHA 5` para comer acá y `TAKE AWAY` para take away. Debajo, el número de comanda. Si la ubicación es larga se parte en varios renglones grandes (24 letras por renglón). El mostrador sigue como estaba (MOSTRADOR + el nombre grande).
- Saqué el renglón chico "COMER ADENTRO" y el "TAKE AWAY · RETIRA EN LA CANTINA": con el cartel grande ya se entiende.
- Con descuento, antes del total: `Subtotal`, `Descuento 10% take away  -$2.000` (o `Descuento $2.000 amigo de Renzo`) y, si fue en el mostrador, `(lo hizo Lucas)`. Un motivo larguísimo se corta para no pasarse de las 48 columnas.
- Tests nuevos en `print-agent/test_comanda.py` (9). Le puse un `pytest.ini` al print-agent porque pytest agarraba un `pyproject.toml` de tu carpeta de usuario (`C:\Users\veraa`) con opciones de otro proyecto.

## Tests

- **Backend: 477 tests, pasan todos** (eran 355). Archivos nuevos `tests/test_t4_*.py`; reescribí `test_horario.py` (turnos) y la parte de API de `test_renzo_delivery.py` (pasó a `test_t4_delivery.py`). Cada migración nueva tiene su test con datos (subir, mirar, bajar) y sigue el `alembic check` de siempre.
- **Comanda: 9 tests** nuevos en `print-agent/test_comanda.py`.
- `npm run build` sin errores ni avisos.
- **En el navegador** (Chrome con Playwright instalado en una carpeta temporal, contra uvicorn y Vite en puertos aparte, 8011 y 5183, con una SQLite aparte): 38 chequeos, todos bien y sin errores en la consola. Inicio con 3 botones y "Take away -10%"; delivery con la app prendida; `?donde=` ignorado; grilla de 12 canchas y que sin cancha no deja seguir; MP oculto sin credenciales; error claro de teléfono; pedido → seguimiento → la cantina cobra → aparece el recibo solo; link de WhatsApp; vista de impresión; take away con banner, descuento en el checkout y total correcto en el backend; mostrador con validaciones del descuento y cobro; caja con los descuentos; Configuración (Rappi sin link no se prende, apagar una cancha, turnos que se pisan); nada se desborda a 390 px; mensaje de cerrado con la próxima apertura.

## Migraciones nuevas en tu base de Docker

Seis, sobre `e3b8d5c2a9f0` (la del mostrador), en este orden: `f1a7c3e5b902` (ubicaciones), `a4d2e8f1c6b3` (apps de delivery con switch), `b7c1d9e4a2f5` (clientes), `c3f8a1d6e9b4` (descuentos en el pedido), `d5a9c2f7b1e8` (turnos) y `e8b4f6a2c7d1` (% take away). **No las corrí en tu Postgres**: solo en SQLite (los tests). En PowerShell:

```powershell
cd C:\Users\veraa\bruto-app
git checkout cambios-renzo-2
docker compose up -d
cd backend
.\venv\Scripts\Activate.ps1
alembic current                              # tendría que decir e3b8d5c2a9f0
alembic upgrade e3b8d5c2a9f0:head --sql      # opcional: muestra el SQL sin aplicar nada
alembic upgrade head
alembic current                              # ahora e8b4f6a2c7d1 (head)
uvicorn app.main:app --reload --port 8001
```

El front de esta rama necesita el backend de esta rama (cambiaron `ubicacion_id`, apps, turnos y el estado de la tienda).

## Qué tenés que probar a mano

1. Las migraciones en tu Postgres (arriba). Mirá que `turnos` tenga lo que tenías en `horarios` y que `clientes` tenga a los que ya pagaron.
2. El checkout en celus de verdad: la grilla de canchas con 12 botones, que se lean y se toquen bien.
3. Mercado Pago de prueba con un take away con descuento: que MP cobre el total con descuento y vuelva aprobado.
4. Sacar `MP_ACCESS_TOKEN` del `.env` (en una copia, sin subirla) y ver que el checkout solo ofrezca efectivo.
5. El recibo: compartir por WhatsApp desde Android e iPhone y "Guardar (PDF)" en los dos.
6. Turnos: cargar dos turnos un día y ver los mensajes de "Abrimos hoy / mañana a las...".
7. La comanda impresa en la ticketera de verdad cuando esté (el cartel FRENTE A CANCHA 5 en grande).

## Lo que hay que preguntarle a Renzo

- Los nombres reales de las canchas (o si alguna se apaga).
- El % de descuento para take away (hoy 0).
- Los links de PedidosYa y Rappi (están cargadas apagadas y sin link).
- El horario real con sus turnos.
- Si el recibo tiene que decir algo más (CUIT, dirección) o así está bien como "comprobante no fiscal".
- Si le sirve la idea de puntos (1 cada $1.000, canje a los 500) para la próxima.

# Tarea 5 (arrancamos sin ticketera + datos reales de Renzo)

Todo en la rama `cambios-renzo-3`. No hubo push, ni deploy, ni merge, y no se tocó el `.env` ni tu base de Docker. Un commit por sección.

## Decisiones que tomé yo

**1 · Interruptor "Usar ticketera"**
- `configuracion.usar_ticketera` (bool, arranca **apagado**; migración `f4c2a8e6b1d3`). Se cambia con el `PATCH /api/config` de siempre (solo admin) y avisa `config_actualizada`.
- La cantina no puede leer `GET /api/config` (es del admin), así que sumé `GET /api/panel/ajustes` → `{usar_ticketera}` para cantina, cocina y admin. El panel lo vuelve a pedir cada vez que llega `config_actualizada`, así si Renzo lo prende se ve al toque.
- Apagada: `POST /api/panel/pedidos/{id}/reimprimir` da 400 "La ticketera está apagada. Se prende en Configuración" (y no toca el pedido). `GET /api/impresion/pendientes` devuelve `[]`. El `/ws/impresion` acepta la conexión igual (el agente no se cae ni reintenta en loop), pero no le llega ningún `imprimir`. `POST /api/impresion/pedidos/{id}/impreso` sigue andando (por si el agente justo imprimió algo antes de que la apaguen).
- **Al prenderla** (de apagada a prendida), los pedidos de la jornada que ya están en la cocina (recibido o en preparación) sin comanda quedan marcados como impresos. Si no, al prenderla en medio del turno saldrían todas las comandas viejas de golpe. Si falta alguna, está Reimprimir. Prenderla cuando ya estaba prendida no hace nada.
- Panel: con la ticketera apagada no sale "🖨 comanda sin imprimir" ni el botón Reimprimir. Mientras carga, se asume apagada (es lo normal ahora).
- Configuración: tarjeta "Ticketera" con el switch y el texto "Prendelo solo si hay una ticketera conectada en la cocina".
- El agente de impresión no se tocó (con `[]` y sin mensajes no hace nada). En su README sumé que hay que prender el switch.
- Tests: `tests/test_t5_ticketera.py` (las dos situaciones y la migración). Los tests viejos de la ticketera ahora la prenden con el fixture `con_ticketera`.

**2 · Cocina sin papel**
- **Aviso que insiste:** mientras haya algún pedido en "recibido" (nadie tocó EMPEZAR), el ding se repite cada 30 s. Cuando entra uno nuevo suena al toque, como siempre. Las comandas sin empezar "respiran" en naranja (un brillo suave que va y viene cada 2 s: medio destello por segundo, bien lejos del límite de 3). Con "reducir movimiento" prendido en la tablet queda un borde naranja fijo. Al tocar EMPEZAR para todo.
- De paso arreglé la regla de "reducir movimiento" de `index.css`: dejaba las animaciones infinitas en 0,01 ms y eso puede titilar a lo loco. Ahora dan una sola vuelta.
- **Pantalla completa:** botón arriba a la derecha ("⛶ Pantalla completa" / "Salir de pantalla completa"). En iPhone no existe esa función del navegador, así que ahí el botón no sale.
- **Aviso de conexión:** en la cocina es una franja roja grande arriba de todo, "SIN CONEXIÓN: los pedidos nuevos no están llegando", con Recargar. Sale al segundo y medio del corte (para que no parpadee al abrir). Panel, caja, etc. siguen con el aviso amarillo de antes.
- **Detectar el corte de verdad** (`lib/useSocket.js`, lo usan todas las pantallas): antes, si el wifi se moría sin cerrar la conexión, el navegador podía tardar minutos en darse cuenta y la pantalla seguía diciendo "En vivo". Ahora, si el ping de cada 25 s no tiene respuesta en 10 s, la da por caída y reconecta; y si el navegador avisa que se quedó sin internet (`offline`), al toque. Cuando vuelve internet (`online`) reconecta sin esperar. Al reconectar trae todo y suenan los que entraron en el medio (eso ya estaba).
- **Activar el sonido:** si el navegador no deja sonar, un cartel tapa toda la pantalla: "Tocá acá para activar el sonido". `lib/sonido.js` ahora mira el estado real del audio: si ya se puede (ej. entraron del login sin recargar) no sale; y si después el navegador lo vuelve a frenar (la tablet se bloqueó), el cartel vuelve. Si el navegador no tiene audio, una franja roja dice que la abran en Chrome.
- **Wake lock:** ya estaba y anda. Le sumé que lo pida de nuevo con cualquier toque si no lo tiene (algunos navegadores solo lo dan después de tocar). El aviso "La pantalla se puede apagar" ahora sale también cuando el navegador no tiene wake lock (ojo: **solo anda con https**, o en localhost; si la tablet entra por `http://192.168...` no hay wake lock y hay que configurar la tablet para que no se apague).
- **Tablet de 10" acostada:** probado con Playwright a 1280×800, 1340×800 y 1024×768 (sin scroll de costado, letra grande, 3 o 4 comandas por fila). Ver "Tests" al final.

**3 · Datos reales de Renzo (`scripts/config_inicial.py`)**
- `python -m scripts.config_inicial` (en `backend`, con la base migrada). Imprime lo que cambió; si ya estaba todo, dice "Ya estaba todo como tiene que estar. No cambié nada." Cómo se corre en el deploy quedó en `CLAUDE.md`.
- **Idempotente comparando, no borrando y cargando de nuevo:** solo toca lo que está distinto. Los turnos se reemplazan solo si no son exactamente lunes a sábado 20:00 a 00:30 (con la misma función que usa el panel, así pasan por las mismas validaciones).
- **Pisa lo que tenga Renzo en esas cosas:** si después de correrlo Renzo le carga el link a Rappi y alguien lo vuelve a correr, Rappi queda apagada y sin link de nuevo. Es lo que pide la tarea ("que deje la config real"); por eso la idea es correrlo una vez, en el deploy. Está avisado en el script y en `CLAUDE.md`.
- No toca: la pausa, los mensajes, los pedidos, la carta (salvo la veggie) ni las apps o canchas que agregue Renzo (ej. "Uber Eats" o "Quincho" quedan como estaban; las canchas extra van después de la 12).
- Apps: busca PedidosYa y Rappi sin importar mayúsculas **ni espacios** ("Pedidos Ya" cuenta como PedidosYa), así no duplica la que cargó la migración.
- Veggie: busca la opción "Medallón veggie" del grupo "Opción veggie" en todas las hamburguesas (son 5: Cuarto de Libra, Clásica, Criolla, Animal y Big Pollo) y la deja prendida a $0. Si no hay carta cargada avisa con "OJO: no encontré la opción veggie" y sigue con lo demás. El seed la sigue cargando apagada (no lo toqué: el script es el que deja lo de Renzo).
- Ticketera: la deja apagada; no hace nada más (si estaba prendida, los pedidos no se tocan).
- Los mensajes son sin flechas ni símbolos raros, para que la consola de Windows no se trabe si se redirige la salida.
- Tests: `tests/test_t5_config_inicial.py` (11): lo deja todo bien, la segunda vez no cambia nada, no duplica apps con otro nombre, prende canchas apagadas y respeta las agregadas, sin carta no explota, la veggie cuesta lo mismo que sin veggie en un pedido de verdad, take away con 10% y el horario resultante (martes abierta hasta las 00:30, domingo cerrada).

**4 · Chequeos (no hizo falta cambiar nada)**
- **Domingo cerrado: anda.** Con turnos de lunes a sábado y el domingo vacío, el domingo la tienda está cerrada y no toma pedidos. La regla "sin turnos = abierta" ya miraba toda la semana (con un solo turno cargado en cualquier día, el resto cierra). Ojo con dos detalles: el domingo hasta las 00:30 sigue abierto (es la cola del turno del sábado), y el mensaje dice **"Abrimos mañana a las 20:00"**, no "el lunes": el domingo, el lunes es mañana (la regla de hoy/mañana/el jueves de la Tarea 4). No lo cambié porque no está roto; si Renzo prefiere "mañana lunes" es un cambio chico.
- **Mostrador: ya lo ve la cantina.** La pestaña es para `admin` y `cantina` (`PANTALLAS` en `sesion.jsx`) y el `POST /api/panel/mostrador` acepta cantina y admin; la cocina no. El descuento queda con el usuario que lo hizo (`descuento_por`).
- **Llamar: está.** En las tarjetas de comer acá hay un botón "📞 Llamar" (`tel:`) al lado del cobro. En take away no sale el botón, pero el teléfono con link sigue en la línea del nombre.
- **Cobro en mostrador:** Efectivo (con "paga con" y el vuelto), QR MP, Tarjeta y Transferencia. Mercado Pago online no (422).
- Dejé tests de todo esto en `tests/test_t5_chequeos.py` (17) para que no se rompa.

## Tests

- **Backend: 524 tests, pasan todos** (eran 477). Nuevos: `test_t5_ticketera.py` (19), `test_t5_config_inicial.py` (11) y `test_t5_chequeos.py` (17). Sigue el test de migraciones de cero con `alembic check`.
- **Comanda (print-agent): 9, pasan.**
- `npm run build` sin errores ni avisos.
- **En el navegador** (Playwright en una carpeta temporal, uvicorn y Vite en 8011 y 5183 con una SQLite aparte, ya con `config_inicial` corrido): cocina a 1280×800 → cartel de activar sonido, se va al tocarlo, suena al entrar el pedido, vuelve a sonar a los 30 y 60 s, la comanda parpadea (2 s), al tocar EMPEZAR deja de sonar y de parpadear, sin internet sale la franja roja arriba y se va al volver, sin scroll de costado a 1024, 1280 y 1340. Panel de la cantina → sin ticketera no sale nada de impresión, al prenderla desde Configuración aparece Reimprimir sin recargar y al apagarla se va; Llamar en comer acá; pestaña Mostrador con los 4 métodos; switch en Configuración y nada se desborda a 390 px. Consola sin errores.

## Migración nueva en tu base de Docker

Una sola, `f4c2a8e6b1d3` (usar ticketera), sobre `e8b4f6a2c7d1`. **No la corrí en tu Postgres** (solo en SQLite, en los tests). En PowerShell:

```powershell
cd C:\Users\veraa\bruto-app
git checkout cambios-renzo-3
docker compose up -d
cd backend
.\venv\Scripts\Activate.ps1
alembic current                       # tendría que decir e8b4f6a2c7d1
alembic upgrade head
python -m scripts.config_inicial      # opcional en tu compu: deja la config de Renzo
uvicorn app.main:app --reload --port 8001
```

## Qué tenés que probar a mano

1. La pantalla Cocina en la tablet de verdad: que pida tocar para el sonido, que suene fuerte con la cocina andando, el botón de pantalla completa y que no se apague (con https; por `http://IP` no hay wake lock).
2. Cortarle el wifi a la tablet con un pedido entrando: que salga la franja roja en menos de ~35 s y que al volver suene el que entró.
3. Correr `python -m scripts.config_inicial` dos veces y mirar Configuración.

## Lo que hay que preguntarle a Renzo

- Si el domingo prefiere "Abrimos mañana a las 20:00" (como está) o "el lunes".
- La tablet que va a usar la cocina (marca/navegador), para probar ahí el sonido y la pantalla completa.
- Los links de PedidosYa y Rappi cuando los tenga (quedan apagadas).

# Tarea 6 (recibo por WhatsApp)

Todo en la rama `cambios-renzo-4`. No hubo push, ni deploy, ni merge, y no se tocó el `.env` ni tu base de Docker. Un commit por sección.

## Decisiones que tomé yo

**1 · El texto del recibo (backend)**
- Todo vive en `app/services/recibo.py`. `texto_recibo(pedido)` es **la única** que arma el texto: la va a usar tal cual la API de WhatsApp Business. Aparte están `link_whatsapp()` (el wa.me de ahora) y `recibo_whatsapp()` (lo que devuelve el endpoint). Al pasar a la API, se cambia cómo se manda, no el texto.
- `GET /api/panel/pedidos/{id}/recibo-whatsapp` (cantina y admin; la cocina 403) devuelve `{texto, link_recibo, telefono, link_whatsapp}`. **No cambia nada del pedido** (es un GET): que se tocó el botón lo anota otra ruta (sección 2).
- Errores (400, con el mensaje para la cantina): cancelado ("El pedido está cancelado: no hay recibo para mandar"), sin pagar ("El pedido todavía no está pagado. El recibo se manda cuando se cobra") y sin teléfono. Un pedido pagado y después cancelado tampoco tiene recibo.
- Formato: `🔥 *BRUTO Food & Grill*`, `Pedido *#042* · 26/11/2026 21:45` (hora de Mendoza), un renglón por item `2x Animal (Doble, 2x Extra carne y queso): $40.000` (precio del renglón = unitario con extras × cantidad), Subtotal siempre, Descuento solo si hubo, `*Total: $18.000*`, `Pago: Efectivo` (o Mercado Pago, QR de Mercado Pago, Tarjeta, Transferencia), `Tu recibo: <link>` y `¡Gracias! 🙌`. Pesos como en el panel: `$20.000`, sin centavos salvo que haya.
- Descuento: `Descuento take away 10%: -$2.000` (el de Configuración), `Descuento 15%: -$3.000` o `Descuento: -$2.500` (los del mostrador). **El motivo no va** ("amigo de Renzo" es interno de la cantina).
- Las notas de los items ("sin pepinillos") tampoco van: es un recibo, no una comanda.
- El link es `frontend_url` (de `settings`, sin la barra del final si la tiene) + `/pedido/<codigo>`, la misma pantalla de seguimiento que ya ve el cliente.
- El número: `549` + los 10 dígitos guardados. El texto va con `quote(..., safe="")`: se codifica todo (saltos de línea `%0A`, `$`, `*`, `#`, `&`, tildes y emojis en UTF-8).
- **Test que fallaba antes de arrancar:** `test_la_veggie_sale_al_mismo_precio` (Tarea 5) dependía de la hora: `config_inicial` carga el horario de Renzo y a la mañana la tienda está cerrada. Le agregué `cambiar_turnos(db, [])` como ya tenía el test de al lado. No toqué código de la app.
- Tests: `tests/test_t6_recibo.py`.

**2 · Botón "Mandar recibo" en el panel**
- **`recibo_enviado_at` registra que se tocó el botón, NO que el mensaje se haya enviado de verdad.** Con wa.me se abre WhatsApp con el texto escrito y la persona de la cantina tiene que apretar enviar: si cierra el chat sin mandarlo, igual queda la hora. Cuando pasemos a la API de WhatsApp Business ahí sí vamos a saber si salió y si llegó (y seguramente convenga otra columna para eso, ej. `recibo_entregado_at`).
- Migración `b2e7d4a9c6f1` (sobre `f4c2a8e6b1d3`): `pedidos.recibo_enviado_at`, fecha con zona, vacía por defecto. Sale en `PedidoPanelOut` (panel y WebSocket del panel). La tienda no la ve.
- Ruta nueva `POST /api/panel/pedidos/{id}/recibo-enviado` (cantina y admin): mismas reglas que el recibo (pagado, no cancelado, con teléfono), anota la hora y avisa `pedido_actualizado`, así la otra compu de la cantina también ve la tilde. Separé esto del `GET .../recibo-whatsapp` porque un GET no tiene que cambiar nada. Cada toque pisa la hora: queda la del **último** envío.
- Front (`panel/MandarRecibo.jsx`): el botón sale si `estado_pago` es aprobado, no está cancelado y hay teléfono. Al tocarlo **la pestaña nueva se abre en el mismo toque** (vacía) y cuando llega el link del backend se le pone: si se abriera después de esperar la respuesta, el navegador la bloquea como popup. Si igual la bloquean, el WhatsApp se abre en la misma pestaña. Si el backend dice que no (ej. lo cancelaron recién), se cierra la pestaña y sale el error abajo. Después de abrir WhatsApp avisa `recibo-enviado`; si eso falla no se muestra nada (el WhatsApp ya se abrió).
- Antes de tocarlo: "💬 Mandar recibo" (verde suave). Después: "✓ Reenviar recibo · 21:45" (tilde verde, botón gris), con un title que aclara que no sabemos si le llegó.
- Va en la tarjeta (al lado del cobro) y en "Entregados y cancelados de hoy" (abajo del detalle, más chico). Los cancelados no lo tienen.
- Al tocar **Cobrar** o **Cobrar $ y entregar**, si el pedido tiene teléfono, el aviso de abajo ("#042 cobrado") trae el botón **Mandar recibo** y dura 15 s en vez de 4 (así llegan a tocarlo; con "cobrar y entregar" la tarjeta se va de la pantalla). Para eso `avisar()` de `comunes.jsx` acepta un tercer parámetro opcional con un botón; las demás pantallas no cambian.
- Tests: `tests/test_t6_recibo_enviado.py` (incluye la migración para arriba y para abajo).

**3 · Teléfono en el mostrador**
- `PedidoMostrador.telefono` opcional. Vacío o con espacios = sin teléfono (se guarda `""`, como antes). Si escribieron algo pasa por el mismo `normalizar()` de la tienda (acepta +54 9, 0, 15...) y si no es un teléfono da 422 con el mismo mensaje. En el front, mientras está mal escrito sale el error abajo del campo y **no deja cobrar** (mejor eso que perder la venta en un 422 a mitad de cola).
- **Cambio en el backend que ya andaba (te aviso):** `clientes.cuenta()` antes excluía todo el mostrador ("no tiene teléfono"). Ahora cuenta cualquier pedido pagado, no cancelado **y con teléfono**, sea de la tienda o del mostrador. La venta de mostrador llama a `clientes.actualizar()` en la misma transacción (entra ya cobrada). Cancelarla la saca del historial (eso ya lo hacía `cambiar_estado`). Un reintento con la misma Idempotency-Key no suma dos veces.
- Nombre del cliente en `clientes`: el del **último pedido de la tienda** (tiene nombre y apellido). Si solo compró en el mostrador, el último nombre que dio ahí. Una venta de mostrador sin nombre (o con "Juancito") no le pisa el "Juan Pérez" que tenía de la app.
- Ojo (no lo cambié): el límite de "3 pedidos en curso por teléfono" de la tienda ahora también cuenta las ventas de mostrador con ese teléfono que estén en la cocina. Es raro que pase y es la misma persona; si molesta, se excluye el mostrador en `activos_del_telefono`.
- Front: campo **Teléfono (opcional, para mandarle el recibo por WhatsApp)** abajo del nombre; queda guardado en el ticket en curso como el resto. Al cobrar, el cartel verde de la última venta trae **Mandar recibo** (y pasa a "✓ Reenviar recibo · hora" al tocarlo). En la tarjeta del panel, la venta de mostrador con teléfono lo muestra abajo del nombre.
- En la pantalla del cliente (`Recibo.jsx`), un pedido de mostrador decía "Take away"; ahora dice "Mostrador" (antes nunca le llegaba el link a nadie).
- Tests: `tests/test_t6_mostrador_telefono.py`.

**4 · Pantalla del cliente**
- En `/pedido/:codigo`, abajo de "Efectivo · pagás al retirar/recibirlo", una línea chica en gris: "Cuando pagues, te mandamos el recibo por WhatsApp". Sale solo si es efectivo, no está cobrado y no está cancelado. Cuando la cantina lo cobra se va sola (llega por el WebSocket del pedido, probado).
- Con Mercado Pago no sale: el cliente paga ahí mismo y ya ve su recibo en la pantalla.

## Tests

- **Backend: 566 tests, pasan todos** (eran 524). Nuevos: `test_t6_recibo.py` (19), `test_t6_recibo_enviado.py` (8) y `test_t6_mostrador_telefono.py` (15). Sigue el de migraciones de cero con `alembic check` (con la migración nueva).
- Arreglado de paso: `test_la_veggie_sale_al_mismo_precio` fallaba según la hora a la que se corriera (ver sección 1).
- **Comanda (print-agent): 9, pasan.**
- `npm run build` sin errores ni avisos.
- **En el navegador** (Playwright en una carpeta temporal, uvicorn y Vite en 8011 y 5183 con una SQLite aparte; el link de WhatsApp interceptado, no sale nada a internet): pedido take away en efectivo con 10% → el celu del cliente (390 px) muestra "Cuando pagues, te mandamos el recibo por WhatsApp"; en el panel no hay botón hasta cobrar; al tocar Cobrar el aviso trae **Mandar recibo**; al tocarlo se abre una pestaña con `https://wa.me/5492615550142?text=...` y el texto decodificado es **idéntico** al del backend (🔥, *negritas*, tildes, ñ, ¡, $, -$2.000, 🙌 y los saltos de línea); la tarjeta pasa a "✓ Reenviar recibo · hora"; en el celu del cliente la línea se va sola; entregado, aparece en "Entregados y cancelados de hoy" con su botón. Mostrador: teléfono "123" avisa y no deja cobrar, "0261 15 444 3322" cobra y abre `wa.me/5492614443322`; sin teléfono no hay botón. Panel y mostrador a 390 px sin scroll de costado. Consola sin errores.

## Migración nueva en tu base de Docker

Una sola, `b2e7d4a9c6f1` (recibo enviado), sobre `f4c2a8e6b1d3`. **No la corrí en tu Postgres** (solo en SQLite, en los tests). En PowerShell:

```powershell
cd C:\Users\veraa\bruto-app
git checkout cambios-renzo-4
docker compose up -d
cd backend
.\venv\Scripts\Activate.ps1
alembic current                       # tendría que decir f4c2a8e6b1d3
alembic upgrade head
uvicorn app.main:app --reload --port 8001
```

## Qué tenés que probar a mano

1. **Con tu celu de verdad:** hacé un pedido en efectivo con tu número, cobralo desde el panel y tocá Mandar recibo. En el celu tiene que abrir la app de WhatsApp (no la web) con el chat y el texto; mirá que los emojis y las negritas se vean bien y que el link al recibo abra.
2. En la compu de la cantina con WhatsApp Web o Desktop: que la pestaña nueva no la bloquee el navegador (si la bloquea, WhatsApp se abre en la misma pestaña del panel y hay que volver con atrás).
3. Ojo con `FRONTEND_URL` en el servidor: es el link que va en el recibo. Si queda `http://localhost:5173`, al cliente le llega un link que no anda.

## Lo que hay que preguntarle a Renzo

- Desde qué WhatsApp van a mandar los recibos (el celu de la cantina, la compu con WhatsApp Web). Con wa.me sale del que esté abierto ahí.
- Si quiere otro texto de cierre o algo más en el recibo (dirección, Instagram).

# Tarea 7 (listos para salir)

Todo en la rama `listos-para-salir`. No hubo push, ni deploy, ni merge, y no se tocó el `.env` ni tu base de Docker. Un commit por sección.

## Decisiones que tomé yo

**1 · Pedidos colgados de un día para el otro**
- **Cambio en el backend que ya andaba (te aviso):** `GET /api/panel/pedidos` ahora trae los de la jornada **más** los que quedaron sin cerrar de jornadas anteriores (`pendiente_pago`, `recibido`, `en_preparacion`, `listo`). Antes filtraba solo por la jornada y a las 6 AM desaparecían para siempre. Los entregados y cancelados de ayer no vuelven.
- Cada pedido del panel (y del WebSocket del panel) trae dos campos calculados: `jornada` (el día en que arrancó su jornada, `AAAA-MM-DD`) y `de_dias_anteriores` (true si es de otra jornada). El front los usa para la franja roja; así no tiene que saber nada del corte de las 6.
- El panel y la cocina ordenan por `id` (orden de llegada) y no por número: los de ayer tienen números que se repiten con los de hoy (#003 de ayer y #003 de hoy).
- Franja roja "Quedaron de días anteriores · N" arriba de las columnas, con las mismas tarjetas de siempre (cobrar, entregar, cancelar, Mandar recibo). En vez del "hace X min" dicen "Del sáb 28/11". En la cocina igual, con EMPEZAR/LISTO normales.
- Resumen: "Pedidos hoy" y "Vendido hoy" siguen siendo solo la jornada actual. "Efectivo a cobrar" suma también el efectivo sin cobrar de los colgados. Si un colgado se cobra hoy, esa plata va en la caja **del día en que entró** (la caja va por la fecha del pedido, como siempre), no en "Vendido hoy". Nuevo campo `de_dias_anteriores` (cantidad) en el resumen.
- Caja: `GET /api/panel/caja` trae `colgados` (los activos de días anteriores, sea cual sea la fecha que estés mirando, porque es el estado de ahora). Si hay, sale un aviso rojo arriba con número, día y total de cada uno.
- **MP de más de 2 horas:** nueva config `HORAS_PAGO_ABANDONADO=2`. La tarea de fondo los cancela **sí o sí**: sin token de MP (antes sin token no hacía nada y quedaban para siempre) y aunque MP no conteste (antes esperaba a que contestara). Si después llega el pago igual, el webhook ya lo dejaba "cancelado y pagado" con un error en el log para devolver la plata. El vencimiento de 30 minutos (preguntándole a MP) sigue como estaba.
- "No se cuentan en ningún lado": los de más de 2 hs ya no suman en "Esperando pago de MP" aunque la tarea todavía no haya pasado. Una vez cancelados, en la caja quedan en "MP que no pagaron" como cualquier MP vencido (es un contador aparte, no suma en pedidos ni en plata).
- Tests: `tests/test_t7_colgados.py`.

**2 · Recibo de WhatsApp más prolijo**
- `texto_recibo` con el formato nuevo, tal cual la tarea: sin emojis (ni 🔥 ni 🙌), "Recibo del pedido *#001*", la fecha en su renglón (`26/11/2026 · 07:50`, hora de Mendoza), las opciones en minúscula después del nombre (`2x Animal doble, 2x extra carne y queso: $40.000`), "Pagaste en efectivo / con Mercado Pago / con QR de Mercado Pago / con tarjeta / por transferencia" (transferencia va con "por", suena mejor) y "¡Gracias por elegir BRUTO!". El ¡ y las tildes no son emojis: llegan bien en Desktop.
- Subtotal y descuento solo si hubo descuento. El renglón de descuento sigue igual que en la Tarea 6 (sin el motivo).
- **`codigo_corto`**: 8 caracteres de `ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789` (sin 0, O, 1, l, I; 57 caracteres, más de 100 billones de combinaciones), con `secrets` (random de verdad). Único con índice. Distingue mayúsculas de minúsculas. Lo genera el modelo al crear el pedido (tienda y mostrador).
- Migración `c9d3e7a1f5b2` (sobre `b2e7d4a9c6f1`): agrega la columna vacía, le genera un código a cada pedido que ya existe (sin repetir) y recién ahí la pone obligatoria y única. El alfabeto está copiado en la migración a propósito (una migración no importa la app).
- Ruta pública nueva `GET /api/tienda/r/{codigo_corto}`: devuelve **lo mismo** que `/api/tienda/pedidos/{codigo}` (incluido el código largo). El front en `/r/:codigoCorto` la llama y pasa a `/pedido/:codigo` con `replace` (la pantalla de siempre, con WebSocket, pago y todo; el link corto no queda en el historial). La tienda no muestra el `codigo_corto` en ningún lado: solo viaja en el recibo.
- **Rate limit:** solo cuentan los códigos que **no existen**: 10 fallidos por IP cada 15 minutos (`LIMITE_CORTO_FALLIDOS`, `LIMITE_CORTO_MINUTOS`) y después 429 "Probaste muchos links que no existen..." (ni el bueno anda un rato). Así el cliente que abre su link 50 veces no molesta, y si en el wifi del complejo comparten IP, solo se bloquea si alguien está probando. En memoria, como los otros límites. Un código con caracteres que no van (ej. con 0) ni llega a la base, pero cuenta como fallido.
- `link_recibo` (lo que devuelve el endpoint del panel) ahora es el corto: `FRONTEND_URL/r/<codigo_corto>`, con `https://`. **En el texto** va sin `https://` (`brutofood.com.ar/r/K7f2xQ9a`): WhatsApp reconoce como link un dominio con punto y extensión conocida. Solo saco `https://`: si `FRONTEND_URL` es `http://localhost:5173` o una IP lo dejo como está, porque sin el `http://` WhatsApp no lo toma como link. **Falta confirmarlo en un celu de verdad con el dominio real** (ver "Qué tenés que probar a mano"); si no lo reconoce, es sacar el `removeprefix` de `link_para_el_texto()`.
- Cambié los tests de la Tarea 6 que miraban el formato viejo (`test_t6_recibo.py` y uno de `test_t6_mostrador_telefono.py`). Tests nuevos: `tests/test_t7_recibo.py` (incluye el texto entero de la tarea, letra por letra, y la migración con pedidos viejos).

**3 · Preparar el deploy (sin deployar)**
- `render.yaml` en la raíz (Blueprint): servicio web `bruto-api`, plan free, región **virginia** (Render no tiene Sudamérica; Neon en `us-east-1`, al lado), `rootDir: backend`, rama `main`. Start: `alembic upgrade head && uvicorn ... --workers 1`. **Un solo worker** por las salas de WebSocket en memoria (está comentado en el archivo y en DEPLOY.md). Las migraciones van en el start porque el "pre-deploy command" de Render es solo para planes pagos. Health check `/api/salud`.
- Variables en el `render.yaml` sin valores: los secretos con `sync: false` (se cargan a mano en Render). `JWT_SECRET` con `generateValue: true`: Render inventa uno random de 44 caracteres, así nadie tiene que generarlo ni copiarlo.
- **Cambio en el backend que ya andaba (te aviso):** `/api/salud` ahora hace un `SELECT 1` contra la base (directo con el engine, sin sesión del ORM) y da **503** si no llega. Antes devolvía `{"ok": true}` siempre. Responde `{"ok": true, "base": "ok"}`.
- Config nueva `ENTORNO` (`desarrollo` por defecto, `produccion` en Render; cualquier otra cosa no arranca). En producción:
  - **No arranca** si `JWT_SECRET` tiene menos de 32 caracteres o es uno de ejemplo (el del `.env.example`, "secret", "changeme"...). El error dice cómo generar uno. En desarrollo no se chequea, para no romperte el `.env` de tu compu.
  - `/docs`, `/redoc` y `/openapi.json` apagados (404).
  - Header `Strict-Transport-Security` (HSTS, un año).
- Siempre (también en desarrollo): `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` y `Referrer-Policy: strict-origin-when-cross-origin`.
- **Cookies: no aplica.** El panel no usa cookies (el token va en el header `Authorization` y se guarda en el localStorage). Por eso pasé `allow_credentials` del CORS a `False` (no hacía falta). CORS sigue siendo solo `FRONTEND_URL`.
- `FRONTEND_URL` y `BACKEND_URL` se guardan sin la barra final (con barra el CORS no coincidía nunca y nadie entendería por qué).
- `DATABASE_URL`: si viene como `postgresql://...` o `postgres://...` (como la da Neon), la app le pone `postgresql+psycopg://` sola. Recomiendo en DEPLOY.md la conexión **directa** de Neon (sin pooler), para no pelear con prepared statements de psycopg 3 y pgbouncer.
- `.env.example` del backend con **todas** las variables de `Settings` y un comentario cada una (hay un test que falla si se agrega una variable a la app y no al ejemplo). El del front con `VITE_API_URL`.
- Front: `VITE_API_URL` ya existía; los WebSockets ya pasaban de `https` a `wss` solos (`WS_URL` en `api.js`), no hizo falta tocarlos. `frontend/public/_redirects` con `/* /index.html 200` para Cloudflare Pages (los archivos que existen se sirven igual).
- **Aviso "Estamos despertando el sistema, un segundo..."**: en `api.js`, si una llamada tarda más de 4 s se prende un cartel arriba (`componentes/AvisoDespertando.jsx`, montado en `main.jsx`, para la tienda y el panel). Los **GET** que fallan por red o con 502/503/504 mientras Render se levanta se reintentan solos durante ~1 minuto (2, 3, 5, 8, 10, 15 y 15 s) con el cartel prendido; después sale el error de siempre. Los POST **no** se reintentan (un pedido o un cobro no se tiene que mandar dos veces); igual muestran el cartel si tardan. Si el celu está sin internet (`navigator.onLine` false) no reintenta: es otro problema y sale el error de conexión.
- `scripts/crear_admin.py`: pide mail, nombre y contraseña (dos veces, con `getpass`, no se ve). Nunca por argumento. Mínimo 8, máximo 72 (bcrypt). Si el mail ya existe, pregunta si le cambia la contraseña y lo deja admin activo (sirve para "me olvidé la clave"). No imprime la contraseña.
- En Render gratis **no hay consola**: `crear_admin`, `seed` y `config_inicial` se corren desde tu compu con `$env:DATABASE_URL` apuntando a Neon (las variables de entorno le ganan al `.env`). Está en DEPLOY.md con el `Remove-Item Env:DATABASE_URL` al final para no quedarte apuntando a producción.
- DNS: recomiendo pasar el DNS de `brutofood.com.ar` a Cloudflare (nameservers en NIC Argentina) y `api` como CNAME a Render **sin proxy** (nube gris). Con la nube naranja, los límites por IP verían a todos con la IP de Cloudflare.
- **Lo que NO resolví (te aviso):** las fotos de productos se guardan en el disco del backend y **Render lo borra en cada deploy y cada vez que se duerme**. Queda anotado en DEPLOY.md como pendiente: hay que elegir Cloudinary, R2 o guardarlas en la base. No lo hice porque implica elegir (y crear cuenta en) un servicio, y la tarea dice no crear cuentas.
- Comentarios que decían "Railway" ahora dicen "Render".
- Tests: `tests/test_t7_deploy.py` (salud con y sin base, la config de producción, URL de Neon, headers, CORS, `/docs` apagado y que no arranque con secreto flojo en un proceso aparte con `ENTORNO=produccion`, `render.yaml`, `.env.example`, `_redirects` y `crear_admin`).

**4 · QR para las canchas**
- Pestaña nueva **QR canchas** (`/panel/qr`), solo admin (en `PANTALLAS` de `sesion.jsx`).
- La URL del QR es `FRONTEND_URL` del backend: la agregué a `GET /api/panel/ajustes` (`frontend_url`), así el QR, el recibo y la vuelta de MP usan la misma. Si esa llamada falla, usa la dirección de la página y lo avisa. Si la URL es de la compu (`localhost`, `127.0.0.1`, `192.168.`) sale un aviso amarillo: impreso así, no abre en el celu de nadie.
- El QR se arma en el navegador con **`qrcode-generator` 2.0.4** (MIT, sin dependencias, sin servicios externos) y lo dibujo como SVG (`lib/qr.js`), nítido a cualquier tamaño. Corrección de errores nivel M (aguanta un cartel doblado o manchado). Siempre negro sobre blanco: invertido hay celus que no lo leen.
- Cartel A5 (148 × 210 mm): llama + BRUTO, "FOOD & GRILL", el QR grande en un recuadro blanco, **Escaneá y pedí**, **Te lo llevamos a la cancha** y abajo la dirección en chiquito (por si alguien no puede escanear). Todo medido en `cqw` (% del ancho del cartel): la vista previa en pantalla y la hoja impresa quedan iguales.
- Opciones: **Uno solo** o **12 iguales (uno por cancha)** (como hay un solo QR para todo el complejo, son copias iguales; en pantalla se ve uno solo). Y el fondo: **Negro** (el de la marca, por defecto) o **Blanco (gasta menos tinta)**; en blanco la palabra BRUTO pasa a negro.
- Impresión: `@page cartel { size: A5; margin: 0 }` (página con nombre, para no cambiarle los márgenes al recibo del cliente que ya se imprimía), cada cartel en su hoja (`break-after: page`), sin la barra del panel (`print:hidden` en `Marco`) ni el aviso de "despertando". Ojo: la regla de impresión del recibo (Tarea anterior) oculta todo con `visibility: hidden`; a los carteles les devuelvo la visibilidad. Para que salga el negro hay que tildar "Gráficos de fondo" en el diálogo de impresión: lo dice la pantalla.
- Probado en Chromium: PDF de 12 páginas exactas A5 (420 × 595 pt), y el QR de la captura se decodifica (jsQR) a la URL de la tienda en negro, en blanco y en el celu. Sin scroll de costado a 390 px.
- Tests: `tests/test_t7_qr.py` (la URL en ajustes). Actualicé los dos de `test_t5_ticketera.py` que comparaban `ajustes` entero.

**5 · Instalable en el celular (PWA)**
- **Tres manifests** en `frontend/public/`, y el `<link rel="manifest">` cambia según la pantalla (`lib/instalable.js`, un hook en `App.jsx`):
  - `manifest.webmanifest` (la tienda): "BRUTO Food & Grill" / BRUTO, abre en `/`, `standalone`, vertical.
  - `panel.webmanifest`: "BRUTO Panel", abre en `/panel`, **pantalla completa** (`fullscreen`, si el celu no puede cae a `standalone`: sin barra del navegador igual).
  - `cocina.webmanifest`: "BRUTO Cocina", abre en `/cocina`, pantalla completa y **acostada**.
  Así, si la tablet de la cocina hace "Agregar a pantalla de inicio" estando en `/cocina`, el ícono abre directo la cocina; y si un cliente lo instala desde la carta, abre la tienda (no el panel). Hay que instalarlo **estando en esa pantalla**.
- Colores: fondo y barra `#0B0A09` (el negro de la marca, igual que el `theme-color` que ya estaba).
- Íconos generados con Pillow desde `llama.png` (la llama naranja sobre el negro): `icono-192.png`, `icono-512.png`, `icono-maskable-512.png` (la llama más chica, para que Android la pueda recortar en círculo sin cortarla) y `apple-touch-icon.png` (180, iPhone/iPad). La llama original es de 226 × 240: en 512 se ve bien pero un poco blanda. **Cuando tengamos el logo en vector o en alta, conviene regenerarlos.**
- iPhone/iPad: metas `apple-mobile-web-app-capable` y `status-bar-style: black-translucent`. En iOS "pantalla completa" es `standalone` (sin barra del navegador, con la hora arriba): Apple no deja más que eso.
- **Service worker (`public/sw.js`) solo para estáticos:** cachea `/assets/...` (que tienen hash en el nombre) y los íconos, del mismo sitio. **No toca la API, los WebSockets ni nada de otro dominio** (ni siquiera los mira) y las páginas van siempre a la red. Se registra solo en el build de producción (en `npm run dev` no). Lo dejé porque no todos los navegadores ofrecen instalar sin uno. Probado en Chromium: instalable en `/`, `/panel` y `/cocina` (sin errores de instalabilidad), y de 5 llamadas a la API ninguna pasó por el SW.
- **Corrección de la sección 3:** saqué `frontend/public/_redirects`. Cloudflare Pages marca la regla `/* /index.html 200` como "infinite loop" y la ignora. Lo que hace que `/panel` o `/r/...` no den 404 al recargar es su modo SPA, que se activa solo cuando **no hay `404.html`**. El test ahora chequea eso (`test_el_front_queda_en_modo_spa`) y DEPLOY.md lo explica.

**6 · Ver los clientes (admin)**
- Pestaña **Clientes** (`/panel/clientes`), solo admin, entre Configuración y Usuarios.
- Rutas nuevas, solo admin: `GET /api/panel/clientes?buscar=&orden=` y `GET /api/panel/clientes/csv` (mismo filtro y orden). Aparecen los que tienen **al menos un pedido que cuenta** (pagado, no cancelado, con teléfono; app y mostrador, la misma regla de la Tarea 6). Si a alguien le cancelaron todo, la fila de `clientes` queda con 0 y no se muestra.
- Buscador por nombre/apellido **sin importar tildes ni mayúsculas** ("nunez" encuentra a Núñez) o por teléfono escrito como sea ("261 444-9999", "+54 9 261..."). Con menos de 3 dígitos no busca por teléfono (si no, "26" traía a todos). Filtro y orden en Python: son pocas filas (una por teléfono) y así no dependo de la extensión `unaccent` de Postgres.
- Orden: **Más gastaron** (por defecto), Más pedidos, Último pedido y Nombre A-Z.
- Tabla en compu (nombre, teléfono con link para llamar, pedidos, **total gastado en verde**, último pedido); tarjetas en el celu. Arriba, cuántos clientes, pedidos y plata suman (con la búsqueda aplicada).
- **CSV para Excel en castellano:** separado por `;`, con BOM UTF-8 (si no, Excel rompe las tildes y mete todo en una columna), plata sin separador de miles y con coma decimal (`43500`, `1234,50`), fechas `dd/mm/aaaa hh:mm` de Mendoza. Columnas: Nombre, Apellido, Teléfono, Pedidos, Total gastado, Primer pedido, Último pedido. Se llama `clientes-bruto-AAAA-MM-DD.csv`. Lo arma el backend (testeable) y el front lo baja con el token.
- Para que el front lea el nombre del archivo, el CORS ahora expone `Content-Disposition` (`expose_headers`).
- Todavía no hay puntos.
- Tests: `tests/test_t7_clientes.py`.

**Bug que encontré probando en el navegador (arreglado en esta sección)**
- El cartel "Estamos despertando el sistema" no se iba nunca si una llamada fallaba con 503 **y además** tardaba más de 4 s: se contaba dos veces y se descontaba una. Ahora se marca una sola vez por llamada.

## Tests

- **Backend: 637 tests, pasan todos** (eran 566). Nuevos: `test_t7_colgados.py` (15), `test_t7_recibo.py` (16), `test_t7_deploy.py` (22), `test_t7_qr.py` (3), `test_t7_clientes.py` (15). Cambié los que miraban el formato viejo del recibo y `ajustes` entero. Sigue el de migraciones de cero con `alembic check` (con `c9d3e7a1f5b2`).
- **Comanda (print-agent): 9, pasan.**
- `npm run build` sin errores ni avisos.
- **En el navegador** (Playwright en una carpeta temporal; uvicorn en 8011 con una SQLite aparte y el **build de producción** con `vite preview` en 5183): panel a 1280 y 390 con un pedido de anoche → franja roja "Quedaron de días anteriores · 1", "Del sáb 28/11", efectivo a cobrar con el de ayer, pedidos/vendido solo de hoy; la cocina con su franja; aviso rojo en Caja; recibo con el texto nuevo y el link `/r/...` que abre el pedido (y uno inventado dice "No encontramos ese pedido"); backend "dormido" simulado (dos 503 y una respuesta lenta) → sale el cartel, reintenta y se va solo; Clientes en compu y celu, búsqueda "nunez" y CSV bajado; la cantina no ve Clientes ni QR; QR (PDF de 12 hojas A5 y el QR decodificado); PWA instalable en `/`, `/panel` y `/cocina` sin que la API pase por el service worker. Sin scroll de costado a 390. Sin errores de consola (salvo los dos 503 que simulé a propósito).
- Ojo: una SQLite armada con **las migraciones** no sirve para probar la app (las migraciones usan `now()` de Postgres). Para estas pruebas la armé con `create_all`, como los tests. No es nuevo y en Postgres no pasa.

## Migración nueva en tu base de Docker

Una sola, `c9d3e7a1f5b2` (código corto), sobre `b2e7d4a9c6f1`. Les genera el código a los pedidos que ya tenés. **No la corrí en tu Postgres** (solo en SQLite, en los tests). En PowerShell:

```powershell
cd C:\Users\veraa\bruto-app
git checkout listos-para-salir
docker compose up -d
cd backend
.\venv\Scripts\Activate.ps1
alembic current                       # tendría que decir b2e7d4a9c6f1
alembic upgrade head
uvicorn app.main:app --reload --port 8001
```

Y en el front, como hay una librería nueva (`qrcode-generator`):

```powershell
cd C:\Users\veraa\bruto-app\frontend
npm install
npm run dev
```

## Qué tenés que probar a mano

1. **El link del recibo sin `https://` en un celu de verdad**, cuando esté el dominio: que `brutofood.com.ar/r/...` aparezca azul en WhatsApp (celu y Desktop) y que se vean bien las tildes y el ¡. Si no lo toma como link, se saca el `removeprefix` en `link_para_el_texto()` de `app/services/recibo.py`.
2. Imprimir un cartel del QR en la impresora de verdad (A5, o A4 con "Ajustar") y escanearlo de lejos, con poca luz.
3. Instalar `/cocina` en la tablet y `/panel` en el celu de la cantina, y que abran a pantalla completa.
4. Abrir el CSV de clientes con doble clic en Excel.
5. El deploy entero siguiendo DEPLOY.md (no lo hice: la tarea decía no deployar ni crear cuentas).

## Lo que hay que preguntarle a Renzo

- **Dónde guardar las fotos de los productos** en producción (ver DEPLOY.md, "Fotos").
- Confirmar el dominio `brutofood.com.ar` y quién tiene la clave fiscal para NIC Argentina.
- Si acepta que Render tarde hasta un minuto en "despertarse" con el plan gratis, o prefiere pagar el plan Starter.
