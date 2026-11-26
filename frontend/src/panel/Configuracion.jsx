import { useCallback, useEffect, useState } from "react";
import { config as api, tienda } from "../api";
import { Campo, claseInput } from "../componentes/Controles";
import { hora } from "../lib/formato";
import { AvisoConexion, Avisos, Boton, Confirmar, EnVivo, Esqueleto, Flechas, Interruptor, Titulo, useAvisos } from "./comunes";
import Marco from "./Marco";
import Pausa from "./Pausa";
import useEventosPanel from "./useEventosPanel";

// Configuración (solo admin): pausa, horario de cada día, ticketera, mensajes, canchas y apps de delivery

const DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"];

function Tarjeta({ titulo, bajada, children }) {
  return (
    <section className="bg-negro border border-gris rounded-2xl p-4 md:p-5 grid gap-3 content-start">
      <div>
        <h2 className="text-[24px]">{titulo}</h2>
        {bajada && <p className="text-tenue text-[13px]">{bajada}</p>}
      </div>
      {children}
    </section>
  );
}

// "Abierta hasta las 00:30", "Cerrada", "En pausa": lo mismo que ve el cliente
function EstadoAhora({ version }) {
  const [estado, setEstado] = useState(null);
  const [fallo, setFallo] = useState(false);
  useEffect(() => {
    let vivo = true;
    const traer = () =>
      tienda
        .estado()
        .then((e) => {
          if (!vivo) return;
          setEstado(e);
          setFallo(false);
        })
        .catch(() => vivo && setFallo(true));
    traer();
    const t = setInterval(traer, 30000);
    return () => {
      vivo = false;
      clearInterval(t);
    };
  }, [version]);

  if (!estado) return <p className="text-tenue text-sm">{fallo ? "No pudimos ver cómo está la tienda." : "Mirando la tienda..."}</p>;
  const [texto, color] = !estado.abierto
    ? ["Cerrada", "text-tenue"]
    : estado.pausado
      ? ["En pausa", "text-alerta"]
      : [`Abierta${estado.cierra_a ? ` hasta las ${hora(estado.cierra_a)}` : ""}`, "text-ok"];
  return (
    <p className="text-sm">
      La tienda ahora: <b className={color}>{texto}</b>
      {estado.mensaje && <span className="block text-tenue text-xs mt-0.5">El cliente ve: “{estado.mensaje}”</span>}
    </p>
  );
}

function aMinutos(hhmm) {
  const [h, m] = hhmm.split(":").map(Number);
  return h * 60 + m;
}

const CORTE = "06:00"; // a esta hora arranca la jornada nueva (como la numeración)
const MAX_TURNOS = 5; // por día, lo mismo que el backend

// Lo mismo que valida el backend, para avisar antes de guardar
function problemaDelDia(dia, turnos) {
  const nombre = DIAS[dia].toLowerCase();
  const tramos = [];
  for (const t of turnos) {
    if (!t.abre || !t.cierra) return `Al ${nombre} le falta completar una hora`;
    if (t.abre === t.cierra) return `Un turno del ${nombre} abre y cierra a la misma hora`;
    if (aMinutos(t.abre) < aMinutos(CORTE)) return `Un turno del ${nombre} arranca antes de las 06:00: cargalo como un turno del día anterior que pasa la medianoche`;
    const cruza = aMinutos(t.cierra) <= aMinutos(t.abre);
    if (cruza && aMinutos(t.cierra) > aMinutos(CORTE)) return `Un turno del ${nombre} termina después de las 06:00 del día siguiente`;
    tramos.push([aMinutos(t.abre), aMinutos(t.cierra) + (cruza ? 1440 : 0), t]);
  }
  tramos.sort((x, y) => x[0] - y[0]);
  for (let i = 1; i < tramos.length; i++) {
    if (tramos[i][0] < tramos[i - 1][1]) {
      const [x, y] = [tramos[i - 1][2], tramos[i][2]];
      return `El ${nombre} se pisan los turnos de ${x.abre} a ${x.cierra} y de ${y.abre} a ${y.cierra}`;
    }
  }
  return null;
}

