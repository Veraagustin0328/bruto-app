// Todo lo que habla con el backend pasa por acá

export const API_URL = (import.meta.env.VITE_API_URL || "http://localhost:8001").replace(/\/$/, "");

// http://... → ws://...  y  https://... → wss://...
export const WS_URL = API_URL.replace(/^http/, "ws");

const CLAVE_SESION = "bruto.sesion";

export class ApiError extends Error {
  constructor(mensaje, status = 0) {
    super(mensaje);
    this.status = status;
  }
}

// ---------- sesión del panel (token + usuario) ----------

export function leerSesion() {
  try {
    const sesion = JSON.parse(localStorage.getItem(CLAVE_SESION));
    return sesion?.token ? sesion : null;
  } catch {
    return null;
  }
}

export function guardarSesion(token, usuario) {
  try {
    localStorage.setItem(CLAVE_SESION, JSON.stringify({ token, usuario }));
  } catch {
    // Navegador en modo privado sin storage: la sesión dura lo que dure la pestaña
  }
}

export function borrarSesion() {
  try {
    localStorage.removeItem(CLAVE_SESION);
  } catch {
    // nada
  }
}

// Cuando el backend dice 401 en el panel, avisamos para volver al login
export const EVENTO_SIN_SESION = "bruto:sin-sesion";

// ---------- backend dormido ----------
// El plan gratis de Render apaga el backend si nadie lo usa un rato y tarda
// ~30-60 s en volver. Si una llamada tarda, mostramos "Estamos despertando el
// sistema" (ver componentes/AvisoDespertando.jsx) en vez de un error, y los GET
// que fallan mientras tanto se reintentan solos

export const EVENTO_DESPERTANDO = "bruto:despertando";
const LENTO_MS = 4000; // a partir de acá se muestra el aviso
const ESPERAS_GET = [2000, 3000, 5000, 8000, 10000, 15000, 15000]; // ~1 min de reintentos
let lentas = 0;

function marcarLenta(cuanto) {
  lentas = Math.max(0, lentas + cuanto);
  window.dispatchEvent(new CustomEvent(EVENTO_DESPERTANDO, { detail: lentas > 0 }));
}

const esperar = (ms) => new Promise((r) => setTimeout(r, ms));
// 502/503/504: Render todavía está levantando el backend
const despertando = (status) => status === 502 || status === 503 || status === 504;

// ---------- errores en castellano ----------

const CAMPOS = {
  nombre: "el nombre",
  apellido: "el apellido",
  telefono: "el teléfono",
  ubicacion: "dónde estás",
  notas: "las notas",
  nota: "la nota",
  items: "el pedido",
  username: "el email",
  password: "la contraseña",
  email: "el email",
  precio: "el precio",
  precio_extra: "el precio extra",
  cantidad_max: "la cantidad máxima",
  max_selecciones: "el tope de opciones",
  descripcion: "la descripción",
  etiqueta: "la etiqueta",
  porcentaje: "el porcentaje",
  link: "el link",
  url: "el link",
  logo_url: "el link del logo",
  apps: "las apps de delivery",
  ubicacion_id: "frente a qué cancha estás",
  mensaje_cerrado: "el mensaje de cerrado",
  mensaje_pausado: "el mensaje de pausa",
  mensaje: "el mensaje",
  abre: "la hora de apertura",
  cierra: "la hora de cierre",
  dias: "el horario",
  turnos: "el horario",
  fecha: "la fecha",
  desde: "la fecha de inicio",
  hasta: "la fecha de fin",
};

// FastAPI devuelve los errores de validación (422) como lista y en inglés.
// Los pasamos a algo que entienda el cliente
function mensajeDe422(detalle) {
  const primero = detalle[0];
  if (!primero) return "Revisá los datos y probá de nuevo";
  const msg = String(primero.msg || "");
  // Los que escribimos nosotros vienen como "Value error, <mensaje>"
  if (msg.startsWith("Value error, ")) {
    const texto = msg.slice("Value error, ".length);
    const campo = CAMPOS[primero.loc?.at(-1)];
    // "el teléfono no parece válido" ya se entiende solo; los del modelo entero también
    return campo && !texto.toLowerCase().includes(campo.split(" ").at(-1))
      ? `Revisá ${campo}: ${texto}`
      : texto.charAt(0).toUpperCase() + texto.slice(1);
  }
  const campo = CAMPOS[primero.loc?.at(-1)] || "los datos";
  return `Revisá ${campo}`;
}

