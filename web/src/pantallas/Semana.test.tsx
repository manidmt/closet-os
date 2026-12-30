import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { haceDias, hoy } from "../datos";
import { abrir, diaSemana, outfit, prenda, respuesta, semana, servidor } from "../prueba/util";
import type { Semana } from "../semana";

const ROPA = [
  prenda(1, { nombre: "Parka", papel: "capa" }), prenda(2, { nombre: "Jersey azul", papel: "arriba" }), prenda(3, { nombre: "Camiseta rosa", papel: "arriba" }),
  prenda(4, { nombre: "Chino", papel: "abajo" }), prenda(5, { nombre: "Vaquero", papel: "abajo" }), prenda(6, { nombre: "Botas", papel: "calzado" }), prenda(7, { nombre: "Puma", papel: "calzado" }),
];
const dentroDe = (n: number) => haceDias(-n);
const TODAS = [1, 2, 3, 4, 5, 6, 7];
const LOOK = [1, 2, 4, 6], OTRO = [3, 5, 7];
const frio = { maxima: 9, minima: 2, cielo: "nubes" as const, prob: 0, llueve: false };
const lluvia = { maxima: 12, minima: 7, cielo: "lluvia" as const, prob: 90, llueve: true };
const SEMANA = (d: Partial<Semana> = {}) => semana([0, 1, 2, 3, 4, 5, 6].map((n) => diaSemana(dentroDe(n), { prendas: n % 2 ? OTRO : LOOK, ropa: TODAS, tiempo: n === 2 ? lluvia : frio, titulo: n ? null : "Azul y tierra", motivo: n === 2 ? "Llueve: Parka y nada de ante" : null })), d);

beforeEach(() => { vi.stubGlobal("matchMedia", () => ({ matches: true })); });