let siguienteId = 1;
const conId = (t) => ({ ...t, id: siguienteId++ });

// Horario por turnos: cada día con 0, 1 o más turnos. Se guarda la semana entera
function Turnos({ inicial, onGuardado, avisar }) {
  const [dias, setDias] = useState(() =>
    DIAS.map((_, i) =>
      inicial
        .filter((t) => t.dia_semana === i)
        .map((t) => conId({ abre: hora(t.abre), cierra: hora(t.cierra) })),
    ),
  );
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState(null);
  const [copiado, setCopiado] = useState(null);

  const cambiarDia = (i, f) => {
    setDias((ds) => ds.map((d, j) => (j === i ? f(d) : d)));
    setError(null);
  };
  const agregar = (i) =>
    cambiarDia(i, (d) => {
      // El que se suma arranca después del último (o 18:00 si es el primero)
      const ultimo = d.at(-1);
      return [...d, conId(ultimo ? { abre: "20:00", cierra: "00:30" } : { abre: "18:00", cierra: "00:30" })];
    });
  const copiarATodos = (i) => {
    setDias((ds) => ds.map(() => ds[i].map((t) => conId({ abre: t.abre, cierra: t.cierra }))));
    setCopiado(i);
    setError(null);
  };

  async function guardar() {
    for (let i = 0; i < 7; i++) {
      const problema = problemaDelDia(i, dias[i]);
      if (problema) {
        setError(problema);
        return;
      }
    }
    setGuardando(true);
    setError(null);
    try {
      const turnos = dias.flatMap((d, i) => d.map((t) => ({ dia_semana: i, abre: t.abre, cierra: t.cierra })));
      onGuardado(await api.turnos(turnos));
      avisar("Horario guardado");
    } catch (e) {
      setError(e.message);
    } finally {
      setGuardando(false);
    }
  }

  const hayAlguno = dias.some((d) => d.length > 0);
  return (
    <>
      <ul className="grid gap-2">
        {dias.map((turnos, i) => (
          <li key={i} className={`rounded-xl bg-carbon px-3 py-2.5 grid gap-2 ${turnos.length ? "" : "text-tenue"}`}>
            <div className="flex items-center justify-between gap-2">
              <b className="font-semibold text-sm">{DIAS[i]}</b>
              {turnos.length > 0 && (
                <button type="button" onClick={() => copiarATodos(i)} className="text-tenue text-[12.5px] underline underline-offset-2 hover:text-texto">
                  {copiado === i ? "Copiado ✓" : "Copiar a todos los días"}
                </button>
              )}
            </div>
            {turnos.length === 0 && <span className="text-sm">Cerrado todo el día</span>}
            {turnos.map((t) => {
              const cruza = t.abre && t.cierra && aMinutos(t.cierra) <= aMinutos(t.abre);
              return (
                <div key={t.id} className="grid gap-0.5">
                  <span className="flex items-center gap-2">
                    <input
                      type="time"
                      className={`${claseInput} max-w-[7.5rem] py-1.5 num`}
                      value={t.abre}
                      onChange={(e) => cambiarDia(i, (d) => d.map((x) => (x.id === t.id ? { ...x, abre: e.target.value } : x)))}
                      aria-label={`${DIAS[i]}: abre`}
                    />
                    <span className="text-tenue text-sm">a</span>
                    <input
                      type="time"
                      className={`${claseInput} max-w-[7.5rem] py-1.5 num`}
                      value={t.cierra}
                      onChange={(e) => cambiarDia(i, (d) => d.map((x) => (x.id === t.id ? { ...x, cierra: e.target.value } : x)))}
                      aria-label={`${DIAS[i]}: cierra`}
                    />
                    <button
                      type="button"
                      onClick={() => cambiarDia(i, (d) => d.filter((x) => x.id !== t.id))}
                      className="w-8 h-8 flex-none rounded-lg bg-rojo/15 text-rojo"
                      aria-label={`Borrar el turno del ${DIAS[i].toLowerCase()} de ${t.abre} a ${t.cierra}`}
                      title="Borrar turno"
                    >
                      ✕
                    </button>
                  </span>
                  {cruza && (
                    <small className="text-tenue text-xs">
                      Pasa la medianoche: cierra el {DIAS[(i + 1) % 7].toLowerCase()} a las {t.cierra}
                    </small>
                  )}
                </div>
              );
            })}
            {turnos.length < MAX_TURNOS && (
              <button type="button" onClick={() => agregar(i)} className="justify-self-start text-naranja text-[13px] font-semibold">
                + Agregar turno
              </button>
            )}
          </li>
        ))}
      </ul>
      {!hayAlguno && (
        <p className="p-3 rounded-xl bg-alerta/15 text-alerta text-sm">Sin ningún turno la tienda queda siempre abierta. Para cerrar un rato usá la pausa.</p>
      )}
      <div className="flex justify-end">
        <Boton grande disabled={guardando} onClick={guardar}>
          {guardando ? "Guardando..." : "Guardar horario"}
        </Boton>
      </div>
      {error && <p className="p-3 rounded-xl bg-rojo/15 text-rojo text-sm">{error}</p>}
    </>
  );
}

