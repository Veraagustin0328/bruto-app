import { useState } from "react";
import { Campo, claseInput } from "../componentes/Controles";
import { CANCHAS } from "../config";

// Lo primero que ve el cliente después de la intro: ¿dónde lo comés?
// Comer adentro → dónde estás → carta. Take away → carta. Delivery → las apps

export const MODOS = {
  comer_adentro: { nombre: "Comer adentro", bajada: "Te lo llevamos adonde estés" },
  take_away: { nombre: "Take away", bajada: "Lo retirás en la cantina" },
  delivery: { nombre: "Delivery", bajada: "Pedís por la app de delivery" },
};

// "Comer adentro · Cancha 3" / "Take away"
export function textoEleccion(eleccion) {
  if (!eleccion) return "";
  const nombre = MODOS[eleccion.modo]?.nombre || "";
  return eleccion.modo === "comer_adentro" && eleccion.ubicacion ? `${nombre} · ${eleccion.ubicacion}` : nombre;
}

// Dibujitos de cada botón (trazo, sin librerías)
function Icono({ modo }) {
  const comun = {
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round",
    strokeLinejoin: "round",
    className: "w-8 h-8",
    "aria-hidden": true,
  };
  if (modo === "comer_adentro") {
    // cubiertos
    return (
      <svg {...comun}>
        <path d="M7 3v8M4.5 3v5a2.5 2.5 0 0 0 5 0V3M7 11v10" />
        <path d="M17 21V3c-2.2 1.2-3.5 3.6-3.5 7v3H17" />
      </svg>
    );
  }
  if (modo === "take_away") {
    // bolsa
    return (
      <svg {...comun}>
        <path d="M5 8h14l-1.2 12.2a1 1 0 0 1-1 .8H7.2a1 1 0 0 1-1-.8z" />
        <path d="M9 10V6.5a3 3 0 0 1 6 0V10" />
      </svg>
    );
  }
  // moto
  return (
    <svg {...comun}>
      <circle cx="5.5" cy="17" r="3" />
      <circle cx="18.5" cy="17" r="3" />
      <path d="M8.5 17h6l2.5-6h-4M14 6h3l1.5 5M5.5 17l3-6h5" />
    </svg>
  );
}

function BotonModo({ modo, onElegir }) {
  const m = MODOS[modo];
  return (
    <button
      type="button"
      onClick={() => onElegir(modo)}
      className="group w-full text-left flex items-center gap-4 p-4 rounded-2xl bg-carbon border border-gris hover:border-naranja active:scale-[0.99] active:border-naranja transition"
    >
      <span className="w-14 h-14 flex-none rounded-xl bg-naranja/14 text-naranja grid place-items-center group-hover:bg-naranja group-hover:text-white transition-colors">
        <Icono modo={modo} />
      </span>
      <span className="flex-1 min-w-0">
        <b className="block font-display font-normal text-[32px] leading-none tracking-wide">{m.nombre}</b>
        <small className="block text-tenue text-[13px] mt-1">{m.bajada}</small>
      </span>
      <span className="text-tenue text-2xl leading-none" aria-hidden="true">
        ›
      </span>
    </button>
  );
}

// El cartel de "cerrada" o "en pausa" (si la cantina no está tomando pedidos)
export function AvisoCerrada({ estado }) {
  if (!estado || estado.acepta_pedidos) return null;
  const pausa = estado.abierto && estado.pausado;
  return (
    <div role="status" className="p-3.5 rounded-xl bg-alerta/15 border border-alerta/30 text-sm grid gap-0.5">
      <b className="text-alerta">{pausa ? "Pedidos en pausa" : "La cantina está cerrada"}</b>
      {estado.mensaje && <span className="text-texto/90">{estado.mensaje}</span>}
      <span className="text-tenue text-xs">Podés mirar la carta igual{pausa ? " y pedir en un ratito" : ""}.</span>
    </div>
  );
}

export function ElegirModo({ cabecera, estado, onElegir }) {
  return (
    <div className="min-h-dvh flex flex-col">
      {cabecera}
      <div className="flex-1 px-4 pt-6 pb-10 flex flex-col gap-4">
        <div className="grid gap-1.5">
          <small className="text-naranja font-semibold text-[11px] tracking-[0.25em] uppercase">Bienvenido a BRUTO</small>
          <h1 className="text-[46px]">¿Dónde lo comés?</h1>
        </div>
        <AvisoCerrada estado={estado} />
        <div className="grid gap-3" role="list">
          {Object.keys(MODOS).map((m) => (
            <div role="listitem" key={m}>
              <BotonModo modo={m} onElegir={onElegir} />
            </div>
          ))}
        </div>
        <p className="text-tenue text-xs text-center mt-auto pt-6">BRUTO · Food &amp; Grill</p>
      </div>
    </div>
  );
}

function Volver({ titulo, onVolver }) {
  return (
    <div className="flex items-center gap-3 px-4 pt-3 pb-3">
      <button type="button" onClick={onVolver} aria-label="Volver" className="w-9 h-9 rounded-full bg-gris grid place-items-center text-xl leading-none">
        ‹
      </button>
      <h3 className="text-[28px]">{titulo}</h3>
    </div>
  );
}

