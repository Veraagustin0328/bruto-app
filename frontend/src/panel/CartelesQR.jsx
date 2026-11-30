import { useEffect, useMemo, useState } from "react";
import { panel } from "../api";
import llama from "../assets/llama.png";
import palabra from "../assets/bruto-blanco.png";
import { armarQR } from "../lib/qr";
import { Boton, Titulo } from "./comunes";
import Marco from "./Marco";

// QR de la tienda para pegar en las canchas (solo admin). Un cartel A5 por hoja.
// Hay un solo QR para todo el complejo: "12" son 12 copias iguales, una por cancha.
// El tamaño de todo va en cqw (% del ancho del cartel), así la vista previa y
// la hoja impresa quedan iguales

const CANTIDADES = [
  { valor: 1, texto: "Uno solo" },
  { valor: 12, texto: "12 iguales (uno por cancha)" },
];
const FONDOS = [
  { valor: "negro", texto: "Negro (el de la marca)" },
  { valor: "blanco", texto: "Blanco (gasta menos tinta)" },
];

function Cartel({ url, qr, fondo, oculto }) {
  const negro = fondo === "negro";
  const sinHttp = url.replace(/^https?:\/\//, "");
  return (
    <section
      className={`cartel ${oculto ? "hidden print:flex" : "flex"} flex-col items-center justify-between text-center mx-auto w-full max-w-[148mm] aspect-[148/210] rounded-2xl print:rounded-none shadow-lg print:shadow-none overflow-hidden ${
        negro ? "bg-negro text-texto" : "bg-white text-negro border border-linea print:border-0"
      }`}
      style={{ padding: "7cqw 8cqw 6cqw" }}
      aria-label="Cartel con el QR de la tienda"
    >
      <div className="flex flex-col items-center" style={{ gap: "2cqw" }}>
        <div className="flex items-center" style={{ gap: "3cqw" }}>
          <img src={llama} alt="" style={{ width: "11cqw" }} />
          {/* La palabra es blanca: en fondo blanco la paso a negro */}
          <img src={palabra} alt="BRUTO" style={{ width: "40cqw", filter: negro ? "none" : "invert(1)" }} />
        </div>
        <span className="font-display tracking-[0.25em] text-naranja" style={{ fontSize: "4.2cqw" }}>
          FOOD &amp; GRILL
        </span>
      </div>

      {/* El QR siempre negro sobre blanco: invertido hay celus que no lo leen */}
      <div className="bg-white rounded-[3cqw]" style={{ padding: "2.5cqw", width: "70cqw" }}>
        <svg viewBox={`0 0 ${qr.tamanio} ${qr.tamanio}`} shapeRendering="crispEdges" className="block w-full h-auto" role="img" aria-label={`QR que abre ${sinHttp}`}>
          <rect width="100%" height="100%" fill="#fff" />
          <path d={qr.d} fill="#0b0a09" />
        </svg>
      </div>

      <div className="flex flex-col items-center" style={{ gap: "1.5cqw" }}>
        <b className="font-display font-normal leading-none text-naranja" style={{ fontSize: "15cqw" }}>
          Escaneá y pedí
        </b>
        <span className="font-semibold leading-tight" style={{ fontSize: "5.6cqw" }}>
          Te lo llevamos a la cancha
        </span>
        <small className={negro ? "text-tenue" : "text-[#5c534d]"} style={{ fontSize: "3.6cqw", marginTop: "1.5cqw" }}>
          {sinHttp}
        </small>
      </div>
    </section>
  );
}

function Opciones({ titulo, opciones, valor, onCambiar }) {
  return (
    <fieldset className="grid gap-1.5">
      <legend className="text-tenue text-[12.5px] mb-1">{titulo}</legend>
      <div className="flex flex-wrap gap-2">
        {opciones.map((o) => (
          <button
            key={o.valor}
            type="button"
            aria-pressed={valor === o.valor}
            onClick={() => onCambiar(o.valor)}
            className={`px-3.5 py-2 rounded-xl text-sm font-semibold border ${valor === o.valor ? "bg-naranja border-naranja text-white" : "bg-negro border-gris text-tenue hover:text-texto"}`}
          >
            {o.texto}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

export default function CartelesQR({ sesion }) {
  // La URL de la tienda es FRONTEND_URL del backend (la misma del recibo).
  // Mientras no llega, la de esta página
  const [url, setUrl] = useState(null);
  const [error, setError] = useState(null);
  const [cantidad, setCantidad] = useState(1);
  const [fondo, setFondo] = useState("negro");

  useEffect(() => {
    let vivo = true;
    panel
      .ajustes()
      .then((a) => vivo && setUrl(a.frontend_url))
      .catch((e) => {
        if (!vivo) return;
        setError(e.message);
        setUrl(window.location.origin);
      });
    return () => {
      vivo = false;
    };
  }, []);

  const qr = useMemo(() => (url ? armarQR(url) : null), [url]);
  const local = url && /localhost|127\.0\.0\.1|192\.168\./.test(url);

  return (
    <Marco sesion={sesion}>
      <div className="print:hidden">
        <Titulo
          bajada="Un solo QR para todo el complejo: abre la tienda y el cliente elige la cancha al pagar."
          derecha={
            <Boton grande disabled={!qr} onClick={() => window.print()}>
              Imprimir
            </Boton>
          }
        >
          QR para las canchas
        </Titulo>
        <div className="px-4 md:px-6 pt-4 grid gap-4 md:grid-cols-2 max-w-4xl">
          <Opciones titulo="Cuántos" opciones={CANTIDADES} valor={cantidad} onCambiar={setCantidad} />
          <Opciones titulo="Fondo" opciones={FONDOS} valor={fondo} onCambiar={setFondo} />
        </div>
        <div className="px-4 md:px-6 pt-3 grid gap-1 text-[13px] text-tenue max-w-4xl">
          {url && (
            <p>
              Abre <b className="text-texto break-all">{url}</b>
            </p>
          )}
          {local && (
            <p role="alert" className="text-alerta">
              Ojo: es una dirección de esta compu, desde el celu de un cliente no va a abrir. Imprimilo cuando esté en el dominio de verdad (FRONTEND_URL).
            </p>
          )}
          {error && <p className="text-naranja">No pudimos traer la dirección de la tienda ({error}). Uso la de esta página.</p>}
          <p>
            Cada cartel sale en una hoja A5. En la ventana de impresión elegí papel <b className="text-texto">A5</b> (o A4 con &quot;Ajustar al tamaño&quot;)
            {fondo === "negro" && (
              <>
                {" "}y tildá <b className="text-texto">Gráficos de fondo</b>, si no el negro no sale
              </>
            )}
            .
          </p>
        </div>
      </div>

      <div className="px-4 md:px-6 py-6 pb-24 print:p-0">
        {qr ? (
          Array.from({ length: cantidad }, (_, i) => <Cartel key={i} url={url} qr={qr} fondo={fondo} oculto={i > 0} />)
        ) : (
          <div className="mx-auto w-full max-w-[148mm] aspect-[148/210] rounded-2xl bg-negro border border-gris animate-pulse" />
        )}
        {cantidad > 1 && <p className="text-center text-tenue text-[13px] mt-3 print:hidden">Se imprimen {cantidad} iguales, uno por hoja.</p>}
      </div>
    </Marco>
  );
}
