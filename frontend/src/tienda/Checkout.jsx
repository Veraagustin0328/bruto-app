import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { pagos, tienda } from "../api";
import { Campo, Radio, Stepper, claseInput } from "../componentes/Controles";
import { CLAVES, local, sesion } from "../lib/almacen";
import { llaveDelIntento, olvidarIntento } from "../lib/llave";
import { recordarPedido } from "../lib/misPedidos";
import { precio, textoOpciones } from "../lib/formato";
import { ERROR_TELEFONO, normalizarTelefono } from "../lib/telefono";
import { useCarrito } from "./carrito";
import { MODOS, previaTakeAway } from "./ElegirModo";

// Pantallas 3 y 4 de la maqueta: "Tu pedido" y "Tus datos" (y pago).
// Comer acá o take away ya lo eligió en el inicio: acá se muestra y se puede cambiar.
// Si come acá, arriba de todo elige frente a qué cancha está (obligatorio)

function Volver({ titulo, onVolver }) {
  return (
    <div className="sticky top-0 z-10 bg-negro/95 backdrop-blur flex items-center gap-3 px-4 pt-3 pb-3">
      <button
        type="button"
        onClick={onVolver}
        aria-label="Volver"
        className="w-9 h-9 rounded-full bg-gris grid place-items-center text-xl leading-none"
      >
        ‹
      </button>
      <h3 className="text-[28px]">{titulo}</h3>
    </div>
  );
}

function Pregunta({ children }) {
  return <h4 className="font-display text-[24px] tracking-wide mt-2">{children}</h4>;
}

// Subtotal, descuento de take away en rojo (si hay) y total
function Total({ previa }) {
  return (
    <div className="grid gap-0.5 pt-1 num">
      {previa.descuento > 0 && (
        <>
          <div className="flex justify-between text-sm">
            <span className="text-tenue">Subtotal</span>
            <span>{precio(previa.total + previa.descuento)}</span>
          </div>
          <div className="flex justify-between text-sm text-rojo font-semibold">
            <span>Descuento take away {previa.pct}%</span>
            <span>−{precio(previa.descuento)}</span>
          </div>
        </>
      )}
      <div className="flex justify-between items-baseline">
        <span className="text-tenue">Total</span>
        <b className="text-[22px] font-bold">{precio(previa.total)}</b>
      </div>
    </div>
  );
}

function BotonFijo({ children, mp = false, ...props }) {
  return (
    <div className="sticky bottom-0 z-10 bg-gradient-to-t from-negro via-negro to-negro/0 px-3 pt-4 pb-[max(14px,env(safe-area-inset-bottom))]">
      <button
        type="button"
        {...props}
        className={`w-full rounded-2xl py-3.5 font-bold tracking-wide text-sm text-white disabled:opacity-60 ${
          mp ? "bg-mp" : "bg-naranja"
        }`}
      >
        {children}
      </button>
    </div>
  );
}

function ItemCarrito({ item }) {
  const { cambiarCantidad, quitar, MAX_CANTIDAD } = useCarrito();
  const opciones = textoOpciones(item.opciones);
  const tachado = item.problema ? "line-through text-tenue" : "";
  return (
    <div className="py-3 border-b border-gris grid gap-1.5">
      <div className="flex justify-between gap-3 num">
        <b className={`font-semibold ${tachado}`}>
          {item.cantidad}× {item.nombre}
        </b>
        <span className={`font-semibold ${tachado}`}>{precio(item.precio_unitario * item.cantidad)}</span>
      </div>
      {item.problema && (
        <p className="text-[13px] font-semibold text-naranja bg-naranja/10 rounded-lg px-2.5 py-1.5">
          {item.problema}. Sacalo para poder seguir.
        </p>
      )}
      {opciones && <p className="text-tenue text-[13px] leading-snug">{opciones}</p>}
      {item.nota && <p className="text-naranja text-[13px] leading-snug">{item.nota}</p>}
      <div className="flex items-center justify-between mt-0.5">
        <Stepper
          valor={item.cantidad}
          etiqueta={item.nombre}
          puedeMas={item.cantidad < MAX_CANTIDAD}
          onMenos={() => cambiarCantidad(item.id, item.cantidad - 1)}
          onMas={() => cambiarCantidad(item.id, item.cantidad + 1)}
        />
        <button type="button" onClick={() => quitar(item.id)} className="text-tenue text-[13px] underline underline-offset-2 px-1 py-1">
          Sacar
        </button>
      </div>
    </div>
  );
}