// El % de descuento para los take away de la app (0 a 50)
function DescuentoTakeAway({ valor, onGuardar }) {
  const [texto, setTexto] = useState(String(valor ?? 0));
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState(null);
  useEffect(() => setTexto(String(valor ?? 0)), [valor]);
  const n = Number(texto);
  const valido = texto.trim() !== "" && Number.isInteger(n) && n >= 0 && n <= 50;
  const cambiado = valido && n !== valor;

  async function guardar(e) {
    e.preventDefault();
    if (!valido) {
      setError("Poné un número entero de 0 a 50");
      return;
    }
    setGuardando(true);
    setError(null);
    try {
      await onGuardar(n);
    } catch (ex) {
      setError(ex.message);
    } finally {
      setGuardando(false);
    }
  }

  return (
    <form onSubmit={guardar} className="grid gap-2">
      <Campo etiqueta="Descuento para take away (%)" id="desc-takeaway" error={error} ayuda="Se aplica solo a los take away de la app, con efectivo o Mercado Pago. 0 = sin descuento. En el mostrador no se aplica.">
        <div className="flex gap-2">
          <input
            id="desc-takeaway"
            inputMode="numeric"
            className={`${claseInput} max-w-[6rem] py-2 num`}
            value={texto}
            aria-invalid={!!error}
            onChange={(e) => {
              setTexto(e.target.value);
              setError(null);
            }}
          />
          {cambiado && (
            <Boton type="submit" disabled={guardando}>
              {guardando ? "Guardando..." : "Guardar"}
            </Boton>
          )}
        </div>
      </Campo>
      {valor > 0 && <p className="text-[13px]">Ahora el cliente ve <b className="text-naranja">Take away -{valor}%</b>.</p>}
    </form>
  );
}

function CampoGuardable({ etiqueta, id, valor, ayuda, multilinea = false, placeholder, onGuardar }) {
  const [texto, setTexto] = useState(valor || "");
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState(null);
  useEffect(() => setTexto(valor || ""), [valor]);
  const cambiado = texto.trim() !== (valor || "");

  async function guardar() {
    setGuardando(true);
    setError(null);
    try {
      await onGuardar(texto.trim());
    } catch (e) {
      setError(e.message);
    } finally {
      setGuardando(false);
    }
  }

  const Input = multilinea ? "textarea" : "input";
  return (
    <div className="grid gap-2">
      <Campo etiqueta={etiqueta} id={id} ayuda={ayuda} error={error}>
        <Input id={id} rows={multilinea ? 2 : undefined} className={`${claseInput} ${multilinea ? "resize-y" : ""}`} placeholder={placeholder} value={texto} onChange={(e) => setTexto(e.target.value)} />
      </Campo>
      {cambiado && (
        <div className="flex justify-end gap-2">
          <Boton secundario onClick={() => setTexto(valor || "")} disabled={guardando}>
            Deshacer
          </Boton>
          <Boton onClick={guardar} disabled={guardando}>
            {guardando ? "Guardando..." : "Guardar"}
          </Boton>
        </div>
      )}
    </div>
  );
}

