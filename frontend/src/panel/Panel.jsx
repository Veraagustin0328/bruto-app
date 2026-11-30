import { useCallback, useEffect, useRef, useState } from "react";
import { panel } from "../api";
import { diaCorto, haceCuanto, horaDe, minutosDesde, numeroPedido, precio, telefono, textoDescuento, textoOpciones } from "../lib/formato";
import { CLASE_MODO, NOMBRE_METODO, NOMBRE_MODO } from "../lib/pedido";
import useSonido from "../lib/sonido";
import { AvisoConexion, AvisoSonido, Avisos, Boton, EnVivo, useAvisos } from "./comunes";
import Marco from "./Marco";
import MandarRecibo, { puedeMandarRecibo } from "./MandarRecibo";
import Pausa from "./Pausa";
import usePedidosEnVivo, { useAhora } from "./usePedidosEnVivo";

// Panel de la cantina (parte 2 de la maqueta)

const ACTIVOS = ["recibido", "en_preparacion", "listo"];
const COLUMNAS = [
  { estado: "recibido", titulo: "Nuevos", corto: "Nuevos" },
  { estado: "en_preparacion", titulo: "En preparación", corto: "Preparando" },
  { estado: "listo", titulo: "Listos para llevar", corto: "Listos" },
];
const TARDE_MIN = 15; // a partir de acá el "hace X min" se pone amarillo

// ---------- tarjeta de un pedido ----------

function Cobro({ p }) {
  if (p.metodo_pago === "mercadopago") {
    return <span className="text-[12px] font-semibold px-2 py-1 rounded-md bg-ok/15 text-ok num">MP pagado · {precio(p.total)}</span>;
  }
  if (p.estado_pago === "aprobado") {
    return (
      <span className="text-[12px] font-semibold px-2 py-1 rounded-md bg-ok/15 text-ok num">
        {NOMBRE_METODO[p.metodo_pago] || p.metodo_pago} cobrado · {precio(p.total)}
      </span>
    );
  }
  return <span className="text-[12px] font-semibold px-2 py-1 rounded-md bg-alerta/15 text-alerta num">Cobrar · {precio(p.total)}</span>;
}

