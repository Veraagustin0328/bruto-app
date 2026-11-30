import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { caja as api } from "../api";
import { claseInput } from "../componentes/Controles";
import { diaCorto, horaDe, numeroPedido, precio, textoDescuento } from "../lib/formato";
import { NOMBRE_MODO } from "../lib/pedido";
import { AvisoConexion, Avisos, Boton, EnVivo, Esqueleto, Titulo, useAvisos } from "./comunes";
import Marco from "./Marco";
import useEventosPanel from "./useEventosPanel";

// Caja del día: lo que se vendió en la jornada (de 6 a 6). La cantina ve la de
// hoy; el admin puede elegir otro día y ver el historial de los últimos 30

// "2026-11-05" → Date local (sin que el navegador lo corra por la zona horaria)
function aFecha(iso) {
  const [a, m, d] = iso.split("-").map(Number);
  return new Date(a, m - 1, d);
}

// "2026-11-05" → "Jueves 5/11"
export function nombreDia(iso, conAnio = false) {
  const f = aFecha(iso);
  const dia = f.toLocaleDateString("es-AR", { weekday: "long" });
  return `${dia.charAt(0).toUpperCase()}${dia.slice(1)} ${f.getDate()}/${f.getMonth() + 1}${conAnio ? `/${f.getFullYear()}` : ""}`;
}

// Los medios de pago en el orden en que se cuentan al cerrar la caja
const METODOS_CAJA = [
  { campo: "efectivo_cobrado", metodo: "efectivo", nombre: "Efectivo" },
  { campo: "mercadopago", metodo: "mercadopago", nombre: "Mercado Pago online" },
  { campo: "qr", metodo: "qr", nombre: "QR Mercado Pago" },
  { campo: "tarjeta", metodo: "tarjeta", nombre: "Tarjeta" },
  { campo: "transferencia", metodo: "transferencia", nombre: "Transferencia" },
];

const cuantos = (n) => `${n} ${n === 1 ? "pedido" : "pedidos"}`;

// El texto para mandar por WhatsApp
export function textoResumen(c) {
  const metodos = METODOS_CAJA.filter((m) => c[m.campo] > 0).map((m) => `${m.nombre} ${precio(c[m.campo])}`);
  return [
    `BRUTO · ${nombreDia(c.fecha)} · ${cuantos(c.pedidos)} · ${precio(c.vendido)}`,
    `App ${precio(c.vendido_app)} (${c.pedidos_app}) · Mostrador ${precio(c.vendido_mostrador)} (${c.pedidos_mostrador})`,
    metodos.length ? metodos.join(" · ") : "Sin cobros",
    ...(c.descuentos > 0 ? [`Descuentos -${precio(c.descuentos)} (${c.pedidos_con_descuento})`] : []),
  ].join("\n");
}

async function copiar(texto) {
  try {
    await navigator.clipboard.writeText(texto);
    return true;
  } catch {
    // Sin https (la wifi del local) no hay clipboard: el truco viejo
    const area = document.createElement("textarea");
    area.value = texto;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    area.remove();
    return ok;
  }
}

// color: "ok" (la plata que entra), "malo" (descuentos, cancelados) o "alerta" (falta cobrar)
function Cuadro({ titulo, valor, detalle, alerta = false, color = alerta ? "alerta" : null, grande = false }) {
  const borde = { alerta: "border-alerta/50", malo: "border-rojo/50", ok: "border-gris" }[color] || "border-gris";
  const texto = { alerta: "text-alerta", malo: "text-rojo", ok: "text-ok" }[color] || "";
  return (
    <div className={`bg-negro border rounded-xl px-3.5 py-3 ${borde} ${grande ? "col-span-2" : ""}`}>
      <small className="text-tenue text-[11.5px] block">{titulo}</small>
      <b className={`block font-bold num leading-tight ${grande ? "text-[30px] md:text-[34px]" : "text-[20px] md:text-[22px]"} ${texto}`}>{valor}</b>
      {detalle && <small className="text-tenue text-[12px] block mt-0.5">{detalle}</small>}
    </div>
  );
}

