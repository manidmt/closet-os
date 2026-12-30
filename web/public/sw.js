// Guarda solo la carcasa de la app. Nunca la API ni las fotos.
const CARCASA = "carcasa-1";
const sirve = (r) => r.ok && !r.redirected && r.type === "basic";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil((async () => {
  for (const c of await caches.keys()) if (c !== CARCASA) await caches.delete(c);
  await self.clients.claim();
})()));

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/") || url.pathname.startsWith("/cdn-cgi/")) return;
  if (e.request.mode === "navigate") e.respondWith(portada(e.request));
  else if (url.pathname.startsWith("/assets/")) e.respondWith(fijo(e.request));
});

// Primero la red: si la sesión ha caducado, Access tiene que poder enseñar su entrada
async function portada(peticion) {
  const cache = await caches.open(CARCASA);
  try {
    const r = await fetch(peticion);
    if (sirve(r)) {
      const html = await r.clone().text();
      await cache.put("/", new Response(html, { headers: { "Content-Type": "text/html; charset=utf-8" } }));
      const usados = new Set([...html.matchAll(/\/assets\/[^"']+/g)].map((m) => m[0]));
      for (const k of await cache.keys()) { const p = new URL(k.url).pathname; if (p.startsWith("/assets/") && /\.(js|css)$/.test(p) && !usados.has(p)) await cache.delete(k); }
    }
    return r;
  } catch (e) {
    const guardada = await cache.match("/");
    if (guardada) return guardada;
    throw e;
  }
}

async function fijo(peticion) {
  const cache = await caches.open(CARCASA);
  const guardado = await cache.match(peticion);
  if (guardado) return guardado;
  const r = await fetch(peticion);
  if (sirve(r)) await cache.put(peticion, r.clone());
  return r;
}
