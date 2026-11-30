# DEPLOY · cómo poner BRUTO en internet

La idea: **Neon** (la base de datos), **Render** (el backend) y **Cloudflare Pages** (la tienda y el panel), con dominio propio:

| Qué | Dónde | URL |
| --- | --- | --- |
| Tienda y panel (React) | Cloudflare Pages | `https://brutofood.com.ar` |
| Backend (FastAPI) | Render | `https://api.brutofood.com.ar` |
| Base de datos (Postgres) | Neon | (no tiene URL pública, solo la "connection string") |

Los tres tienen plan gratis. Los dominios `brutofood.com.ar` y `api.brutofood.com.ar` están **a confirmar**: si es otro, cambialo en todos lados donde diga `brutofood.com.ar`.

Todos los comandos son para **PowerShell** en tu compu, en `C:\Users\veraa\bruto-app`.

---

## 0. Antes de empezar

Necesitás:

- El repo subido a **GitHub** (Render y Cloudflare lo leen de ahí). La rama que se publica es **`main`**: lo que no esté mergeado en `main` no sale.
- Acceso a **NIC Argentina** (nic.ar) con la clave fiscal de quien registró `brutofood.com.ar`.
- La cuenta de **Mercado Pago** de Renzo (la de producción, donde va a entrar la plata).
- Un rato largo: el cambio de DNS puede tardar unas horas en andar.

Orden: Neon → Render → cargar la base → Cloudflare Pages → dominio → Mercado Pago → probar.

---

## 1. Neon (la base de datos)

1. Entrá a **https://neon.tech** → **Sign up** → registrate con GitHub o con un mail.
2. Te pide crear un proyecto:
   - **Project name:** `bruto`
   - **Postgres version:** 16
   - **Region:** `AWS US East (N. Virginia)` (`us-east-1`). Es la misma zona que Render, así la base y el backend están cerca.
3. Cuando lo crea te muestra el **Connection string**. Arriba de la cadena hay un switch **Connection pooling**: **apagalo** (usá la conexión directa, la que no tiene `-pooler` en el nombre). Copiala, es algo así:
   ```
   postgresql://neondb_owner:XXXXXXXX@ep-algo-123456.us-east-1.aws.neon.tech/neondb?sslmode=require
   ```
   Esa es tu **`DATABASE_URL`**. Tiene la contraseña adentro: **no la pegues en el código, en un commit ni en WhatsApp**. Guardala en un gestor de contraseñas.
   (Empieza con `postgresql://` y no con `postgresql+psycopg://`: está bien, la app lo arregla sola.)
4. Listo. Las tablas las crea el backend al arrancar (paso 2).

> Neon gratis "duerme" la base si nadie la usa 5 minutos. La primera consulta después tarda ~1 segundo más. No hay que hacer nada.

---

## 2. Render (el backend)

1. Entrá a **https://render.com** → **Get Started** → registrate **con GitHub** (así ya ve tus repos).
2. Arriba a la derecha **New +** → **Blueprint**.
3. Elegí el repo `bruto-app` (si no aparece: **Configure account** y dale acceso a ese repo).
4. Render lee el archivo `render.yaml` de la raíz y te muestra el servicio **bruto-api**. Te pide las variables que no tienen valor. Completá:

   | Variable | Qué poner |
   | --- | --- |
   | `DATABASE_URL` | La connection string de Neon (paso 1) |
   | `FRONTEND_URL` | Por ahora `https://bruto.pages.dev` (la cambiamos en el paso 5) |
   | `BACKEND_URL` | Por ahora `https://bruto-api.onrender.com` (la cambiamos en el paso 5) |
   | `MP_ACCESS_TOKEN` | Dejalo **vacío** por ahora (paso 6). Vacío = solo efectivo |
   | `MP_WEBHOOK_SECRET` | Vacío por ahora (paso 6) |

   `JWT_SECRET` no te lo pide: Render inventa uno largo y random solo. `ENTORNO=produccion` ya viene puesto.
5. **Apply**. Render instala todo y arranca. Tarda unos minutos. Para ver qué hace: entrá al servicio **bruto-api** → **Logs**. Tenés que ver:
   ```
   Running upgrade  -> d8545d1f29c6, tablas iniciales
   ...
   Running upgrade b2e7d4a9c6f1 -> c9d3e7a1f5b2, codigo corto
   Uvicorn running on http://0.0.0.0:10000
   ```
   Las migraciones (`alembic upgrade head`) corren **solas cada vez que arranca** (está en el start command del `render.yaml`). En el plan gratis Render no tiene "pre-deploy command", por eso van ahí.
