import { useEffect, useState } from "react";
import { EVENTO_DESPERTANDO } from "../api";

// Cartelito arriba mientras el backend tarda en contestar (el plan gratis de
// Render lo duerme si nadie lo usa). Lo prende y apaga api.js
export default function AvisoDespertando() {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const alCambiar = (e) => setVisible(!!e.detail);
    window.addEventListener(EVENTO_DESPERTANDO, alCambiar);
    return () => window.removeEventListener(EVENTO_DESPERTANDO, alCambiar);
  }, []);

  if (!visible) return null;
  return (
    <div role="status" aria-live="polite" className="fixed top-3 inset-x-0 z-[70] flex justify-center px-4 pointer-events-none print:hidden">
      <div className="max-w-md w-full rounded-2xl bg-carbon border border-naranja/60 shadow-lg px-4 py-3 flex items-center gap-3">
        <span className="h-5 w-5 shrink-0 rounded-full border-2 border-naranja border-t-transparent animate-spin" aria-hidden="true" />
        <span className="text-sm">
          <b className="block">Estamos despertando el sistema, un segundo...</b>
          <small className="text-tenue">Si nadie lo usó en un rato tarda hasta un minuto. No cierres la página.</small>
        </span>
      </div>
    </div>
  );
}
