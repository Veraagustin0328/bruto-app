import { useRef, useState } from "react";
import { panel } from "../api";
import { horaDe } from "../lib/formato";

// El botón "Mandar recibo": abre WhatsApp con el chat del cliente y el recibo
// ya escrito (wa.me), y le avisa al backend que se tocó. El texto y el link los
// arma el backend (GET .../recibo-whatsapp), así después lo cambiamos por la API
// de WhatsApp sin tocar el panel

// Se puede mandar si está pagado, no se canceló y tiene teléfono (el backend chequea lo mismo)
export function puedeMandarRecibo(p) {
  return Boolean(p && p.estado_pago === "aprobado" && p.estado !== "cancelado" && p.telefono);
}

// chico: la versión para la lista de "lo que ya salió hoy"
export default function MandarRecibo({ p, onActualizado, avisar, chico = false, className = "" }) {
  const [ocupado, setOcupado] = useState(false);
  const enCurso = useRef(false);

  if (!puedeMandarRecibo(p)) return null;
  const yaSalio = Boolean(p.recibo_enviado_at);

  async function mandar() {
    if (enCurso.current) return;
    enCurso.current = true;
    setOcupado(true);
    // La pestaña se abre ya, en el toque: si la abro después de esperar al
    // backend, el navegador la bloquea como popup. Después le pongo el link
    const ventana = window.open("", "_blank");
    if (ventana) ventana.opener = null;
    try {
      const { link_whatsapp: link } = await panel.reciboWhatsapp(p.id);
      if (ventana) ventana.location.href = link;
      else window.location.href = link; // sin pestaña nueva (bloqueada): va en esta
      // Que se tocó. Si esto falla no pasa nada grave: el WhatsApp ya se abrió
      panel
        .reciboEnviado(p.id)
        .then((actualizado) => onActualizado?.(actualizado))
        .catch(() => {});
    } catch (e) {
      ventana?.close();
      avisar?.(e.message, "error");
    } finally {
      enCurso.current = false;
      setOcupado(false);
    }
  }

  return (
    <button
      type="button"
      onClick={mandar}
      disabled={ocupado}
      className={`inline-flex items-center gap-1.5 font-semibold rounded-lg ${chico ? "text-[12.5px] px-2.5 py-1.5" : "text-[13px] px-3 py-2"} whitespace-nowrap disabled:opacity-50 ${
        yaSalio ? "bg-gris text-texto hover:bg-linea" : "bg-ok/15 text-ok hover:bg-ok/25"
      } ${className}`}
      title={yaSalio ? "Se tocó Mandar recibo a esa hora (no sabemos si el cliente lo recibió)" : "Abre WhatsApp con el recibo ya escrito"}
    >
      {ocupado ? (
        "Abriendo WhatsApp..."
      ) : yaSalio ? (
        <>
          <span className="text-ok" aria-hidden="true">✓</span> Reenviar recibo
          <span className="text-tenue font-normal num">· {horaDe(p.recibo_enviado_at)}</span>
        </>
      ) : (
        <>
          <span aria-hidden="true">💬</span> Mandar recibo
        </>
      )}
    </button>
  );
}