function mensajeDeError(status, cuerpo) {
  const detalle = cuerpo?.detail;
  if (typeof detalle === "string") return detalle;
  if (Array.isArray(detalle)) return mensajeDe422(detalle);
  if (status === 429) return "Demasiados intentos seguidos, esperá unos minutos";
  if (status >= 500) return "Se nos trabó algo del lado nuestro. Probá de nuevo en un ratito";
  return "Algo salió mal. Probá de nuevo";
}

// ---------- el fetch de siempre ----------

async function pedir(ruta, { metodo = "GET", body, form, archivo, conToken = false, extra = {} } = {}) {
  const headers = { ...extra };
  let cuerpo;

  if (form) {
    cuerpo = new URLSearchParams(form);
  } else if (archivo) {
    // multipart: el navegador pone solo el Content-Type con el boundary
    cuerpo = archivo;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    cuerpo = JSON.stringify(body);
  }

  if (conToken) {
    const sesion = leerSesion();
    if (sesion) headers.Authorization = `Bearer ${sesion.token}`;
  }

  let respuesta;
  let lenta = false;
  // Ojo: lenta se marca una sola vez (por el reloj o por un reintento), si no el cartel no se va más
  const reloj = setTimeout(() => {
    if (lenta) return;
    lenta = true;
    marcarLenta(1);
  }, LENTO_MS);
  try {
    // Solo los GET se reintentan: un POST repetido podría hacer algo dos veces
    for (let intento = 0; ; intento++) {
      const ultimo = metodo !== "GET" || intento >= ESPERAS_GET.length;
      try {
        respuesta = await fetch(`${API_URL}${ruta}`, { method: metodo, headers, body: cuerpo });
      } catch {
        if (ultimo || !navigator.onLine) throw new ApiError("No pudimos conectarnos. Revisá tu conexión y probá de nuevo", 0);
        respuesta = null;
      }
      if (respuesta && (!despertando(respuesta.status) || ultimo)) break;
      if (!lenta) {
        lenta = true;
        marcarLenta(1);
      }
      await esperar(ESPERAS_GET[intento]);
    }
  } finally {
    clearTimeout(reloj);
    if (lenta) marcarLenta(-1);
  }

  let datos = null;
  try {
    datos = await respuesta.json();
  } catch {
    // respuesta sin cuerpo
  }

  if (!respuesta.ok) {
    if (respuesta.status === 401 && conToken) {
      borrarSesion();
      window.dispatchEvent(new Event(EVENTO_SIN_SESION));
    }
    throw new ApiError(mensajeDeError(respuesta.status, datos), respuesta.status);
  }
  return datos;
}

// ---------- tienda (público) ----------

export const tienda = {
  menu: () => pedir("/api/tienda/menu"),
  estado: () => pedir("/api/tienda/estado"),
  // clave: una por intento de checkout. Si se reintenta con la misma, el backend
  // devuelve el pedido que ya había en vez de crear otro (mala señal en la cancha)
  crearPedido: (pedido, clave) =>
    pedir("/api/tienda/pedidos", { metodo: "POST", body: pedido, extra: clave ? { "Idempotency-Key": clave } : {} }),
  pedido: (codigo) => pedir(`/api/tienda/pedidos/${encodeURIComponent(codigo)}`),
  // El link corto del recibo (/r/K7f2xQ9a): devuelve el mismo pedido, con su código largo
  pedidoCorto: (corto) => pedir(`/api/tienda/r/${encodeURIComponent(corto)}`),
};

export const pagos = {
  preferencia: (codigo) =>
    pedir(`/api/pagos/${encodeURIComponent(codigo)}/preferencia`, { metodo: "POST" }),
  verificar: (codigo) =>
    pedir(`/api/pagos/${encodeURIComponent(codigo)}/verificar`, { metodo: "POST" }),
};

// ---------- login y panel ----------

export const auth = {
  // Va como formulario: username (el email) y password
  login: (email, password) =>
    pedir("/api/auth/login", { metodo: "POST", form: { username: email, password } }),
  yo: () => pedir("/api/auth/yo", { conToken: true }),
};

