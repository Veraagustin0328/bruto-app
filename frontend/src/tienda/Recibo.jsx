import Logo from "../componentes/Logo";
import { fecha, horaDe, numeroPedido, precio, textoOpciones } from "../lib/formato";
import { NOMBRE_METODO } from "../lib/pedido";

// El recibo del cliente: sale en /pedido/:codigo cuando el pedido ya está pagado.
// Se puede mandar por WhatsApp o guardar como PDF (imprimir del navegador).
// Todos los números vienen del backend: acá solo se muestran

// "20/11/2026"
function diaDe(iso) {
  return fecha(iso).toLocaleDateString("es-AR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    timeZone: "America/Argentina/Mendoza",
  });
}

function suma(pedido) {
  return pedido.items.reduce((s, it) => s + Number(it.precio_unitario) * it.cantidad, 0);
}

// "Comer acá · Cancha 5" / "Take away"
function dondeDe(pedido) {
  return pedido.modo === "comer_adentro" ? `Comer acá · ${pedido.ubicacion}` : "Take away";
}

// "10% take away" / "$2.000 · amigo de Renzo"
export function textoDescuento(pedido) {
  const base =
    pedido.descuento_tipo === "porcentaje"
      ? `${Number(pedido.descuento_valor)}%`
      : pedido.descuento_tipo === "monto"
        ? precio(pedido.descuento_valor)
        : "";
  const motivo = pedido.descuento_origen === "takeaway" ? "take away" : pedido.descuento_motivo;
  return [base, motivo].filter(Boolean).join(" ");
}

// El resumen corto para WhatsApp, con el link al recibo
export function textoWhatsApp(pedido, link) {
  const lineas = [`BRUTO · Pedido ${numeroPedido(pedido.numero)}`, `${diaDe(pedido.created_at)} ${horaDe(pedido.created_at)} · ${dondeDe(pedido)}`];
  const MAX = 3;
  for (const it of pedido.items.slice(0, MAX)) lineas.push(`${it.cantidad}× ${it.nombre_producto}`);
  if (pedido.items.length > MAX) lineas.push(`y ${pedido.items.length - MAX} más`);
  lineas.push(`Total ${precio(pedido.total)} · ${NOMBRE_METODO[pedido.metodo_pago] || pedido.metodo_pago}`);
  lineas.push(`Recibo: ${link}`);
  return lineas.join("\n");
}

export default function Recibo({ pedido }) {
  const subtotal = pedido.subtotal ?? suma(pedido);
  const descuento = Number(pedido.descuento_monto || 0);
  const link = `${window.location.origin}/pedido/${pedido.codigo}`;
  const whatsapp = `https://wa.me/?text=${encodeURIComponent(textoWhatsApp(pedido, link))}`;

  return (
    <section aria-labelledby="titulo-recibo" className="grid gap-3">
      <div className="recibo rounded-2xl bg-carbon border border-gris p-4 grid gap-3 text-sm">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id="titulo-recibo" className="text-[26px] leading-none">
              Recibo
            </h2>
            <p className="text-tenue text-xs mt-1 num">
              {diaDe(pedido.created_at)} · {horaDe(pedido.created_at)}
            </p>
          </div>
          <div className="text-right">
            <span className="solo-imprimir hidden">
              <Logo />
            </span>
            <b className="block font-display font-normal text-[30px] leading-none text-naranja num">{numeroPedido(pedido.numero)}</b>
          </div>
        </div>

        <p className="text-[13px]">
          <span className="text-tenue">Pedido de </span>
          <b className="font-semibold">
            {pedido.nombre} {pedido.apellido}
          </b>
          <span className="block text-tenue">{dondeDe(pedido)}</span>
        </p>

        <ul className="grid gap-2 border-t border-dashed border-linea pt-3">
          {pedido.items.map((it, i) => (
            <li key={i}>
              <div className="flex justify-between gap-3 num">
                <span>
                  {it.cantidad}× {it.nombre_producto}
                </span>
                <span>{precio(it.precio_unitario * it.cantidad)}</span>
              </div>
              {it.opciones.length > 0 && <small className="block text-tenue text-xs">{textoOpciones(it.opciones)}</small>}
              {it.nota && <small className="block text-tenue text-xs italic">{it.nota}</small>}
            </li>
          ))}
        </ul>

        <dl className="grid gap-1 border-t border-dashed border-linea pt-3 num">
          <div className="flex justify-between">
            <dt className="text-tenue">Subtotal</dt>
            <dd>{precio(subtotal)}</dd>
          </div>
          {descuento > 0 && (
            <div className="flex justify-between text-rojo">
              <dt>Descuento {textoDescuento(pedido)}</dt>
              <dd>−{precio(descuento)}</dd>
            </div>
          )}
          <div className="flex justify-between items-baseline pt-1">
            <dt className="font-semibold">Total</dt>
            <dd className="text-[20px] font-bold">{precio(pedido.total)}</dd>
          </div>
          <div className="flex justify-between text-[13px]">
            <dt className="text-tenue">Pagado con</dt>
            <dd className="font-semibold text-ok">{NOMBRE_METODO[pedido.metodo_pago] || pedido.metodo_pago}</dd>
          </div>
        </dl>

        <p className="text-tenue text-[11px] text-center">BRUTO · Food &amp; Grill · Comprobante no fiscal</p>
      </div>

      <div className="no-imprimir grid grid-cols-2 gap-2">
        <a
          href={whatsapp}
          target="_blank"
          rel="noopener noreferrer"
          className="rounded-xl py-3 text-center font-semibold text-sm bg-[#25D366] text-[#06260f]"
        >
          Compartir por WhatsApp
        </a>
        <button type="button" onClick={() => window.print()} className="rounded-xl py-3 font-semibold text-sm bg-gris">
          Guardar (PDF)
        </button>
      </div>
    </section>
  );
}
