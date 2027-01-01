import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import type { Hueco, Idea, MiEstilo, Pauta, Veredicto } from "../compras";
import { abrir, detalle, prenda, respuesta, servidor, VOCABULARIO } from "../prueba/util";

const ROPA = [prenda(1, { nombre: "Jersey gris", papel: "arriba", tipo: "jersey" }), prenda(2, { nombre: "Vaquero", papel: "abajo" }), prenda(3, { nombre: "Botas", papel: "calzado" })];
const CHINO = { nombre: "Chino oliva", estado: "deseada", papel: "abajo", tipo: "chino", tono: "verde oliva", tono_hex: "#5a5f32", casa: null } as const;
const vacio = { prenda: null, siguiente: "esperar", ya_existe: [], enlace: null, colores: [] };
const veredicto = (d: Partial<Veredicto> = {}): Veredicto => ({
  valor: "si", titulo: "Sí, te vendría bien", frase: "Le tocaría salir uno de cada 5 días.", motivos: [], cada: 5, abre: 54, pega: [{ papel: "arriba", pegan: [1], total: 1 }], no_pega: [], parecidas: [], rescata: [], ejemplos: [[1, 9, 3]], estilo: [], faltan: [], si_fuera: [], ...d });
const pendiente = veredicto({ valor: "pendiente", titulo: "Todavía no sé qué es", frase: "En cuanto lo sepa te digo si te hace falta.", cada: null, abre: null, pega: [], ejemplos: [], faltan: ["tipo"],
  si_fuera: [{ papel: "abajo", tienes: 4, cada: 6, valor: "si" }, { papel: "arriba", tienes: 19, cada: 13, valor: "no" }] });
const hueco = (id: number, d: Partial<Hueco> = {}): Hueco => ({ prenda: prenda(id, { nombre: "Mocasines marrones", tipo: "mocasines", papel: "calzado", tono_hex: "#7a4e2a" }), zona: "Tienes 4 pares de calzado para 19 partes de arriba.", porque: "No tienes mocasines.", cada: 4, ejemplos: [[1, 2, id]], deseadas: [], ideas: [], busqueda: "listo", ...d });
const old: Pauta = { nombre: "Old money", texto: "Ropa clásica", si: { tipo: ["jersey"] }, no: { tipo: ["pantalón"] }, propuesta: true };
const estilo = (pauta: Pauta): MiEstilo => ({ pauta, tienes: [{ id: 1, nivel: "encaja", a_favor: ["jersey"], en_contra: [], sin_saber: [] }, { id: 2, nivel: "no", a_favor: [], en_contra: ["vaquero"], sin_saber: [] }], falta: [hueco(-7)] });

beforeEach(() => { vi.stubGlobal("matchMedia", () => ({ matches: true })); });

test("de un enlace al veredicto, sin pasar por el armario", async () => {
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/compras": [], "POST /api/compras": { ...vacio, prenda: prenda(9, CHINO) }, "GET /api/prendas/9": detalle(9, CHINO), "GET /api/compras/9": veredicto() });
  const router = abrir("/compras");
  await userEvent.type(await screen.findByLabelText("Enlace o referencia"), "https://shop.mango.com/x{Enter}");
  expect(await screen.findByText("Sí, te vendría bien")).toBeVisible();
  expect(router.state.location.search).toEqual({ prenda: 9 });
  expect(pedidas.filter((p) => p.metodo === "POST")).toEqual([{ metodo: "POST", ruta: "/api/compras", cuerpo: { texto: "https://shop.mango.com/x" } }]);
  expect(screen.getByRole("link", { name: "Abrir en la ruleta: Jersey gris, Chino oliva, Botas" })).toHaveAttribute("href", "/outfits?p=1-9-3");
});

test("mientras se completa dice algo útil, y no pide foto antes de tiempo", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/prendas/9": detalle(9, { nombre: null, marca: "Mango", referencia: "87070616", estado: "deseada", casa: null, siguiente: "esperar" }), "GET /api/compras/9": pendiente });
  abrir("/compras?prenda=9");
  expect(await screen.findByText("Todavía no sé qué es")).toBeVisible();
  expect(screen.getByText(/Buscando los datos en Mango/)).toBeVisible();
  expect(screen.getByText("Un pantalón: te vendría bien.")).toBeVisible();
  expect(screen.getByText("Algo de arriba: tiene que encantarte.")).toBeVisible();
  expect(screen.queryByText(/No tengo foto/)).toBeNull();
});