// Las canchas: el cliente elige una en "Estoy en frente de:". No se borran, se apagan
function Ubicaciones({ inicial, onGuardado, avisar }) {
  const [nombres, setNombres] = useState(() => Object.fromEntries(inicial.map((u) => [u.id, u.nombre])));
  const [nueva, setNueva] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState(null);

  async function hacer(accion, textoOk) {
    setOcupado(true);
    setError(null);
    try {
      onGuardado(await accion());
      if (textoOk) avisar(textoOk);
      return true;
    } catch (e) {
      setError(e.message);
      return false;
    } finally {
      setOcupado(false);
    }
  }

  function renombrar(u) {
    const nombre = (nombres[u.id] || "").trim().replace(/\s+/g, " ");
    if (nombre === u.nombre) return;
    if (!nombre) {
      setNombres((n) => ({ ...n, [u.id]: u.nombre }));
      return;
    }
    hacer(() => api.editarUbicacion(u.id, { nombre }), `Ahora se llama ${nombre}`).then((ok) => {
      if (!ok) setNombres((n) => ({ ...n, [u.id]: u.nombre }));
    });
  }

  function mover(i, delta) {
    const ids = inicial.map((u) => u.id);
    [ids[i], ids[i + delta]] = [ids[i + delta], ids[i]];
    hacer(() => api.ordenarUbicaciones(ids));
  }

  async function agregar(e) {
    e.preventDefault();
    const nombre = nueva.trim().replace(/\s+/g, " ");
    if (!nombre) return;
    if (await hacer(() => api.crearUbicacion(nombre), `${nombre} agregada`)) setNueva("");
  }

  const activas = inicial.filter((u) => u.activa).length;
  return (
    <>
      <p className="text-tenue text-[13px]">
        {activas} de {inicial.length} prendidas. Las apagadas no le aparecen al cliente.
      </p>
      <ul className="grid gap-1.5">
        {inicial.map((u, i) => (
          <li key={u.id} className={`rounded-xl bg-carbon px-2 py-1.5 flex items-center gap-2 ${u.activa ? "" : "opacity-60"}`}>
            <Flechas etiqueta={u.nombre} primero={i === 0} ultimo={i === inicial.length - 1} disabled={ocupado} onMover={(d) => mover(i, d)} />
            <input
              aria-label={`Nombre de ${u.nombre}`}
              className={`${claseInput} py-1.5 flex-1 min-w-0`}
              maxLength={40}
              value={nombres[u.id] ?? u.nombre}
              disabled={ocupado}
              onChange={(e) => setNombres((n) => ({ ...n, [u.id]: e.target.value }))}
              onBlur={() => renombrar(u)}
              onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
            />
            <Interruptor
              prendido={u.activa}
              disabled={ocupado}
              etiqueta={`${u.nombre}: ${u.activa ? "prendida" : "apagada"}`}
              onCambiar={(v) => hacer(() => api.editarUbicacion(u.id, { activa: v }), `${u.nombre} ${v ? "prendida" : "apagada"}`)}
            />
          </li>
        ))}
      </ul>
      <form onSubmit={agregar} className="flex gap-2">
        <input
          aria-label="Nombre de la ubicación nueva"
          className={`${claseInput} py-2 flex-1 min-w-0`}
          maxLength={40}
          placeholder="Ej: Cancha 13, Quincho"
          value={nueva}
          onChange={(e) => setNueva(e.target.value)}
        />
        <Boton type="submit" disabled={ocupado || !nueva.trim()}>
          + Agregar
        </Boton>
      </form>
      {error && <p className="p-3 rounded-xl bg-rojo/15 text-rojo text-sm">{error}</p>}
    </>
  );
}