export const panel = {
  pedidos: ({ todos = false } = {}) =>
    pedir(`/api/panel/pedidos${todos ? "?todos=true" : ""}`, { conToken: true }),
  resumen: () => pedir("/api/panel/resumen", { conToken: true }),
  cambiarEstado: (id, estado) =>
    pedir(`/api/panel/pedidos/${id}/estado`, { metodo: "PATCH", body: { estado }, conToken: true }),
  cobrar: (id) => pedir(`/api/panel/pedidos/${id}/cobrar`, { metodo: "POST", conToken: true }),
  cobrarYEntregar: (id) =>
    pedir(`/api/panel/pedidos/${id}/cobrar-y-entregar`, { metodo: "POST", conToken: true }),
  reimprimir: (id) =>
    pedir(`/api/panel/pedidos/${id}/reimprimir`, { metodo: "POST", conToken: true }),
  // El recibo por WhatsApp: el texto y el wa.me ya armados (no cambia nada)
  reciboWhatsapp: (id) => pedir(`/api/panel/pedidos/${id}/recibo-whatsapp`, { conToken: true }),
  // Anota que se tocó "Mandar recibo" (devuelve el pedido con recibo_enviado_at)
  reciboEnviado: (id) => pedir(`/api/panel/pedidos/${id}/recibo-enviado`, { metodo: "POST", conToken: true }),
  // Lo de Configuración que necesita el panel (si hay ticketera)
  ajustes: () => pedir("/api/panel/ajustes", { conToken: true }),
  // Venta en la caja. clave: una por ticket, así un reintento con mal wifi no la carga dos veces
  mostrador: (venta, clave) =>
    pedir("/api/panel/mostrador", {
      metodo: "POST",
      body: venta,
      conToken: true,
      extra: clave ? { "Idempotency-Key": clave } : {},
    }),
};

// Atajos para las rutas del panel (todas con token)
const conToken = (ruta, opciones = {}) => pedir(ruta, { ...opciones, conToken: true });
const json = (metodo) => (ruta, body) => conToken(ruta, { metodo, body });
const post = json("POST");
const patch = json("PATCH");
const put = json("PUT");
const borrar = (ruta) => conToken(ruta, { metodo: "DELETE" });

// ---------- carta y precios (admin; prender y apagar también la cantina) ----------

export const carta = {
  ver: () => conToken("/api/carta"),
  crearCategoria: (datos) => post("/api/carta/categorias", datos),
  editarCategoria: (id, cambios) => patch(`/api/carta/categorias/${id}`, cambios),
  borrarCategoria: (id) => borrar(`/api/carta/categorias/${id}`),
  ordenarCategorias: (ids) => put("/api/carta/categorias/orden", { ids }),
  ordenarProductos: (categoriaId, ids) => put(`/api/carta/categorias/${categoriaId}/orden-productos`, { ids }),
  crearProducto: (datos) => post("/api/carta/productos", datos),
  editarProducto: (id, cambios) => patch(`/api/carta/productos/${id}`, cambios),
  borrarProducto: (id) => borrar(`/api/carta/productos/${id}`),
  disponibleProducto: (id, disponible) => patch(`/api/carta/productos/${id}/disponible`, { disponible }),
  subirFoto: (id, archivo) => {
    const form = new FormData();
    form.append("foto", archivo);
    return conToken(`/api/carta/productos/${id}/foto`, { metodo: "POST", archivo: form });
  },
  borrarFoto: (id) => borrar(`/api/carta/productos/${id}/foto`),
  crearGrupo: (productoId, datos) => post(`/api/carta/productos/${productoId}/grupos`, datos),
  editarGrupo: (id, cambios) => patch(`/api/carta/grupos/${id}`, cambios),
  borrarGrupo: (id) => borrar(`/api/carta/grupos/${id}`),
  crearOpcion: (grupoId, datos) => post(`/api/carta/grupos/${grupoId}/opciones`, datos),
  editarOpcion: (id, cambios) => patch(`/api/carta/opciones/${id}`, cambios),
  borrarOpcion: (id) => borrar(`/api/carta/opciones/${id}`),
  disponibleOpcion: (id, disponible) => patch(`/api/carta/opciones/${id}/disponible`, { disponible }),
  vistaPrevia: (datos) => post("/api/carta/aumento/vista-previa", datos),
  aplicarAumento: (datos) => post("/api/carta/aumento/aplicar", datos),
};

