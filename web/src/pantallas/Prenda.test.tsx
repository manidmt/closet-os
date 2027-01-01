import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { abrir, detalle, servidor } from "../prueba/util";

const FOTO = { id: 5, clase: "puesta", procedencia: "tienda" } as const;

test("se puede pegar una foto copiada de cualquier web", async () => {
  const pedidas = servidor({ "GET /api/prendas/6": detalle(6, { foto_id: 5, fotos: [FOTO] }), "POST /api/prendas/6/foto-tienda": {} });
  const persona = userEvent.setup();
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { read: vi.fn().mockResolvedValue([{ types: ["image/png"], getType: async () => new Blob(["x"], { type: "image/png" }) }]) } });
  abrir("/prenda/6");
  await persona.click(await screen.findByRole("button", { name: "Pegar foto" }));
  await waitFor(() => expect(pedidas.some((p) => p.metodo === "POST")).toBe(true));
  expect(pedidas.find((p) => p.metodo === "POST")!.cuerpo).not.toHaveProperty("url");
});

test("busca más fotos en la tienda y dice si no hay", async () => {
  const pedidas = servidor({ "GET /api/prendas/6": detalle(6, { marca: "Mango", referencia: "17086721", foto_id: 5, fotos: [FOTO] }), "POST /api/prendas/6/mas-fotos": { trabajo_id: 40 }, "GET /api/trabajos": [] });
  abrir("/prenda/6");
  await userEvent.click(await screen.findByRole("button", { name: "Buscar más fotos en Mango" }));
  expect(await screen.findByText("No hay más que las que ya tienes.")).toBeVisible();
  expect(pedidas.filter((p) => p.metodo === "POST")).toHaveLength(1);
});

test("sin referencia no ofrece buscar", async () => {
  servidor({ "GET /api/prendas/6": detalle(6, { marca: "Mango" }) });
  abrir("/prenda/6");
  expect(await screen.findByRole("button", { name: "Pegar foto" })).toBeVisible();
  expect(screen.queryByRole("button", { name: /Buscar más fotos/ })).toBeNull();
});

test("si la foto es de IA lo dice la ficha, no la foto", async () => {
  servidor({ "GET /api/prendas/4": detalle(4, { nombre: "Vaquero", foto_id: 11, foto_procedencia: "ia", fotos: [{ id: 11, clase: "plano", procedencia: "ia" }] }) });
  abrir("/prenda/4");
  expect((await screen.findByText("Hecha con IA")).closest("dl")).not.toBeNull();
  expect(screen.getByRole("img", { name: "Vaquero" })).toHaveAttribute("src", "/api/fotos/11/recorte?v=2&lado=1280");
});
