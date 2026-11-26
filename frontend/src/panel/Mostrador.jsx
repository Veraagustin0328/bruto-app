import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { panel, tienda } from "../api";
import { Stepper, claseInput } from "../componentes/Controles";
import { CLAVES, sesion } from "../lib/almacen";
import { leerPrecio, numeroPedido, precio, textoOpciones } from "../lib/formato";
import { aleatoria } from "../lib/llave";
import { NOMBRE_METODO } from "../lib/pedido";
import { ERROR_TELEFONO, normalizarTelefono } from "../lib/telefono";
import HojaProducto from "../tienda/HojaProducto";
import { claveDe, repasarConCarta } from "../tienda/carrito";
import { AvisoConexion, Avisos, EnVivo, useAvisos } from "./comunes";
import MandarRecibo from "./MandarRecibo";
import Marco from "./Marco";
import useEventosPanel from "./useEventosPanel";

// Venta en el mostrador (admin y cantina), pensada para tablet y compu: la carta
// en grilla a la izquierda, el ticket a la derecha. Entra cobrada y en "recibido":
// va a la cocina y a la ticketera como cualquier pedido, con su número del día.
// Los precios de acá son para mostrar: el total que vale lo calcula el backend

const METODOS = ["efectivo", "qr", "tarjeta", "transferencia"];
const MAX_CANTIDAD = 20; // lo que acepta el backend por item
const VACIO = { items: [], nombre: "", telefono: "", metodo: "efectivo", pagaCon: "", desc: null };
// desc (el descuento a mano): null o { tipo: "monto" | "porcentaje", valor: "2000", motivo: "" }

// El ticket en curso queda en la pestaña: si se recarga la página no se pierde
function leerTicket() {
  const t = sesion.leer(CLAVES.ticketMostrador);
  return t && Array.isArray(t.items) ? { ...VACIO, ...t } : VACIO;
}

// Billetes con los que te pueden pagar: el próximo redondo de 1.000, 5.000, 10.000 y 20.000
function billetes(total) {
  const lista = new Set();
  for (const paso of [1000, 5000, 10000, 20000]) {
    const v = Math.ceil(total / paso) * paso;
    if (v > total) lista.add(v);
  }
  return [...lista].sort((a, b) => a - b).slice(0, 3);
}

function BotonProducto({ producto, onTocar }) {
  const apagado = !producto.disponible;
  return (
    <button
      type="button"
      disabled={apagado}
      onClick={() => onTocar(producto)}
      className="text-left rounded-xl bg-negro border border-gris p-3 min-h-[88px] flex flex-col justify-between gap-2 transition hover:border-naranja active:scale-[0.97] active:border-naranja disabled:opacity-40 disabled:cursor-not-allowed"
    >
      <b className="font-display font-normal text-[21px] leading-none tracking-wide break-words">{producto.nombre}</b>
      <span className="flex items-end justify-between gap-2">
        <span className="num font-semibold text-sm">{precio(producto.precio)}</span>
        {apagado ? (
          <small className="text-tenue text-[11px]">Hoy no hay</small>
        ) : (
          producto.grupos.length > 0 && <small className="text-tenue text-[11px]">opciones ›</small>
        )}
      </span>
    </button>
  );
}