6. Arriba del servicio está su URL, algo como `https://bruto-api.onrender.com`. Abrí en el navegador:
   ```
   https://bruto-api.onrender.com/api/salud
   ```
   Tiene que decir `{"ok":true,"base":"ok"}`. Si dice `"base":"sin conexión"`, la `DATABASE_URL` está mal (Settings → Environment en Render).

> Si en los logs dice **`JWT_SECRET no sirve para producción`**: alguien puso un JWT_SECRET corto a mano. Borralo en Environment y generá uno: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

> `/docs` en producción da 404 a propósito (no publicamos la lista de rutas). Para mirar la API usá tu compu.

### Ojo: un solo worker

El start command tiene `--workers 1`. **No lo subas.** Las conexiones en vivo (panel, cocina, el celu del cliente) viven en la memoria del proceso: con dos workers, un pedido podría entrar por uno y la cocina estar escuchando el otro, y no sonaría nada.

---

## 3. Cargar la carta, la config de Renzo y el admin

En el plan gratis de Render no hay consola, así que esto se corre **desde tu compu, apuntando a la base de Neon**. Las variables que ponés con `$env:` le ganan al `.env` y duran lo que dure esa ventana de PowerShell.

```powershell
cd C:\Users\veraa\bruto-app\backend
.\venv\Scripts\Activate.ps1

# La de Neon (paso 1). Entre comillas simples
$env:DATABASE_URL = 'postgresql://neondb_owner:XXXXXXXX@ep-algo-123456.us-east-1.aws.neon.tech/neondb?sslmode=require'

alembic current                     # tiene que decir c9d3e7a1f5b2 (head): Render ya migró
python -m scripts.crear_admin       # te pide mail, nombre y contraseña (la contraseña no se ve al escribir)
python -m scripts.seed              # la carta. Como ya hay admin, dice "Ya hay un admin, no creo otro"
python -m scripts.config_inicial    # take away -10%, turnos, canchas, veggie, ticketera apagada

# Muy importante: sacá la variable, así lo próximo que corras va a tu base de Docker
Remove-Item Env:DATABASE_URL
```

- `crear_admin` se puede correr de nuevo con el mismo mail para **cambiarle la contraseña** al admin (te pregunta antes).
- La contraseña nunca va como argumento del comando: así no queda en el historial de PowerShell.
- `config_inicial` se puede correr dos veces sin problema. Pero si Renzo ya cambió algo desde el panel, lo vuelve a dejar como estaba: **corrélo solo esta primera vez**.

---

## 4. Cloudflare Pages (la tienda y el panel)

1. Entrá a **https://dash.cloudflare.com/sign-up** y creá la cuenta (plan **Free**).
2. Menú de la izquierda → **Workers & Pages** → **Create** → pestaña **Pages** → **Connect to Git**.
3. Conectá GitHub y elegí el repo `bruto-app`.
4. Configuración del build:

   | Campo | Valor |
   | --- | --- |
   | Project name | `bruto` (la URL queda `https://bruto.pages.dev`) |
   | Production branch | `main` |
   | Framework preset | `None` (o Vite) |
   | Build command | `npm run build` |
   | Build output directory | `dist` |
   | Root directory (advanced) | `frontend` |

5. En **Environment variables (advanced)** agregá:

   | Variable | Valor |
   | --- | --- |
   | `VITE_API_URL` | `https://bruto-api.onrender.com` (sin barra al final; la cambiamos en el paso 5) |
   | `NODE_VERSION` | `22` |

   Ojo: `VITE_API_URL` se "hornea" en el build. Si la cambiás después, hay que volver a deployar (Deployments → los tres puntitos del último → **Retry deployment**). Si te olvidás de ponerla, el front intenta hablarle a `localhost:8001` y nada anda.
6. **Save and Deploy**. Cuando termina, abrí `https://bruto.pages.dev`: tiene que aparecer la carta.
   - Si la primera vez tarda y sale el cartel **"Estamos despertando el sistema, un segundo..."**: es Render que se estaba despertando (ver "Render se duerme" abajo). Es normal.
   - Si sale la carta pero sin productos o con un error de conexión: el `VITE_API_URL` está mal o el `FRONTEND_URL` de Render no coincide con la URL del front (el CORS solo deja pasar a esa).