test("si ya la tienes te lo dice, y no la apunta", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/compras": [], "POST /api/compras": { ...vacio, ya_existe: [ROPA[0]] } });
  abrir("/compras");
  await userEvent.type(await screen.findByLabelText("Enlace o referencia"), "123{Enter}");
  expect(await screen.findByText("Es esta misma: ya la tienes")).toBeVisible();
  expect(screen.getByText("Jersey gris")).toBeVisible();
  expect(screen.getByRole("button", { name: "Mirar otra igual" })).toBeVisible();
});

test("si falla la tienda se dice y se puede reintentar", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/compras": [], "POST /api/compras": () => respuesta({ detail: "No entiendo esa referencia" }, 422) });
  abrir("/compras");
  await userEvent.type(await screen.findByLabelText("Enlace o referencia"), "zzz{Enter}");
  expect(await screen.findByText("No entiendo esa referencia")).toBeVisible();
  expect(screen.getByRole("button", { name: "¿Me lo compro?" })).toBeEnabled();
});

test("un «no» enseña las casi iguales, con su nombre y en qué cambian", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/prendas/9": detalle(9, { ...CHINO, papel: "arriba" }), "GET /api/compras/9": veredicto({ valor: "no", titulo: "No te hace falta", parecidas: [{ id: 1, casi_igual: true, diferencias: ["corte recto"] }], no_pega: [{ id: 3, motivo: "Mismo color" }] }) });
  abrir("/compras?prenda=9");
  const casi = within((await screen.findByText("Lo que ya tienes casi igual")).closest("section")!);
  expect(casi.getByRole("link")).toHaveTextContent("Jersey grisCasi igual. La tuya: corte recto");
  expect(screen.getByText("Con qué no, y por qué")).toBeVisible();
});

