import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import type { Mirada, Sugerencia } from "../api";
import { hoy } from "../datos";
import { abrir, outfit, prenda, respuesta, servidor } from "../prueba/util";

const ROPA = [
  prenda(1, { nombre: "Gabardina", papel: "capa" }), prenda(2, { nombre: "Jersey azul", papel: "arriba" }), prenda(3, { nombre: "Camiseta rosa", papel: "arriba", tipo: "camiseta" }),
  prenda(4, { nombre: "Chino", papel: "abajo" }), prenda(5, { nombre: "Vaquero", papel: "abajo" }), prenda(6, { nombre: "Botas", papel: "calzado" }), prenda(7, { nombre: "Puma", papel: "calzado" }),
  prenda(8, { nombre: "Jersey de casa de Pueblo", papel: "arriba", casa: "Pueblo" }),
];
const sugerencia = (prendas: number[], d: Partial<Sugerencia> = {}): Sugerencia => ({ prendas, titulo: "Domingo", motivo: "Azul con beige", ocasion: "diario", origen: "ia", valor: null, de_temporada: true, ...d });
const mirada = (d: Partial<Mirada> = {}): Mirada => ({ avisos: [], puesto: null, titulo: null, motivo: null, ocasion: null, valor: null, ...d });
const fila = async (nombre: string) => within(await screen.findByRole("group", { name: nombre }));

beforeEach(() => { vi.stubGlobal("matchMedia", () => ({ matches: true })); });   // sin animación

test("abre con un sugerido y «Otro outfit» pide el siguiente sin repetir", async () => {
  const cola = [sugerencia([1, 2, 4, 6]), sugerencia([3, 5, 7], { titulo: "Paseo" })];
  const pedidas = servidor({ "GET /api/prendas": ROPA, "POST /api/outfits/otro": () => cola.shift() ?? null, "GET /api/outfits/mirar": (_: unknown, url: URL) => mirada({ titulo: url.searchParams.getAll("prenda").includes("1") ? "Domingo" : "Paseo" }) });
  const router = abrir("/outfits");
  expect(await screen.findByText("Domingo")).toBeVisible();
  expect((await fila("Arriba")).getByRole("button", { name: "Dejar fijo: Jersey azul" })).toBeInTheDocument();
  expect(router.state.location.search).toEqual({ p: "1-2-4-6" });
  await waitFor(() => expect(screen.getByRole("button", { name: "Otro outfit" })).toBeEnabled());
  await userEvent.click(screen.getByRole("button", { name: "Otro outfit" }));
  expect(await screen.findByText("Paseo")).toBeInTheDocument();
  expect((await fila("Abrigo")).getAllByText("Sin abrigo").length).toBeGreaterThan(0);
  expect(pedidas.filter((p) => p.ruta === "/api/outfits/otro").map((p) => p.cuerpo.vistos)).toEqual([[], [[1, 2, 4, 6]]]);
});

test("girar una fila cambia solo esa prenda y avisa si no pega", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/outfits/mirar": (_: unknown, url: URL) => mirada(url.searchParams.getAll("prenda").includes("3") ? { avisos: [{ texto: "Rosa y rojo se pelean", grave: true }] } : {}) });
  const router = abrir("/outfits?p=1-2-4-6");
  expect(await screen.findByText("Nada desentona")).toBeVisible();
  await userEvent.click((await fila("Arriba")).getByRole("button", { name: "Arriba: siguiente" }));
  expect(await screen.findByText("Rosa y rojo se pelean")).toBeVisible();
  expect(screen.getByText("Esto no pega")).toBeVisible();
  expect(router.state.location.search).toEqual({ p: "1-3-4-6" });
  expect(screen.getByRole("button", { name: "Me lo pongo hoy" })).toBeEnabled();
});

test("se arrastra con el dedo y no salen las prendas de otra casa", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/outfits/mirar": mirada() });
  const router = abrir("/outfits?p=2-4-6");
  const abajo = (await screen.findByRole("group", { name: "Abajo" })).firstElementChild!;
  fireEvent.pointerDown(abajo, { clientX: 300, pointerId: 1 });
  fireEvent.pointerMove(abajo, { clientX: 240, pointerId: 1 });
  fireEvent.pointerMove(abajo, { clientX: 180, pointerId: 1 });
  fireEvent.pointerUp(abajo, { clientX: 180, pointerId: 1 });
  await waitFor(() => expect(router.state.location.search).toEqual({ p: "2-5-6" }));
  expect(screen.queryByText("Jersey de casa de Pueblo")).toBeNull();
});

