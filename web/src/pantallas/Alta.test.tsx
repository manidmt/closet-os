import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { codificar } from "../marcador";
import { abrir, detalle, prenda, respuesta, servidor } from "../prueba/util";

afterEach(() => { history.replaceState(null, "", "/"); });
const vacio = { prenda: null, siguiente: "completa", ya_existe: [], enlace: null, colores: [] };

test("si ya existe la enseña y deja añadir otra igual", async () => {
  const pedidas = servidor({
    "POST /api/altas": (c: { forzar: boolean }) => (c.forzar ? { ...vacio, prenda: prenda(9, { estado: "borrador" }) } : { ...vacio, ya_existe: [prenda(2, { nombre: "Balloon caqui" })] }), "GET /api/prendas/9": detalle(9, { estado: "borrador" }), "GET /api/prendas/9/equivalentes": [],
  });
  const router = abrir("/alta");
  await userEvent.type(await screen.findByLabelText("Referencia o enlace"), "4860/106/505{Enter}");
  expect(await screen.findByText("Balloon caqui")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Añadir otra igual" }));
  await waitFor(() => expect(router.state.location.search).toEqual({ prenda: 9 }));
  expect(pedidas.filter((p) => p.metodo === "POST").map((p) => p.cuerpo)).toEqual([{ texto: "4860/106/505", forzar: false }, { texto: "4860/106/505", forzar: true }]);
});

test("Mango sin color pregunta cuál es", async () => {
  const pedidas = servidor({ "POST /api/altas": (c: { texto: string }) => (c.texto.includes("-") ? { ...vacio, prenda: prenda(9) } : { ...vacio, siguiente: "elegir_color", colores: [["99", "https://m/99"], ["56", "https://m/56"]] }), "GET /api/prendas/9": detalle(9), "GET /api/prendas/9/equivalentes": [] });
  abrir("/alta");
  await userEvent.type(await screen.findByLabelText("Referencia o enlace"), "87070616{Enter}");
  await userEvent.click(await screen.findByRole("button", { name: "Color 56" }));
  await waitFor(() => expect(pedidas.filter((p) => p.metodo === "POST").at(-1)!.cuerpo.texto).toBe("87070616-56"));
});

test("al guardar un borrador ofrece las antiguas, con Ninguna de entrada", async () => {
  const pedidas = servidor({
    "GET /api/prendas/9": detalle(9, { estado: "borrador", papel: "abajo" }), "GET /api/prendas/9/equivalentes": [{ id: "a", nombre: "Zara Verdes", papel: "abajo", casa: "Madrid", usos: 24 }, { id: "b", nombre: "Cargo Verde", papel: "abajo", casa: null, usos: 1 }],
    "POST /api/prendas/9/heredar": {}, "PATCH /api/prendas/9": {},
  });
  abrir("/alta?prenda=9");
  expect(await screen.findByRole("button", { name: "Cargo Verde, 1 uso" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Ninguna" })).toHaveAttribute("aria-pressed", "true");
  await userEvent.click(screen.getByRole("button", { name: "Zara Verdes, 24 usos" }));
  await userEvent.click(screen.getByRole("button", { name: "Guardar en el armario" }));
  await waitFor(() => expect(pedidas.filter((p) => p.metodo !== "GET").map((p) => p.cuerpo)).toEqual([{ vieja_id: "a" }, { estado: "activa" }]));
  expect(await screen.findByText("Hecho. ¿Otra?")).toBeVisible();
});

test("si el navegador tampoco puede con las fotos, ofrece abrir la tienda y subir una captura", async () => {
  const url = "https://dam.elcorteingles.es/x-00.jpg";
  servidor({ [`GET ${url}`]: () => respuesta({}, 403), "GET /api/prendas/9": detalle(9, { estado: "borrador", marca: "El Corte Inglés", siguiente: "bajar_fotos", fotos_pendientes: [[url, "puesta"]], enlace_tienda: "https://www.elcorteingles.es/x" }), "GET /api/prendas/9/equivalentes": [] });
  abrir("/alta?prenda=9");
  expect(await screen.findByRole("link", { name: "Abrir en El Corte Inglés" })).toHaveAttribute("href", "https://www.elcorteingles.es/x");
  expect(screen.getByLabelText("Captura de la tienda")).toBeInTheDocument();
  fireEvent.error(screen.getByRole("img", { name: "Prenda 9" }));
  expect(screen.getByText("Sin foto")).toBeVisible();
});

test("si la tienda deja ver sus fotos pero no copiarlas, se pegan una a una", async () => {
  const urls = ["https://dam.elcorteingles.es/y-00.jpg", "https://dam.elcorteingles.es/y-01.jpg", "https://dam.elcorteingles.es/y-02.jpg"];
  const pedidas = servidor({ ...Object.fromEntries(urls.map((u) => [`GET ${u}`, () => { throw new TypeError("Failed to fetch"); }])), "GET /api/prendas/9": detalle(9, { nombre: "Jersey", estado: "borrador", marca: "El Corte Inglés", siguiente: "bajar_fotos", fotos_pendientes: urls.map((u) => [u, "puesta"]) }), "GET /api/prendas/9/equivalentes": [], "POST /api/prendas/9/foto-tienda": {} });
  const leer = vi.fn().mockResolvedValueOnce([{ types: ["text/html"] }]).mockResolvedValue([{ types: ["text/html", "image/png"], getType: async () => new Blob(["x"], { type: "image/png" }) }]);
  const persona = userEvent.setup();
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { read: leer } });
  abrir("/alta?prenda=9");
  fireEvent.load(await screen.findByAltText("Foto 1 de la tienda"));
  fireEvent.error(screen.getByAltText("Foto 3 de la tienda"));
  expect(await screen.findByText("Quedan 3 fotos por copiar")).toBeVisible();
  expect(screen.getByRole("link", { name: "Abrir foto 3" })).toHaveAttribute("href", urls[2]); // la que no carga no desaparece sin avisar
  expect(screen.getByRole("button", { name: "Pegar foto 3" })).toBeVisible();
  expect(pedidas.filter((p) => p.ruta.startsWith("https://dam"))).toHaveLength(1); // si no deja leer una, no se prueba con las demás
  await persona.click(screen.getByRole("button", { name: "Pegar foto 2" }));
  expect(await screen.findByText(/No hay ninguna foto copiada/)).toBeVisible();
  await persona.click(screen.getByRole("button", { name: "Pegar foto 2" }));
  await waitFor(() => expect(pedidas.find((p) => p.metodo === "POST")?.cuerpo).toMatchObject({ url: urls[1], pegada: "true" }));
});

test("en el borrador también se puede pegar una foto que no esté en la lista, aunque ya haya otra", async () => {
  const url = "https://dam.elcorteingles.es/z-01.jpg";
  const pedidas = servidor({ [`GET ${url}`]: () => { throw new TypeError("Failed to fetch"); }, "GET /api/prendas/9": detalle(9, { estado: "borrador", marca: "El Corte Inglés", siguiente: "bajar_fotos", foto_id: 5, fotos: [{ id: 5, clase: "puesta", procedencia: "tienda" }], fotos_pendientes: [[url, "puesta"]], enlace_tienda: "https://www.elcorteingles.es/x" }), "GET /api/prendas/9/equivalentes": [], "POST /api/prendas/9/foto-tienda": {} });
  const persona = userEvent.setup();
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { read: vi.fn().mockResolvedValue([{ types: ["image/png"], getType: async () => new Blob(["x"], { type: "image/png" }) }]) } });
  abrir("/alta?prenda=9");
  expect(await screen.findByRole("link", { name: "Abrir en El Corte Inglés" })).toBeVisible();
  await persona.click(screen.getByRole("button", { name: "Pegar otra foto" }));
  await waitFor(() => expect(pedidas.some((p) => p.metodo === "POST")).toBe(true));
  expect(pedidas.find((p) => p.metodo === "POST")!.cuerpo).not.toHaveProperty("url");
});

