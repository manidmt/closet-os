/** El marcador: un botón en la barra del navegador que lee la página de tienda abierta y se la pasa a Closet. */
export interface PaginaCruda { url: string; jsonld: string[]; metas: Record<string, string>; texto: string; imagenes: string[] }

/** Va entera dentro del marcador, así que no puede usar nada de fuera. Solo lee: no toca la página ni pide nada. */
export function leerPagina(doc: Document, url: string): PaginaCruda {
  const corto = (v: unknown, n: number) => (typeof v === "string" ? v.slice(0, n) : undefined);
  const lista = (v: unknown): any[] => (Array.isArray(v) ? v : v ? [v] : []);
  const jsonld: string[] = [];
  const buscar = (nodo: any) => {
    if (!nodo || typeof nodo !== "object" || jsonld.length) return;
    if (Array.isArray(nodo)) return nodo.forEach(buscar);
    if (lista(nodo["@type"]).some((t) => t === "Product" || t === "ProductGroup")) {
      const oferta = (n: any) => lista(n?.offers).slice(0, 1).map((o) => ({ price: o.price, lowPrice: o.lowPrice }));
      const marca = typeof nodo.brand === "object" ? nodo.brand?.name : nodo.brand;
      jsonld.push(JSON.stringify({
        "@type": "Product", name: corto(nodo.name, 200), brand: corto(marca, 80), sku: nodo.sku, mpn: nodo.mpn, description: corto(nodo.description, 800),
        image: lista(nodo.image).slice(0, 10).map((i) => (typeof i === "string" ? i : i.url || i.contentUrl)), offers: oferta(nodo),
        hasVariant: lista(nodo.hasVariant).slice(0, 1).map((v) => ({ offers: oferta(v) })),
      }));
      return;
    }
    buscar(nodo["@graph"]);
  };
  doc.querySelectorAll('script[type="application/ld+json"]').forEach((s) => {
    try { buscar(JSON.parse(s.textContent || "")); } catch { /* algunas tiendas lo escriben mal */ }
  });
  const metas: Record<string, string> = {};
  doc.querySelectorAll("meta, link[itemprop]").forEach((m) => {
    const prop = m.getAttribute("itemprop");
    const clave = m.getAttribute("property") || m.getAttribute("name") || (prop ? "itemprop:" + prop : "");
    const valor = m.getAttribute("content") || m.getAttribute("href");
    if (valor && !metas[clave] && /^(og:(title|image|site_name|description)|description|product:price:amount|itemprop:(name|image|price|mpn))$/.test(clave)) metas[clave] = valor.slice(0, 600);
  });
  const texto = ((doc.body as HTMLElement).innerText || doc.body.textContent || "").split("\n")
    .map((l) => l.trim()).filter((l) => l.length < 400 && /%|€|\d{4}\/\d{3}|\bref/i.test(l)).join("\n").slice(0, 4000);
  const imagenes: string[] = [];
  doc.querySelectorAll("img").forEach((i) => {
    const src = i.currentSrc || i.src;
    const ancho = i.naturalWidth || Number(i.getAttribute("width")) || 0;
    if (/^https:/.test(src) && src.length < 400 && ancho >= 200 && imagenes.indexOf(src) < 0 && imagenes.length < 24) imagenes.push(src);
  });
  return { url: url.split("#")[0].slice(0, 2000), jsonld, metas, texto, imagenes };
}

/** Va en el fragmento (#): así los datos no llegan a ningún registro de servidor. */
export function codificar(p: PaginaCruda): string {
  const bytes = new TextEncoder().encode(JSON.stringify(p));
  let binario = "";
  for (const b of bytes) binario += String.fromCharCode(b);
  return btoa(binario).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function descodificar(fragmento: string): PaginaCruda | null {
  const m = /[#&]ficha=([\w-]+)/.exec(fragmento);
  if (!m) return null;
  try {
    const p = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(m[1].replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0))));
    return typeof p?.url === "string" && Array.isArray(p.imagenes) ? p : null;
  } catch {
    return null;
  }
}

export const enlaceAlta = (origen: string, p: PaginaCruda) => `${origen}/alta#ficha=${codificar(p)}`;

/** El código que se arrastra a la barra de marcadores. */
export function enlaceMarcador(origen: string): string {
  const codigo = `(function(){var leerPagina=${leerPagina.toString()};var codificar=${codificar.toString()};` +
    `var u=${JSON.stringify(origen)}+"/alta#ficha="+codificar(leerPagina(document,location.href));window.open(u,"_blank")||(location.href=u)})()`;
  return "javascript:" + encodeURIComponent(codigo);
}
