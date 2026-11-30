# TAREA 7 — Listos para salir

Rama: `listos-para-salir` (sale de `cambios-renzo-4`).
Leé `CLAUDE.md` y `DECISIONES.md` antes de arrancar.

## Reglas de siempre

- No hagas push, no toques `.env`, no hagas deploy, no crees cuentas en ningún servicio.
- Cada cambio de base va con su migración de Alembic.
- Un commit por sección. Tests para cada cosa nueva y que pasen los que ya estaban.
- Toda decisión que tomes por tu cuenta, anotala en `DECISIONES.md`.
- Si alguna sección ya está hecha (puede que haya corrido parte de esto antes), verificala, completá lo que falte y decímelo en el resumen.
- Cuando termines, pará y mostrame un resumen. No mergees nada.

---

## 1. Bug: pedidos que quedan colgados de un día para el otro

Hoy los pedidos activos (pendiente_pago, recibido, en_preparacion, listo) de una jornada anterior desaparecen del panel y de /cocina cuando cambia la jornada a las 6 AM. Quedan colgados para siempre y nadie los puede cerrar.

- El panel y /cocina muestran **todos** los pedidos activos, sean de la jornada que sean. Los de jornadas anteriores van en una franja roja arriba de las columnas: "Quedaron de días anteriores", con la fecha. Se pueden cobrar, entregar o cancelar normal.
- Los números de arriba (pedidos hoy, vendido hoy) siguen contando solo la jornada actual. "Efectivo a cobrar" incluye lo pendiente de días anteriores.
- En Caja, si hay pedidos activos de días anteriores, un aviso en rojo.
- Los `pendiente_pago` de Mercado Pago con más de 2 horas se cancelan solos (pagos que nunca se completaron). No se cuentan en ningún lado.

## 2. Recibo de WhatsApp más prolijo

En WhatsApp Desktop los emojis del recibo llegan rotos (�) y el link es larguísimo.

- **Sin emojis.** Solo texto y `*negritas*`.
- Formato nuevo de `texto_recibo`:

```
*BRUTO Food & Grill*
Recibo del pedido *#001*
26/11/2026 · 07:50

2x Cuarto de Libra doble: $29.000

*Total: $29.000*
Pagaste en efectivo

Ver tu recibo: brutofood.com.ar/r/K7f2xQ9a

¡Gracias por elegir BRUTO!
```

- Subtotal y descuento aparecen solo si hubo descuento. Opciones en minúscula después del nombre. "Pagaste en efectivo", "Pagaste con Mercado Pago" o el método que corresponda.
- **Link corto:** `codigo_corto` de 8 caracteres alfanuméricos en Pedido (sin 0/O/1/l/I), único, generado al crear el pedido. La migración también se lo genera a los pedidos que ya existen. Ruta del front `/r/:codigo_corto`, que muestra lo mismo que `/pedido/:codigo`. Rate limit en la búsqueda por código corto, para que no se puedan probar códigos al azar.
- En el texto, el link va sin `https://` si WhatsApp igual lo reconoce como link. Si no lo reconoce, dejalo con `https://`.

## 3. Preparar el deploy (sin deployar)

La idea: **Neon** (Postgres), **Render** (backend) y **Cloudflare Pages** (front), todo con dominio propio (`brutofood.com.ar` y `api.brutofood.com.ar`, a confirmar).

- `render.yaml` para el backend: build, start con uvicorn (**un solo worker**, porque las salas de WebSocket están en memoria), health check y las variables de entorno listadas (sin valores).
- Endpoint `GET /api/salud` que chequee la base y responda rápido, para el health check.
- Al arrancar en producción, correr `alembic upgrade head` solo (o documentar el comando de pre-deploy de Render).
- `.env.example` actualizado con **todas** las variables y un comentario de para qué es cada una.
- Configuración de producción:
  - CORS solo para `FRONTEND_URL`.
  - Si `JWT_SECRET` es el de ejemplo o tiene menos de 32 caracteres, que no arranque.
  - Cookies y headers seguros si aplica.
  - Docs de FastAPI (`/docs`) apagadas en producción.
- Front: variable `VITE_API_URL` para apuntar al backend. `_redirects` (o lo que pida Cloudflare Pages) para que las rutas de React no den 404 al recargar.
- WebSockets por `wss://` en producción.
- El plan gratis de Render se duerme. Agregá en el front un aviso amable si el backend tarda en responder ("Estamos despertando el sistema, un segundo..."), en vez de un error.
- Script `backend/scripts/crear_admin.py` que cree el usuario admin pidiendo mail y contraseña por consola (nunca por argumento ni en el código).
- `DEPLOY.md` paso a paso, para alguien que nunca usó Render ni Neon ni Cloudflare: crear cada cuenta, conectar el repo, cargar variables, correr migraciones, `config_inicial`, `crear_admin`, apuntar el dominio de NIC Argentina y probar. Incluí cómo cargar las credenciales de Mercado Pago y el webhook con la URL real.

## 4. QR para las canchas

- Página `/panel/qr` (solo admin) que muestra el QR de la tienda (`FRONTEND_URL`) listo para imprimir: un cartel A5 con el logo de BRUTO, el QR grande, "Escaneá y pedí" y "Te lo llevamos a la cancha".
- Botón "Imprimir" con estilos de impresión limpios (cada cartel en su hoja).
- Opción de imprimir 12 iguales (uno por cancha) o uno solo.
- El QR se genera en el front con una librería, sin servicios externos.

## 5. Instalable en el celular (PWA)

- `manifest.webmanifest` con nombre BRUTO, colores de la marca e íconos (usá el logo que ya está).
- Que el panel y /cocina se puedan "Agregar a pantalla de inicio" y abran a pantalla completa, sin barra del navegador.
- **Sin** service worker que guarde en caché las llamadas a la API (los pedidos tienen que ser siempre en vivo). Si hace falta uno para que sea instalable, que solo cachee los archivos estáticos.

## 6. Ver los clientes (admin)

- Pestaña **Clientes** en el panel, solo admin: tabla con nombre, teléfono, cantidad de pedidos, total gastado (en verde) y último pedido. Buscador por nombre o teléfono y orden por total gastado.
- Botón para exportar a CSV.
- Es la base para el sistema de puntos de más adelante. Todavía no hay puntos.

---

## Al terminar

- Correr todos los tests y `npm run build`.
- Actualizar `CLAUDE.md`, `DECISIONES.md` y `DEPLOY.md`.
- Resumen por sección, con lo que quedó para hacer a mano.