function OpcionPago({ on, onElegir, logo, colorLogo, titulo, bajada }) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={on}
      onClick={onElegir}
      className={`w-full text-left flex items-center gap-3 p-3 rounded-xl bg-carbon border ${on ? "border-naranja" : "border-gris"}`}
    >
      <span className={`w-10 h-10 rounded-lg grid place-items-center font-bold text-xs flex-none ${colorLogo}`}>{logo}</span>
      <span className="flex-1 leading-tight">
        <b className="block text-sm font-semibold">{titulo}</b>
        <small className="text-tenue text-xs">{bajada}</small>
      </span>
      <Radio on={on} />
    </button>
  );
}

// "Estoy en frente de:" y la grilla de canchas (las prendidas en Configuración).
// Obligatorio para comer acá, sin texto libre
function ElegirUbicacion({ ubicaciones, cargando, elegida, error, onElegir }) {
  return (
    <section aria-labelledby="titulo-ubicacion" className={`grid gap-2.5 rounded-2xl p-3 -mx-1 border ${error ? "border-rojo bg-rojo/10" : "border-transparent"}`}>
      <h4 id="titulo-ubicacion" className="font-display text-[26px] tracking-wide">
        Estoy en frente de:
      </h4>
      {cargando ? (
        <div className="grid grid-cols-3 gap-2 animate-pulse" aria-label="Cargando las canchas">
          {Array.from({ length: 6 }, (_, i) => (
            <div key={i} className="h-12 rounded-xl bg-carbon" />
          ))}
        </div>
      ) : ubicaciones.length === 0 ? (
        <p className="text-tenue text-sm">No pudimos cargar las canchas. Esperá un toque y probá de nuevo.</p>
      ) : (
        <div role="radiogroup" aria-label="Estoy en frente de" className="grid grid-cols-3 gap-2">
          {ubicaciones.map((u) => {
            const on = u.id === elegida;
            return (
              <button
                key={u.id}
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => onElegir(u.id)}
                className={`min-h-12 px-2 py-2.5 rounded-xl border text-[14px] font-semibold leading-tight break-words transition active:scale-[0.97] ${
                  on ? "bg-naranja border-naranja text-white" : "bg-carbon border-gris text-texto"
                }`}
              >
                {u.nombre}
              </button>
            );
          })}
        </div>
      )}
      {error && (
        <p role="alert" className="text-rojo text-[13px] font-semibold">
          Tocá frente a qué cancha estás así te lo llevamos.
        </p>
      )}
    </section>
  );
}

// Lo que va cargando en el checkout se guarda en la pestaña: si toca
// "+ Agregar algo más" y vuelve, sigue todo como lo dejó
function leerBorrador() {
  return sesion.leer(CLAVES.borrador, {}) || {};
}

// "Comer acá · Te lo llevamos a Cancha 3 · Cambiar"
function Eleccion({ eleccion, ubicacion, onCambiar }) {
  if (!eleccion) {
    return (
      <div role="alert" className="flex items-center justify-between gap-3 p-3.5 rounded-xl bg-carbon border border-naranja">
        <span className="text-sm">Todavía no elegiste dónde lo comés</span>
        <button type="button" onClick={onCambiar} className="flex-none px-3.5 py-2 rounded-lg bg-naranja text-white text-[13px] font-semibold">
          Elegir
        </button>
      </div>
    );
  }
  const adentro = eleccion.modo === "comer_adentro";
  return (
    <div className="flex items-center justify-between gap-3 p-3.5 rounded-xl bg-carbon border border-linea">
      <span className="min-w-0 leading-tight">
        <b className="block font-display font-normal text-[24px] tracking-wide">{MODOS[eleccion.modo].nombre}</b>
        <small className="block text-tenue text-[13px] mt-0.5 break-words">
          {adentro ? (
            ubicacion ? (
              <>
                Te lo llevamos a <b className="text-texto font-semibold">{ubicacion}</b>
              </>
            ) : (
              "Te lo llevamos adonde estés"
            )
          ) : (
            "Te avisamos acá cuando esté listo y lo retirás por la cantina"
          )}
        </small>
      </span>
      <button type="button" onClick={onCambiar} className="flex-none px-3.5 py-2 rounded-lg bg-gris text-[13px] font-semibold">
        Cambiar
      </button>
    </div>
  );
}