function ItemTicket({ item, onCantidad, onNota }) {
  const [editando, setEditando] = useState(false);
  const opciones = textoOpciones(item.opciones);
  const tachado = item.problema ? "line-through text-tenue" : "";
  return (
    <li className="py-2.5 border-b border-gris grid gap-1">
      <div className="flex justify-between gap-3 num">
        <b className={`font-semibold text-[15px] leading-snug ${tachado}`}>{item.nombre}</b>
        <span className={`font-semibold ${tachado}`}>{precio(item.precio_unitario * item.cantidad)}</span>
      </div>
      {opciones && <p className="text-tenue text-[13px] leading-snug">{opciones}</p>}
      {item.problema && <p className="text-[12.5px] font-semibold text-naranja">{item.problema}: sacalo para cobrar</p>}
      {editando ? (
        <input
          autoFocus
          aria-label={`Nota de ${item.nombre}`}
          className={`${claseInput} py-1.5 text-sm`}
          placeholder="Ej: sin cebolla"
          maxLength={200}
          value={item.nota || ""}
          onChange={(e) => onNota(e.target.value)}
          onBlur={() => setEditando(false)}
          onKeyDown={(e) => e.key === "Enter" && setEditando(false)}
        />
      ) : (
        item.nota && <p className="text-naranja text-[13px] font-semibold leading-snug">{item.nota}</p>
      )}
      <div className="flex items-center justify-between mt-0.5">
        <Stepper
          valor={item.cantidad}
          etiqueta={item.nombre}
          puedeMas={item.cantidad < MAX_CANTIDAD}
          onMenos={() => onCantidad(item.cantidad - 1)}
          onMas={() => onCantidad(item.cantidad + 1)}
        />
        <button type="button" onClick={() => setEditando(true)} className="text-tenue text-[13px] underline underline-offset-2 px-1 py-1">
          {item.nota ? "Editar nota" : "+ Nota"}
        </button>
      </div>
    </li>
  );
}

// El descuento a mano: $ o %, el valor y un motivo opcional. Solo para mostrar:
// lo que se descuenta de verdad lo calcula el backend
function calcularDescuento(subtotal, desc) {
  if (!desc) return { monto: 0, error: null };
  const texto = String(desc.valor ?? "").trim();
  if (!texto) return { monto: 0, error: null };
  const v = leerPrecio(texto);
  if (Number.isNaN(v)) return { monto: 0, error: "Poné solo el número, ej: 10 o 2000" };
  if (desc.tipo === "porcentaje") {
    if (v > 100) return { monto: 0, error: "El porcentaje va de 0 a 100" };
    return { monto: Math.round((subtotal * v) / 100), error: null };
  }
  if (Math.round(v) > subtotal) return { monto: 0, error: "No puede ser más que el subtotal" };
  return { monto: Math.round(v), error: null };
}

function Descuento({ desc, error, onCambiar }) {
  if (!desc) {
    return (
      <button type="button" onClick={() => onCambiar({ tipo: "porcentaje", valor: "", motivo: "" })} className="justify-self-start text-[13px] font-semibold text-tenue underline underline-offset-2 hover:text-texto">
        + Descuento
      </button>
    );
  }
  const tipos = [
    ["monto", "$"],
    ["porcentaje", "%"],
  ];
  return (
    <div className="grid gap-2 rounded-xl border border-rojo/40 bg-rojo/5 p-2.5">
      <div className="flex items-center justify-between">
        <span className="text-xs text-tenue font-medium">Descuento</span>
        <button type="button" onClick={() => onCambiar(null)} className="text-tenue text-[12.5px] underline underline-offset-2">
          Quitar
        </button>
      </div>
      <div className="flex gap-2">
        <div role="radiogroup" aria-label="Descuento en pesos o en porcentaje" className="flex rounded-lg overflow-hidden border border-linea flex-none">
          {tipos.map(([t, signo]) => (
            <button
              key={t}
              type="button"
              role="radio"
              aria-checked={desc.tipo === t}
              onClick={() => onCambiar({ ...desc, tipo: t })}
              className={`w-11 py-2 text-sm font-bold ${desc.tipo === t ? "bg-rojo text-white" : "bg-carbon text-tenue"}`}
            >
              {signo}
            </button>
          ))}
        </div>
        <input
          aria-label={desc.tipo === "porcentaje" ? "Porcentaje de descuento" : "Pesos de descuento"}
          inputMode="decimal"
          autoComplete="off"
          className={`${claseInput} py-2 num`}
          placeholder={desc.tipo === "porcentaje" ? "Ej: 10" : "Ej: 2000"}
          value={desc.valor}
          aria-invalid={!!error}
          onChange={(e) => onCambiar({ ...desc, valor: e.target.value })}
        />
      </div>
      <input
        aria-label="Motivo del descuento"
        className={`${claseInput} py-2 text-sm`}
        maxLength={120}
        placeholder="Motivo (opcional), ej: amigo de Renzo"
        value={desc.motivo}
        onChange={(e) => onCambiar({ ...desc, motivo: e.target.value })}
      />
      {error && <p className="text-rojo text-xs font-semibold">{error}</p>}
    </div>
  );
}