7. Que `/panel`, `/cocina`, `/pedido/...` y `/r/...` no den 404 al recargar lo hace Cloudflare solo: si el sitio **no tiene un `404.html`**, Pages lo trata como una app de React y responde con el `index.html` en cualquier ruta. Por eso no hay archivo `_redirects` (la regla típica `/* /index.html 200` Cloudflare la marca como "infinite loop" y la ignora). Probá: entrá a `https://bruto.pages.dev/panel/login` y apretá F5. Si diera 404, revisá que no haya un `404.html` en `frontend/public`.

---

## 5. El dominio (NIC Argentina → Cloudflare)

La forma más simple: que **Cloudflare maneje el DNS** de `brutofood.com.ar`. Se hace una sola vez.

### 5.1 Pasar el DNS a Cloudflare

1. En Cloudflare, arriba → **Add a domain** (o "Add site") → escribí `brutofood.com.ar` → plan **Free**.
2. Cloudflare te da **dos nameservers**, algo como `ana.ns.cloudflare.com` y `bob.ns.cloudflare.com`. Anotalos.
3. Entrá a **https://nic.ar** → **Ingresar** con clave fiscal (AFIP/ARCA) → **Mis dominios** → `brutofood.com.ar` → **Delegaciones** (o "Modificar delegaciones").
4. Borrá las delegaciones que haya y cargá los **dos nameservers de Cloudflare** (sin IP). Guardá.
5. Esperá. Puede tardar de minutos a 24-48 hs. Cloudflare te manda un mail cuando el dominio queda **Active**.

### 5.2 La tienda en `brutofood.com.ar`

1. Cloudflare → **Workers & Pages** → `bruto` → **Custom domains** → **Set up a custom domain** → `brutofood.com.ar` → Activate. Cloudflare crea el registro DNS solo.
2. Repetí con `www.brutofood.com.ar` si querés que ande con www.

### 5.3 El backend en `api.brutofood.com.ar`

1. Render → `bruto-api` → **Settings** → **Custom Domains** → **Add Custom Domain** → `api.brutofood.com.ar`. Render te dice que crees un **CNAME** apuntando a `bruto-api.onrender.com`.
2. Cloudflare → `brutofood.com.ar` → **DNS** → **Records** → **Add record**:
   - Type: `CNAME`
   - Name: `api`
   - Target: `bruto-api.onrender.com`
   - Proxy status: **DNS only** (la nubecita **gris**, no naranja). Importante: con la nube naranja, Render no puede sacar el certificado y además todos los pedidos le llegarían con la IP de Cloudflare (y los límites contra abusos bloquearían a todos juntos).
3. Volvé a Render y tocá **Verify**. En unos minutos queda con certificado (https).

### 5.4 Cambiar las URLs a las de verdad

1. **Render** → `bruto-api` → **Environment**:
   - `FRONTEND_URL` = `https://brutofood.com.ar`
   - `BACKEND_URL` = `https://api.brutofood.com.ar`
   - **Save changes** (Render reinicia solo).
2. **Cloudflare Pages** → `bruto` → **Settings** → **Variables and Secrets** (Production):
   - `VITE_API_URL` = `https://api.brutofood.com.ar`
   - Después **Deployments** → último → **Retry deployment** (si no, sigue con la URL vieja).
3. Probá `https://api.brutofood.com.ar/api/salud` y `https://brutofood.com.ar`.

`FRONTEND_URL` importa mucho: es el único origen que deja pasar el CORS, a donde vuelve el cliente después de pagar con MP, el link del recibo de WhatsApp y el QR de las canchas. Sin barra al final.

Los WebSockets (panel, cocina, el celu del cliente) van solos por `wss://` porque `VITE_API_URL` es `https://`.

---

## 6. Mercado Pago (credenciales y webhook)

Con la cuenta de **Renzo** (la que cobra):

1. Entrá a **https://www.mercadopago.com.ar/developers/panel** → **Crear aplicación**.
   - Nombre: `BRUTO pedidos`
   - Tipo de solución: **Pagos online** → **Checkout Pro**
   - ¿Usás plataforma de e-commerce?: **No**
2. Entrá a la aplicación → **Credenciales de producción** (te puede pedir completar datos del negocio para activarlas).
   - Copiá el **Access Token** (empieza con `APP_USR-`). Ese es **`MP_ACCESS_TOKEN`**. Es la llave de la plata: no la mandes por WhatsApp ni la pegues en el código.