export default function Checkout({ paso, irA, eleccion, onCambiarModo, estadoTienda }) {
  const navigate = useNavigate();
  const { items, total, vaciar, repasar, conProblema } = useCarrito();
  const [borrador] = useState(leerBorrador);
  const guardados = local.leer(CLAVES.datos, {}) || {};

  const modo = eleccion?.modo || null;
  const adentro = modo === "comer_adentro";
  // La cancha que eligió. Si Renzo la apagó en el medio, es como no haber elegido
  const ubicaciones = estadoTienda?.ubicaciones || [];
  const [ubicacionId, setUbicacionId] = useState(borrador.ubicacion_id ?? null);
  const ubicacion = adentro ? ubicaciones.find((u) => u.id === ubicacionId) || null : null;
  const faltaUbicacion = adentro && !ubicacion;
  const previa = previaTakeAway(total, modo, estadoTienda);
  const [avisoUbicacion, setAvisoUbicacion] = useState(false);
  const [nombre, setNombre] = useState(borrador.nombre ?? guardados.nombre ?? "");
  const [apellido, setApellido] = useState(borrador.apellido ?? guardados.apellido ?? "");
  const [telefono, setTelefono] = useState(borrador.telefono ?? guardados.telefono ?? "");
  const [metodoElegido, setMetodo] = useState(borrador.metodo || "mercadopago");
  // Si el servidor no tiene credenciales de MP, ni se ofrece: solo efectivo
  const hayMp = estadoTienda?.mercadopago !== false;
  const metodo = hayMp ? metodoElegido : "efectivo";
  const [errores, setErrores] = useState({});
  const [errorEnvio, setErrorEnvio] = useState(null);
  const [enviando, setEnviando] = useState(false);
  const [preciosNuevos, setPreciosNuevos] = useState(0);
  const enviandoRef = useRef(false); // para que dos toques rápidos no manden dos pedidos

  useEffect(() => {
    sesion.guardar(CLAVES.borrador, { nombre, apellido, telefono, metodo: metodoElegido, ubicacion_id: ubicacionId });
  }, [nombre, apellido, telefono, metodoElegido, ubicacionId]);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [paso]);

  // Al entrar al checkout traigo la carta de ahora: si Renzo cambió precios o
  // se apagó algo mientras el pedido estaba en el carrito, se ve acá y no
  // recién en Mercado Pago. El precio que vale igual lo calcula el backend
  const repasarRef = useRef(repasar);
  repasarRef.current = repasar;
  const revisarCarta = useCallback(async () => {
    try {
      const cambiaron = repasarRef.current(await tienda.menu());
      if (cambiaron) setPreciosNuevos(cambiaron);
    } catch {
      // sin internet: sigue con lo que tenía, el backend igual valida todo
    }
  }, []);
  useEffect(() => {
    revisarCarta();
  }, [paso, revisarCarta]);

  const cerrada = estadoTienda && !estadoTienda.acepta_pedidos;
  const textoCerrada = estadoTienda?.abierto && estadoTienda?.pausado ? "PEDIDOS EN PAUSA" : "CANTINA CERRADA";

  function continuar() {
    if (cerrada || conProblema.length || !modo) return;
    if (faltaUbicacion) {
      setAvisoUbicacion(true);
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    irA("datos");
  }

  async function confirmar() {
    if (enviandoRef.current) return;
    // Sin modo o sin cancha no se puede mandar (ej: entró directo con un link a ?paso=datos)
    if (!modo || faltaUbicacion) {
      if (faltaUbicacion) setAvisoUbicacion(true);
      irA("pedido");
      return;
    }
    const e = {};
    if (nombre.trim().length < 2) e.nombre = "Poné tu nombre";
    if (apellido.trim().length < 2) e.apellido = "Poné tu apellido";
    if (!normalizarTelefono(telefono)) e.telefono = ERROR_TELEFONO;
    setErrores(e);
    if (Object.keys(e).length) return;

    enviandoRef.current = true;
    setEnviando(true);
    setErrorEnvio(null);

    let pedido;
    try {
      // Misma llave mientras no entre: si se cortó la señal y reintenta, no se duplica
      pedido = await tienda.crearPedido({
        modo,
        ubicacion_id: adentro ? ubicacion.id : null,
        nombre: nombre.trim(),
        apellido: apellido.trim(),
        telefono: telefono.trim(),
        metodo_pago: metodo,
        notas: null,
        items: items.map((i) => ({
          producto_id: i.producto_id,
          cantidad: i.cantidad,
          nota: i.nota,
          opciones: i.opciones.map((o) => ({ opcion_id: o.opcion_id, cantidad: o.cantidad })),
        })),
      }, llaveDelIntento());
    } catch (err) {
      // Si fue por algo de la carta (se apagó un producto, cambió algo), repaso
      // el carrito así en "Tu pedido" se marca cuál es
      if (err.status === 400) revisarCarta();
      // El backend ya manda el mensaje escrito para el cliente. Sin conexión no
      // sabemos si llegó: puede tocar de nuevo tranquilo, con la misma llave no se duplica
      setErrorEnvio(
        err.status === 0
          ? "Se cortó la señal y no sabemos si tu pedido llegó. Tocá el botón de nuevo: si ya había entrado, no se duplica."
          : err.message,
      );
      setEnviando(false);
      enviandoRef.current = false;
      return;
    }

    // El pedido ya existe: guardo lo que sirve para la próxima y vacío el carrito.
    // La llave ya cumplió: el próximo pedido lleva otra
    olvidarIntento();
    local.guardar(CLAVES.datos, { nombre: nombre.trim(), apellido: apellido.trim(), telefono: telefono.trim() });
    recordarPedido(pedido.codigo);
    sesion.guardar(CLAVES.borrador, null);
    vaciar();

    if (metodo === "efectivo") {
      navigate(`/pedido/${pedido.codigo}`, { replace: true });
      return;
    }

    try {
      const { link_pago } = await pagos.preferencia(pedido.codigo);
      window.location.assign(link_pago);
    } catch {
      // Si MP no responde, desde el seguimiento puede volver a intentar el pago
      navigate(`/pedido/${pedido.codigo}?pago=error`, { replace: true });
    }
  }

  if (!items.length) {
    return (
      <div className="min-h-dvh flex flex-col">
        <Volver titulo="Tu pedido" onVolver={() => irA(null)} />
        <div className="flex-1 grid place-items-center px-6 text-center">
          <div className="grid gap-3 justify-items-center">
            <p className="font-display text-3xl">Tu pedido está vacío</p>
            <p className="text-tenue text-sm">Elegí algo de la carta y volvé acá.</p>
            <button type="button" onClick={() => irA(null)} className="mt-2 px-5 py-2.5 rounded-xl bg-naranja font-semibold">
              Ver la carta
            </button>
          </div>
        </div>
      </div>
    );
  }

  // ---------- paso 1: tu pedido + dónde lo comés ----------
  if (paso === "pedido") {
    return (
      <div className="min-h-dvh flex flex-col">
        <Volver titulo="Tu pedido" onVolver={() => irA(null)} />
        <div className="flex-1 px-4 flex flex-col gap-3">
          <Eleccion eleccion={eleccion} ubicacion={ubicacion?.nombre} onCambiar={onCambiarModo} />
          {adentro && (
            <ElegirUbicacion
              ubicaciones={ubicaciones}
              cargando={!estadoTienda}
              elegida={ubicacion?.id ?? null}
              error={avisoUbicacion && faltaUbicacion}
              onElegir={(id) => {
                setUbicacionId(id);
                setAvisoUbicacion(false);
              }}
            />
          )}

          <Pregunta>Tu pedido</Pregunta>
          <div>
            {items.map((i) => (
              <ItemCarrito key={i.id} item={i} />
            ))}
          </div>
          <button type="button" onClick={() => irA(null)} className="self-start text-naranja text-sm font-semibold py-1">
            + Agregar algo más
          </button>

          {preciosNuevos > 0 && (
            <p className="p-3 rounded-xl bg-alerta/15 text-alerta text-sm">
              Actualizamos {preciosNuevos === 1 ? "un precio" : "los precios"} de tu pedido con los de ahora.
            </p>
          )}

          <Total previa={previa} />

          {cerrada && (
            <p role="alert" className="p-3 rounded-xl bg-alerta/15 text-alerta text-sm">
              {estadoTienda.mensaje || "Ahora no estamos tomando pedidos"} Tu pedido queda guardado acá.
            </p>
          )}
          {!cerrada && conProblema.length > 0 && (
            <p role="alert" className="p-3 rounded-xl bg-naranja/15 text-naranja text-sm">
              Hay {conProblema.length === 1 ? "algo" : "cosas"} en tu pedido que hoy no tenemos. Sacalo para seguir.
            </p>
          )}
        </div>

        <BotonFijo onClick={continuar} disabled={cerrada || conProblema.length > 0 || !modo}>
          {cerrada ? textoCerrada : !modo ? "ELEGÍ CÓMO LO QUERÉS" : faltaUbicacion ? "ELEGÍ FRENTE A QUÉ CANCHA ESTÁS" : "CONTINUAR"}
        </BotonFijo>
      </div>
    );
  }

  // ---------- paso 2: tus datos + cómo pagás ----------
  const efectivoBajada = adentro ? "Le pagás al que te lo lleva" : "Pagás al retirar en la cantina";
  return (
    <div className="min-h-dvh flex flex-col">
      <Volver titulo="Tus datos" onVolver={() => irA("pedido")} />
      <div className="flex-1 px-4 flex flex-col gap-3">
        <Eleccion eleccion={eleccion} ubicacion={ubicacion?.nombre} onCambiar={onCambiarModo} />
        <div className="grid grid-cols-2 gap-2">
          <Campo etiqueta="Nombre" id="nombre" error={errores.nombre}>
            <input id="nombre" className={claseInput} autoComplete="given-name" maxLength={60} value={nombre} aria-invalid={!!errores.nombre} onChange={(e) => setNombre(e.target.value)} />
          </Campo>
          <Campo etiqueta="Apellido" id="apellido" error={errores.apellido}>
            <input id="apellido" className={claseInput} autoComplete="family-name" maxLength={60} value={apellido} aria-invalid={!!errores.apellido} onChange={(e) => setApellido(e.target.value)} />
          </Campo>
        </div>
        <Campo etiqueta="Teléfono" id="telefono" error={errores.telefono} ayuda="Lo usamos para encontrarte si no te ubicamos y para mandarte tu recibo.">
          <input
            id="telefono"
            type="tel"
            inputMode="tel"
            autoComplete="tel"
            className={`${claseInput} num`}
            placeholder="261 555 0142"
            maxLength={25}
            value={telefono}
            aria-invalid={!!errores.telefono}
            onChange={(e) => setTelefono(e.target.value)}
          />
        </Campo>

        <Pregunta>¿Cómo pagás?</Pregunta>
        <div role="radiogroup" aria-label="Cómo pagás" className="grid gap-2">
          {hayMp && (
            <OpcionPago
              on={metodo === "mercadopago"}
              onElegir={() => setMetodo("mercadopago")}
              logo="MP"
              colorLogo="bg-mp text-white"
              titulo="Mercado Pago"
              bajada="Tarjeta, dinero en cuenta o QR"
            />
          )}
          <OpcionPago
            on={metodo === "efectivo"}
            onElegir={() => setMetodo("efectivo")}
            logo="$"
            colorLogo="bg-gris"
            titulo="Efectivo"
            bajada={efectivoBajada}
          />
        </div>

        <Total previa={previa} />

        {cerrada && (
          <p role="alert" className="p-3 rounded-xl bg-alerta/15 text-alerta text-sm">
            {estadoTienda.mensaje || "Ahora no estamos tomando pedidos"}
          </p>
        )}
        {errorEnvio && (
          <div role="alert" className="p-3 rounded-xl bg-naranja/15 text-naranja text-sm grid gap-2">
            <p>{errorEnvio}</p>
            {conProblema.length > 0 && (
              <button type="button" onClick={() => irA("pedido")} className="justify-self-start font-semibold underline underline-offset-2">
                Revisar mi pedido
              </button>
            )}
          </div>
        )}
      </div>

      <BotonFijo mp={metodo === "mercadopago" && !cerrada} onClick={confirmar} disabled={enviando || cerrada}>
        {cerrada
          ? textoCerrada
          : enviando
          ? metodo === "mercadopago"
            ? "YENDO A MERCADO PAGO..."
            : "MANDANDO TU PEDIDO..."
          : metodo === "mercadopago"
            ? "PAGAR CON MERCADO PAGO"
            : `CONFIRMAR PEDIDO · ${precio(previa.total)}`}
      </BotonFijo>
    </div>
  );
}
