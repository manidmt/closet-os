import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import type { Look } from "../looks";
import { descartar, mirarCola } from "../subidas";
import { abrir, prenda, respuesta, servidor } from "../prueba/util";

const PRENDAS = [prenda(1, { papel: "arriba", nombre: "Camiseta blanca" }), prenda(2, { papel: "abajo", nombre: "Vaquero" }), prenda(3, { papel: "calzado", nombre: "Stan Smith" }), prenda(4, { papel: "arriba", nombre: "Polo" }), prenda(5, { papel: "capa", nombre: "Parka" })];
const vista = (tipo: string, tono: string) => ({ tipo, tono, corte: null, caja: null });
const look = (d: Partial<Look> = {}): Look => ({
  id: 7, foto_id: 70, enlace: null, titulo: "Abrigo camel", creado: "", procesado: true, aviso: null, agotado: false, trabajo_id: null, aviso_personas: null, frase: "Te falta: abrigo en camel. He puesto lo más cercano.", prendas: [1, 2, 3], falta: ["abrigo en camel"], extras: [], avisos: [],
  piezas: [
    { zona: "capa", nivel: "falta", vista: vista("abrigo", "camel"), prenda_id: null, diferencias: [], nota: null, opciones: [{ prenda_id: 5, diferencias: [], casa: "Pueblo" }] },
    { zona: "arriba", nivel: "parecida", vista: vista("camisa", "blanco óptico"), prenda_id: 1, diferencias: ["camiseta en vez de camisa", "corte más ancho"], nota: null, opciones: [{ prenda_id: 1, diferencias: [], casa: null }, { prenda_id: 4, diferencias: [], casa: null }] },
    { zona: "abajo", nivel: "igual", vista: vista("vaquero", "vaquero claro"), prenda_id: 2, diferencias: [], nota: null, opciones: [] },
    { zona: "calzado", nivel: "no_se_ve", vista: null, prenda_id: 3, diferencias: [], nota: null, opciones: [] }], ...d,
});
const FOTO = new File(["x"], "look.jpg", { type: "image/jpeg" });

afterEach(async () => { for (const r of (await mirarCola()).rechazadas) await descartar(r.clave); });

test("subir una foto la manda como look y abre el resultado", async () => {
  const pedidas = servidor({ "GET /api/looks": [], "POST /api/looks/foto": look({ procesado: false, prendas: [], piezas: [] }), "GET /api/looks/7": look(), "GET /api/prendas": PRENDAS });
  const router = abrir("/looks");
  await userEvent.upload(await screen.findByLabelText("Subir foto"), FOTO);
  expect(await screen.findByRole("heading", { name: "Abrigo camel" })).toBeInTheDocument();
  expect(router.state.location.pathname).toBe("/look/7");
  expect(pedidas.filter((p) => p.metodo === "POST").map((p) => p.ruta)).toEqual(["/api/looks/foto"]);
});

test("pegar con el teclado también vale", async () => {
  const pedidas = servidor({ "GET /api/looks": [], "POST /api/looks/foto": look(), "GET /api/looks/7": look(), "GET /api/prendas": PRENDAS });
  abrir("/looks");
  await screen.findByText("Pegar foto");
  fireEvent.paste(window, { clipboardData: { files: [FOTO] } });
  await waitFor(() => expect(pedidas.some((p) => p.ruta === "/api/looks/foto")).toBe(true));
  expect(await screen.findByRole("heading", { name: "Abrigo camel" })).toBeInTheDocument();
});

