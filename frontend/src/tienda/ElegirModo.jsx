// Lo primero que ve el cliente después de la intro: tres botones grandes.
// Comer acá → carta (la cancha se elige en el checkout). Take away → carta.
// Delivery → las apps prendidas (si no hay ninguna, el botón no sale)

export const MODOS = {
  comer_adentro: { nombre: "Comer acá", bajada: "Te lo llevamos a tu cancha" },
  take_away: { nombre: "Take away", bajada: "Lo retirás en la cantina" },
  delivery: { nombre: "Delivery", bajada: "Pedís por la app de delivery" },
};

// "Comer acá" / "Take away"
export function textoEleccion(eleccion) {
  return eleccion ? MODOS[eleccion.modo]?.nombre || "" : "";
}

// El % de take away de Configuración (0 = sin descuento)
export const pctTakeAway = (estado) => Number(estado?.descuento_takeaway_pct || 0);

// Lo que se ve antes de mandar: el descuento de take away sobre el subtotal,
// redondeado a pesos como el backend. Solo para mostrar: el que vale es el del backend
export function previaTakeAway(subtotal, modo, estado) {
  const pct = modo === "take_away" ? pctTakeAway(estado) : 0;
  const descuento = pct ? Math.round((subtotal * pct) / 100) : 0;
  return { pct, descuento, total: subtotal - descuento };
}

// Hay delivery si hay al menos una app prendida
export const hayDelivery = (estado) => (estado?.apps_delivery || []).length > 0;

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

function BotonModo({ modo, onElegir, extra }) {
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
        <b className="block font-display font-normal text-[32px] leading-none tracking-wide">
          {m.nombre}
          {extra && <span className="text-naranja"> {extra}</span>}
        </b>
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
  const modos = ["comer_adentro", "take_away", ...(hayDelivery(estado) ? ["delivery"] : [])];
  return (
    <div className="min-h-dvh flex flex-col">
      {cabecera}
      <div className="flex-1 px-4 pt-6 pb-10 flex flex-col gap-4">
        <div className="grid gap-1.5">
          <small className="text-naranja font-semibold text-[11px] tracking-[0.25em] uppercase">Bienvenido a BRUTO</small>
          <h1 className="text-[46px]">¿Cómo lo querés?</h1>
        </div>
        <AvisoCerrada estado={estado} />
        <div className="grid gap-3" role="list">
          {modos.map((m) => (
            <div role="listitem" key={m}>
              <BotonModo modo={m} onElegir={onElegir} extra={m === "take_away" && pctTakeAway(estado) ? `-${pctTakeAway(estado)}%` : null} />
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

// Delivery: no pasa por nuestra carta. Un botón por cada app prendida en Configuración
export function Delivery({ estado, fallo, onVolver }) {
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
          // Solo si entró con un link directo: el botón del inicio no sale sin apps
          <div className="p-5 rounded-2xl bg-carbon border border-linea grid gap-3 text-center justify-items-center">
            <p className="font-display text-[28px] leading-none">Hoy no hay delivery</p>
            <p className="text-tenue text-sm">Podés pedir para comer acá o take away y retirarlo en la cantina.</p>
            <button type="button" onClick={onVolver} className="mt-1 px-5 py-2.5 rounded-xl bg-naranja text-white font-semibold text-sm">
              Volver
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
                    href={a.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-4 p-4 rounded-2xl bg-carbon border border-gris hover:border-naranja active:scale-[0.99] transition"
                  >
                    {a.logo_url ? (
                      <img src={a.logo_url} alt="" className="w-14 h-14 flex-none rounded-xl object-cover bg-gris" />
                    ) : (
                      <span className={`w-14 h-14 flex-none rounded-xl grid place-items-center font-display text-[30px] leading-none ${colorDe(a.nombre)}`} aria-hidden="true">
                        {a.nombre.charAt(0).toUpperCase()}
                      </span>
                    )}
                    <span className="flex-1 min-w-0">
                      <b className="block font-display font-normal text-[30px] leading-none tracking-wide truncate">Pedir por {a.nombre}</b>
                      <small className="block text-tenue text-[12.5px] mt-1 truncate">{dominio(a.url)}</small>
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