// ---------- configuración: horario, pausa, apps de delivery ----------

export const config = {
  ver: () => conToken("/api/config"),
  editar: (cambios) => patch("/api/config", cambios),
  // La semana entera: [{ dia_semana, abre: "20:00", cierra: "00:30" }, ...]
  turnos: (turnos) => put("/api/config/turnos", { turnos }),
  // Apps de delivery, una por una: { nombre, url, activa, logo_url }
  crearApp: (datos) => post("/api/config/delivery", datos),
  editarApp: (id, cambios) => patch(`/api/config/delivery/${id}`, cambios),
  borrarApp: (id) => borrar(`/api/config/delivery/${id}`),
  ordenarApps: (ids) => put("/api/config/delivery/orden", { ids }),
  // Ubicaciones (las canchas): agregar, renombrar, prender/apagar y ordenar
  crearUbicacion: (nombre) => post("/api/config/ubicaciones", { nombre }),
  editarUbicacion: (id, cambios) => patch(`/api/config/ubicaciones/${id}`, cambios),
  ordenarUbicaciones: (ids) => put("/api/config/ubicaciones/orden", { ids }),
  // La pausa la puede tocar también la cantina
  pausa: () => conToken("/api/config/pausa"),
  pausar: (pausado) => put("/api/config/pausa", { pausado }),
};

// ---------- usuarios (solo admin) ----------

export const usuarios = {
  lista: () => conToken("/api/auth/usuarios"),
  crear: (datos) => post("/api/auth/usuarios", datos),
  editar: (id, cambios) => patch(`/api/auth/usuarios/${id}`, cambios),
};

// ---------- caja del día ----------

export const caja = {
  // fecha "AAAA-MM-DD"; sin fecha, la jornada de hoy
  dia: (fecha) => conToken(`/api/panel/caja${fecha ? `?fecha=${encodeURIComponent(fecha)}` : ""}`),
  historial: (desde, hasta) => {
    const q = new URLSearchParams();
    if (desde) q.set("desde", desde);
    if (hasta) q.set("hasta", hasta);
    const texto = q.toString();
    return conToken(`/api/panel/caja/historial${texto ? `?${texto}` : ""}`);
  },
};

// ---------- clientes (solo admin) ----------

function consultaClientes(buscar, orden) {
  const q = new URLSearchParams();
  if (buscar?.trim()) q.set("buscar", buscar.trim());
  if (orden) q.set("orden", orden);
  const texto = q.toString();
  return texto ? `?${texto}` : "";
}

export const clientes = {
  // orden: total (lo que más gastaron), pedidos, ultimo o nombre
  lista: (buscar, orden) => conToken(`/api/panel/clientes${consultaClientes(buscar, orden)}`),
  // Baja el CSV (con el mismo filtro y orden). No pasa por pedir() porque no es JSON
  csv: async (buscar, orden) => {
    const sesion = leerSesion();
    let r;
    try {
      r = await fetch(`${API_URL}/api/panel/clientes/csv${consultaClientes(buscar, orden)}`, {
        headers: sesion ? { Authorization: `Bearer ${sesion.token}` } : {},
      });
    } catch {
      throw new ApiError("No pudimos conectarnos. Revisá tu conexión y probá de nuevo", 0);
    }
    if (!r.ok) {
      if (r.status === 401) {
        borrarSesion();
        window.dispatchEvent(new Event(EVENTO_SIN_SESION));
      }
      throw new ApiError("No pudimos bajar el archivo. Probá de nuevo", r.status);
    }
    const nombre = /filename="([^"]+)"/.exec(r.headers.get("content-disposition") || "")?.[1] || "clientes-bruto.csv";
    return { archivo: await r.blob(), nombre };
  },
};

// ---------- WebSockets ----------

export const ws = {
  pedido: (codigo) => `${WS_URL}/ws/pedido/${encodeURIComponent(codigo)}`,
  panel: (token) => `${WS_URL}/ws/panel?token=${encodeURIComponent(token)}`,
};