// Barras de ventas por hora, en SVG (sin librerías). Muestra desde la primera
// hora con ventas hasta la última; si no hubo nada, el horario típico
function VentasPorHora({ horas }) {
  const conVentas = horas.map((h, i) => (h.pedidos ? i : -1)).filter((i) => i >= 0);
  let desde = conVentas.length ? conVentas[0] : 12; // 18 hs
  let hasta = conVentas.length ? conVentas.at(-1) : 18; // 0 hs
  // Por lo menos 8 horas, así una sola hora con ventas no queda como una pared
  while (hasta - desde < 7) {
    if (desde > 0) desde -= 1;
    if (hasta - desde < 7 && hasta < 23) hasta += 1;
  }
  const lista = horas.slice(desde, hasta + 1);
  const max = Math.max(1, ...lista.map((h) => h.total));
  const pico = lista.reduce((a, b) => (b.total > a.total ? b : a), lista[0]);

  const ancho = 100 / lista.length;
  const ALTO = 150;
  return (
    <div className="grid gap-2">
      {conVentas.length > 0 && (
        <p className="text-tenue text-[13px]">
          Se llenó a las <b className="text-texto">{String(pico.hora).padStart(2, "0")} hs</b>: {pico.pedidos} {pico.pedidos === 1 ? "pedido" : "pedidos"} · {precio(pico.total)}
        </p>
      )}
      <svg viewBox={`0 0 100 ${ALTO + 22}`} preserveAspectRatio="none" className="w-full h-48" role="img" aria-label="Ventas por hora">
        <line x1="0" x2="100" y1={ALTO} y2={ALTO} stroke="var(--color-linea)" strokeWidth="0.3" vectorEffect="non-scaling-stroke" />
        {lista.map((h, i) => {
          const alto = (h.total / max) * (ALTO - 14);
          const x = i * ancho + ancho * 0.18;
          const w = ancho * 0.64;
          return (
            <g key={h.hora}>
              <title>{`${String(h.hora).padStart(2, "0")} hs: ${h.pedidos} pedidos, ${precio(h.total)}`}</title>
              <rect x={x} y={ALTO - alto} width={w} height={Math.max(alto, h.pedidos ? 0.8 : 0)} rx="0.8" fill={h === pico && h.total ? "var(--color-naranja)" : "#8a3a20"} />
            </g>
          );
        })}
      </svg>
      {/* Las etiquetas van en HTML: en el SVG estirado la letra se deformaría */}
      <div className="grid -mt-7 text-[10.5px] text-tenue num" style={{ gridTemplateColumns: `repeat(${lista.length}, minmax(0, 1fr))` }}>
        {lista.map((h, i) => (
          <span key={h.hora} className="text-center">
            {lista.length > 12 && i % 2 ? "" : String(h.hora).padStart(2, "0")}
          </span>
        ))}
      </div>
      <div className="grid text-[10.5px] num" style={{ gridTemplateColumns: `repeat(${lista.length}, minmax(0, 1fr))` }}>
        {lista.map((h) => (
          <span key={h.hora} className="text-center text-texto font-semibold">
            {h.pedidos || ""}
          </span>
        ))}
      </div>
      <small className="text-tenue text-[11px]">Arriba la plata, abajo la cantidad de pedidos de cada hora.</small>
    </div>
  );
}

// App (el celu) contra mostrador (la caja)
function PorCanal({ c }) {
  const canales = [
    { nombre: "App", bajada: "Comer adentro y take away", ...c.por_canal.find((x) => x.canal === "app") },
    { nombre: "Mostrador", bajada: "Ventas en la caja", ...c.por_canal.find((x) => x.canal === "mostrador") },
  ];
  const max = Math.max(1, ...canales.map((x) => x.total));
  return (
    <ul className="grid gap-3">
      {canales.map((x) => (
        <li key={x.nombre} className="grid gap-1.5">
          <div className="flex justify-between items-baseline gap-3">
            <span>
              <b className="font-semibold">{x.nombre}</b> <small className="text-tenue text-[12px]">{x.bajada}</small>
            </span>
            <b className="num font-bold text-[18px]">{precio(x.total)}</b>
          </div>
          <span className="block h-2 rounded-full bg-gris overflow-hidden">
            <span className="block h-full bg-naranja rounded-full" style={{ width: `${(x.total / max) * 100}%` }} />
          </span>
          <small className="text-tenue text-[12px] num">
            {cuantos(x.pedidos)}
            {x.total !== x.vendido && ` · cobrado ${precio(x.vendido)}`}
          </small>
        </li>
      ))}
    </ul>
  );
}