test("comprarla la lleva al armario y descartarla vuelve a la lista", async () => {
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/compras": [], "GET /api/prendas/9": detalle(9, CHINO), "GET /api/compras/9": veredicto(), "POST /api/compras/9/comprada": prenda(9), "POST /api/compras/9/descartar": prenda(9) });
  const router = abrir("/compras?prenda=9");
  await userEvent.click(await screen.findByRole("button", { name: "La he comprado" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/prenda/9"));
  await router.navigate({ to: "/compras", search: { prenda: 9 } });
  await userEvent.click(await screen.findByRole("button", { name: "Descartar" }));
  await waitFor(() => expect(router.state.location.href).toBe("/compras"));
  expect(pedidas.filter((p) => p.metodo === "POST").map((p) => p.ruta)).toEqual(["/api/compras/9/comprada", "/api/compras/9/descartar"]);
});

test("las deseadas salen con lo que pienso de cada una", async () => {
  servidor({ "GET /api/prendas": [...ROPA, prenda(9, CHINO)], "GET /api/compras": [{ id: 9, valor: "no", titulo: "No te hace falta" }] });
  abrir("/compras");
  expect(await screen.findByRole("link", { name: /Chino oliva.*No te hace falta/ })).toHaveAttribute("href", "/compras?prenda=9");
});

test("qué me falta: por zonas, con razones, y dice de qué vas servido", async () => {
  servidor({ "GET /api/prendas": [...ROPA, prenda(9, CHINO)], "GET /api/compras/huecos": { huecos: [hueco(-1, { deseadas: [9] }), hueco(-2, { prenda: prenda(-2, { nombre: "Chino caqui", papel: "abajo", tipo: "chino" }), cada: 5 })], servido: [{ papel: "arriba", tienes: 19, cada: 13, valor: "no" }], epocas: ["invierno", "primavera"] } });
  abrir("/compras?ver=falta");
  expect(await screen.findByText("Mocasines marrones")).toBeVisible();
  expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual(["Calzado", "Pantalones", "De la parte de arriba vas servido"]);
  expect(screen.getByText("Le tocaría salir uno de cada 4 días.")).toBeVisible();
  expect(screen.getByText(/contando invierno y primavera/)).toBeVisible();
  expect(screen.getByRole("link", { name: "Chino oliva" })).toHaveAttribute("href", "/compras?prenda=9");
});

test("sin ropa no se inventa huecos: manda a añadir", async () => {
  servidor({ "GET /api/prendas": [], "GET /api/compras/huecos": { huecos: [], servido: [], epocas: ["invierno"] } });
  abrir("/compras?ver=falta");
  expect(await screen.findByRole("link", { name: "Añade la primera prenda" })).toHaveAttribute("href", "/alta");
});

test("la pauta se nota que es una propuesta y se puede cambiar", async () => {
  let mia = old;
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/vocabulario": VOCABULARIO, "GET /api/estilos": () => [mia], "GET /api/estilos/Old%20money": () => estilo(mia), "PUT /api/estilos/Old%20money": (c: object) => (mia = { ...old, ...c, propuesta: false }) });
  abrir("/compras?ver=estilo");
  expect(await screen.findByText(/Esta pauta la he escrito yo para empezar/)).toBeVisible();
  expect(screen.getByText("Ya tienes, 1")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Cambiar la pauta" }));
  await userEvent.click(await screen.findByRole("button", { name: "Quitar pantalón de Prendas, no" }));
  await userEvent.selectOptions(screen.getByLabelText("Añadir a Prendas, sí"), "chino");
  await userEvent.click(screen.getByRole("button", { name: "Guardar mi pauta" }));
  await waitFor(() => expect(screen.queryByText(/la he escrito yo/)).toBeNull());
  expect(pedidas.find((p) => p.metodo === "PUT")!.cuerpo).toEqual({ texto: "Ropa clásica", si: { tipo: ["jersey", "chino"] }, no: { tipo: [] } });
});

test("en la ruleta, con algo que aún no tienes no se puede apuntar el día", async () => {
  servidor({ "GET /api/prendas": [...ROPA, prenda(9, CHINO)], "GET /api/outfits/mirar": { avisos: [], puesto: null, titulo: null, motivo: null, ocasion: null, valor: null } });
  abrir("/outfits?p=1-9-3");
  expect(await screen.findByRole("link", { name: "Aún no la tienes: ¿te la compras?" })).toHaveAttribute("href", "/compras?prenda=9");
  expect(screen.queryByRole("button", { name: "Me lo pongo hoy" })).toBeNull();
  expect(document.querySelector('[role=group] svg[aria-label="Chino oliva"]')).not.toBeNull();   // dibujada: no hay foto que recortar
});

test("lo que no tienes no gira en la ruleta ni sale en el armario", async () => {
  servidor({ "GET /api/prendas": (_: unknown, url: URL) => (url.searchParams.get("estado") === "todas" ? [...ROPA, prenda(9, CHINO)] : ROPA), "GET /api/outfits/mirar": { avisos: [], puesto: null, titulo: null, motivo: null, ocasion: null, valor: null } });
  const router = abrir("/outfits?p=1-2-3");
  await screen.findByRole("group", { name: "Pantalón" }).catch(() => screen.findByRole("group", { name: "Abajo" }));
  expect(screen.queryByRole("button", { name: /Chino oliva/ })).toBeNull();
  await router.navigate({ to: "/armario", search: {} });
  expect(await screen.findByText("Jersey gris")).toBeVisible();
  expect(screen.queryByText("Chino oliva")).toBeNull();
});

const idea = (id: number, d: Partial<Idea> = {}): Idea => ({ id, nombre: `Mocasín ${id}`, marca: null, tienda: `Tienda ${id}`, precio: 99, enlace: `https://tienda${id}.com/x`, imagen: null, foto_id: 50 + id, plano_id: null, sola: true, comprobada: true, porque: "Suela de goma.", vista: "2026-12-30", ...d });
const falta = (h: Hueco) => ({ huecos: [h], servido: [], epocas: ["invierno"] });

test("lo que falta sale con productos de verdad: tocar uno lo pone en los outfits y se puede ir a la tienda", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/compras/huecos": falta(hueco(-1, { ideas: [idea(2), idea(3, { precio: 129, marca: "Bexley" }), idea(1, { precio: 59.95, sola: false })] })) });
  abrir("/compras?ver=falta");
  const lista = within(await screen.findByRole("list", { name: "Productos: Mocasines marrones" }));
  expect(lista.getAllByRole("button").map((b) => b.textContent)).toEqual(["99 €Tienda 2", "129 €Bexley, en Tienda 3", "59,95 €Tienda 1"]);
  expect(lista.getByRole("button", { name: /Tienda 2/ })).toHaveAttribute("aria-pressed", "true");
  const dibujado = () => [...document.querySelectorAll("img.recortada.absolute")].map((i) => i.getAttribute("src"));
  expect(dibujado()).toEqual(["/api/fotos/52/recorte?v=2&lado=640"]);
  await userEvent.click(lista.getByRole("button", { name: /Tienda 3/ }));
  expect(dibujado()).toEqual(["/api/fotos/53/recorte?v=2&lado=640"]);
  expect(screen.getByRole("link", { name: "Ver en Tienda 3" })).toHaveAttribute("href", "https://tienda3.com/x");
  await userEvent.click(lista.getByRole("button", { name: /Tienda 1/ }));
  expect(dibujado()).toEqual(["/api/fotos/52/recorte?v=2&lado=640"]);   // la 1 lleva modelo: en los outfits va otra, y se dice
  expect(screen.getByText(/Con el de Tienda 2: la foto del que miras lleva modelo/)).toBeVisible();
  expect(screen.getByText(/Precios vistos el 30 dic 2026/)).toBeVisible();
});

test("la primera vez los busca sin pedirlo, una sola vez", async () => {
  let estado: Hueco["busqueda"] = "sin_buscar";
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/compras/huecos": () => falta(hueco(-1, { busqueda: estado })), "POST /api/compras/ideas": () => { estado = "buscando"; return { busqueda: estado }; } });
  abrir("/compras?ver=falta");
  expect(await screen.findByText(/Buscando productos en tiendas/)).toBeVisible();
  await waitFor(() => expect(pedidas.filter((p) => p.ruta === "/api/compras/huecos").length).toBeGreaterThan(1));
  expect(pedidas.filter((p) => p.metodo === "POST").map((p) => p.cuerpo)).toEqual([{ para: "Mocasines marrones", otras: false }]);
  expect(screen.queryByText("Con tu ropa")).toBeNull();   // ni dibujos mientras tanto
});

test("si falla al pedirlos no insiste solo, y deja repetir", async () => {
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/compras/huecos": falta(hueco(-1, { busqueda: "fallo" })), "POST /api/compras/ideas": { busqueda: "buscando" } });
  abrir("/compras?ver=falta");
  expect(await screen.findByText(/La búsqueda ha fallado/)).toBeVisible();
  expect(pedidas.some((p) => p.metodo === "POST")).toBe(false);
  await userEvent.click(screen.getByRole("button", { name: "Buscar otra vez" }));
  await waitFor(() => expect(pedidas.find((p) => p.metodo === "POST")?.cuerpo).toEqual({ para: "Mocasines marrones", otras: true }));
});

test("de una idea al veredicto, y lo que no se ha podido comprobar se dice", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/compras/huecos": falta(hueco(-1, { ideas: [idea(2, { comprobada: false })] })), "POST /api/compras/ideas/2/desear": { ...vacio, prenda: prenda(9, CHINO) }, "GET /api/prendas/9": detalle(9, CHINO), "GET /api/compras/9": veredicto() });
  const router = abrir("/compras?ver=falta");
  expect(await screen.findByText(/Tienda 2 no me deja abrir la ficha/)).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "¿Me lo compro?" }));
  await waitFor(() => expect(router.state.location.search).toEqual({ prenda: 9 }));
});

test("si todas llevan modelo, en los outfits va la hecha con IA y se avisa", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/compras/huecos": falta(hueco(-1, { ideas: [idea(2, { sola: false, plano_id: 77 })] })) });
  abrir("/compras?ver=falta");
  expect(await screen.findByText(/hecha con IA a partir de la foto/)).toBeVisible();
  expect(document.querySelector("img.recortada.absolute")).toHaveAttribute("src", "/api/fotos/77/recorte?v=2&lado=640");
  expect(within(screen.getByRole("list", { name: /Productos/ })).getByRole("img")).toHaveAttribute("src", expect.stringContaining("/api/fotos/52"));   // en la ficha, la de verdad
});