function TarjetaPedido({ p, nuevo, ahora, ticketera, onActualizado, avisar }) {
  const [ocupado, setOcupado] = useState(false);
  const [confirmando, setConfirmando] = useState(false);
  const [error, setError] = useState(null);
  const enCurso = useRef(false); // así dos toques rápidos no mandan dos veces

  // conRecibo: al cobrar, el aviso de "cobrado" trae el botón Mandar recibo
  async function hacer(accion, textoOk, conRecibo = false) {
    if (enCurso.current) return;
    enCurso.current = true;
    setOcupado(true);
    setError(null);
    try {
      const actualizado = await accion();
      onActualizado(actualizado);
      if (actualizado.aviso) avisar(actualizado.aviso, "alerta");
      else if (conRecibo && puedeMandarRecibo(actualizado)) {
        avisar(textoOk, "ok", <MandarRecibo p={actualizado} onActualizado={onActualizado} avisar={avisar} />);
      } else if (textoOk) avisar(textoOk);
      setConfirmando(false);
    } catch (e) {
      setError(e.message);
    } finally {
      enCurso.current = false;
      setOcupado(false);
    }
  }

  const mover = (estado, texto) => hacer(() => panel.cambiarEstado(p.id, estado), texto);
  const sinCobrar = p.metodo_pago === "efectivo" && p.estado_pago !== "aprobado";
  const minutos = minutosDesde(p.created_at, ahora);
  const tiempo = p.estado === "listo" ? `listo ${haceCuanto(p.updated_at, ahora)}` : haceCuanto(p.created_at, ahora);
  const tarde = p.estado !== "listo" && minutos >= TARDE_MIN;
  const n = numeroPedido(p.numero);

  return (
    <article
      className={`bg-negro border rounded-2xl p-3.5 grid gap-2 transition-shadow ${
        nuevo ? "border-naranja shadow-[0_0_0_3px_rgba(240,92,43,0.25),0_0_24px_rgba(240,92,43,0.35)] animate-pulse" : "border-gris"
      }`}
    >
      <div className="flex justify-between items-center">
        <b className="font-display font-normal text-[30px] tracking-wide leading-none num">{n}</b>
        {p.de_dias_anteriores ? (
          <span className="text-xs font-bold px-2 py-1 rounded-md bg-rojo text-white num">Del {diaCorto(p.jornada)}</span>
        ) : (
          <time className={`text-xs num ${tarde ? "text-alerta font-semibold" : "text-tenue"}`}>{tiempo}</time>
        )}
      </div>
      <div className="flex items-center gap-2 flex-wrap">
        <span className={`text-[10.5px] font-bold tracking-wider uppercase px-2 py-1 rounded ${CLASE_MODO[p.modo] || "border border-texto"}`}>
          {NOMBRE_MODO[p.modo] || p.modo}
        </span>
        {ticketera && !p.impreso_at && p.estado !== "listo" && <span className="text-[11px] text-tenue">🖨 comanda sin imprimir</span>}
      </div>
      {p.modo === "comer_adentro" && (
        <div className="font-display text-[26px] tracking-wide leading-[1.05] break-words">{p.ubicacion}</div>
      )}
      {p.modo === "mostrador" ? (
        // Venta de la caja: el nombre (si lo dieron) para cantarlo. El teléfono es opcional (para el recibo)
        <>
          {p.nombre ? (
            <div className="font-display text-[24px] tracking-wide leading-[1.05] break-words">{p.nombre}</div>
          ) : (
            <div className="text-tenue text-[13px]">Sin nombre · cantá el número</div>
          )}
          {p.telefono && <div className="text-tenue text-[13px] num">{telefono(p.telefono)}</div>}
        </>
      ) : (
        <div className="text-tenue text-[13px]">
          {p.nombre} {p.apellido} ·{" "}
          <a href={`tel:${p.telefono}`} className="underline-offset-2 hover:underline num">
            {telefono(p.telefono)}
          </a>
        </div>
      )}
      <ul className="text-[13.5px] border-t border-dashed border-linea pt-2 grid gap-1">
        {p.items.map((it, i) => (
          <li key={i}>
            <span className="num">{it.cantidad}×</span> {it.nombre_producto}
            {it.opciones.length > 0 && <small className="block text-tenue pl-5 text-[12.5px]">{textoOpciones(it.opciones)}</small>}
            {it.nota && <small className="block text-naranja pl-5 text-[12.5px] font-semibold">{it.nota}</small>}
          </li>
        ))}
        {p.notas && <li className="text-naranja text-[12.5px] font-semibold">Nota: {p.notas}</li>}
      </ul>

      {p.descuento_monto > 0 && (
        <p className="text-rojo text-[12.5px] font-semibold num">
          Descuento −{precio(p.descuento_monto)}
          {/* En % se aclara cuánto; en pesos ya está dicho, solo el motivo */}
          {p.descuento_tipo === "porcentaje" ? ` (${textoDescuento(p)})` : p.descuento_motivo ? ` (${p.descuento_motivo})` : ""}
          {p.descuento_por && <span className="font-normal"> · lo hizo {p.descuento_por}</span>}
        </p>
      )}
      <div className="flex justify-between items-center gap-2 flex-wrap">
        <Cobro p={p} />
        <MandarRecibo p={p} onActualizado={onActualizado} avisar={avisar} />
        {/* Comer acá: si no lo encuentran en la cancha, lo llaman */}
        {p.modo === "comer_adentro" && p.telefono && (
          <a
            href={`tel:${p.telefono}`}
            className="inline-flex items-center gap-1.5 text-[13px] font-semibold px-3 py-2 rounded-lg bg-gris text-texto hover:bg-linea"
            aria-label={`Llamar a ${p.nombre} al ${telefono(p.telefono)}`}
          >
            <span aria-hidden="true">📞</span> Llamar
          </a>
        )}
      </div>

      {error && (
        <p role="alert" className="text-naranja text-[13px]">
          {error}
        </p>
      )}

      {confirmando ? (
        <div className="rounded-xl bg-naranja/10 border border-naranja/40 p-2.5 grid gap-2">
          <p className="text-sm font-semibold">¿Cancelar el {n}? No se puede deshacer.</p>
          <div className="flex gap-2 justify-end">
            <Boton secundario disabled={ocupado} onClick={() => setConfirmando(false)}>
              No, dejalo
            </Boton>
            <Boton disabled={ocupado} onClick={() => mover("cancelado", `${n} cancelado`)}>
              {ocupado ? "Cancelando..." : "Sí, cancelar"}
            </Boton>
          </div>
        </div>
      ) : (
        <div className="flex gap-1.5 flex-wrap justify-end">
          <Boton peligro disabled={ocupado} onClick={() => setConfirmando(true)} aria-label={`Cancelar el ${n}`}>
            Cancelar
          </Boton>
          {ticketera && p.estado !== "listo" && (
            <Boton secundario disabled={ocupado} onClick={() => hacer(() => panel.reimprimir(p.id), `${n}: la comanda sale de nuevo`)} title="Reimprimir la comanda">
              🖨 Reimprimir
            </Boton>
          )}
          {sinCobrar && p.estado !== "listo" && (
            <Boton secundario disabled={ocupado} onClick={() => hacer(() => panel.cobrar(p.id), `${n} cobrado`, true)}>
              Cobrar
            </Boton>
          )}
          {p.estado === "recibido" && (
            <Boton disabled={ocupado} onClick={() => mover("en_preparacion")}>
              A la cocina
            </Boton>
          )}
          {p.estado === "en_preparacion" && (
            <Boton disabled={ocupado} onClick={() => mover("listo")}>
              Listo
            </Boton>
          )}
          {p.estado === "listo" &&
            (sinCobrar ? (
              <Boton disabled={ocupado} onClick={() => hacer(() => panel.cobrarYEntregar(p.id), `${n} cobrado y entregado`, true)}>
                Cobrar {precio(p.total)} y entregar
              </Boton>
            ) : (
              <Boton disabled={ocupado} onClick={() => mover("entregado", `${n} entregado`)}>
                Entregado
              </Boton>
            ))}
        </div>
      )}
    </article>
  );
}

