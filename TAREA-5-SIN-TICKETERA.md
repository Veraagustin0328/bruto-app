# TAREA 5 — Arrancamos sin ticketera + datos reales de Renzo

Rama: `cambios-renzo-3` (sale de `cambios-renzo-2`).
Leé `CLAUDE.md` y `DECISIONES.md` antes de arrancar.

## Reglas de siempre

- No hagas push, no toques `.env`, no hagas deploy.
- Cada cambio de base va con su migración de Alembic.
- Un commit por sección. Tests para cada cosa nueva y que pasen los que ya estaban.
- Toda decisión que tomes por tu cuenta, anotala en `DECISIONES.md`.
- Cuando termines, pará y mostrame un resumen. No mergees nada.

## Contexto

Renzo confirmó que **por ahora no hay ticketera**. La cocina va a trabajar con una tablet o una compu con la pantalla `/cocina`. Más adelante puede que compren una, así que la impresión **no se borra**: queda apagada.

---

## 1. Interruptor "Usar ticketera"

- Config nueva `usar_ticketera` (bool), **apagada por defecto**. Se edita en **Configuración**, con este texto: "Prendelo solo si hay una ticketera conectada en la cocina".
- Con la ticketera **apagada**:
  - En el panel no aparece nada de impresión: ni el aviso "🖨 comanda sin imprimir" ni el botón **Reimprimir**.
  - El endpoint de reimprimir responde con un error claro ("La ticketera está apagada").
  - Si el agente de impresión se conecta igual, no recibe comandas. Que no rompa nada.
- Con la ticketera **prendida**, todo funciona exactamente como hoy.
- Tests de las dos situaciones.

## 2. Cocina sin papel: que no se pierda ningún pedido

Ahora la pantalla `/cocina` es la única forma de que la cocina se entere de un pedido. Reforzala:

- **Aviso que insiste:** mientras haya pedidos en "Nuevos" que nadie tocó, el sonido se repite cada 30 segundos y la tarjeta parpadea suave (sin flashear más de 3 veces por segundo). Para cuando alguien toca EMPEZAR.
- **Botón de pantalla completa** arriba, pensado para una tablet.
- **Aviso de conexión bien visible:** si se corta, que se vea grande en rojo arriba de todo ("SIN CONEXIÓN: los pedidos nuevos no están llegando"), no solo un texto chico.
- **Primer toque para el sonido:** si el navegador bloquea el audio, mostrá un botón grande "Tocá acá para activar el sonido" que tape la pantalla hasta que lo toquen. Sin sonido, la cocina no se entera.
- Revisá que la pantalla siga sin apagarse sola (wake lock) y que se vea bien en una tablet horizontal de 10".

## 3. Datos reales de Renzo

Armá un script `backend/scripts/config_inicial.py`, idempotente (se puede correr dos veces sin duplicar nada), que deje la config real:

- Descuento take away: **10%**.
- Turnos: **lunes a sábado de 20:00 a 00:30**. **Domingo sin turno** (cerrado).
- `usar_ticketera`: apagada.
- PedidosYa y Rappi: cargadas, **apagadas** y sin link.
- Opción veggie de las hamburguesas: **prendida, a $0 extra** (mismo precio, solo cambia el medallón).
- Ubicaciones: Cancha 1 a 12, activas.

Este script es el que vamos a correr en producción cuando hagamos el deploy. Documentá cómo se corre en `CLAUDE.md`.

## 4. Chequeos (sin cambiar nada salvo que esté roto)

Verificá estas cosas y contame qué encontraste:

- **Domingo cerrado:** con turnos cargados de lunes a sábado y el domingo vacío, el domingo la tienda tiene que aparecer **cerrada** ("Abrimos el lunes a las 20:00"). La regla de "sin turnos = abierta" vale solo si no hay **ningún** turno cargado en toda la semana. Si no funciona así, arreglalo y agregá un test.
- **Pestaña Mostrador:** ¿la ve el rol `cantina` o solo el `admin`? Tiene que verla también la cantina, porque es la que atiende el mostrador. Si hoy solo la ve el admin, habilitala para la cantina (el descuento sigue quedando registrado con el usuario que lo hizo).
- **Botón Llamar:** que esté en las tarjetas de "comer acá" del panel.
- **Cobro en mostrador:** contame qué métodos de pago deja elegir hoy.

---

## Al terminar

- Correr todos los tests y `npm run build`.
- Actualizar `CLAUDE.md` y `DECISIONES.md`.
- Hacer un resumen por sección y las respuestas de los chequeos del punto 4.
