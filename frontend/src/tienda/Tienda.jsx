import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { tienda } from "../api";
import Logo from "../componentes/Logo";
import { CLAVES, sesion } from "../lib/almacen";
import { hora, numeroPedido, precio } from "../lib/formato";
import { misPedidos, olvidarPedido } from "../lib/misPedidos";
import { Carta, EsqueletoCarta } from "./Carta";
import Checkout from "./Checkout";
import { Delivery, ElegirModo, pctTakeAway, textoEleccion } from "./ElegirModo";
import HojaProducto from "./HojaProducto";
import IntroBruto from "./IntroBruto";
import { useCarrito } from "./carrito";
import useEstadoTienda from "./useEstadoTienda";

// Arriba a la derecha: "Cantina abierta hasta las 00:30", "Cerrada" o "En pausa"
function EstadoCantina({ estado, fallo }) {
  if (!estado) {
    return fallo ? (
      <div className="text-[11.5px] text-tenue text-right leading-tight max-w-36">No pudimos ver si la cantina está abierta</div>
    ) : null;
  }
  if (estado.acepta_pedidos) {
    return (
      <div className="text-[11.5px] text-tenue text-right leading-tight">
        Cantina abierta
        {estado.cierra_a && <b className="block text-texto font-semibold">hasta las {hora(estado.cierra_a)}</b>}
      </div>
    );
  }
  return (
    <div className="text-[11.5px] text-right leading-tight">
      <b className="block text-alerta font-semibold">{estado.pausado && estado.abierto ? "Pedidos en pausa" : "Cantina cerrada"}</b>
    </div>
  );
}

export function Cabecera({ estado, fallo }) {
  return (
    <header className="flex items-center justify-between px-4 pt-3 pb-1">
      <Logo />
      <EstadoCantina estado={estado} fallo={fallo} />
    </header>
  );
}

// Si tiene pedidos en curso de hace poco, un acceso a cada uno
const NOMBRE_ESTADO = {
  pendiente_pago: "esperando el pago",
  recibido: "recibido",
  en_preparacion: "en la plancha",
  listo: "listo",
};

function MisPedidos() {
  const [pedidos, setPedidos] = useState([]);

  useEffect(() => {
    let vivo = true;
    Promise.all(
      misPedidos().map((m) =>
        tienda
          .pedido(m.codigo)
          .then((p) => {
            if (NOMBRE_ESTADO[p.estado]) return p;
            olvidarPedido(m.codigo); // ya terminó: no lo muestro más
            return null;
          })
          .catch(() => null),
      ),
    ).then((lista) => vivo && setPedidos(lista.filter(Boolean).sort((a, b) => a.numero - b.numero)));
    return () => {
      vivo = false;
    };
  }, []);

  return pedidos.map((pedido) => (
    <Link
      key={pedido.codigo}
      to={`/pedido/${pedido.codigo}`}
      className="mx-4 mt-2 mb-1 flex items-center justify-between gap-3 rounded-xl border border-naranja/50 bg-naranja/10 px-3.5 py-2.5 text-sm"
    >
      <span>
        Tu pedido <b className="num">{numeroPedido(pedido.numero)}</b> está {NOMBRE_ESTADO[pedido.estado]}
      </span>
      <span className="text-naranja font-semibold whitespace-nowrap">Ver mi pedido ›</span>
    </Link>
  ));
}

export function ErrorConReintento({ mensaje, onReintentar }) {
  return (
    <div className="mx-4 mt-10 p-5 rounded-2xl bg-carbon border border-linea text-center flex flex-col gap-3 items-center">
      <p className="font-display text-2xl">No pudimos cargar la carta</p>
      <p className="text-tenue text-sm">{mensaje}</p>
      <button
        type="button"
        onClick={onReintentar}
        className="mt-1 px-5 py-2.5 rounded-xl bg-naranja text-white font-semibold"
      >
        Reintentar
      </button>
    </div>
  );
}

// Lo que eligió en el inicio: comer acá o take away (la cancha se elige en el checkout).
// Vive en la pestaña, como el checkout. El delivery no se guarda: no pasa por la carta
function leerEleccion() {
  const e = sesion.leer(CLAVES.modo);
  return e?.modo === "take_away" || e?.modo === "comer_adentro" ? { modo: e.modo } : null;
}

// Arriba de la carta: "Comer acá" o "Take away", con el botón para cambiarlo
function BarraEleccion({ eleccion, onCambiar }) {
  return (
    <div className="mx-4 mt-1.5 mb-1 flex items-center justify-between gap-3 rounded-xl bg-carbon border border-linea pl-3.5 pr-1.5 py-1.5">
      <b className="min-w-0 text-sm font-semibold leading-snug line-clamp-2 break-words">{textoEleccion(eleccion)}</b>
      <button type="button" onClick={onCambiar} className="flex-none px-3 py-1.5 rounded-lg bg-gris text-[13px] font-semibold">
        Cambiar
      </button>
    </div>
  );
}