test("si el enlace no deja, lo dice y sigue en la pantalla", async () => {
  servidor({ "GET /api/looks": [], "POST /api/looks/enlace": () => respuesta({ detail: "No he podido sacar la foto de ahí. Cópiala y pégala, o sube una captura." }, 422), "GET /api/prendas": PRENDAS });
  const router = abrir("/looks");
  await userEvent.type(await screen.findByLabelText("Enlace de la foto"), "https://pin.it/x");
  await userEvent.click(screen.getByRole("button", { name: "Traer" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Cópiala y pégala");
  expect(router.state.location.pathname).toBe("/looks");
});

test("dice qué falta, en qué se diferencia y abre la ruleta con lo montado", async () => {
  servidor({ "GET /api/looks/7": look(), "GET /api/prendas": PRENDAS });
  abrir("/look/7");
  expect(await screen.findByText("Te falta: abrigo en camel.")).toBeInTheDocument();
  const arriba = screen.getByRole("region", { name: "Camisa en blanco óptico" });
  expect(arriba).toHaveTextContent("Camiseta blanca");
  expect(arriba).toHaveTextContent("Parecido: camiseta en vez de camisa y corte más ancho");
  expect(screen.getByRole("region", { name: "Vaquero claro" })).toHaveTextContent("Clavado");
  expect(screen.getByRole("link", { name: "Abrirlo en la ruleta" })).toHaveAttribute("href", expect.stringContaining("1-2-3"));
});

test("cambiar una pieza la guarda", async () => {
  const pedidas = servidor({ "GET /api/looks/7": look(), "GET /api/prendas": PRENDAS, "PUT /api/looks/7/prenda": look({ prendas: [4, 2, 3] }) });
  abrir("/look/7");
  await userEvent.click(await screen.findByRole("button", { name: "Cambiar camisa en blanco óptico" }));
  await userEvent.click(within(screen.getByRole("region", { name: "Camisa en blanco óptico" })).getByRole("button", { name: /Polo/ }));
  await waitFor(() => expect(screen.getByRole("link", { name: "Abrirlo en la ruleta" })).toHaveAttribute("href", expect.stringContaining("4-2-3")));
  expect(pedidas.find((p) => p.metodo === "PUT")?.cuerpo).toEqual({ zona: "arriba", prenda_id: 4 });
  await userEvent.click(screen.getByRole("button", { name: "Cambiar abrigo en camel" }));
  expect(screen.getByText("En Pueblo")).toBeInTheDocument();
});

test("sin cupo se explica y no se ofrece nada que no funcione", async () => {
  servidor({ "GET /api/looks/7": look({ procesado: false, aviso: "Cupo de IA agotado", prendas: [], piezas: [], titulo: null, frase: "", falta: [] }), "GET /api/prendas": PRENDAS });
  abrir("/look/7");
  expect(await screen.findByText(/no tiene cupo ahora/)).toBeInTheDocument();
  expect(screen.queryByText("Probar otra vez")).toBeNull();
});

test("agotado: se puede reintentar", async () => {
  const pedidas = servidor({ "GET /api/looks/7": look({ procesado: false, aviso: "x", agotado: true, trabajo_id: 9, prendas: [], piezas: [], falta: [] }), "GET /api/prendas": PRENDAS, "POST /api/trabajos/9/reintentar": () => respuesta(null, 204) });
  abrir("/look/7");
  await userEvent.click(await screen.findByRole("button", { name: "Probar otra vez" }));
  await waitFor(() => expect(pedidas.some((p) => p.ruta === "/api/trabajos/9/reintentar")).toBe(true));
});

test("una foto sin ropa no enseña un outfit vacío", async () => {
  servidor({ "GET /api/looks/7": look({ titulo: null, prendas: [], piezas: [], falta: [], frase: "No veo ropa que copiar en esta foto." }), "GET /api/prendas": PRENDAS });
  abrir("/look/7");
  expect(await screen.findByText(/No veo ropa/)).toBeInTheDocument();
  expect(screen.queryByText("Abrirlo en la ruleta")).toBeNull();
});

test("borrar pide permiso y vuelve a la lista", async () => {
  vi.stubGlobal("confirm", () => true);
  const pedidas = servidor({ "GET /api/looks": [], "GET /api/looks/7": look(), "GET /api/prendas": PRENDAS, "DELETE /api/looks/7": () => respuesta(null, 204) });
  const router = abrir("/look/7");
  await userEvent.click(await screen.findByRole("button", { name: "Borrar este look" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/looks"));
  expect(pedidas.some((p) => p.metodo === "DELETE")).toBe(true);
});
