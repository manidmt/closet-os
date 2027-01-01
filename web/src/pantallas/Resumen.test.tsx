import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Resumen } from "../looks";
import { abrir, prenda, servidor } from "../prueba/util";

const PRENDAS = [prenda(1, { papel: "arriba", nombre: "Jersey", tono_hex: "#ebe2ce" }), prenda(2, { papel: "abajo", nombre: "Vaquero", tono_hex: "#5b7694" }), prenda(3, { papel: "calzado", nombre: "Botas", casa: "Pueblo" })];
const resumen = (d: Partial<Resumen> = {}): Resumen => ({
  desde: "2025-12-31", hasta: "2026-12-30", anios: [], primer_dia: "2026-12-24", dias: 1, usadas: 2, total: 3, calendario: [{ fecha: "2026-12-24", prendas: [1, 2] }], mas_puestas: [], olvidadas: null,
  familias: [{ nombre: "Blancos", prendas: [1], usos: 1 }, { nombre: "Azules", prendas: [2], usos: 1 }], contraste: null, coste: [], con_precio_sin_usos: 0, sin_precio: [1, 2], ...d,
});

test("con un día cuenta ese día y no saca conclusiones", async () => {
  servidor({ "GET /api/resumen": resumen(), "GET /api/prendas": PRENDAS });
  abrir("/resumen");
  expect(await screen.findByText("Un día apuntado")).toBeInTheDocument();
  expect(screen.getByText("De momento, tu año es esto.")).toBeInTheDocument();
  expect(screen.queryByText("Lo más puesto")).toBeNull();
  expect(screen.getByText(/Todavía no puedo saberlo/)).toBeInTheDocument();
  expect(screen.getByText("1 prenda de arriba, 1 pantalón y 1 par de zapatos.")).toBeInTheDocument();
});

test("sin ningún día sigue enseñando el armario", async () => {
  servidor({ "GET /api/resumen": resumen({ dias: 0, usadas: 0, primer_dia: null, calendario: [] }), "GET /api/prendas": PRENDAS });
  abrir("/resumen");
  expect(await screen.findByText(/Todavía no hay ningún día apuntado/)).toBeInTheDocument();
  expect(screen.getByText("De qué está hecho tu armario")).toBeInTheDocument();
});

test("poner el precio ahí mismo", async () => {
  const pedidas = servidor({ "GET /api/resumen": resumen(), "GET /api/prendas": PRENDAS, "PATCH /api/prendas/1": {} });
  abrir("/resumen");
  const campo = await screen.findByLabelText("Precio de Jersey");
  const poner = within(campo.closest("li")!).getByRole("button", { name: "Poner" });
  await userEvent.type(campo, "barato");
  await userEvent.click(poner);
  expect(screen.getByRole("alert")).toHaveTextContent("59,99");
  await userEvent.clear(campo);
  await userEvent.type(campo, "59,99");
  await userEvent.click(poner);
  await waitFor(() => expect(pedidas.find((p) => p.metodo === "PATCH")?.cuerpo).toEqual({ precio: 59.99 }));
  expect(pedidas.filter((p) => p.metodo === "PATCH")).toHaveLength(1);
});

test("con muchos días: lo más puesto, lo olvidado y tocar un día", async () => {
  const dias = Array.from({ length: 6 }, (_, i) => ({ fecha: `2026-12-1${i}`, prendas: [1, 2] }));
  servidor({ "GET /api/resumen": resumen({ dias: 6, calendario: dias, mas_puestas: [{ prenda_id: 1, dias: 6 }], olvidadas: [{ prenda_id: 3, ultimo_uso: "2026-09-15" }], coste: [{ prenda_id: 3, precio: 180, usos: 12, por_uso: 15, de_antes: 11 }] }), "GET /api/prendas": PRENDAS });
  abrir("/resumen");
  expect(await screen.findByText("6 días")).toBeInTheDocument();
  expect(screen.getByText(/^Desde el 15 de septiembre/)).toBeInTheDocument();
  expect(screen.getByText("En Pueblo")).toBeInTheDocument();
  expect(screen.getByText("180,00 € en 12 usos, 11 de tu registro antiguo")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: /12 dic 2026/ }));
  expect(screen.getByText(/^12 de diciembre/)).toBeInTheDocument();
});

test("un año pasado no habla de ahora", async () => {
  const pedidas = servidor({ "GET /api/resumen": resumen({ anios: [2026, 2025], desde: "2025-01-01", hasta: "2025-12-31", calendario: [{ fecha: "2025-12-24", prendas: [1, 2] }] }), "GET /api/prendas": PRENDAS });
  abrir("/resumen");
  await userEvent.selectOptions(await screen.findByLabelText("Periodo"), "2025");
  await waitFor(() => expect(pedidas.some((p) => p.ruta === "/api/resumen?anio=2025")).toBe(true));
  expect(screen.queryByText("Sin salir en dos meses")).toBeNull();
  expect(screen.queryByText("Lo que te cuesta cada uso")).toBeNull();
});