// ---------- la pantalla ----------

function Resumen({ datos, fallo }) {
  // Pedidos y vendido: solo hoy. Efectivo a cobrar incluye lo que quedó de días anteriores
  const cuadros = [
    { titulo: "Pedidos hoy", valor: datos?.pedidos },
    { titulo: "Vendido hoy", valor: datos && precio(datos.vendido) },
    { titulo: "Efectivo a cobrar", valor: datos && precio(datos.efectivo_a_cobrar), alerta: true },
    { titulo: "Esperando pago de MP", valor: datos?.esperando_pago_mp },
  ];
  return (
    <div className="px-4 md:px-6 pt-4 grid gap-1.5">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5 md:gap-3">
        {cuadros.map((c) => (
          <div key={c.titulo} className="bg-negro border border-gris rounded-xl px-3.5 py-2.5">
            <small className="text-tenue text-[11.5px] block">{c.titulo}</small>
            {datos ? (
              <b className={`text-[20px] md:text-[22px] font-bold num ${c.alerta && datos.efectivo_a_cobrar > 0 ? "text-alerta" : ""}`}>{c.valor}</b>
            ) : (
              <span className="block h-[30px] md:h-[33px] w-16 rounded bg-gris animate-pulse" aria-label="Cargando" />
            )}
          </div>
        ))}
      </div>
      {fallo && (
        <p className="text-alerta text-xs">
          {datos ? "No pudimos actualizar estos números, puede que estén atrasados." : "No pudimos traer los números del día."} Probamos de nuevo en un minuto.
        </p>
      )}
    </div>
  );
}