3. En la misma aplicación → **Webhooks** → **Configurar notificaciones**:
   - Pestaña **Modo productivo**
   - **URL:** `https://api.brutofood.com.ar/api/pagos/webhook`
   - **Eventos:** tildá solo **Pagos**
   - **Guardar**. Te muestra una **Clave secreta**: esa es **`MP_WEBHOOK_SECRET`** (sirve para chequear que el aviso es de verdad de MP).
4. Render → `bruto-api` → **Environment** → cargá `MP_ACCESS_TOKEN` y `MP_WEBHOOK_SECRET` → **Save changes**.
5. Ya está. Con el token cargado, en la tienda aparece pagar con Mercado Pago. Además, cada pedido le pasa a MP la misma URL del webhook (`BACKEND_URL` + `/api/pagos/webhook`), así que aunque falle el paso 3 el aviso llega igual; y si tampoco llega, el celu le pregunta a MP al volver y la tarea de fondo revisa cada minuto.

> Para probar sin plata de verdad, usá las **Credenciales de prueba** y usuarios de prueba de MP (en tu compu, no en producción).

---

## 7. Probar que todo anda

Con el celu (con datos, no con el wifi de tu casa) y una compu:

1. `https://api.brutofood.com.ar/api/salud` → `{"ok":true,"base":"ok"}`.
2. `https://brutofood.com.ar` → la intro y la carta con precios. Si dice "cerrado", es por el horario de Renzo (lunes a sábado de 20:00 a 00:30): para probar fuera de hora, pausá/cambiá el horario desde Configuración y después dejalo como estaba.
3. En la compu: `https://brutofood.com.ar/panel/login` → entrá con el admin del paso 3. Apretá F5: no tiene que dar 404.
4. Hacé un pedido en efectivo desde el celu con tu teléfono → tiene que sonar y aparecer en el panel y en `/cocina` al toque.
5. Pasalo por la cocina (EMPEZAR, LISTO) → el celu se actualiza solo.
6. En el panel: Cobrar → **Mandar recibo** → se abre WhatsApp con el texto. Mandátelo y fijate que el link `brutofood.com.ar/r/...` **aparezca como link** (azul) y abra tu pedido.
7. Un pedido con Mercado Pago, pagando de verdad (un producto barato) → al volver al sitio el pedido aparece pagado y entra a la cocina. Devolvé la plata desde MP.
8. **Configuración → QR para las canchas**: imprimí uno y escanealo con el celu.
9. Agregá el panel a la pantalla de inicio de la tablet (ver CLAUDE.md, "Instalable") y abrilo desde el ícono.

---

## Cosas a saber

### Render se duerme

El plan gratis de Render **apaga el backend si nadie lo usa 15 minutos**. El primer pedido después tarda **30 a 60 segundos** en contestar. Mientras, la tienda y el panel muestran **"Estamos despertando el sistema, un segundo..."** y reintentan solos (no sale un error). Con el panel o la cocina abiertos, el ping del WebSocket cada 25 s debería mantenerlo despierto (a confirmar en la primera noche: si en los Logs de Render se ve que se apaga con el panel abierto, avisame).

Si molesta (ej. el primer cliente de la noche), dos opciones:
- Pasar a un plan pago de Render (Starter): no se duerme nunca.
- O abrir el panel en la cantina un rato antes de las 20:00.

### Fotos de los productos (pendiente)

Hoy las fotos se guardan en el disco del backend (`STORAGE=local`). **En Render ese disco se borra en cada deploy y cada vez que se duerme**: las fotos que suba Renzo desaparecen. Antes de que Renzo cargue fotos hay que decidir dónde van (Cloudinary, Cloudflare R2, o guardarlas en la base). En `app/storage.py` solo hay que cambiar `guardar_archivo` y `borrar_archivo`. Mientras tanto, la carta anda sin fotos.

### Publicar una versión nueva

Mergeás a `main` y listo: Render y Cloudflare Pages arman y publican solos (Render corre las migraciones al arrancar). Mirá los Logs de Render la primera vez.

### Si algo no anda

- **Render → bruto-api → Logs**: errores del backend (si no arranca, dice por qué).
- **Cloudflare → Workers & Pages → bruto → Deployments → View details**: errores del build del front.
- En el navegador, F12 → Console: si dice CORS, `FRONTEND_URL` (Render) y la URL que estás usando no son iguales (ojo `www.` y la barra final).

### Todas las variables del backend

Están en `backend/.env.example`, con un comentario de para qué es cada una. En Render se cargan en **Environment**; nunca en un archivo del repo.