// El banner del descuento de take away arriba de la carta
function BannerTakeAway({ eleccion, estado, onTakeAway }) {
  const pct = pctTakeAway(estado);
  if (!pct || !eleccion) return null;
  if (eleccion.modo === "take_away") {
    return (
      <div className="mx-4 mt-2 rounded-xl bg-naranja text-white px-3.5 py-2.5 flex items-center gap-3">
        <b className="font-display font-normal text-[30px] leading-none num">-{pct}%</b>
        <span className="text-[13px] leading-snug font-semibold">Por ser take away te descontamos el {pct}% de todo el pedido.</span>
      </div>
    );
  }
  return (
    <button type="button" onClick={onTakeAway} className="mx-4 mt-2 w-[calc(100%-2rem)] text-left rounded-xl border border-naranja/50 bg-naranja/10 px-3.5 py-2 text-[13px]">
      <b className="text-naranja">Take away -{pct}%</b> <span className="text-tenue">si lo retirás vos por la cantina.</span>
    </button>
  );
}

// La barra naranja de abajo: "Ver mi pedido · 2 · $29.000"
function BarraCarrito({ onVer, pct = 0 }) {
  const { cantidad, total: subtotal } = useCarrito();
  const total = subtotal - Math.round((subtotal * pct) / 100);
  if (!cantidad) return null;
  return (
    <div className="fixed inset-x-0 bottom-0 z-30 pointer-events-none">
      <div className="max-w-[560px] mx-auto px-3 pb-[max(14px,env(safe-area-inset-bottom))]">
        <button
          type="button"
          onClick={onVer}
          className="pointer-events-auto w-full flex items-center justify-between rounded-2xl bg-naranja text-white font-semibold px-4 py-3.5 shadow-[0_8px_22px_rgba(240,92,43,0.35)] num"
        >
          <span className="flex items-center">
            <span className="bg-black/25 rounded-md px-2 mr-2.5">{cantidad}</span>
            Ver mi pedido
          </span>
          <span>{precio(total)}</span>
        </button>
      </div>
    </div>
  );
}

const PASOS = ["modo", "delivery", "pedido", "datos"];
const CHECKOUT = ["pedido", "datos"];