test("un borrador con foto tuya deja pegar otra de la web o hacerla en plano con IA", async () => {
  const pedidas = servidor({ "GET /api/prendas/9": detalle(9, { estado: "borrador", marca: "Tommy Jeans", foto_id: 5, fotos: [{ id: 5, clase: "puesta", procedencia: "mia" }], enlace_tienda: "https://www.stylefile.de/x" }), "GET /api/prendas/9/equivalentes": [], "POST /api/prendas/9/plano": { trabajo_id: 40 }, "GET /api/trabajos": [{ id: 40, tipo: "generar_plano", estado: "en_curso", error: null }] });
  abrir("/alta?prenda=9");
  expect(await screen.findByRole("button", { name: "Pegar otra foto" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Abrir en Tommy Jeans" })).toHaveAttribute("href", "https://www.stylefile.de/x");
  await userEvent.click(screen.getByRole("button", { name: "Hacer una en plano con IA" }));
  expect(await screen.findByText(/Haciendo la foto/)).toBeVisible();
  expect(pedidas.some((p) => p.ruta === "/api/prendas/9/plano")).toBe(true);
  expect(screen.getByRole("button", { name: "Guardar en el armario" })).toBeEnabled();
});

test("lo que manda el marcador no se guarda hasta pulsar", async () => {
  const p = { url: "https://www.zara.com/x", jsonld: [], metas: { "og:title": "Balloon" }, texto: "4860/106", imagenes: [] };
  history.replaceState(null, "", `/alta#ficha=${codificar(p)}`);
  const pedidas = servidor({ "POST /api/altas/pagina": { ...vacio, prenda: prenda(9) }, "GET /api/prendas/9": detalle(9), "GET /api/prendas/9/equivalentes": [] });
  abrir("/alta");
  expect(await screen.findByText("Balloon")).toBeVisible();
  expect(pedidas.some((x) => x.metodo === "POST")).toBe(false);
  await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
  await waitFor(() => expect(pedidas.find((x) => x.metodo === "POST")?.cuerpo).toEqual({ ...p, forzar: false }));
});

test("a medio alta se puede decir que aún no es mía", async () => {
  const pedidas = servidor({ "GET /api/prendas/9": detalle(9, { estado: "borrador", papel: "abajo" }), "GET /api/prendas/9/equivalentes": [], "POST /api/compras/9/desear": prenda(9, { estado: "deseada" }) });
  const router = abrir("/alta?prenda=9");
  await userEvent.click(await screen.findByRole("button", { name: "Aún no la tengo: ¿me la compro?" }));
  await waitFor(() => expect(router.state.location.href).toBe("/compras?prenda=9"));
  expect(pedidas.filter((p) => p.metodo !== "GET").map((p) => p.ruta)).toEqual(["/api/compras/9/desear"]);
});

test("si estaba entre las deseadas no dice que ya la tienes", async () => {
  servidor({ "POST /api/altas": { ...vacio, ya_existe: [prenda(2, { nombre: "Balloon caqui", estado: "deseada" })] } });
  abrir("/alta");
  await userEvent.type(await screen.findByLabelText("Referencia o enlace"), "4860/106/505{Enter}");
  expect(await screen.findByText("La tenías entre las deseadas")).toBeVisible();
  expect(screen.queryByText("Ya la tienes")).toBeNull();
});