test("lo primero es el outfit de hoy con el tiempo, y basta un toque", async () => {
  const s = SEMANA();
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/semana": () => s, "POST /api/dias": () => { s.dias[0] = { ...s.dias[0], estado: "puesto", outfit_id: 8 }; return outfit(8, { estado: "puesto" }); } });
  abrir("/");
  const boton = await screen.findByRole("button", { name: "Me lo pongo" });
  const zona = within(screen.getByRole("region", { name: "Outfit de hoy" }));
  expect(zona.getByText("Azul y tierra")).toBeVisible();
  expect(zona.getByText("9° / 2°")).toBeVisible();
  await userEvent.dblClick(boton);
  expect(await screen.findByText("Apuntado para hoy")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Me lo pongo" })).toBeNull();
  expect(screen.getByRole("link", { name: "Corregir" })).toHaveAttribute("href", "/dia/8");
  expect(pedidas.filter((p) => p.ruta === "/api/dias").map((p) => p.cuerpo)).toEqual([{ prendas: LOOK, fecha: hoy() }]);
});

test("los otros seis días, y al tocar uno se ve entero y se fija", async () => {
  const s = SEMANA();
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/semana": () => s, [`PUT /api/semana/${dentroDe(2)}`]: () => { s.dias[2] = { ...s.dias[2], estado: "plan", outfit_id: 4 }; return outfit(4, { estado: "planificado" }); }, [`DELETE /api/semana/${dentroDe(2)}`]: () => respuesta(null, 204) });
  abrir("/");
  const lista = within(await screen.findByRole("list", { name: "Los próximos días" }));
  expect(lista.getAllByRole("link")).toHaveLength(6);
  expect(lista.getAllByRole("link")[0]).toHaveTextContent("Mañana");
  await userEvent.click(lista.getAllByRole("link")[1]);
  expect(await screen.findByText("Llueve: Parka y nada de ante")).toBeVisible();
  expect(screen.getByRole("link", { name: "Cambiar" })).toHaveAttribute("href", `/outfits?p=1-2-4-6&dia=${dentroDe(2)}`);
  await userEvent.click(screen.getByRole("button", { name: "Fijar este outfit" }));
  await userEvent.click(await screen.findByRole("button", { name: "Soltar" }));
  expect(pedidas.filter((p) => p.metodo === "PUT" || p.metodo === "DELETE").map((p) => [p.metodo, p.cuerpo])).toEqual([["PUT", { prendas: LOOK }], ["DELETE", undefined]]);
});

test("la ruleta de un día solo tiene lo que habrá ese día y lo deja puesto en él", async () => {
  const dia = dentroDe(3);
  const s = SEMANA();
  s.dias[3] = { ...s.dias[3], ropa: [2, 3, 4, 5, 6], prendas: [2, 4, 6] };
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/semana": s, "GET /api/outfits/mirar": { avisos: [], puesto: null, titulo: null, motivo: null, ocasion: null, valor: null },
    [`POST /api/semana/${dia}/otro`]: { prendas: [3, 5, 6], titulo: null, motivo: null, ocasion: null, origen: "reglas", valor: null, de_temporada: true }, [`PUT /api/semana/${dia}`]: outfit(4, { estado: "planificado" }) });
  const router = abrir(`/outfits?p=2-4-6&dia=${dia}`);
  expect(await screen.findByText(/^Para el /)).toBeVisible();
  expect(within(screen.getByRole("group", { name: "Calzado" })).queryByText("Puma")).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Otro outfit" }));
  await waitFor(() => expect(router.state.location.search).toEqual({ p: "3-5-6", dia }));
  await userEvent.click(await screen.findByRole("button", { name: /^Ponerlo el / }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/"));
  expect(pedidas.find((p) => p.metodo === "PUT")).toMatchObject({ ruta: `/api/semana/${dia}`, cuerpo: { prendas: [3, 5, 6] } });
  expect(pedidas.some((p) => p.ruta === "/api/outfits/otro")).toBe(false);
});

test("pide el tiempo aparte, una vez, sin hacer esperar a la semana", async () => {
  let llega!: () => void;
  const s = SEMANA({ tiempo: { estado: "pendiente", pedir: true } });
  s.dias[0].tiempo = null;
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/semana": () => s, "POST /api/semana/tiempo": () => new Promise((si) => { llega = () => { Object.assign(s, SEMANA()); si({ nuevo: true }); }; }) });
  abrir("/");
  expect(await screen.findByRole("button", { name: "Me lo pongo" })).toBeEnabled();
  expect(within(screen.getByRole("region", { name: "Outfit de hoy" })).queryByText("9° / 2°")).toBeNull();
  llega();
  expect(await within(screen.getByRole("region", { name: "Outfit de hoy" })).findByText("9° / 2°")).toBeVisible();
  expect(pedidas.filter((p) => p.ruta === "/api/semana/tiempo")).toHaveLength(1);
});

test("si el tiempo falla lo dice y todo lo demás sigue", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/semana": SEMANA({ tiempo: { estado: "fallo", pedir: false } }) });
  abrir("/");
  expect(await screen.findByText(/No llega la previsión/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Me lo pongo" })).toBeEnabled();
});

test("si una casa no tiene ciudad la pregunta, con buscador", async () => {
  const s = SEMANA({ casa: "Pueblo", ciudad: null, tiempo: { estado: "sin_ciudad", pedir: false } });
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/semana": () => s, "GET /api/ciudades": [{ nombre: "Segovia", detalle: "Andalucía, España", lat: 37.19, lon: -3.61 }],
    "PUT /api/casas/Pueblo/ciudad": () => { Object.assign(s, { ciudad: "Segovia", tiempo: { estado: "bien", pedir: false } }); return { Pueblo: "Segovia" }; } });
  abrir("/");
  await userEvent.click(await screen.findByRole("button", { name: "Decir en qué ciudad está Pueblo" }));
  await userEvent.type(screen.getByLabelText("Ciudad"), "granad");
  await userEvent.click(await screen.findByRole("button", { name: /Segovia.*Andalucía, España/ }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(pedidas.find((p) => p.metodo === "PUT")!.cuerpo).toEqual({ nombre: "Segovia", lat: 37.19, lon: -3.61 });
  expect(pedidas.filter((p) => p.ruta.startsWith("/api/ciudades"))).toHaveLength(1);
});

test("con la foto de hoy por confirmar no ofrece apuntar otro", async () => {
  const s = SEMANA();
  s.dias[0] = { ...s.dias[0], estado: "por_confirmar", outfit_id: 2, prendas: [] };
  servidor({ "GET /api/prendas": ROPA, "GET /api/semana": s, "GET /api/dias": [outfit(2, { fecha: hoy() })] });
  abrir("/");
  expect(await screen.findByRole("link", { name: /Hoy está por confirmar/ })).toBeVisible();
  await screen.findByRole("list", { name: "Los próximos días" });
  expect(screen.queryByRole("button", { name: "Me lo pongo" })).toBeNull();
});

test("un plan de ayer se confirma o se descarta con un toque", async () => {
  const s = SEMANA({ sin_confirmar: [{ fecha: haceDias(1), prendas: LOOK }, { fecha: haceDias(2), prendas: OTRO }] });
  const quita = (n: number) => { s.sin_confirmar = s.sin_confirmar.filter((x) => x.fecha !== haceDias(n)); };
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/semana": () => s, "POST /api/dias": () => { quita(1); return outfit(3); }, [`DELETE /api/semana/${haceDias(2)}`]: () => { quita(2); return respuesta(null, 204); } });
  abrir("/");
  await userEvent.click(within((await screen.findByText("¿Te pusiste esto ayer?")).closest("li")!).getByRole("button", { name: "Sí" }));
  await waitFor(() => expect(screen.queryByText("¿Te pusiste esto ayer?")).toBeNull());
  await userEvent.click(screen.getByRole("button", { name: "No" }));
  await waitFor(() => expect(screen.queryByText(/¿Te pusiste esto/)).toBeNull());
  expect(pedidas.find((p) => p.ruta === "/api/dias")!.cuerpo).toEqual({ prendas: LOOK, fecha: haceDias(1) });
});

test("lo planificado no sale como día por confirmar", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/semana": SEMANA(), "GET /api/dias": [outfit(1, { fecha: haceDias(1), estado: "planificado", prendas: LOOK, foto_id: null })] });
  abrir("/");
  await screen.findByRole("button", { name: "Me lo pongo" });
  expect(screen.getAllByLabelText(/: sin apuntar$/)).toHaveLength(7);
});

test("con el armario casi vacío dice qué falta y ofrece la maleta", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/semana": semana([diaSemana(hoy(), { estado: "nada", casa: "Pueblo" })], { casa: "Pueblo", falta: ["abajo", "calzado"] }) });
  abrir("/");
  expect(await screen.findByText(/Para proponerte algo falta tener en Pueblo un pantalón y calzado/)).toBeVisible();
  expect(screen.queryByRole("heading", { name: "Los próximos días" })).toBeNull();       // sin nada debajo sobra
  expect(screen.getByRole("link", { name: "Hacer la maleta" })).toHaveAttribute("href", "/maleta");
});

test("si la semana falla, la foto del día sigue funcionando", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/semana": () => respuesta({ detail: "roto" }, 400) });
  abrir("/");
  expect(await screen.findByText("roto")).toBeVisible();
  expect(screen.getByLabelText("Foto de hoy")).toBeEnabled();
});

test("si la app se queda abierta hasta el día siguiente, se puede volver a apuntar", async () => {
  const s = SEMANA();
  servidor({ "GET /api/prendas": ROPA, "GET /api/semana": () => s, "POST /api/dias": () => { s.dias[0] = { ...s.dias[0], estado: "puesto", outfit_id: 8 }; return outfit(8, { estado: "puesto" }); },
    "PUT /api/casas/actual": () => { s.dias = [diaSemana(dentroDe(1), { prendas: OTRO })]; return { casas: ["Pueblo", "Madrid"], actual: "Pueblo" }; } });
  abrir("/");
  await userEvent.click(await screen.findByRole("button", { name: "Me lo pongo" }));
  await screen.findByText("Apuntado para hoy");
  await userEvent.selectOptions(screen.getByLabelText("Estoy en"), "Pueblo");       // cualquier cosa que refresque: ya es mañana
  expect(await screen.findByRole("button", { name: "Me lo pongo" })).toBeEnabled();
});
