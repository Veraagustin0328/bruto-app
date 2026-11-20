import { useCallback, useEffect, useState } from "react";
import { config as api, tienda } from "../api";
import { Campo, claseInput } from "../componentes/Controles";
import { hora } from "../lib/formato";
import { AvisoConexion, Avisos, Boton, Confirmar, EnVivo, Esqueleto, Flechas, Interruptor, Titulo, useAvisos } from "./comunes";
import Marco from "./Marco";
import Pausa from "./Pausa";
import useEventosPanel from "./useEventosPanel";

// Configuración (solo admin): pausa, horario de cada día, mensajes, canchas y apps de delivery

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
      : [`Abierta${estado.horario_hoy ? ` hasta las ${hora(estado.horario_hoy.cierra)}` : ""}`, "text-ok"];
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

function Horarios({ inicial, onGuardado, avisar }) {
  const [dias, setDias] = useState(() =>
    DIAS.map((_, i) => {
      const h = inicial.find((x) => x.dia_semana === i);
      return { dia_semana: i, abierto: h ? h.abierto : false, abre: h ? hora(h.abre) : "18:00", cierra: h ? hora(h.cierra) : "00:30" };
    }),
  );
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState(null);
  const cambiar = (i, cambios) => setDias((ds) => ds.map((d, j) => (j === i ? { ...d, ...cambios } : d)));

  async function guardar() {
    const malo = dias.find((d) => !d.abre || !d.cierra || d.abre === d.cierra);
    if (malo) {
      setError(`El ${DIAS[malo.dia_semana].toLowerCase()} tiene que abrir y cerrar a horas distintas`);
      return;
    }
    setGuardando(true);
    setError(null);
    try {
      onGuardado(await api.horarios(dias));
      avisar("Horario guardado");
    } catch (e) {
      setError(e.message);
    } finally {
      setGuardando(false);
    }
  }

  return (
    <>
      <ul className="grid gap-2">
        {dias.map((d, i) => {
          const cruza = d.abierto && d.abre && d.cierra && aMinutos(d.cierra) < aMinutos(d.abre);
          return (
            <li key={i} className={`rounded-xl bg-carbon px-3 py-2.5 grid grid-cols-[1fr_auto] sm:grid-cols-[100px_auto_1fr] gap-x-3 gap-y-2 items-center ${d.abierto ? "" : "text-tenue"}`}>
              <b className="font-semibold text-sm">{DIAS[i]}</b>
              <Interruptor prendido={d.abierto} onCambiar={(v) => cambiar(i, { abierto: v })} etiqueta={`Abre el ${DIAS[i].toLowerCase()}`} />
              {d.abierto ? (
                <span className="col-span-2 sm:col-span-1 flex items-center gap-2">
                  <input type="time" className={`${claseInput} sm:max-w-[7.5rem] py-1.5 num`} value={d.abre} onChange={(e) => cambiar(i, { abre: e.target.value })} aria-label={`${DIAS[i]}: abre`} />
                  <span className="text-tenue text-sm">a</span>
                  <input type="time" className={`${claseInput} sm:max-w-[7.5rem] py-1.5 num`} value={d.cierra} onChange={(e) => cambiar(i, { cierra: e.target.value })} aria-label={`${DIAS[i]}: cierra`} />
                </span>
              ) : (
                <span className="col-span-2 sm:col-span-1 text-sm">No abre</span>
              )}
              {cruza && (
                <small className="col-span-2 sm:col-span-1 sm:col-start-3 text-tenue text-xs">
                  Pasa la medianoche: cierra el {DIAS[(i + 1) % 7].toLowerCase()} a las {d.cierra}
                </small>
              )}
            </li>
          );
        })}
      </ul>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          onClick={() => setDias((ds) => ds.map((d) => ({ ...d, abierto: ds[0].abierto, abre: ds[0].abre, cierra: ds[0].cierra })))}
          className="text-tenue text-[13px] underline underline-offset-2"
        >
          Usar el horario del lunes para todos
        </button>
        <Boton grande disabled={guardando} onClick={guardar}>
          {guardando ? "Guardando..." : "Guardar horario"}
        </Boton>
      </div>
      {error && <p className="p-3 rounded-xl bg-naranja/15 text-naranja text-sm">{error}</p>}
    </>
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

          <Tarjeta titulo="Mensajes para el cliente">
            {!datos ? (
              <Esqueleto alto="h-28" />
            ) : (
              <>
                <CampoGuardable etiqueta="Cuando los pedidos están en pausa" id="msj-pausa" multilinea valor={datos.mensaje_pausado} onGuardar={guardar("mensaje_pausado", "Mensaje de pausa guardado")} />
                <CampoGuardable etiqueta="Cuando la cantina está cerrada" id="msj-cerrado" multilinea valor={datos.mensaje_cerrado} onGuardar={guardar("mensaje_cerrado", "Mensaje de cerrado guardado")} />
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
          <Tarjeta titulo="Horario" bajada="De 18:00 a 00:30 pasa la medianoche: la madrugada del martes cuenta como turno del lunes.">
            {!datos ? <Esqueleto alto="h-80" /> : <Horarios key={JSON.stringify(datos.horarios)} inicial={datos.horarios} onGuardado={setDatos} avisar={avisar} />}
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