const MAX_APPS = 10; // lo mismo que acepta el backend
const esHttps = (t) => /^https:\/\/\S+$/.test((t || "").trim());

function dominio(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

// Alta y edición de una app: nombre, link de la tienda de BRUTO y logo (opcional)
function FormApp({ inicial, onGuardar, onCancelar }) {
  const [nombre, setNombre] = useState(inicial?.nombre || "");
  const [url, setUrl] = useState(inicial?.url || "");
  const [logo, setLogo] = useState(inicial?.logo_url || "");
  const [errores, setErrores] = useState({});
  const [error, setError] = useState(null);
  const [guardando, setGuardando] = useState(false);
  const id = inicial ? `app-${inicial.id}` : "app-nueva";

  async function guardar(e) {
    e.preventDefault();
    const err = {};
    if (!nombre.trim()) err.nombre = "Ponele un nombre";
    if (url.trim() && !esHttps(url)) err.url = "El link tiene que empezar con https://";
    if (logo.trim() && !esHttps(logo)) err.logo = "El link del logo tiene que empezar con https://";
    if (inicial?.activa && !url.trim()) err.url = "Está prendida: para sacarle el link, apagala primero";
    setErrores(err);
    if (Object.keys(err).length) return;
    setGuardando(true);
    setError(null);
    try {
      await onGuardar({ nombre: nombre.trim(), url: url.trim(), logo_url: logo.trim() || null });
    } catch (ex) {
      setError(ex.message);
      setGuardando(false);
    }
  }

  return (
    <form onSubmit={guardar} className="grid gap-2 p-3 rounded-xl bg-carbon border border-linea">
      <Campo etiqueta="Nombre" id={`${id}-nombre`} error={errores.nombre}>
        <input id={`${id}-nombre`} className={`${claseInput} py-2`} maxLength={40} placeholder="PedidosYa" value={nombre} onChange={(e) => setNombre(e.target.value)} autoFocus />
      </Campo>
      <Campo etiqueta="Link de la tienda de BRUTO en la app" id={`${id}-url`} error={errores.url} ayuda="Sin link se puede guardar, pero no se puede prender.">
        <input
          id={`${id}-url`}
          type="url"
          inputMode="url"
          className={`${claseInput} py-2`}
          maxLength={500}
          placeholder="https://www.pedidosya.com.ar/restaurantes/mendoza/bruto..."
          value={url}
          aria-invalid={!!errores.url}
          onChange={(e) => setUrl(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Logo (opcional)" id={`${id}-logo`} error={errores.logo} ayuda="Link https a una imagen cuadrada. Sin logo sale la inicial.">
        <input id={`${id}-logo`} type="url" inputMode="url" className={`${claseInput} py-2`} maxLength={500} placeholder="https://..." value={logo} onChange={(e) => setLogo(e.target.value)} />
      </Campo>
      {error && <p className="p-2.5 rounded-lg bg-rojo/15 text-rojo text-sm">{error}</p>}
      <div className="flex justify-end gap-2">
        <Boton secundario disabled={guardando} onClick={onCancelar}>
          Cancelar
        </Boton>
        <Boton type="submit" disabled={guardando}>
          {guardando ? "Guardando..." : inicial ? "Guardar" : "Agregar"}
        </Boton>
      </div>
    </form>
  );
}

// Una fila de la lista, como los productos de la carta: switch para prender o apagar
function FilaApp({ app, primero, ultimo, ocupado, onMover, onEditar, onSwitch, onBorrar }) {
  const [borrando, setBorrando] = useState(false);
  const sinUrl = !app.url;
  return (
    <li className={`rounded-xl bg-carbon ${app.activa ? "" : "text-tenue"}`}>
      <div className="flex items-center gap-2 px-2.5 py-2">
        <Flechas etiqueta={app.nombre} primero={primero} ultimo={ultimo} disabled={ocupado} onMover={onMover} />
        {app.logo_url ? (
          <img src={app.logo_url} alt="" className="w-8 h-8 flex-none rounded-lg object-cover bg-gris" />
        ) : (
          <span className="w-8 h-8 flex-none rounded-lg bg-gris grid place-items-center font-display text-[18px]" aria-hidden="true">
            {app.nombre.charAt(0).toUpperCase()}
          </span>
        )}
        <div className="flex-1 min-w-0 text-[13.5px] leading-tight">
          <span className="font-medium block truncate">{app.nombre}</span>
          {sinUrl ? (
            <small className="text-alerta">Sin link: cargalo para poder prenderla</small>
          ) : (
            <a href={app.url} target="_blank" rel="noopener noreferrer" className="text-tenue text-[12px] hover:underline truncate block">
              {dominio(app.url)} ↗
            </a>
          )}
        </div>
        <Interruptor
          prendido={app.activa}
          disabled={ocupado || (sinUrl && !app.activa)}
          onCambiar={onSwitch}
          etiqueta={`${app.nombre}: ${app.activa ? "prendida" : "apagada"}`}
        />
        <button type="button" onClick={onEditar} disabled={ocupado} className="w-8 h-8 flex-none rounded-lg bg-gris text-tenue hover:text-texto" aria-label={`Editar ${app.nombre}`} title="Editar">
          ✎
        </button>
        <button type="button" onClick={() => setBorrando(true)} disabled={ocupado} className="w-8 h-8 flex-none rounded-lg bg-rojo/15 text-rojo" aria-label={`Borrar ${app.nombre}`} title="Borrar">
          ✕
        </button>
      </div>
      {borrando && (
        <div className="px-2.5 pb-2.5">
          <Confirmar texto={`¿Borrar ${app.nombre}? Si solo anda mal hoy, mejor apagala.`} si="Sí, borrar" ocupado={ocupado} onSi={onBorrar} onNo={() => setBorrando(false)} />
        </div>
      )}
    </li>
  );
}

// Las apps de delivery: el botón Delivery de la tienda muestra las prendidas, en este orden
function AppsDelivery({ inicial, onGuardado, avisar }) {
  const [editando, setEditando] = useState(null); // id, "nueva" o null
  const [ocupado, setOcupado] = useState(false);

  async function hacer(accion, textoOk) {
    setOcupado(true);
    try {
      onGuardado(await accion());
      if (textoOk) avisar(textoOk);
    } catch (e) {
      avisar(e.message, "error");
    } finally {
      setOcupado(false);
    }
  }

  function mover(i, delta) {
    const ids = inicial.map((a) => a.id);
    [ids[i], ids[i + delta]] = [ids[i + delta], ids[i]];
    hacer(() => api.ordenarApps(ids));
  }

  const prendidas = inicial.filter((a) => a.activa).length;
  return (
    <>
      <p className="text-tenue text-[13px]">
        {prendidas === 0
          ? "Ninguna prendida: el botón Delivery no le aparece al cliente."
          : `${prendidas} ${prendidas === 1 ? "prendida" : "prendidas"}. Si una anda mal, apagala y listo.`}
      </p>
      {inicial.length > 0 && (
        <ul className="grid gap-1.5">
          {inicial.map((a, i) =>
            editando === a.id ? (
              <li key={a.id}>
                <FormApp
                  inicial={a}
                  onCancelar={() => setEditando(null)}
                  onGuardar={async (datos) => {
                    onGuardado(await api.editarApp(a.id, datos));
                    setEditando(null);
                    avisar(`${datos.nombre} guardada`);
                  }}
                />
              </li>
            ) : (
              <FilaApp
                key={a.id}
                app={a}
                primero={i === 0}
                ultimo={i === inicial.length - 1}
                ocupado={ocupado}
                onMover={(d) => mover(i, d)}
                onEditar={() => setEditando(a.id)}
                onSwitch={(v) => hacer(() => api.editarApp(a.id, { activa: v }), `${a.nombre} ${v ? "prendida" : "apagada"}`)}
                onBorrar={() => hacer(() => api.borrarApp(a.id), `${a.nombre} borrada`)}
              />
            ),
          )}
        </ul>
      )}
      {editando === "nueva" ? (
        <FormApp
          onCancelar={() => setEditando(null)}
          onGuardar={async (datos) => {
            onGuardado(await api.crearApp(datos));
            setEditando(null);
            avisar(`${datos.nombre} agregada. Prendela cuando quieras que se vea`);
          }}
        />
      ) : (
        <div>
          <Boton secundario disabled={ocupado || inicial.length >= MAX_APPS} onClick={() => setEditando("nueva")}>
            + Agregar app
          </Boton>
        </div>
      )}
    </>
  );
}

// Hay ticketera en la cocina o no. Apagada, del panel desaparece todo lo de imprimir
function Ticketera({ prendida, onCambiar }) {
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState(null);

  async function cambiar(valor) {
    setOcupado(true);
    setError(null);
    try {
      await onCambiar(valor);
    } catch (e) {
      setError(e.message);
    } finally {
      setOcupado(false);
    }
  }

  return (
    <div className="grid gap-2">
      <div className="flex items-center justify-between gap-3 rounded-xl bg-negro border border-gris p-3">
        <span className="min-w-0">
          <b className="block font-semibold text-sm">Usar ticketera</b>
          <span className="text-tenue text-[12.5px]">Prendelo solo si hay una ticketera conectada en la cocina</span>
        </span>
        <Interruptor prendido={prendida} disabled={ocupado} onCambiar={cambiar} etiqueta={`Usar ticketera: ${prendida ? "prendido" : "apagado"}`} />
      </div>
      <p className="text-tenue text-[12.5px]">
        {prendida
          ? "Las comandas salen por la ticketera y en Pedidos aparece el botón Reimprimir."
          : "La cocina se entera de los pedidos solo por la pantalla Cocina. Dejala abierta en la tablet."}
      </p>
      {error && (
        <p role="alert" className="text-naranja text-[13px]">
          {error}
        </p>
      )}
    </div>
  );
}

export default function Configuracion({ sesion }) {
  const [datos, setDatos] = useState(null);
  const [error, setError] = useState(null);
  const [version, setVersion] = useState(0);
  const { avisos, avisar } = useAvisos();

  const cargar = useCallback(async () => {
    try {
      setDatos(await api.ver());
      setError(null);
    } catch (e) {
      setError(e.message);
    }
  }, []);
  useEffect(() => {
    cargar();
  }, [cargar]);

  const conectado = useEventosPanel(sesion.token, {
    onEvento: (m) => {
      if (m.evento !== "config_actualizada") return;
      setVersion((v) => v + 1);
      cargar();
    },
    onReconecta: cargar,
  });

  const guardar = (campo, textoOk) => async (valor) => {
    const r = await api.editar({ [campo]: valor || null });
    setDatos(r);
    setVersion((v) => v + 1);
    avisar(textoOk);
  };

  return (
    <Marco sesion={sesion} derecha={<EnVivo conectado={conectado} />}>
      <AvisoConexion conectado={conectado} error={error} onReintentar={cargar} />
      <Titulo bajada="Lo que cambies acá lo ve el cliente al toque en la tienda.">Configuración</Titulo>

      <div className="px-4 md:px-6 py-4 pb-24 grid lg:grid-cols-2 gap-4 items-start">
        <div className="grid gap-4">
          <Tarjeta titulo="Pedidos" bajada="La pausa también la pueden tocar los chicos de la cantina desde Pedidos.">
            <Pausa grande version={version} avisar={avisar} />
            <EstadoAhora version={version} />
          </Tarjeta>

          <Tarjeta titulo="Descuento take away" bajada="Cada pedido guarda el % que usó: si lo cambiás, los pedidos viejos quedan como estaban.">
            {!datos ? (
              <Esqueleto alto="h-16" />
            ) : (
              <DescuentoTakeAway
                valor={datos.descuento_takeaway_pct}
                onGuardar={async (pct) => {
                  setDatos(await api.editar({ descuento_takeaway_pct: pct }));
                  setVersion((v) => v + 1);
                  avisar(pct ? `Take away con ${pct}% de descuento` : "Take away sin descuento");
                }}
              />
            )}
          </Tarjeta>

          <Tarjeta titulo="Ticketera">
            {!datos ? (
              <Esqueleto alto="h-16" />
            ) : (
              <Ticketera
                prendida={datos.usar_ticketera}
                onCambiar={async (valor) => {
                  setDatos(await api.editar({ usar_ticketera: valor }));
                  setVersion((v) => v + 1);
                  avisar(valor ? "Ticketera prendida: las comandas nuevas salen impresas" : "Ticketera apagada: la cocina trabaja con la pantalla");
                }}
              />
            )}
          </Tarjeta>

          <Tarjeta titulo="Mensajes para el cliente">
            {!datos ? (
              <Esqueleto alto="h-28" />
            ) : (
              <>
                <CampoGuardable etiqueta="Cuando los pedidos están en pausa" id="msj-pausa" multilinea valor={datos.mensaje_pausado} onGuardar={guardar("mensaje_pausado", "Mensaje de pausa guardado")} />
                <CampoGuardable
                  etiqueta="Cuando está cerrada y no hay ningún turno cargado"
                  id="msj-cerrado"
                  multilinea
                  ayuda="Con turnos cargados, el cliente ve “Ahora estamos cerrados. Abrimos hoy a las 20:00” (o mañana, o el día que toque)."
                  valor={datos.mensaje_cerrado}
                  onGuardar={guardar("mensaje_cerrado", "Mensaje de cerrado guardado")}
                />
              </>
            )}
          </Tarjeta>

          <Tarjeta titulo="Delivery" bajada="El botón Delivery de la tienda muestra las prendidas, en este orden. El delivery no pasa por nuestro sistema.">
            {!datos ? (
              <Esqueleto alto="h-16" />
            ) : (
              <AppsDelivery
                inicial={datos.apps_delivery}
                onGuardado={(r) => {
                  setDatos(r);
                  setVersion((v) => v + 1);
                }}
                avisar={avisar}
              />
            )}
          </Tarjeta>
        </div>

        <div className="grid gap-4">
          <Tarjeta
            titulo="Horario"
            bajada="Cada día puede tener varios turnos. Si cierra antes de la hora en que abre (20:00 a 00:30) pasa la medianoche: la madrugada del martes cuenta como turno del lunes. Ninguno puede terminar después de las 06:00."
          >
            {!datos ? <Esqueleto alto="h-80" /> : <Turnos key={JSON.stringify(datos.turnos)} inicial={datos.turnos} onGuardado={setDatos} avisar={avisar} />}
          </Tarjeta>

          <Tarjeta titulo="Canchas" bajada="Lo que elige el cliente en “Estoy en frente de:” cuando come acá. Tocá el nombre para cambiarlo.">
            {!datos ? (
              <Esqueleto alto="h-64" />
            ) : (
              <Ubicaciones
                key={JSON.stringify(datos.ubicaciones)}
                inicial={datos.ubicaciones}
                onGuardado={(r) => {
                  setDatos(r);
                  setVersion((v) => v + 1);
                }}
                avisar={avisar}
              />
            )}
          </Tarjeta>
        </div>
      </div>
      <Avisos avisos={avisos} />
    </Marco>
  );
}