// Los activos que quedaron de otra jornada (antes desaparecían a las 6 AM y nadie los podía cerrar)
function DiasAnteriores({ pedidos, ...props }) {
  if (!pedidos.length) return null;
  const dias = [...new Set(pedidos.map((p) => diaCorto(p.jornada)))].join(", ");
  return (
    <section className="mx-4 md:mx-6 mt-4 rounded-2xl border-2 border-rojo bg-rojo/10 p-3 md:p-4 grid gap-3" aria-label="Quedaron de días anteriores">
      <div className="flex items-baseline justify-between gap-x-3 gap-y-1 flex-wrap">
        <h3 className="text-[24px] text-rojo">
          Quedaron de días anteriores <span className="num">· {pedidos.length}</span>
        </h3>
        <small className="text-texto/80">Del {dias}. Cobralos, entregalos o cancelalos para cerrarlos.</small>
      </div>
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3 items-start">
        {pedidos.map((p) => (
          <TarjetaPedido key={p.id} p={p} nuevo={false} {...props} />
        ))}
      </div>
    </section>
  );
}

// Lo que ya salió hoy: entregados y cancelados (?todos=true)
function Terminados({ firma, avisar }) {
  const [abierto, setAbierto] = useState(false);
  const [lista, setLista] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!abierto) return undefined;
    let vivo = true;
    panel
      .pedidos({ todos: true })
      .then((todos) => {
        if (!vivo) return;
        setLista(todos.filter((p) => p.estado === "entregado" || p.estado === "cancelado").reverse());
        setError(null);
      })
      .catch((e) => vivo && setError(e.message));
    return () => {
      vivo = false;
    };
  }, [abierto, firma]);

  // Al tocar Mandar recibo, la tilde aparece sin esperar a la próxima recarga
  const reemplazar = (actualizado) => setLista((l) => l && l.map((x) => (x.id === actualizado.id ? actualizado : x)));

  return (
    <section className="px-4 md:px-6 pb-24">
      <button
        type="button"
        onClick={() => setAbierto((a) => !a)}
        aria-expanded={abierto}
        className="w-full md:w-auto px-4 py-2.5 rounded-xl bg-negro border border-gris text-sm font-semibold text-tenue hover:text-texto"
      >
        {abierto ? "▾" : "▸"} Entregados y cancelados de hoy
        {abierto && lista && <span className="num"> · {lista.length}</span>}
      </button>
      {abierto && (
        <div className="mt-2.5 bg-negro border border-gris rounded-2xl overflow-hidden">
          {error ? (
            <p className="p-4 text-naranja text-sm">No pudimos traerlos: {error}</p>
          ) : !lista ? (
            <div className="h-24 animate-pulse bg-gris/40" />
          ) : lista.length === 0 ? (
            <p className="p-4 text-tenue text-sm">Todavía no se entregó ninguno.</p>
          ) : (
            <ul className="divide-y divide-gris">
              {lista.map((p) => (
                <li key={p.id} className="px-4 py-2.5 grid grid-cols-[auto_1fr_auto] gap-x-3 items-center text-[13.5px]">
                  <b className="font-display font-normal text-[22px] num">{numeroPedido(p.numero)}</b>
                  <span className="min-w-0">
                    <span className="block truncate">
                      {`${p.nombre} ${p.apellido}`.trim() || "Sin nombre"} · {p.modo === "comer_adentro" ? p.ubicacion : NOMBRE_MODO[p.modo]}
                    </span>
                    <small className="text-tenue block truncate">{p.items.map((it) => `${it.cantidad}× ${it.nombre_producto}`).join(", ")}</small>
                    {puedeMandarRecibo(p) && (
                      <MandarRecibo p={p} onActualizado={reemplazar} avisar={avisar} chico className="mt-1.5" />
                    )}
                  </span>
                  <span className="text-right">
                    <span className="block num font-semibold">{precio(p.total)}</span>
                    <small className={p.estado === "cancelado" ? "text-naranja" : "text-ok"}>
                      {p.estado === "cancelado" ? "Cancelado" : "Entregado"} · {horaDe(p.updated_at)}
                    </small>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}

export default function Panel({ sesion }) {
  const { sonar, habilitado } = useSonido();
  const ahora = useAhora(30000);
  const { avisos, avisar } = useAvisos();
  const [resumen, setResumen] = useState(null);
  const [falloResumen, setFalloResumen] = useState(false);
  const [pestania, setPestania] = useState("recibido");

  const cargarResumen = useCallback(() => {
    panel
      .resumen()
      .then((r) => {
        setResumen(r);
        setFalloResumen(false);
      })
      .catch(() => setFalloResumen(true));
  }, []);

  const [versionConfig, setVersionConfig] = useState(0);
  // Si hay ticketera. Mientras no sé, nada de impresión (lo normal es que no haya)
  const [ticketera, setTicketera] = useState(false);
  useEffect(() => {
    let vivo = true;
    panel
      .ajustes()
      .then((a) => vivo && setTicketera(a.usar_ticketera))
      .catch(() => {});
    return () => {
      vivo = false;
    };
  }, [versionConfig]);

  const { lista, cargando, recargando, error, conectado, recargar, actualizar, destacados } = usePedidosEnVivo(sesion.token, ACTIVOS, {
    onNuevo: sonar,
    onEvento: (m) => m.evento === "config_actualizada" && setVersionConfig((v) => v + 1),
  });

  const viejos = lista.filter((p) => p.de_dias_anteriores);
  const deHoy = lista.filter((p) => !p.de_dias_anteriores);

  // El resumen se recalcula cada vez que cambia algo (y cada minuto por las dudas)
  const firma = lista.map((p) => `${p.id}:${p.estado}:${p.estado_pago}`).join(",");
  useEffect(() => {
    const t = setTimeout(cargarResumen, 400);
    return () => clearTimeout(t);
  }, [firma, cargarResumen]);
  useEffect(() => {
    const t = setInterval(cargarResumen, 60000);
    return () => clearInterval(t);
  }, [cargarResumen]);

  return (
    <Marco sesion={sesion} derecha={<EnVivo conectado={conectado} />}>
      <AvisoConexion conectado={conectado} error={error} onReintentar={recargar} recargando={recargando} />
      <AvisoSonido habilitado={habilitado} />

      <Resumen datos={resumen} fallo={falloResumen} />
      <div className="px-4 md:px-6 pt-2.5">
        <Pausa version={versionConfig} avisar={avisar} />
      </div>

      <DiasAnteriores pedidos={viejos} ahora={ahora} ticketera={ticketera} onActualizado={actualizar} avisar={avisar} />

      {/* En el celu las columnas pasan a pestañas */}
      <div className="md:hidden flex gap-1 px-4 pt-4" role="tablist">
        {COLUMNAS.map((c) => {
          const cant = deHoy.filter((p) => p.estado === c.estado).length;
          return (
            <button
              key={c.estado}
              type="button"
              role="tab"
              aria-selected={pestania === c.estado}
              onClick={() => setPestania(c.estado)}
              className={`flex-1 rounded-lg py-2 text-[13px] font-semibold ${pestania === c.estado ? "bg-naranja text-white" : "bg-negro text-tenue border border-gris"}`}
            >
              {c.corto} <span className="num opacity-80">· {cant}</span>
            </button>
          );
        })}
      </div>

      <main className="grid md:grid-cols-3 gap-4 px-4 md:px-6 pt-4 pb-6 items-start">
        {COLUMNAS.map((c) => {
          const pedidos = deHoy.filter((p) => p.estado === c.estado);
          return (
            <section key={c.estado} className={`grid gap-2.5 ${pestania === c.estado ? "" : "hidden md:grid"}`}>
              <div className="hidden md:flex items-center justify-between px-0.5">
                <h3 className={`text-[24px] ${c.estado === "recibido" ? "text-naranja" : ""}`}>{c.titulo}</h3>
                <span className="bg-gris rounded-full px-2.5 text-xs font-semibold num">{pedidos.length}</span>
              </div>
              {cargando ? (
                <div className="h-40 rounded-2xl bg-negro border border-gris animate-pulse" />
              ) : pedidos.length === 0 ? (
                <p className="text-tenue text-sm px-1 py-6 text-center border border-dashed border-gris rounded-2xl">Nada por acá</p>
              ) : (
                pedidos.map((p) => (
                  <TarjetaPedido key={p.id} p={p} nuevo={destacados.has(p.id)} ahora={ahora} ticketera={ticketera} onActualizado={actualizar} avisar={avisar} />
                ))
              )}
            </section>
          );
        })}
      </main>

      <Terminados firma={firma} avisar={avisar} />

      <Avisos avisos={avisos} />
    </Marco>
  );
}
