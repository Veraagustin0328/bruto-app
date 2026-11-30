import { useCallback, useEffect, useRef, useState } from "react";
import { panel } from "../api";
import { diaCorto, fecha, numeroPedido, reloj, textoOpciones } from "../lib/formato";
import useSonido from "../lib/sonido";
import { AvisoConexion, EnVivo } from "./comunes";
import Marco from "./Marco";
import { useSalir } from "./sesion";
import usePedidosEnVivo, { useAhora } from "./usePedidosEnVivo";

// Pantalla de la cocina (parte 3 de la maqueta), para una tablet acostada:
// letra grande, solo lo que hay que cocinar y un botón por comanda.
// Sin ticketera es la única forma de que la cocina se entere de un pedido, así
// que insiste: suena cada 30 s mientras haya alguno sin EMPEZAR

const EN_COCINA = ["recibido", "en_preparacion"];
const TARDE_SEG = 12 * 60; // a los 12 minutos el reloj se pone amarillo
const REPETIR_MS = 30 * 1000; // cada cuánto vuelve a sonar si nadie tocó EMPEZAR

// Que la pantalla de la tablet no se apague (si el navegador deja)
function usePantallaPrendida() {
  const [prendida, setPrendida] = useState(false);
  useEffect(() => {
    if (!("wakeLock" in navigator)) return undefined;
    let lock = null;
    let terminado = false;

    async function pedir() {
      try {
        lock = await navigator.wakeLock.request("screen");
        if (terminado) {
          lock.release();
          return;
        }
        setPrendida(true);
        lock.addEventListener("release", () => setPrendida(false));
      } catch {
        // sin batería o el navegador no quiso: seguimos igual
      }
    }
    // El lock se suelta solo cuando la pestaña queda atrás; al volver lo pido de nuevo.
    // Algunos navegadores solo lo dan después de un toque: si no lo tengo, lo pido al tocar
    const alVolver = () => document.visibilityState === "visible" && pedir();
    const alTocar = () => (!lock || lock.released) && pedir();
    pedir();
    document.addEventListener("visibilitychange", alVolver);
    window.addEventListener("pointerdown", alTocar);
    return () => {
      terminado = true;
      document.removeEventListener("visibilitychange", alVolver);
      window.removeEventListener("pointerdown", alTocar);
      lock?.release().catch(() => {});
    };
  }, []);
  return prendida;
}

// Pantalla completa para la tablet (sin la barra del navegador). En iPhone no existe: el botón no sale
function usePantallaCompleta() {
  const el = document.documentElement;
  const pedir = el.requestFullscreen || el.webkitRequestFullscreen;
  const salir = document.exitFullscreen || document.webkitExitFullscreen;
  const actual = () => !!(document.fullscreenElement || document.webkitFullscreenElement);
  const [activa, setActiva] = useState(actual);

  useEffect(() => {
    const alCambiar = () => setActiva(actual());
    document.addEventListener("fullscreenchange", alCambiar);
    document.addEventListener("webkitfullscreenchange", alCambiar);
    return () => {
      document.removeEventListener("fullscreenchange", alCambiar);
      document.removeEventListener("webkitfullscreenchange", alCambiar);
    };
  }, []);

  function alternar() {
    try {
      const r = actual() ? salir?.call(document) : pedir?.call(el, { navigationUI: "hide" });
      Promise.resolve(r).catch(() => {});
    } catch {
      // el navegador no quiso: queda como estaba
    }
  }

  return { puede: !!pedir, activa, alternar };
}

// Tapa toda la pantalla hasta que la toquen: sin sonido la cocina no se entera de los pedidos
function ActivarSonido() {
  return (
    <button
      type="button"
      className="fixed inset-0 z-[60] bg-negro/95 grid place-items-center content-center gap-5 p-8 text-center"
      aria-label="Tocá acá para activar el sonido"
    >
      <span className="text-[90px] leading-none" aria-hidden="true">
        🔔
      </span>
      <b className="font-display font-normal text-[44px] md:text-[60px] leading-none tracking-wide text-naranja">Tocá acá para activar el sonido</b>
      <span className="text-tenue text-lg max-w-[34ch]">El navegador no deja sonar nada hasta que alguien toca la pantalla. Sin sonido, la cocina no se entera de los pedidos nuevos.</span>
    </button>
  );
}

