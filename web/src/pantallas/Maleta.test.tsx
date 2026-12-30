import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { haceDias, hoy } from "../datos";
import { abrir, diaSemana, prenda, respuesta, semana, servidor } from "../prueba/util";
import type { Maleta } from "../semana";

const ROPA = [
  prenda(1, { nombre: "Parka", papel: "capa" }), prenda(2, { nombre: "Jersey azul", papel: "arriba" }), prenda(3, { nombre: "Camiseta rosa", papel: "arriba" }),
  prenda(4, { nombre: "Chino", papel: "abajo" }), prenda(6, { nombre: "Botas", papel: "calzado" }), prenda(8, { nombre: "Sudadera vieja", papel: "arriba", casa: "Pueblo" }),
];
const maleta = (d: Partial<Maleta> = {}): Maleta => ({ id: 7, casa: "Pueblo", desde: "Madrid", nombre: "Pueblo", ciudad: "Segovia", ida: haceDias(-2), vuelta: haceDias(-6), estado: "preparando", prendas: [1, 2, 4, 6], marcadas: [], alli: [8], outfits: 6,
  dias: [diaSemana(haceDias(-2), { prendas: [1, 2, 4, 6], ciudad: "Segovia", tiempo: { maxima: 14, minima: 3, cielo: "sol", prob: 0, llueve: false } })], tiempo: { estado: "bien", pedir: false }, ...d });

test("a una casa: se elige, se ponen fechas y sale la lista", async () => {
  let m: Maleta | null = null;
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/maleta": () => m, "GET /api/casas/ciudades": { Pueblo: "Segovia", Playa: null, Madrid: "Madrid" }, "POST /api/maleta": () => (m = maleta()) });
  abrir("/maleta");
  await userEvent.click(await screen.findByRole("button", { name: /Pueblo/ }));
  expect(screen.queryByRole("button", { name: /^Madrid/ })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Hacer la maleta" }));
  expect(await screen.findByText(/4 prendas/)).toHaveTextContent("4 prendas dan para 6 outfits");
  expect(pedidas.find((p) => p.metodo === "POST")!.cuerpo).toMatchObject({ casa: "Pueblo", ida: haceDias(-1) });
  expect(screen.getByText(/En Pueblo ya tienes 1 prenda/)).toBeVisible();
});

test("si la casa no tiene ciudad la pide, pero se puede seguir sin ella", async () => {
  servidor({ "GET /api/prendas": ROPA });
  abrir("/maleta");
  await userEvent.click(await screen.findByRole("button", { name: /Playa/ }));
  expect(screen.getByText(/¿En qué ciudad está Playa\?/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Hacer la maleta" })).toBeEnabled();
});

test("a otra ciudad hay que decir cuál", async () => {
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/ciudades": [{ nombre: "Roma", detalle: "Italia", lat: 41.89, lon: 12.48 }], "POST /api/maleta": maleta({ casa: null, nombre: "Roma" }) });
  abrir("/maleta");
  await userEvent.click(await screen.findByRole("button", { name: "Otra ciudad" }));
  expect(screen.getByRole("button", { name: "Hacer la maleta" })).toBeDisabled();
  await userEvent.type(screen.getByLabelText("Ciudad"), "roma");
  await userEvent.click(await screen.findByRole("button", { name: /Roma.*Italia/ }));
  await userEvent.click(screen.getByRole("button", { name: "Hacer la maleta" }));
  await waitFor(() => expect(pedidas.find((p) => p.metodo === "POST")?.cuerpo).toMatchObject({ ciudad: { nombre: "Roma", lat: 41.89, lon: 12.48 } }));
});

test("una vuelta antes de la ida no se puede", async () => {
  servidor({ "GET /api/prendas": ROPA });
  abrir("/maleta");
  await userEvent.click(await screen.findByRole("button", { name: /Pueblo/ }));
  const vuelta = screen.getByLabelText("Vuelta");
  await userEvent.clear(vuelta);
  await userEvent.type(vuelta, hoy());
  expect(screen.getByRole("button", { name: "Hacer la maleta" })).toBeDisabled();
});

test("se marca, se quita y se cambia una prenda", async () => {
  let m = maleta();
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/maleta": () => m, "PUT /api/maleta/7/prendas/1": () => (m = { ...m, marcadas: [1] }),
    "PATCH /api/maleta/7": (c: any) => (m = { ...m, prendas: [...m.prendas.filter((i) => !c.quitar.includes(i)), ...c.poner] }) });
  abrir("/maleta");
  await userEvent.click(await screen.findByRole("checkbox", { name: "Parka" }));
  await waitFor(() => expect(screen.getByRole("checkbox", { name: "Parka" })).toBeChecked());
  await userEvent.click(screen.getByRole("button", { name: "Quitar Botas" }));
  await waitFor(() => expect(screen.queryByRole("checkbox", { name: "Botas" })).toBeNull());
  await userEvent.click(screen.getByRole("button", { name: "Cambiar Jersey azul" }));
  const caja = within(await screen.findByRole("dialog"));
  expect(caja.queryByRole("button", { name: /Sudadera vieja|Chino/ })).toBeNull();     // ni lo que ya está allí ni lo que ya va
  await userEvent.click(caja.getByRole("button", { name: /Camiseta rosa/ }));
  expect(await screen.findByRole("checkbox", { name: "Camiseta rosa" })).toBeVisible();
  expect(pedidas.filter((p) => p.metodo === "PATCH").map((p) => p.cuerpo)).toEqual([{ quitar: [6], poner: [] }, { quitar: [2], poner: [3] }]);
});

test("ya estoy allí: si no está todo marcado pregunta qué se lleva", async () => {
  let m = maleta({ marcadas: [1, 2] });
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/maleta": () => m, "POST /api/maleta/7/llegar": () => (m = maleta({ estado: "alli", prendas: [1, 2] })) });
  abrir("/maleta");
  await userEvent.click(await screen.findByRole("button", { name: "Ya estoy allí" }));
  await userEvent.click(screen.getByRole("button", { name: "Solo lo marcado" }));
  expect(await screen.findByRole("heading", { name: "Estás en Pueblo" })).toBeVisible();
  expect(pedidas.find((p) => p.ruta.endsWith("/llegar"))!.cuerpo).toEqual({ prendas: [1, 2] });
});

test("vuelvo: vuelve todo menos lo que se queda", async () => {
  const pedidas = servidor({ "GET /api/prendas": ROPA, "GET /api/maleta": maleta({ estado: "alli" }), "POST /api/maleta/7/volver": () => respuesta(null, 204) });
  const router = abrir("/maleta");
  await userEvent.click(await screen.findByRole("checkbox", { name: "Botas" }));
  expect(screen.getByText("1 se queda en Pueblo")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Vuelvo a Madrid" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/"));
  expect(pedidas.find((p) => p.ruta.endsWith("/volver"))!.cuerpo).toEqual({ se_quedan: [6] });
});

test("en Hoy se ve el viaje que viene", async () => {
  servidor({ "GET /api/prendas": ROPA, "GET /api/semana": semana([diaSemana(hoy(), { prendas: [1, 2, 4, 6] })], { viaje: { nombre: "Pueblo", ida: haceDias(-2), vuelta: haceDias(-6), estado: "preparando", total: 4, dentro: 1 } }) });
  abrir("/");
  expect(await screen.findByRole("link", { name: /Maleta para Pueblo.*1 de 4 dentro/ })).toHaveAttribute("href", "/maleta");
});
