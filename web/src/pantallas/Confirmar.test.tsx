import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { Deteccion, Outfit } from "../api";
import { abrir, outfit, prenda, servidor } from "../prueba/util";

const vista = (d: Partial<Deteccion["vista"]> = {}): Deteccion["vista"] => ({ tipo: "chino", papel: "abajo", tono: "negro", corte: "slim", visibilidad: "visible", caja: [30, 40, 70, 95], ...d });
const clara: Deteccion = { id: 1, vista: vista(), candidatas: [1, 2], propuesta_id: 1, otro_color_de: null, marcada: true };
const dudosa: Deteccion = { id: 2, vista: vista({ tipo: "jersey", papel: "arriba", tono: "topo", corte: null }), candidatas: [3, 4, 5, 6], propuesta_id: null, otro_color_de: null, marcada: false };
const tapada: Deteccion = { id: 3, vista: vista({ tipo: "camiseta", papel: "arriba", tono: "", corte: null, visibilidad: "tapada", caja: null }), candidatas: [7], propuesta_id: null, otro_color_de: null, marcada: false };
const ARMARIO = [1, 2, 3, 4, 5, 6, 7, 8].map((n) => prenda(n));

function dia(d: Partial<Outfit>) {
  const pedidas = servidor({ "GET /api/dias/1": outfit(1, d), "GET /api/prendas": ARMARIO, "POST /api/dias/1/confirmar": outfit(1, { estado: "puesto" }) });
  return { router: abrir("/dia/1"), enviado: () => pedidas.find((p) => p.metodo === "POST")?.cuerpo };
}

test("con todo reconocido basta un toque", async () => {
  const { router, enviado } = dia({ detecciones: [clara, tapada] });
  await userEvent.click(await screen.findByRole("button", { name: "Confirmar" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/"));
  expect(enviado()).toEqual({ decisiones: [{ deteccion_id: 1, accion: "mia", prenda_id: 1 }, { deteccion_id: 3, accion: "saltar", prenda_id: null }], fecha: "2026-12-30", nota: "" });
});

test("lo dudoso da tres opciones, Otra, Es nueva y Saltar, y hay que decidirlo", async () => {
  const { enviado } = dia({ detecciones: [clara, dudosa] });
  const duda = await screen.findByRole("region", { name: "Jersey topo" });
  expect(within(duda).getAllByRole("button").map((b) => b.textContent)).toEqual(["Sin fotoPrenda 3", "Sin fotoPrenda 4", "Sin fotoPrenda 5", "Otra", "Es nueva", "Saltar"]);
  expect(screen.getByRole("button", { name: "Falta 1 por decidir" })).toBeDisabled();
  await userEvent.click(within(duda).getByRole("button", { name: "Es nueva" }));
  await userEvent.click(screen.getByRole("button", { name: "Confirmar" }));
  await waitFor(() => expect(enviado().decisiones[1]).toEqual({ deteccion_id: 2, accion: "nueva", prenda_id: null }));
});

test("una propuesta sin marcar no cuenta hasta que la toco", async () => {
  dia({ detecciones: [{ ...clara, marcada: false }] });
  expect(await screen.findByText("Creo que es la primera")).toBeVisible();
  expect(screen.getByRole("button", { name: "Falta 1 por decidir" })).toBeDisabled();
});

test("Otra deja elegir de todo el armario", async () => {
  const { enviado } = dia({ detecciones: [dudosa] });
  await userEvent.click(await screen.findByRole("button", { name: "Otra" }));
  await userEvent.type(screen.getByLabelText("Buscar en el armario"), "prenda 8");
  await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: /Prenda 8/ }));
  await userEvent.click(screen.getByRole("button", { name: "Confirmar" }));
  await waitFor(() => expect(enviado().decisiones).toEqual([{ deteccion_id: 2, accion: "mia", prenda_id: 8 }]));
});

test("lo de debajo se pregunta y viene saltado", async () => {
  dia({ detecciones: [clara, tapada] });
  const debajo = await screen.findByRole("region", { name: "Camiseta de debajo" });
  expect(within(debajo).getByText("¿Qué camiseta llevabas debajo?")).toBeVisible();
  expect(within(debajo).getByRole("button", { name: "Saltar" })).toHaveAttribute("aria-pressed", "true");
  expect(within(debajo).queryByRole("button", { name: "Es nueva" })).toBeNull();
});

test("la fecha se ve y se cambia", async () => {
  const { enviado } = dia({ detecciones: [clara] });
  const fecha = await screen.findByLabelText("Fecha");
  expect(fecha).toHaveValue("2026-12-30");
  fireEvent.change(fecha, { target: { value: "2026-12-29" } });
  await userEvent.click(screen.getByRole("button", { name: "Confirmar" }));
  await waitFor(() => expect(enviado().fecha).toBe("2026-12-29"));
});

test("un día confirmado se corrige como una lista", async () => {
  const { enviado } = dia({ estado: "puesto", prendas: [1, 2], detecciones: [clara] });
  await userEvent.click((await screen.findAllByRole("button", { name: "Quitar" }))[0]);
  await userEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
  await waitFor(() => expect(enviado().decisiones).toEqual([{ deteccion_id: null, accion: "mia", prenda_id: 2 }]));
});

test("un accesorio que no se parece a nada mío viene saltado", async () => {
  const cinturon: Deteccion = { ...dudosa, id: 9, vista: vista({ tipo: "cinturón", papel: "accesorio", corte: null }), candidatas: [] };
  const { enviado } = dia({ detecciones: [clara, cinturon] });
  await userEvent.click(await screen.findByRole("button", { name: "Confirmar" }));
  await waitFor(() => expect(enviado().decisiones[1]).toEqual({ deteccion_id: 9, accion: "saltar", prenda_id: null }));
});

test("la foto sustituye a lo que se apuntó esa mañana, si no se dice lo contrario", async () => {
  const pedidas = servidor({ "GET /api/dias/1": outfit(1, { detecciones: [clara] }), "GET /api/prendas": ARMARIO, "POST /api/dias/1/confirmar": outfit(1, { estado: "puesto" }),
    "GET /api/dias": [outfit(1), outfit(9, { estado: "puesto", foto_id: null, prendas: [2] }), outfit(10, { estado: "puesto", foto_id: 91, prendas: [3] })] });
  abrir("/dia/1");
  expect(await screen.findByRole("checkbox", { name: /Quitar lo que ya habías apuntado/ })).toBeChecked();
  await userEvent.click(screen.getByRole("button", { name: "Confirmar" }));
  await waitFor(() => expect(pedidas.find((p) => p.metodo === "POST")?.cuerpo.sustituye).toEqual([9]));
});

test("un plan ya pasado se abre como lista, sin hablar de fotos", async () => {
  dia({ estado: "planificado", foto_id: null, prendas: [1, 2], fecha: "2020-01-02" });
  expect(await screen.findByRole("heading", { name: "Lo que pensabas ponerte" })).toBeVisible();
  expect(screen.queryByText(/No he reconocido/)).toBeNull();
  expect(screen.getByRole("button", { name: "Me lo puse" })).toBeEnabled();
});