test("lo fijado se conserva al pedir otro", async () => {
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/outfits/mirar": mirada(), "POST /api/outfits/otro": sugerencia([2, 5, 7]) });
  abrir("/outfits?p=2-4-6");
  await userEvent.click(await screen.findByRole("button", { name: "Dejar fijo: Jersey azul" }));
  await userEvent.click(screen.getByRole("button", { name: "Otro outfit" }));
  await waitFor(() => expect(pedidas.find((p) => p.ruta === "/api/outfits/otro")?.cuerpo).toEqual({ fijas: [2], vistos: [[2, 4, 6]] }));
});

test("desde una prenda se le busca combinación, con ella fija", async () => {
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/outfits/mirar": mirada(), "POST /api/outfits/otro": sugerencia([2, 5, 7]) });
  abrir("/outfits?p=5");
  expect(await screen.findByRole("button", { name: "Dejar fijo: Vaquero" })).toHaveAttribute("aria-pressed", "true");
  expect(pedidas.find((p) => p.ruta === "/api/outfits/otro")!.cuerpo).toEqual({ fijas: [5], vistos: [] });
});

test("cuando se acaban vuelve a empezar", async () => {
  let n = 0;
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/outfits/mirar": mirada(), "POST /api/outfits/otro": () => (n++ ? sugerencia([3, 5, 7]) : null) });
  const router = abrir("/outfits?p=2-4-6");
  await userEvent.click(await screen.findByRole("button", { name: "Otro outfit" }));
  await waitFor(() => expect(router.state.location.search).toEqual({ p: "3-5-7" }));
  expect(pedidas.filter((p) => p.ruta === "/api/outfits/otro")).toHaveLength(2);
});

test("me lo pongo hoy y no me convence", async () => {
  let puesto: string | null = null;
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/outfits/mirar": () => mirada({ puesto }), "POST /api/outfits/otro": sugerencia([3, 5, 7]),
    "POST /api/dias": () => { puesto = hoy(); return outfit(9, { estado: "puesto" }); }, "PUT /api/sugerencias/voto": () => respuesta(null, 204) });
  const router = abrir("/outfits?p=2-4-6");
  await userEvent.click(await screen.findByRole("button", { name: "Me lo pongo hoy" }));
  expect(await screen.findByRole("button", { name: "Apuntado para hoy" })).toBeDisabled();
  expect(pedidas.find((p) => p.ruta === "/api/dias")!.cuerpo).toEqual({ prendas: [2, 4, 6] });
  await userEvent.click(screen.getByRole("button", { name: "No me convence" }));
  await waitFor(() => expect(router.state.location.search).toEqual({ p: "3-5-7" }));
  expect(pedidas.find((p) => p.metodo === "PUT")!.cuerpo).toEqual({ prendas: [2, 4, 6], valor: "no" });
});

test("sin calzado dice qué falta en vez de girar", async () => {
  servidor({ "GET /api/prendas": ROPA.filter((p) => p.papel !== "calzado") });
  abrir("/outfits");
  expect(await screen.findByText(/te falta tener en Madrid calzado/)).toBeVisible();
});

test("sugeridos: se filtran por ocasión, se abren en la ruleta y se piden más", async () => {
  const pedidas = servidor({ "GET /api/prendas": ROPA, "POST /api/sugerencias/pensar": { trabajo_id: 1 }, "GET /api/outfits/mirar": mirada(),
    "GET /api/sugerencias": { outfits: [sugerencia([1, 2, 4, 6]), sugerencia([3, 5, 7], { titulo: "Trote", ocasion: "deporte" })], pensando: false, aviso: null } });
  const router = abrir("/outfits?ver=sugeridos");
  await userEvent.click(await screen.findByRole("button", { name: "Deporte" }));
  expect(screen.queryByText("Domingo")).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Pensar otros" }));
  await waitFor(() => expect(pedidas.some((p) => p.ruta === "/api/sugerencias/pensar")).toBe(true));
  await userEvent.click(screen.getByRole("link", { name: /Trote/ }));
  await waitFor(() => expect(router.state.location.search).toEqual({ p: "3-5-7" }));
});

test("llevados: solo los confirmados, con enlace para probar cambios", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/dias": [outfit(1, { estado: "puesto", prendas: [1, 2, 3, 4, 6] }), outfit(2, { prendas: [2] })], "GET /api/outfits/mirar": mirada() });
  const router = abrir("/outfits?ver=llevados");
  await userEvent.click(await screen.findByRole("link", { name: "Probar cambios" }));
  expect((await fila("Arriba")).getByRole("button", { name: /Dejar fijo: Jersey azul/ })).toBeInTheDocument();   // la de fuera, no la camiseta de debajo
  expect(router.state.location.search).toEqual({ p: "1-2-3-4-6" });
});