function Comanda({ p, nuevo, ahora, onActualizado }) {
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState(null);
  const enCurso = useRef(false);

  const segundos = (ahora - fecha(p.created_at).getTime()) / 1000;
  const tarde = segundos >= TARDE_SEG;
  const recien = nuevo || segundos < 60;
  const esperando = p.estado === "recibido"; // nadie tocó EMPEZAR
  const siguiente = p.estado === "recibido" ? "en_preparacion" : "listo";

  async function avanzar() {
    if (enCurso.current) return;
    enCurso.current = true;
    setOcupado(true);
    setError(null);
    try {
      onActualizado(await panel.cambiarEstado(p.id, siguiente));
    } catch (e) {
      setError(e.message);
    } finally {
      enCurso.current = false;
      setOcupado(false);
    }
  }

  return (
    <article
      className={`bg-carbon rounded-2xl overflow-hidden border flex flex-col ${recien || esperando ? "border-naranja" : "border-gris"} ${
        esperando ? "comanda-esperando" : ""
      }`}
    >
      <div
        className={`px-4 py-2.5 flex justify-between items-center ${
          tarde ? "bg-alerta/20" : recien ? "bg-naranja" : "bg-gris"
        }`}
      >
        <b className="font-display font-normal text-[36px] leading-none num">{numeroPedido(p.numero)}</b>
        {p.de_dias_anteriores ? (
          <span className="font-bold text-base px-2 py-0.5 rounded-md bg-rojo text-white num">Del {diaCorto(p.jornada)}</span>
        ) : (
          <time className={`font-bold text-lg num ${tarde ? "text-alerta" : ""}`}>{reloj(segundos)}</time>
        )}
      </div>
      <div className="px-4 pt-2.5 text-[13px] font-bold tracking-wider uppercase text-tenue flex items-center gap-2 flex-wrap">
        {p.modo === "mostrador" ? (
          <>
            <span className="px-1.5 py-0.5 rounded bg-texto text-negro text-[11px]">Mostrador</span>
            {p.nombre && <span className="text-texto">{p.nombre}</span>}
          </>
        ) : p.modo === "comer_adentro" ? (
          `Adentro · ${p.ubicacion}`
        ) : (
          `Take away · ${p.nombre}`
        )}
      </div>
      <ul className="px-4 pt-2 pb-3 grid gap-2.5 flex-1">
        {p.items.map((it, i) => (
          <li key={i} className="text-[20px] font-semibold leading-tight">
            <em className="not-italic text-naranja mr-1 num">{it.cantidad}×</em>
            {it.nombre_producto}
            {it.opciones.length > 0 && (
              <small className="block text-[15px] font-medium text-tenue mt-0.5">+ {textoOpciones(it.opciones)}</small>
            )}
            {it.nota && <small className="block text-[15px] font-bold text-alerta mt-0.5 uppercase">{it.nota}</small>}
          </li>
        ))}
        {p.notas && <li className="text-[15px] font-bold text-alerta uppercase">Nota: {p.notas}</li>}
      </ul>
      {error && <p className="px-4 pb-2 text-naranja text-sm">{error}</p>}
      <button
        type="button"
        onClick={avanzar}
        disabled={ocupado}
        className={`mx-3 mb-3 py-4 rounded-xl font-bold text-lg tracking-wider disabled:opacity-60 ${
          p.estado === "recibido" ? "bg-naranja text-white" : "bg-ok text-[#062814]"
        }`}
      >
        {ocupado ? "..." : p.estado === "recibido" ? "EMPEZAR" : "LISTO"}
      </button>
    </article>
  );
}

// "#042 listo · Deshacer": por si tocaron LISTO sin querer (el pedido ya se fue de la pantalla)
function Deshacer({ pedido, onDeshacer, onCerrar }) {
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState(null);
  useEffect(() => {
    const t = setTimeout(onCerrar, 10000);
    return () => clearTimeout(t);
  }, [pedido.id, onCerrar]);

  async function deshacer() {
    setOcupado(true);
    setError(null);
    try {
      await onDeshacer(pedido);
    } catch (e) {
      setError(e.message);
      setOcupado(false);
    }
  }

  return (
    <div className="fixed bottom-4 inset-x-0 z-50 flex justify-center px-4" role="status">
      <div className="max-w-md w-full rounded-2xl bg-gris shadow-lg px-4 py-3 flex items-center justify-between gap-3">
        <span className="font-semibold">
          <span className="num">{numeroPedido(pedido.numero)}</span> listo
          {error && <small className="block text-naranja font-normal">{error}</small>}
        </span>
        <button type="button" onClick={deshacer} disabled={ocupado} className="px-4 py-2.5 rounded-xl bg-negro font-bold tracking-wide text-sm disabled:opacity-60">
          {ocupado ? "..." : "DESHACER"}
        </button>
      </div>
    </div>
  );
}