export default function Tienda() {
  const [menu, setMenu] = useState(null);
  const [error, setError] = useState(null);
  const { estado, fallo } = useEstadoTienda();
  const { agregar } = useCarrito();

  // Todo va en la misma página con ?paso=: modo (el inicio), delivery, y
  // pedido y datos (el checkout). La hoja del producto va con ?ver=<id>.
  // Así el botón "atrás" del celu vuelve un paso o cierra la hoja.
  // Hay un solo QR para todo el complejo: si viene un ?donde= viejo, se ignora
  const [params, setParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const paso = PASOS.includes(params.get("paso")) ? params.get("paso") : null;
  const verId = Number(params.get("ver")) || null;

  const [eleccion, setEleccion] = useState(leerEleccion);
  const elegir = useCallback((nueva) => {
    sesion.guardar(CLAVES.modo, nueva);
    setEleccion(nueva);
  }, []);

  // Cuántas pantallas de "elegir" apilé arriba de donde arrancó (la carta o el
  // checkout). Al terminar de elegir vuelvo todas juntas: así "atrás" no repite pantallas
  // y si cambió desde el checkout, vuelve al checkout
  const apiladas = location.state?.apiladas || 0;
  const conHistoria = apiladas > 0 && location.key !== "default";
  const apilar = useCallback(
    (destino) => {
      const sig = new URLSearchParams(params);
      sig.set("paso", destino);
      sig.delete("ver");
      setParams(sig, { state: { apiladas: apiladas + 1 } });
    },
    [params, setParams, apiladas],
  );
  const terminarDeElegir = useCallback(() => {
    if (conHistoria) navigate(-apiladas);
    else {
      const sig = new URLSearchParams(params);
      sig.delete("paso");
      setParams(sig, { replace: true });
    }
  }, [conHistoria, apiladas, navigate, params, setParams]);
  const volverUno = useCallback(() => {
    if (conHistoria) navigate(-1);
    else {
      const sig = new URLSearchParams(params);
      sig.set("paso", "modo");
      setParams(sig, { replace: true });
    }
  }, [conHistoria, navigate, params, setParams]);

  function alElegirModo(modo) {
    if (modo === "delivery") apilar("delivery");
    else {
      elegir({ modo });
      terminarDeElegir();
    }
  }

  // La intro sale una sola vez por visita, y no si entra directo al checkout
  const [verIntro, setVerIntro] = useState(() => !CHECKOUT.includes(paso) && !verId && !sesion.leer(CLAVES.intro));
  useEffect(() => {
    if (verIntro) sesion.guardar(CLAVES.intro, 1);
  }, [verIntro]);
  const terminarIntro = useCallback(() => setVerIntro(false), []);

  function irA(destino) {
    const sig = new URLSearchParams(params);
    if (destino) sig.set("paso", destino);
    else sig.delete("paso");
    const pasos = [null, "pedido", "datos"];
    const vuelve = pasos.indexOf(destino) < pasos.indexOf(paso);
    // Volver: si hay historia nuestra, uso el atrás del navegador; si no, reemplazo
    if (vuelve && location.key !== "default") navigate(-1);
    else setParams(sig, { replace: vuelve });
  }

  // El producto abierto en la hoja (solo si existe y se puede pedir)
  const abierto = useMemo(() => {
    if (!verId || !menu) return null;
    for (const c of menu) {
      const p = c.productos.find((x) => x.id === verId);
      if (p) return p.disponible ? p : null;
    }
    return null;
  }, [verId, menu]);

  const abrirHoja = useCallback(
    (producto) => {
      const sig = new URLSearchParams(params);
      sig.set("ver", producto.id);
      setParams(sig, { state: { hoja: true } });
    },
    [params, setParams],
  );

  const cerrarHoja = useCallback(() => {
    // Si la abrimos nosotros, "atrás" (así no queda en el historial); si vino
    // con ?ver= en el link, saco el parámetro
    if (location.state?.hoja) navigate(-1);
    else {
      const sig = new URLSearchParams(params);
      sig.delete("ver");
      setParams(sig, { replace: true });
    }
  }, [location.state, navigate, params, setParams]);

  const cargar = useCallback(async () => {
    setError(null);
    setMenu(null);
    try {
      setMenu(await tienda.menu());
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useEffect(() => {
    cargar();
  }, [cargar]);

  const cabecera = <Cabecera estado={estado} fallo={fallo} />;
  const avisos = (
    <>
      {eleccion && <BarraEleccion eleccion={eleccion} onCambiar={() => apilar("modo")} />}
      <BannerTakeAway eleccion={eleccion} estado={estado} onTakeAway={() => elegir({ modo: "take_away" })} />
      {estado && !estado.acepta_pedidos && estado.mensaje && (
        <p className="mx-4 mt-2 p-3 rounded-xl bg-alerta/15 text-alerta text-sm">{estado.mensaje}</p>
      )}
      <MisPedidos />
    </>
  );
  const intro = verIntro && (
    <IntroBruto onTerminar={terminarIntro} />
  );

  if (CHECKOUT.includes(paso)) {
    return (
      <div className="max-w-[560px] mx-auto min-h-dvh">
        <Checkout paso={paso} irA={irA} eleccion={eleccion} onCambiarModo={() => apilar("modo")} estadoTienda={estado} />
      </div>
    );
  }

  if (paso === "delivery") {
    return (
      <div className="max-w-[560px] mx-auto min-h-dvh">
        <Delivery estado={estado} fallo={fallo} onVolver={volverUno} />
        {intro}
      </div>
    );
  }

  // Primero "¿dónde lo comés?", después la carta
  if (paso === "modo" || !eleccion) {
    return (
      <div className="max-w-[560px] mx-auto min-h-dvh">
        <ElegirModo
          cabecera={
            <>
              {cabecera}
              <MisPedidos />
            </>
          }
          estado={estado}
          onElegir={alElegirModo}
        />
        {intro}
      </div>
    );
  }

  return (
    <div className="max-w-[560px] mx-auto min-h-dvh">
      {error ? (
        <>
          {cabecera}
          {avisos}
          <ErrorConReintento mensaje={error} onReintentar={cargar} />
        </>
      ) : !menu ? (
        <>
          {cabecera}
          {avisos}
          <EsqueletoCarta />
        </>
      ) : (
        <Carta categorias={menu} arriba={cabecera} avisos={avisos} onElegir={abrirHoja} />
      )}

      <BarraCarrito onVer={() => irA("pedido")} pct={eleccion?.modo === "take_away" ? pctTakeAway(estado) : 0} />

      {intro}

      {abierto && (
        <HojaProducto
          key={abierto.id}
          producto={abierto}
          onCerrar={cerrarHoja}
          onAgregar={(item) => {
            agregar(item);
            cerrarHoja();
          }}
        />
      )}
    </div>
  );
}
