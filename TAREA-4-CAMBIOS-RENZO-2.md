# TAREA 4 — Cambios de Renzo (segunda tanda)

Rama: `cambios-renzo-2` (sale de `cambios-renzo`).
Leé `CLAUDE.md` y `DECISIONES.md` antes de arrancar.

## Reglas de siempre

- No hagas push, no toques `.env`, no hagas deploy.
- Cada cambio de base va con su migración de Alembic.
- Los precios, descuentos y totales se calculan **siempre en el backend**. El front solo muestra.
- Un commit por sección (1, 2, 3...). Tests para cada cosa nueva y que pasen los que ya estaban.
- Toda decisión que tomes por tu cuenta, anotala en `DECISIONES.md`.
- Montos redondeados a pesos enteros.
- En pantallas del panel: la plata que entra en verde, lo malo (descuentos, cancelados, errores) en rojo.
- Cuando termines todo, pará y mostrame un resumen. No mergees nada.

---

## 1. Canchas (12, fijas en config)

- Tabla `ubicaciones` (id, nombre, orden, activa). Seed: "Cancha 1" a "Cancha 12".
- En **Configuración**, Renzo puede renombrar, reordenar, agregar y apagar ubicaciones.
- Hay **un solo QR para todo el complejo**. El parámetro `?donde=` deja de usarse: si viene en la URL, se ignora.

## 2. Nuevo flujo del cliente

**Pantalla de inicio:** 3 botones grandes.

- **Comer acá**
- **Take away** (si hay descuento cargado, se ve: "Take away -10%")
- **Delivery**

**Comer acá:** carta, carrito y checkout. En el checkout aparece arriba:

> **Estoy en frente de:**

Abajo, una grilla con las ubicaciones activas (Cancha 1, Cancha 2...), tocables tipo botón. Es obligatorio elegir una. No hay texto libre.

**Take away:** carta, carrito y checkout sin ubicación. En el resumen se ve el descuento.

**Delivery:** pantalla con un botón por cada app de delivery **activa** (ver punto 3). Cada botón abre la app o su página directo. Si no hay ninguna activa, el botón Delivery del inicio no aparece.

## 3. Apps de delivery con prender/apagar

Ya existe la tabla de apps de delivery. Verificá que tenga todo esto y completá lo que falte:

- Campos: nombre, url, activa, orden (y logo opcional).
- En **Configuración**, una lista igual a la de productos, con un switch para prender o apagar cada una (por ejemplo, PedidosYa anda mal y la apagan ese día), más alta, edición y baja.
- Seed: PedidosYa y Rappi, **apagadas y con url vacía** hasta que Renzo cargue los links.
- No se puede activar una app sin url. La url tiene que ser `https://`.
- Nota: Uber Eats no opera en Argentina. No la agregues al seed, pero Renzo puede cargar la que quiera.

## 4. Mercado Pago

- Revisá que el flujo siga así: el cliente toca "Pagar con Mercado Pago", lo manda al `init_point` de Checkout Pro con el monto final (ya con descuento), paga y vuelve a `/pedido/:codigo` con el estado.
- Si el servidor no tiene credenciales de MP configuradas, la opción Mercado Pago **no se muestra** (solo efectivo). Que no tire error.

## 5. Teléfono y clientes (base para puntos)

- El teléfono sigue obligatorio. Normalizalo a formato argentino: solo dígitos, aceptá `+54 9`, `0` y `15`, y guardá código de área + número (10 dígitos). Si no es válido, mostrá un error claro en el formulario.
- Debajo del campo poné el texto: "Lo usamos para encontrarte si no te ubicamos y para mandarte tu recibo."
- Tabla nueva `clientes`: telefono (único), nombre, apellido, total_gastado, cantidad_pedidos, primer_pedido_at, ultimo_pedido_at.
- Se actualiza cuando un pedido queda **pagado** (MP aprobado o efectivo cobrado). Si un pedido se cancela, no suma.
- **Todavía no hay sistema de puntos.** Solo dejamos el historial listo. Anotá en `DECISIONES.md` la idea a futuro: 1 punto cada $1.000 y canje a los 500 puntos.
- En el panel, en cada tarjeta de pedido de "comer acá", agregá un botón **Llamar** (`tel:`) con el teléfono.