export default function Cocina({ sesion }) {
  const salir = useSalir();
  const [ultimoListo, setUltimoListo] = useState(null);
  const cerrarDeshacer = useCallback(() => setUltimoListo(null), []);
  const { sonar, habilitado, soportado } = useSonido();
  const ahora = useAhora(1000);
  const prendida = usePantallaPrendida();
  const completa = usePantallaCompleta();
  const { lista, cargando, recargando, error, conectado, recargar, actualizar, destacados } = usePedidosEnVivo(sesion.token, EN_COCINA, {
    onNuevo: sonar,
  });

  // Mientras haya pedidos sin EMPEZAR, vuelve a sonar cada 30 s
  const insistir = lista.some((p) => p.estado === "recibido");
  useEffect(() => {
    if (!insistir) return undefined;
    const t = setInterval(sonar, REPETIR_MS);
    return () => clearInterval(t);
  }, [insistir, sonar]);

  const viejos = lista.filter((p) => p.de_dias_anteriores);
  const deHoy = lista.filter((p) => !p.de_dias_anteriores);
  const comanda = (p) => (
    <Comanda
      key={p.id}
      p={p}
      nuevo={destacados.has(p.id)}
      ahora={ahora}
      onActualizado={(nuevo) => {
        actualizar(nuevo);
        if (nuevo.estado === "listo") setUltimoListo(nuevo);
      }}
    />
  );

  const horaActual = new Date(ahora).toLocaleTimeString("es-AR", { hour: "2-digit", minute: "2-digit", hour12: false });

  // La cocina (tablet) no tiene pestañas: solo su pantalla. Admin y cantina la ven
  // dentro del marco del panel, con las pestañas arriba
  const soloCocina = sesion.usuario.rol === "cocina";
  const pantalla = (
    <div className="min-h-dvh bg-negro">
      <AvisoConexion grande conectado={conectado} error={error} onReintentar={recargar} recargando={recargando} />
      {soportado && !habilitado && <ActivarSonido />}
      {!soportado && (
        <p role="alert" className="bg-rojo text-white font-semibold px-4 py-3">
          Este navegador no puede hacer sonar los pedidos nuevos. Abrí la pantalla Cocina en Chrome.
        </p>
      )}

      <header className="flex justify-between items-center gap-3 px-4 md:px-6 py-3.5 border-b border-gris">
        <h1 className="text-[26px] sm:text-[32px] whitespace-nowrap">
          Cocina <span className="text-naranja num">· {lista.length}<span className="hidden sm:inline"> en marcha</span></span>
        </h1>
        <div className="flex items-center gap-3 sm:gap-4 text-[13px] text-tenue">
          <span className="font-semibold text-texto text-lg num">{horaActual}</span>
          <EnVivo conectado={conectado} />
          {/* Sin wake lock (http sin candado, iPad viejo) también avisa: hay que configurar la tablet para que no se apague */}
          {!prendida && (
            <span className="hidden md:inline text-alerta text-xs" title="Configurá la tablet para que la pantalla no se apague nunca mientras está enchufada">
              La pantalla se puede apagar
            </span>
          )}
          {completa.puede && (
            <button
              type="button"
              onClick={completa.alternar}
              className="px-3.5 py-2.5 rounded-xl bg-gris text-texto font-semibold text-sm whitespace-nowrap hover:bg-linea"
              aria-pressed={completa.activa}
            >
              <span aria-hidden="true">{completa.activa ? "🗗" : "⛶"}</span>
              <span className="hidden sm:inline"> {completa.activa ? "Salir de pantalla completa" : "Pantalla completa"}</span>
              <span className="sm:hidden sr-only">{completa.activa ? "Salir de pantalla completa" : "Pantalla completa"}</span>
            </button>
          )}
          {soloCocina && (
            <button type="button" onClick={salir} className="px-2 py-2.5 hover:text-texto">
              Salir
            </button>
          )}
        </div>
      </header>

      {/* Los que quedaron de otra jornada: arriba, en rojo, para que alguien los cierre */}
      {viejos.length > 0 && (
        <section className="mx-4 md:mx-6 mt-4 rounded-2xl border-2 border-rojo bg-rojo/10 p-3 md:p-4 grid gap-3" aria-label="Quedaron de días anteriores">
          <h2 className="text-[28px] text-rojo">
            Quedaron de días anteriores <span className="num">· {viejos.length}</span>
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 items-start">{viejos.map(comanda)}</div>
        </section>
      )}

      <main className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 p-4 md:p-6 items-start">
        {cargando ? (
          [0, 1, 2].map((i) => <div key={i} className="h-64 rounded-2xl bg-carbon animate-pulse" />)
        ) : deHoy.length === 0 ? (
          <p className="col-span-full text-center text-tenue text-xl py-24 font-display tracking-wide">
            Nada en la plancha. Cuando entre un pedido aparece acá.
          </p>
        ) : (
          deHoy.map(comanda)
        )}
      </main>

      {ultimoListo && (
        <Deshacer
          key={ultimoListo.id}
          pedido={ultimoListo}
          onCerrar={cerrarDeshacer}
          onDeshacer={async (p) => {
            actualizar(await panel.cambiarEstado(p.id, "en_preparacion"));
            setUltimoListo(null);
          }}
        />
      )}
    </div>
  );

  if (soloCocina) return pantalla;
  return (
    <Marco sesion={sesion} fondo="bg-negro">
      {pantalla}
    </Marco>
  );
}