// Lo último que se cobró: número, y el vuelto bien grande si fue en efectivo.
// Si dejaron el teléfono, el botón para mandarle el recibo por WhatsApp
function UltimaVenta({ venta, onCerrar, onActualizado, avisar }) {
  return (
    <div role="status" className="mx-4 mt-3 rounded-xl bg-ok/15 border border-ok/40 p-3 grid gap-1">
      <div className="flex items-start justify-between gap-2">
        <p className="text-sm">
          <b className="font-display font-normal text-[26px] leading-none num align-middle mr-1.5">{numeroPedido(venta.numero)}</b>
          <span className="text-ok font-semibold">a la cocina</span>
          {venta.nombre && <span className="text-tenue"> · {venta.nombre}</span>}
        </p>
        <button type="button" onClick={onCerrar} aria-label="Cerrar" className="text-tenue px-1 text-lg leading-none">
          ✕
        </button>
      </div>
      <p className="text-tenue text-[13px] num">
        {NOMBRE_METODO[venta.metodo]} · {precio(venta.total)}
        {venta.descuento > 0 && <span className="text-rojo"> · descuento {precio(venta.descuento)}</span>}
        {venta.distinto && " (el precio se actualizó)"}
      </p>
      {venta.vuelto !== null && (
        <p className="font-display text-[34px] leading-none num">
          Vuelto <span className="text-ok">{precio(venta.vuelto)}</span>
        </p>
      )}
      {venta.pedido?.telefono && (
        <div className="pt-1">
          <MandarRecibo p={venta.pedido} onActualizado={onActualizado} avisar={avisar} />
        </div>
      )}
    </div>
  );
}

