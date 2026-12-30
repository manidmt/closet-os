import { expect, test, vi } from "vitest";
import { descodificar, enlaceAlta, enlaceMarcador, leerPagina } from "./marcador";

const FOTO = "https://static.zara.net/assets/public/a/04860106505-e1/04860106505-e1.jpg?w=560";
const producto = { "@type": "ProductGroup", name: "PANTALÓN BALLOON", brand: { name: "ZARA" }, description: "x".repeat(5000), image: Array(40).fill(FOTO), hasVariant: Array(60).fill({ offers: { price: "29.95" }, description: "y".repeat(900) }) };

function pagina() {
  const doc = document.implementation.createHTMLDocument("Pantalón");
  doc.head.innerHTML = `<meta property="og:title" content="Pantalón «balloon»"><meta name="csrf-token" content="secreto"><script type="application/ld+json">{roto</script>
    <script type="application/ld+json">${JSON.stringify({ "@graph": [{ "@type": "BreadcrumbList" }, producto] })}</script>`;
  doc.body.innerHTML = `<p>4860/106/505</p>\n<p>98% algodón, 2% elastano</p>\n<p>Hola, Manuel</p><img src="${FOTO}" width="560"><img src="https://x.com/logo.png" width="40">`;
  return doc;
}

test("una página de ejemplo cabe de sobra en el enlace", () => {
  const url = enlaceAlta("https://closet.example.com", leerPagina(pagina(), "https://www.zara.com/es/es/x-p04860106.html#hola"));
  expect(url).toMatch(/^https:\/\/closet\.example\.com\/alta#ficha=[\w-]+$/);
  expect(url.length).toBeLessThan(30_000);
  const p = descodificar(new URL(url).hash)!;
  expect(p.url).toBe("https://www.zara.com/es/es/x-p04860106.html");
  expect(JSON.parse(p.jsonld[0])).toMatchObject({ name: "PANTALÓN BALLOON", brand: "ZARA", hasVariant: [{ offers: [{ price: "29.95" }] }] });
  expect(p.metas).toEqual({ "og:title": "Pantalón «balloon»" });
  expect(p.texto).toBe("4860/106/505\n98% algodón, 2% elastano");
  expect(p.imagenes).toEqual([FOTO]);
});

test("el marcador funciona suelto, sin nada de la app", () => {
  const abierta = vi.fn(() => ({}));
  const codigo = decodeURIComponent(enlaceMarcador("https://closet.example.com").replace("javascript:", ""));
  new Function("document", "location", "window", codigo)(pagina(), { href: "https://www.zara.com/es/es/x-p04860106.html" }, { open: abierta });
  expect(descodificar(String((abierta.mock.calls as unknown[][])[0][0]))?.imagenes).toEqual([FOTO]);
});

test("un enlace estropeado no rompe nada", () => {
  expect(descodificar("#ficha=%%%")).toBeNull();
  expect(descodificar("#ficha=abcd")).toBeNull();
  expect(descodificar("")).toBeNull();
});