// Lo cobrado con cada medio de pago: lo que hay que tener en la caja, en el posnet, etc.
function PorMetodo({ c }) {
  const filas = Object.fromEntries(c.por_metodo.map((m) => [m.metodo, m]));
  return (
    <ul className="divide-y divide-gris">
      {METODOS_CAJA.map((m) => {
        const fila = filas[m.metodo] || { pedidos: 0, total: 0 };
        return (
          <li key={m.metodo} className={`flex justify-between items-baseline gap-3 py-2 text-[14px] ${fila.pedidos ? "" : "text-tenue"}`}>
            <span>
              {m.nombre} <small className="text-tenue num">· {fila.pedidos}</small>
            </span>
            <b className="num font-semibold">{precio(fila.total)}</b>
          </li>
        );
      })}
      <li className="flex justify-between items-baseline gap-3 pt-2.5 text-[15px]">
        <b>Total cobrado</b>
        <b className="num font-bold text-[18px]">{precio(c.vendido)}</b>
      </li>
      {c.efectivo_a_cobrar > 0 && (
        <li className="flex justify-between items-baseline gap-3 pt-2 text-[13px] text-alerta border-t-0">
          <span>Efectivo que falta cobrar</span>
          <b className="num">{precio(c.efectivo_a_cobrar)}</b>
        </li>
      )}
    </ul>
  );
}

// Qué pedidos tuvieron descuento, de cuánto y quién lo hizo
function ConDescuento({ pedidos }) {
  if (!pedidos.length) return <p className="text-tenue text-sm">Hoy no hubo descuentos.</p>;
  return (
    <ul className="divide-y divide-gris">
      {pedidos.map((p) => (
        <li key={p.id} className="py-2 grid grid-cols-[auto_1fr_auto] gap-x-3 items-center text-[13.5px]">
          <b className="font-display font-normal text-[22px] num">{numeroPedido(p.numero)}</b>
          <span className="min-w-0">
            <span className="block truncate">
              {textoDescuento(p)}
              <span className="text-tenue"> · {p.descuento_origen === "takeaway" ? "automático" : p.descuento_por || "?"}</span>
            </span>
            <small className="text-tenue block num">
              {NOMBRE_MODO[p.modo]} · {horaDe(p.created_at)} · {precio(p.subtotal)} → {precio(p.total)}
            </small>
          </span>
          <b className="num text-rojo">−{precio(p.descuento_monto)}</b>
        </li>
      ))}
    </ul>
  );
}

function MasVendidos({ productos }) {
  if (!productos.length) return <p className="text-tenue text-sm">Todavía no se vendió nada.</p>;
  const max = productos[0].cantidad;
  return (
    <ol className="grid gap-2">
      {productos.map((p, i) => (
        <li key={p.nombre} className="grid grid-cols-[22px_1fr_auto] gap-x-2.5 items-center text-[13.5px]">
          <span className="text-tenue num text-right">{i + 1}</span>
          <span className="min-w-0">
            <span className="flex justify-between gap-2">
              <span className="truncate">{p.nombre}</span>
              <b className="num font-semibold">{p.cantidad}</b>
            </span>
            <span className="block h-1.5 rounded-full bg-gris mt-1 overflow-hidden">
              <span className="block h-full bg-naranja rounded-full" style={{ width: `${(p.cantidad / max) * 100}%` }} />
            </span>
          </span>
          <span className="num text-tenue w-[84px] text-right">{precio(p.total)}</span>
        </li>
      ))}
    </ol>
  );
}

