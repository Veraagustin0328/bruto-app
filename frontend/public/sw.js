// Service worker de BRUTO. Está solo para que el panel y la cocina se puedan
// instalar en el celu o la tablet ("Agregar a pantalla de inicio").
//
// Guarda en caché SOLO archivos estáticos de este mismo sitio (/assets/..., íconos).
// Nunca toca la API, los WebSockets ni nada de otro dominio: los pedidos
// tienen que ser siempre en vivo. Las páginas (HTML) tampoco: van siempre a la red,
// así una versión nueva se ve al toque

const CACHE = "bruto-estaticos-v1";
const ESTATICO = /^\/(assets\/|icono-|apple-touch-icon|llama\.png)/;

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (e) => {
  // Borro las cachés de versiones viejas de este archivo
  e.waitUntil(
    caches
      .keys()
      .then((claves) => Promise.all(claves.filter((c) => c !== CACHE).map((c) => caches.delete(c))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  // Otro dominio (la API, Mercado Pago, Google Fonts): ni lo miro
  if (url.origin !== self.location.origin) return;
  if (!ESTATICO.test(url.pathname)) return;

  // Los de /assets tienen un hash en el nombre: si está en caché, es ese
  e.respondWith(
    caches.open(CACHE).then(async (cache) => {
      const guardado = await cache.match(req);
      if (guardado) return guardado;
      const respuesta = await fetch(req);
      if (respuesta.ok) cache.put(req, respuesta.clone());
      return respuesta;
    }),
  );
});