// Comer adentro: dónde estás (el mismo campo y botones de cancha del checkout de antes)
export function DondeEstas({ inicial = "", onListo, onVolver }) {
  const [ubicacion, setUbicacion] = useState(inicial);
  const [error, setError] = useState(null);

  function seguir(e) {
    e?.preventDefault();
    const limpia = ubicacion.trim().replace(/\s+/g, " ");
    if (limpia.length < 3) {
      setError("Decinos dónde estás así te lo llevamos");
      return;
    }
    onListo(limpia.slice(0, 120));
  }

  return (
    <form onSubmit={seguir} className="min-h-dvh flex flex-col">
      <Volver titulo="Comer adentro" onVolver={onVolver} />
      <div className="flex-1 px-4 flex flex-col gap-3">
        <h4 className="font-display text-[26px] tracking-wide mt-1">¿Dónde estás?</h4>
        <Campo etiqueta="Así te encuentran los chicos de la cantina" id="ubicacion" error={error}>
          <input
            id="ubicacion"
            className={claseInput}
            placeholder="Ej: frente a la cancha 3"
            maxLength={120}
            autoComplete="off"
            value={ubicacion}
            aria-invalid={!!error}
            onChange={(e) => {
              setUbicacion(e.target.value);
              setError(null);
            }}
          />
        </Campo>
        <div className="flex gap-2 flex-wrap">
          {CANCHAS.map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => {
                setUbicacion(c);
                setError(null);
              }}
              className={`px-3.5 py-1.5 rounded-full border text-[13px] ${
                ubicacion.trim().toLowerCase() === c.toLowerCase() ? "bg-naranja border-naranja text-white font-semibold" : "border-linea text-tenue"
              }`}
            >
              {c}
            </button>
          ))}
        </div>
        <p className="text-tenue text-xs">Escribilo corto, como se lo dirías a un amigo. Los botones lo completan solos.</p>
      </div>
      <div className="sticky bottom-0 bg-gradient-to-t from-negro via-negro to-negro/0 px-3 pt-4 pb-[max(14px,env(safe-area-inset-bottom))]">
        <button type="submit" className="w-full rounded-2xl py-3.5 font-bold tracking-wide text-sm text-white bg-naranja">
          VER LA CARTA
        </button>
      </div>
    </form>
  );
}

// Para las apps conocidas, su color; las demás van con el naranja de BRUTO
const COLORES = [
  [/pedidos\s*ya/i, "bg-[#FA0050] text-white"],
  [/rappi/i, "bg-[#FF441F] text-white"],
];

function colorDe(nombre) {
  return COLORES.find(([re]) => re.test(nombre))?.[1] || "bg-naranja text-white";
}

function dominio(link) {
  try {
    return new URL(link).hostname.replace(/^www\./, "");
  } catch {
    return link;
  }
}

// Delivery: no pasa por nuestra carta. Un botón por cada app que cargó Renzo
export function Delivery({ estado, fallo, onVolver, onTakeAway }) {
  const apps = estado?.apps_delivery || [];
  return (
    <div className="min-h-dvh flex flex-col">
      <Volver titulo="Delivery" onVolver={onVolver} />
      <div className="flex-1 px-4 pb-10 flex flex-col gap-3">
        {!estado ? (
          fallo ? (
            <p className="p-4 rounded-xl bg-carbon border border-linea text-sm text-tenue">No pudimos cargar las apps de delivery. Revisá tu conexión y probá de nuevo.</p>
          ) : (
            <div className="grid gap-3 animate-pulse" aria-label="Cargando">
              <div className="h-20 rounded-2xl bg-carbon" />
              <div className="h-20 rounded-2xl bg-carbon" />
            </div>
          )
        ) : apps.length === 0 ? (
          <div className="p-5 rounded-2xl bg-carbon border border-linea grid gap-3 text-center justify-items-center">
            <p className="font-display text-[28px] leading-none">Por ahora no hay delivery</p>
            <p className="text-tenue text-sm">Muy pronto vas a poder pedir BRUTO a tu casa. Mientras tanto podés pedir take away y retirarlo en la cantina.</p>
            <button type="button" onClick={onTakeAway} className="mt-1 px-5 py-2.5 rounded-xl bg-naranja text-white font-semibold text-sm">
              Pedir take away
            </button>
          </div>
        ) : (
          <>
            <p className="text-sm text-tenue">
              El delivery lo hacen las apps. Tocá la que uses y pedí desde la tienda de BRUTO.
            </p>
            <AvisoCerrada estado={estado} />
            <ul className="grid gap-3">
              {apps.map((a) => (
                <li key={a.nombre}>
                  <a
                    href={a.link}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-4 p-4 rounded-2xl bg-carbon border border-gris hover:border-naranja active:scale-[0.99] transition"
                  >
                    <span className={`w-14 h-14 flex-none rounded-xl grid place-items-center font-display text-[30px] leading-none ${colorDe(a.nombre)}`} aria-hidden="true">
                      {a.nombre.charAt(0).toUpperCase()}
                    </span>
                    <span className="flex-1 min-w-0">
                      <b className="block font-display font-normal text-[30px] leading-none tracking-wide truncate">Pedir por {a.nombre}</b>
                      <small className="block text-tenue text-[12.5px] mt-1 truncate">{dominio(a.link)}</small>
                    </span>
                    <span className="text-naranja text-xl" aria-hidden="true">
                      ↗
                    </span>
                  </a>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </div>
  );
}