export default function Mostrador({ sesion: sesionPanel }) {
  const [menu, setMenu] = useState(null);
  const [errorMenu, setErrorMenu] = useState(null);
  const [ticket, setTicket] = useState(leerTicket);
  const [abierto, setAbierto] = useState(null);
  const [enviando, setEnviando] = useState(false);
  const [errorEnvio, setErrorEnvio] = useState(null);
  const [ultima, setUltima] = useState(null);
  const enviandoRef = useRef(false); // dos toques rápidos no cobran dos veces
  const { avisos, avisar } = useAvisos();
  const { items, nombre, telefono, metodo, pagaCon, desc } = ticket;

  useEffect(() => {
    sesion.guardar(CLAVES.ticketMostrador, items.length || nombre || telefono ? ticket : null);
  }, [ticket, items.length, nombre, telefono]);

  const cambiar = (cambios) => setTicket((t) => ({ ...t, ...cambios }));
  const cerrarHoja = useCallback(() => setAbierto(null), []);

  // La carta (la misma que ve el cliente). Si Renzo cambia un precio o apaga
  // algo, se trae de nuevo y el ticket se pone al día
  const cargarMenu = useCallback(async () => {
    try {
      const m = await tienda.menu();
      setMenu(m);
      setErrorMenu(null);
      setTicket((t) => {
        const nuevos = repasarConCarta(t.items, m);
        return JSON.stringify(nuevos) === JSON.stringify(t.items) ? t : { ...t, items: nuevos };
      });
    } catch (e) {
      setErrorMenu(e.message);
    }
  }, []);
  useEffect(() => {
    cargarMenu();
  }, [cargarMenu]);
  const conectado = useEventosPanel(sesionPanel.token, {
    onEvento: (m) => m.evento === "carta_actualizada" && cargarMenu(),
    onReconecta: cargarMenu,
  });

  const agregar = useCallback((nuevo) => {
    setUltima(null);
    setErrorEnvio(null);
    setTicket((t) => {
      const clave = claveDe(nuevo);
      const igual = t.items.find((i) => claveDe(i) === clave);
      const sig = igual
        ? t.items.map((i) => (i === igual ? { ...i, cantidad: Math.min(MAX_CANTIDAD, i.cantidad + nuevo.cantidad) } : i))
        : [...t.items, { ...nuevo, id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}` }];
      return { ...t, items: sig };
    });
  }, []);

  // Sin opciones se suma de una (rápido); con opciones se abre la hoja, con las mismas reglas que la tienda
  function tocar(producto) {
    if (producto.grupos.length === 0) {
      agregar({ producto_id: producto.id, nombre: producto.nombre, precio_unitario: Number(producto.precio), cantidad: 1, nota: null, opciones: [] });
    } else {
      setAbierto(producto);
    }
  }

  const cambiarCantidad = (id, cantidad) =>
    setTicket((t) => ({
      ...t,
      items: cantidad <= 0 ? t.items.filter((i) => i.id !== id) : t.items.map((i) => (i.id === id ? { ...i, cantidad: Math.min(MAX_CANTIDAD, cantidad) } : i)),
    }));
  const cambiarNota = (id, nota) => setTicket((t) => ({ ...t, items: t.items.map((i) => (i.id === id ? { ...i, nota } : i)) }));

  const subtotal = useMemo(() => items.reduce((s, i) => (i.problema ? s : s + i.precio_unitario * i.cantidad), 0), [items]);
  const { monto: descuento, error: errorDescuento } = calcularDescuento(subtotal, desc);
  const total = subtotal - descuento;
  const cantidad = items.reduce((s, i) => s + i.cantidad, 0);
  const conProblema = items.some((i) => i.problema);
  const pagaConNum = metodo === "efectivo" ? leerPrecio(pagaCon) : NaN;
  const vuelto = Number.isNaN(pagaConNum) ? null : pagaConNum - total;
  const falta = vuelto !== null && vuelto < 0;
  const pagaConMal = metodo === "efectivo" && pagaCon.trim() !== "" && Number.isNaN(pagaConNum);
  // Teléfono opcional; si escribieron algo, tiene que ser un teléfono (lo mismo que la tienda)
  const telefonoMal = telefono.trim() !== "" && !normalizarTelefono(telefono);
  const puedeCobrar = items.length > 0 && !conProblema && !falta && !pagaConMal && !errorDescuento && !telefonoMal && !enviando;

  async function cobrar() {
    if (enviandoRef.current || !puedeCobrar) return;
    const venta = {
      items: items.map((i) => ({
        producto_id: i.producto_id,
        cantidad: i.cantidad,
        nota: (i.nota || "").trim() || null,
        opciones: i.opciones.map((o) => ({ opcion_id: o.opcion_id, cantidad: o.cantidad })),
      })),
      nombre: nombre.trim() || null,
      metodo_pago: metodo,
    };
    if (telefono.trim()) venta.telefono = telefono.trim();
    if (desc && descuento > 0) {
      venta.descuento = { tipo: desc.tipo, valor: leerPrecio(desc.valor), motivo: (desc.motivo || "").trim() || null };
    }
    // Misma llave mientras el ticket sea el mismo: si se corta el wifi y se toca
    // de nuevo, no se carga dos veces. Si cambió algo, es otra venta
    const firma = JSON.stringify(venta);
    const intento = sesion.leer(CLAVES.intentoMostrador);
    const llave = intento?.firma === firma ? intento.llave : aleatoria();
    sesion.guardar(CLAVES.intentoMostrador, { firma, llave });

    enviandoRef.current = true;
    setEnviando(true);
    setErrorEnvio(null);
    try {
      const pedido = await panel.mostrador(venta, llave);
      sesion.guardar(CLAVES.intentoMostrador, null);
      // El vuelto con el total que cobró el backend (por si cambió un precio)
      const vueltoReal = Number.isNaN(pagaConNum) ? null : pagaConNum - Number(pedido.total);
      setUltima({
        numero: pedido.numero,
        nombre: pedido.nombre,
        metodo: pedido.metodo_pago,
        total: pedido.total,
        descuento: Number(pedido.descuento_monto || 0),
        vuelto: vueltoReal !== null && vueltoReal >= 0 ? vueltoReal : null,
        distinto: Math.round(Number(pedido.total)) !== Math.round(total),
        pedido, // para Mandar recibo
      });
      setTicket(VACIO);
      avisar(`${numeroPedido(pedido.numero)} cargado y a la cocina`);
    } catch (e) {
      if (e.status === 400) cargarMenu(); // capaz se apagó algo: se marca en el ticket
      setErrorEnvio(
        e.status === 0 ? "Se cortó la conexión y no sabemos si entró. Tocá Cobrar de nuevo: si ya había entrado, no se carga dos veces." : e.message,
      );
    } finally {
      enviandoRef.current = false;
      setEnviando(false);
    }
  }

  function irACategoria(id) {
    document.getElementById(`mostrador-cat-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  return (
    <Marco sesion={sesionPanel} derecha={<EnVivo conectado={conectado} />} lleno>
      <AvisoConexion conectado={conectado} error={errorMenu} onReintentar={cargarMenu} />
      <div className="lg:flex-1 lg:min-h-0 lg:grid lg:grid-cols-[minmax(0,1fr)_400px] xl:grid-cols-[minmax(0,1fr)_440px]">
        {/* La carta */}
        <section aria-label="Carta" className="lg:overflow-y-auto lg:min-h-0 pb-6">
          <nav aria-label="Categorías" className="sticky top-0 z-10 bg-carbon/95 backdrop-blur flex gap-2 overflow-x-auto sin-scrollbar px-4 md:px-6 py-2.5">
            {(menu || []).map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => irACategoria(c.id)}
                className="flex-none px-3.5 py-1.5 rounded-full border border-linea text-[13px] text-tenue whitespace-nowrap hover:text-texto hover:border-naranja"
              >
                {c.nombre}
              </button>
            ))}
          </nav>
          {!menu ? (
            errorMenu ? (
              <p className="px-4 md:px-6 py-10 text-center text-tenue">No pudimos traer la carta. Probá con Recargar arriba.</p>
            ) : (
              <div className="px-4 md:px-6 pt-2 grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-4 gap-2.5 animate-pulse" aria-label="Cargando la carta">
                {Array.from({ length: 12 }, (_, i) => (
                  <div key={i} className="h-[88px] rounded-xl bg-negro border border-gris" />
                ))}
              </div>
            )
          ) : (
            <div className="px-4 md:px-6 grid gap-5 pt-1">
              {menu.map((c) => (
                <div key={c.id} id={`mostrador-cat-${c.id}`} className="scroll-mt-14 grid gap-2">
                  <h2 className="text-[24px]">{c.nombre}</h2>
                  <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-4 gap-2.5">
                    {c.productos.map((p) => (
                      <BotonProducto key={p.id} producto={p} onTocar={tocar} />
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* El ticket */}
        <aside id="ticket" aria-label="Ticket" className="bg-negro border-t lg:border-t-0 lg:border-l border-gris flex flex-col lg:min-h-0 pb-24 lg:pb-0">
          <div className="flex-none flex items-center justify-between gap-3 px-4 pt-3.5 pb-2.5 border-b border-gris">
            <h2 className="text-[28px]">
              Ticket {cantidad > 0 && <span className="text-naranja num">· {cantidad}</span>}
            </h2>
            {items.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  setTicket(VACIO);
                  setErrorEnvio(null);
                }}
                className="text-tenue text-[13px] underline underline-offset-2"
              >
                Vaciar
              </button>
            )}
          </div>

          {ultima && (
            <UltimaVenta
              venta={ultima}
              onCerrar={() => setUltima(null)}
              onActualizado={(pedido) => setUltima((u) => (u && u.pedido?.id === pedido.id ? { ...u, pedido } : u))}
              avisar={avisar}
            />
          )}

          <div className="lg:flex-1 lg:overflow-y-auto lg:min-h-0 px-4">
            {items.length === 0 ? (
              <p className="text-tenue text-sm py-8 text-center">Tocá un producto de la carta para sumarlo.</p>
            ) : (
              <ul>
                {items.map((i) => (
                  <ItemTicket key={i.id} item={i} onCantidad={(n) => cambiarCantidad(i.id, n)} onNota={(n) => cambiarNota(i.id, n)} />
                ))}
              </ul>
            )}
          </div>

          <div className="flex-none border-t border-gris px-4 pt-3 pb-4 grid gap-3">
            <div className="grid gap-1">
              <label htmlFor="mostrador-nombre" className="text-xs text-tenue font-medium">
                Nombre del cliente <span className="font-normal">(opcional, para cantarlo)</span>
              </label>
              <input
                id="mostrador-nombre"
                className={`${claseInput} py-2`}
                maxLength={60}
                autoComplete="off"
                placeholder="Ej: Lucas"
                value={nombre}
                onChange={(e) => cambiar({ nombre: e.target.value })}
              />
            </div>

            <div className="grid gap-1">
              <label htmlFor="mostrador-telefono" className="text-xs text-tenue font-medium">
                Teléfono <span className="font-normal">(opcional, para mandarle el recibo por WhatsApp)</span>
              </label>
              <input
                id="mostrador-telefono"
                type="tel"
                inputMode="tel"
                className={`${claseInput} py-2 num`}
                maxLength={25}
                autoComplete="off"
                placeholder="261 555 0142"
                value={telefono}
                aria-invalid={telefonoMal}
                aria-describedby={telefonoMal ? "mostrador-telefono-error" : undefined}
                onChange={(e) => cambiar({ telefono: e.target.value })}
              />
              {telefonoMal && (
                <p id="mostrador-telefono-error" className="text-rojo text-xs font-semibold">
                  {ERROR_TELEFONO}
                </p>
              )}
            </div>

            <div role="radiogroup" aria-label="Cómo paga" className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-2 xl:grid-cols-4 gap-1.5">
              {METODOS.map((m) => (
                <button
                  key={m}
                  type="button"
                  role="radio"
                  aria-checked={metodo === m}
                  onClick={() => cambiar({ metodo: m })}
                  className={`rounded-lg px-2 py-2.5 text-[13px] font-semibold leading-tight ${
                    metodo === m ? "bg-naranja text-white" : "bg-carbon border border-linea text-tenue hover:text-texto"
                  }`}
                >
                  {m === "qr" ? "QR MP" : NOMBRE_METODO[m]}
                </button>
              ))}
            </div>

            {metodo === "efectivo" && (
              <div className="grid gap-2">
                <div className="grid grid-cols-[1fr_auto] gap-3 items-end">
                  <div className="grid gap-1">
                    <label htmlFor="mostrador-paga" className="text-xs text-tenue font-medium">
                      Paga con
                    </label>
                    <input
                      id="mostrador-paga"
                      inputMode="numeric"
                      autoComplete="off"
                      className={`${claseInput} py-2 num`}
                      placeholder="$"
                      value={pagaCon}
                      aria-invalid={pagaConMal || falta}
                      onChange={(e) => cambiar({ pagaCon: e.target.value })}
                      onKeyDown={(e) => e.key === "Enter" && cobrar()}
                    />
                  </div>
                  <div className="text-right pb-1 min-w-[110px]" aria-live="polite">
                    <small className="block text-tenue text-xs">{falta ? "Falta" : "Vuelto"}</small>
                    <b className={`font-display font-normal text-[30px] leading-none num ${falta ? "text-naranja" : vuelto ? "text-ok" : "text-tenue"}`}>
                      {vuelto === null ? "—" : precio(Math.abs(vuelto))}
                    </b>
                  </div>
                </div>
                {total > 0 && (
                  <div className="flex gap-1.5 flex-wrap">
                    <button type="button" onClick={() => cambiar({ pagaCon: String(total) })} className="px-3 py-1.5 rounded-full border border-linea text-[13px] text-tenue hover:text-texto">
                      Justo
                    </button>
                    {billetes(total).map((b) => (
                      <button key={b} type="button" onClick={() => cambiar({ pagaCon: String(b) })} className="px-3 py-1.5 rounded-full border border-linea text-[13px] text-tenue hover:text-texto num">
                        {precio(b)}
                      </button>
                    ))}
                  </div>
                )}
                {pagaConMal && <p className="text-naranja text-xs">Poné solo el número, ej: 20000</p>}
              </div>
            )}

            <Descuento desc={desc} error={errorDescuento} onCambiar={(d) => cambiar({ desc: d })} />

            <div className="grid gap-0.5 num">
              {descuento > 0 && (
                <>
                  <div className="flex justify-between text-sm">
                    <span className="text-tenue">Subtotal</span>
                    <span>{precio(subtotal)}</span>
                  </div>
                  <div className="flex justify-between text-sm text-rojo font-semibold">
                    <span>Descuento{desc?.tipo === "porcentaje" ? ` ${leerPrecio(desc.valor)}%` : ""}</span>
                    <span>−{precio(descuento)}</span>
                  </div>
                </>
              )}
              <div className="flex justify-between items-baseline">
                <span className="text-tenue">Total</span>
                <b className="text-[26px] font-bold">{precio(total)}</b>
              </div>
            </div>

            {errorEnvio && (
              <p role="alert" className="p-3 rounded-xl bg-naranja/15 text-naranja text-sm">
                {errorEnvio}
              </p>
            )}

            <button
              type="button"
              onClick={cobrar}
              disabled={!puedeCobrar}
              className="w-full rounded-2xl py-4 font-bold tracking-wide text-[15px] bg-naranja text-white disabled:bg-gris disabled:text-tenue num"
            >
              {enviando
                ? "CARGANDO..."
                : !items.length
                  ? "SUMÁ ALGO AL TICKET"
                  : conProblema
                    ? "SACÁ LO QUE NO HAY"
                    : falta
                      ? `FALTAN ${precio(-vuelto)}`
                      : `COBRAR ${precio(total)} · ${metodo === "qr" ? "QR" : NOMBRE_METODO[metodo].toUpperCase()}`}
            </button>
          </div>
        </aside>
      </div>

      {/* En el celu y la tablet parada el ticket queda abajo: un atajo para ir */}
      {items.length > 0 && (
        <div className="lg:hidden fixed inset-x-0 bottom-0 z-30 px-3 pb-[max(12px,env(safe-area-inset-bottom))] pointer-events-none">
          <a
            href="#ticket"
            className="pointer-events-auto flex items-center justify-between rounded-2xl bg-naranja text-white font-semibold px-4 py-3.5 shadow-[0_8px_22px_rgba(240,92,43,0.35)] num"
          >
            <span>
              <span className="bg-black/25 rounded-md px-2 mr-2.5">{cantidad}</span>
              Ver ticket
            </span>
            <span>{precio(total)}</span>
          </a>
        </div>
      )}

      {abierto && (
        <HojaProducto
          key={abierto.id}
          producto={abierto}
          centrada
          onCerrar={cerrarHoja}
          onAgregar={(item) => {
            agregar(item);
            setAbierto(null);
          }}
        />
      )}

      <Avisos avisos={avisos} />
    </Marco>
  );
}
