# TAREA 6 — Mandar el recibo por WhatsApp desde el panel

Rama: `cambios-renzo-4` (sale de `cambios-renzo-3`).
Leé `CLAUDE.md` y `DECISIONES.md` antes de arrancar.

## Reglas de siempre

- No hagas push, no toques `.env`, no hagas deploy.
- Cada cambio de base va con su migración de Alembic.
- Un commit por sección. Tests para cada cosa nueva y que pasen los que ya estaban.
- Toda decisión que tomes por tu cuenta, anotala en `DECISIONES.md`.
- Cuando termines, pará y mostrame un resumen. No mergees nada.

## Contexto

No hay papel en BRUTO: ni comanda ni ticket. El recibo le llega al cliente por WhatsApp a su número. Por ahora lo hacemos semi automático y gratis: la cantina toca un botón y se abre WhatsApp con el chat del cliente y el recibo ya escrito; solo tiene que apretar enviar. Más adelante lo vamos a pasar a la API de WhatsApp Business para que salga solo, así que dejalo armado para que ese cambio sea fácil.

## 1. Armar el mensaje del recibo (backend)

- Función en el backend que arma el texto del recibo de un pedido. Que sea una sola función, así después la usa también la API de WhatsApp.
- El texto, corto y prolijo para WhatsApp (con *negrita* de WhatsApp): emoji de fuego + "*BRUTO Food & Grill*", número de pedido y fecha/hora, un renglón por item con cantidad y opciones, subtotal, descuento (solo si hubo, con su tipo y monto), *Total*, método de pago, link al recibo y "¡Gracias!" con un emoji.
- El link usa `frontend_url` de la config y apunta a /pedido/:codigo.
- Endpoint `GET /api/panel/pedidos/{id}/recibo-whatsapp` (admin y cantina). Devuelve el texto y el link `https://wa.me/549XXXXXXXXXX?text=...` ya armado con el teléfono del cliente (54 + 9 + los 10 dígitos guardados) y el texto codificado para URL.
- Si el pedido no está pagado, o no tiene teléfono, devuelve un error claro.

## 2. Botón "Mandar recibo" en el panel

- En la tarjeta del pedido y en la lista de "lo que ya salió hoy": botón **Mandar recibo**, visible solo si el pedido está pagado y tiene teléfono.
- Al tocarlo se abre el link de wa.me en una pestaña nueva (en el celular abre la app de WhatsApp).
- Guardá `recibo_enviado_at` en el pedido cuando se toca (migración nueva). Después, el botón pasa a decir **Reenviar recibo** con una tilde verde y la hora.
- Anotá en `DECISIONES.md` que `recibo_enviado_at` registra que se tocó el botón, no que el mensaje se haya enviado de verdad. Con la API más adelante sí vamos a saber si llegó.
- Cuando se toca **Cobrar** o **Cobrar $ y entregar** en un pedido con teléfono, el aviso de "cobrado" trae también el botón **Mandar recibo**, para que no se olviden.

## 3. Mostrador

- En la venta de mostrador, agregá un campo **Teléfono (opcional)** con la misma validación que en la tienda.
- Si se cargó el teléfono, al terminar la venta aparece el botón **Mandar recibo**.
- Si se cargó, también suma al historial de `clientes`, como cualquier pedido pagado.

## 4. Pantalla del cliente

- Mientras el pedido en efectivo no está cobrado, en /pedido/:codigo poné una línea chiquita: "Cuando pagues, te mandamos el recibo por WhatsApp".

## Al terminar

- Correr todos los tests y `npm run build`.
- Probar el link de wa.me con un número de ejemplo y verificar que el texto llegue bien (tildes, emojis, $, saltos de línea).
- Actualizar `CLAUDE.md` y `DECISIONES.md`.
- Resumen por sección.