function Historial({ fechaElegida, onElegir }) {
  const [datos, setDatos] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    api
      .historial()
      .then(setDatos)
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <p className="text-naranja text-sm">No pudimos traer el historial: {error}</p>;
  if (!datos) return <Esqueleto alto="h-48" />;
  const max = Math.max(1, ...datos.dias.map((d) => d.vendido));
  const dias = [...datos.dias].reverse(); // el más nuevo arriba
  return (
    <div className="grid gap-3">
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
        <Cuadro
          titulo="Vendido en 30 días"
          valor={precio(datos.totales.vendido)}
          detalle={`App ${precio(datos.totales.vendido_app)} · Mostrador ${precio(datos.totales.vendido_mostrador)}`}
          grande
        />
        <Cuadro titulo="Pedidos" valor={datos.totales.pedidos} detalle={`${datos.totales.cancelados} cancelados`} />
        <Cuadro titulo="Descuentos en 30 días" valor={`−${precio(datos.totales.descuentos)}`} color={datos.totales.descuentos > 0 ? "malo" : null} detalle={`${datos.totales.pedidos_con_descuento} pedidos`} />
      </div>
      <ul className="grid gap-1">
        {dias.map((d) => (
          <li key={d.fecha}>
            <button
              type="button"
              onClick={() => onElegir(d.fecha)}
              className={`w-full grid grid-cols-[96px_1fr_auto] gap-2.5 items-center px-2 py-1.5 rounded-lg text-left text-[13px] hover:bg-carbon ${
                d.fecha === fechaElegida ? "bg-carbon ring-1 ring-naranja/60" : ""
              } ${d.pedidos ? "" : "text-tenue"}`}
            >
              <span className="truncate">{nombreDia(d.fecha)}</span>
              <span className="h-2.5 rounded-full bg-gris overflow-hidden">
                <span className="block h-full bg-naranja rounded-full" style={{ width: `${(d.vendido / max) * 100}%` }} />
              </span>
              <span className="num text-right w-[110px]">
                {d.pedidos ? (
                  <>
                    <b className="font-semibold text-ok">{precio(d.vendido)}</b> <small className="text-tenue">· {d.pedidos}</small>
                    {d.descuentos > 0 && <small className="block text-rojo">−{precio(d.descuentos)} desc.</small>}
                  </>
                ) : (
                  "—"
                )}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function Caja({ sesion }) {
  const esAdmin = sesion.usuario.rol === "admin";
  const [fecha, setFecha] = useState(null); // null = la jornada de hoy
  const [c, setC] = useState(null);
  const [hoy, setHoy] = useState(null);
  const [error, setError] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [verHistorial, setVerHistorial] = useState(false);
  const [textoManual, setTextoManual] = useState(null);
  const { avisos, avisar } = useAvisos();

  const cargar = useCallback(async () => {
    setCargando(true);
    try {
      const r = await api.dia(fecha);
      setC(r);
      if (!fecha) setHoy(r.fecha);
      setError(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setCargando(false);
    }
  }, [fecha]);

  useEffect(() => {
    cargar();
  }, [cargar]);

  // Si es la de hoy, se actualiza sola cuando entra o cambia un pedido
  const esHoy = !fecha || fecha === hoy;
  const espera = useRef(null);
  const conectado = useEventosPanel(sesion.token, {
    onEvento: (m) => {
      if (!esHoy || !m.evento.startsWith("pedido_")) return;
      clearTimeout(espera.current);
      espera.current = setTimeout(cargar, 800);
    },
    onReconecta: () => esHoy && cargar(),
  });
  useEffect(() => () => clearTimeout(espera.current), []);

  async function copiarResumen() {
    const texto = textoResumen(c);
    if (await copiar(texto)) {
      setTextoManual(null);
      avisar("Resumen copiado, pegalo en WhatsApp");
    } else {
      setTextoManual(texto); // que lo copie a mano
    }
  }

  const modos = useMemo(() => Object.fromEntries((c?.por_modo || []).map((m) => [m.modo, m])), [c]);

  const elegirDia = (f) => {
    setFecha(f === hoy ? null : f);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  return (
    <Marco sesion={sesion} derecha={<EnVivo conectado={conectado} />}>
      <AvisoConexion conectado={conectado} error={error} onReintentar={cargar} recargando={cargando} />
      <Titulo
        bajada={c ? `${nombreDia(c.fecha, !esHoy)}${esHoy ? " · la jornada de hoy, de 6 a 6" : " · de 6 a 6"}` : "La jornada va de las 6 de la mañana a las 6 del día siguiente."}
        derecha={
          <div className="flex flex-wrap items-center gap-2">
            {esAdmin && (
              <>
                <input
                  type="date"
                  className={`${claseInput} w-auto py-2 num`}
                  value={fecha || hoy || ""}
                  max={hoy || undefined}
                  onChange={(e) => e.target.value && setFecha(e.target.value === hoy ? null : e.target.value)}
                  aria-label="Elegir el día"
                />
                {!esHoy && (
                  <Boton secundario grande onClick={() => setFecha(null)}>
                    Hoy
                  </Boton>
                )}
              </>
            )}
            <Boton grande disabled={!c} onClick={copiarResumen}>
              Copiar resumen
            </Boton>
          </div>
        }
      >
        Caja{esHoy ? " del día" : ""}
      </Titulo>

      {textoManual && (
        <div className="mx-4 md:mx-6 mt-3 p-3 rounded-xl bg-carbon border border-linea grid gap-2">
          <small className="text-tenue">No pudimos copiarlo solo. Mantené apretado el texto y copialo:</small>
          <textarea readOnly rows={4} className={`${claseInput} text-sm`} value={textoManual} onFocus={(e) => e.target.select()} />
        </div>
      )}

      <div className={`px-4 md:px-6 py-4 pb-24 grid gap-4 transition-opacity ${cargando && c ? "opacity-60" : ""}`}>
        {c?.colgados?.length > 0 && (
          <div role="alert" className="rounded-xl border-2 border-rojo bg-rojo/10 px-4 py-3 grid gap-1">
            <b className="text-rojo">
              {c.colgados.length === 1 ? "Hay 1 pedido activo" : `Hay ${c.colgados.length} pedidos activos`} de días anteriores
            </b>
            <small className="text-texto/80 num">
              {c.colgados.map((p) => `${numeroPedido(p.numero)} del ${diaCorto(p.jornada)} (${precio(p.total)})`).join(" · ")}. Cerralos desde
              Pedidos (cobrar, entregar o cancelar). Van en la caja del día en que entraron, no en la de hoy.
            </small>
          </div>
        )}

        {!c ? (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
            {[0, 1, 2, 3, 4, 5].map((i) => (
              <Esqueleto key={i} alto="h-20" />
            ))}
          </div>
        ) : (
          <>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
              <Cuadro grande color="ok" titulo="Vendido" valor={precio(c.vendido)} detalle={`App ${precio(c.vendido_app)} · Mostrador ${precio(c.vendido_mostrador)}`} />
              <Cuadro titulo="Efectivo a cobrar" valor={precio(c.efectivo_a_cobrar)} alerta={c.efectivo_a_cobrar > 0} detalle={c.efectivo_a_cobrar > 0 ? "Pedidos sin cobrar" : "Todo cobrado"} />
              <Cuadro titulo="Pedidos" valor={c.pedidos} detalle={`Ticket promedio ${precio(c.ticket_promedio)}`} />
              <Cuadro titulo="Comer adentro" valor={modos.comer_adentro?.pedidos ?? 0} detalle={precio(modos.comer_adentro?.total ?? 0)} />
              <Cuadro titulo="Take away" valor={modos.take_away?.pedidos ?? 0} detalle={precio(modos.take_away?.total ?? 0)} />
              <Cuadro titulo="Mostrador" valor={modos.mostrador?.pedidos ?? 0} detalle={precio(modos.mostrador?.total ?? 0)} />
              <Cuadro
                titulo="Cancelados"
                valor={c.cancelados}
                color={c.cancelados > 0 ? "malo" : null}
                detalle={c.mp_sin_pagar ? `+ ${c.mp_sin_pagar} de MP que no pagaron` : "Ninguno de MP sin pagar"}
              />
              <Cuadro
                titulo="Descuentos"
                valor={`−${precio(c.descuentos)}`}
                color={c.descuentos > 0 ? "malo" : null}
                detalle={c.pedidos_con_descuento ? `${c.pedidos_con_descuento} ${c.pedidos_con_descuento === 1 ? "pedido" : "pedidos"}` : "Ninguno"}
              />
            </div>

            <div className="grid lg:grid-cols-2 gap-4 items-start">
              <section className="bg-negro border border-gris rounded-2xl p-4 grid gap-3">
                <h2 className="text-[24px]">Por canal</h2>
                <PorCanal c={c} />
              </section>
              <section className="bg-negro border border-gris rounded-2xl p-4 grid gap-2">
                <h2 className="text-[24px]">Por medio de pago</h2>
                <PorMetodo c={c} />
              </section>
            </div>

            {c.con_descuento.length > 0 && (
              <section className="bg-negro border border-gris rounded-2xl p-4 grid gap-2">
                <div className="flex items-baseline justify-between gap-3">
                  <h2 className="text-[24px]">Pedidos con descuento</h2>
                  <b className="num text-rojo">−{precio(c.descuentos)}</b>
                </div>
                <ConDescuento pedidos={c.con_descuento} />
              </section>
            )}

            <div className="grid lg:grid-cols-2 gap-4 items-start">
              <section className="bg-negro border border-gris rounded-2xl p-4 grid gap-3">
                <h2 className="text-[24px]">Ventas por hora</h2>
                <VentasPorHora horas={c.por_hora} />
              </section>
              <section className="bg-negro border border-gris rounded-2xl p-4 grid gap-3">
                <h2 className="text-[24px]">Lo más vendido</h2>
                <MasVendidos productos={c.productos} />
              </section>
            </div>
          </>
        )}

        {esAdmin && (
          <section className="bg-negro border border-gris rounded-2xl p-4 grid gap-3">
            <button type="button" onClick={() => setVerHistorial((v) => !v)} aria-expanded={verHistorial} className="flex items-center justify-between text-left">
              <h2 className="text-[24px]">Últimos 30 días</h2>
              <span className="text-tenue text-sm">{verHistorial ? "▾ Ocultar" : "▸ Ver"}</span>
            </button>
            {verHistorial && <Historial fechaElegida={c?.fecha} onElegir={elegirDia} />}
          </section>
        )}
      </div>
      <Avisos avisos={avisos} />
    </Marco>
  );
}