## 6. Recibo del cliente

- En `/pedido/:codigo`, cuando el pedido está pagado, se muestra un recibo con: número, fecha y hora, detalle de items con opciones, subtotal, descuento (si hay), total, método de pago y ubicación o take away.
- Botón **Compartir por WhatsApp**: un link `https://wa.me/?text=` con un resumen corto y el link al recibo.
- Botón **Guardar**: que se pueda imprimir o guardar como PDF desde el navegador, con estilos de impresión limpios.
- Anotá en `DECISIONES.md` que el envío automático por WhatsApp queda para más adelante, con la API de WhatsApp Business.

## 7. Descuento en mostrador (solo mostrador)

- En la pantalla Mostrador, antes de cobrar: un campo **Descuento** con un selector **$ / %** y el valor, más un motivo opcional (por ejemplo, "amigo de Renzo").
- Validaciones: el % va de 0 a 100 y el monto no puede ser mayor que el subtotal.
- En el pedido se guardan: `subtotal`, `descuento_tipo` (monto | porcentaje), `descuento_valor`, `descuento_monto` (lo que se descontó en pesos), `descuento_origen` (mostrador | takeaway), `descuento_motivo` y el usuario que lo aplicó.
- En **Caja**: el total de descuentos del día en rojo y, en el historial, se ve qué pedidos tuvieron descuento, de cuánto y quién lo hizo.
- El cliente desde la app **nunca** puede mandar un descuento manual. El backend rechaza cualquier campo de descuento que no venga del mostrador.

## 8. Horarios por turnos

- Reemplazar el horario fijo por una tabla `turnos` (id, dia_semana 0-6, abre, cierra).
- Un día puede tener 0, 1 o más turnos (por ejemplo, martes de 12:00 a 16:00 y de 20:00 a 00:30).
- Si `cierra <= abre`, el turno **pasa la medianoche** y termina al día siguiente. Para saber si está abierto, se mira el turno de hoy y también el de ayer que cruza a hoy. Zona horaria `America/Argentina/Mendoza`.
- Validaciones: que no se pisen turnos del mismo día y que ningún turno termine después de las 06:00 del día siguiente (ahí corta la jornada).
- La **pausa** sigue pisando todo, como ahora.
- Migración: pasar el horario actual (18:00 a 00:30) como un turno para cada día.
- En **Configuración**: por cada día, la lista de sus turnos con "+ Agregar turno" y botón para borrar, más un botón "Copiar a todos los días".
- Cuando está cerrado, el cliente ve: "Ahora estamos cerrados. Abrimos hoy a las 20:00" o "mañana a las 12:00".

## 9. Descuento take away

- Config `descuento_takeaway_pct` (0 a 50, por defecto 0), editable en **Configuración**.
- Se aplica a todos los pedidos take away hechos desde la app, sean con efectivo o con Mercado Pago, sobre el subtotal con extras incluidos.
- Se ve en la carta (banner), en el checkout (subtotal, descuento en rojo y total) y en el recibo.
- En mostrador **no** se aplica solo, porque ahí está el descuento manual.
- El pedido guarda el % que se usó en ese momento. Si Renzo lo cambia después, los pedidos viejos no cambian.

## 10. Comanda impresa

- Para comer acá, la ubicación va bien grande arriba: `FRENTE A CANCHA 5`.
- Para take away: `TAKE AWAY`.
- Si tuvo descuento, que figure en la comanda.

---

## Al terminar

- Correr todos los tests.
- Actualizar `CLAUDE.md` si cambió algo de cómo se usa la app.
- Hacer un resumen por sección: qué hiciste, qué decidiste solo y qué quedó pendiente.
