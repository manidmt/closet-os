import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { abrir, detalle, prenda, respuesta, servidor } from "../prueba/util";

test("la rejilla enseña la prenda entera, su tono y ninguna marca encima", async () => {
  const lista = [prenda(1, { nombre: "Balloon", foto_id: 5, foto_procedencia: "ia", tono_hex: "#463f33" }), prenda(2, { nombre: "Polo", foto_id: 6, foto_procedencia: "tienda" })];
  servidor({ "GET /api/prendas": (_: unknown, u: URL) => (u.searchParams.has("estado") ? [] : lista) });
  abrir("/armario");
  const balloon = await screen.findByRole("link", { name: /Balloon/ });
  expect(within(balloon).getByRole("img")).toHaveClass("object-contain");
  expect(within(balloon).queryByText(/IA/)).toBeNull();
  expect(within(balloon).getByRole("img")).toHaveAttribute("src", "/api/fotos/5/recorte?v=2&lado=640");   // sin fondo: todas sobre el mismo
  expect(balloon.querySelector("[style*='background']")).toHaveStyle({ background: "#463f33" });
});

test("los filtros piden al servidor y quedan en la dirección", async () => {
  const pedidas = servidor({});
  const router = abrir("/armario");
  await userEvent.click(await screen.findByRole("button", { name: "Abajo" }));
  await userEvent.click(screen.getByRole("button", { name: "Más filtros" }));
  await screen.findByRole("option", { name: "Madrid" });
  await userEvent.selectOptions(screen.getByLabelText("Casa"), "Madrid");
  await waitFor(() => expect(pedidas.some((p) => { const q = new URLSearchParams(p.ruta.split("?")[1]); return p.ruta.startsWith("/api/prendas?") && q.get("casa") === "Madrid" && q.get("papel") === "abajo"; })).toBe(true));
  expect(router.state.location.search).toEqual({ casa: "Madrid", papel: "abajo" });
});

test("buscar una referencia con barras funciona", async () => {
  const pedidas = servidor({});
  const router = abrir("/armario");
  await userEvent.type(await screen.findByLabelText("Buscar"), "4860/106");
  await waitFor(() => expect(router.state.location.search).toEqual({ texto: "4860/106" }));
  await waitFor(() => expect(pedidas.at(-1)!.ruta).toBe("/api/prendas?texto=4860%2F106"));
});

test("la sesión caducada se explica", async () => {
  servidor({ "GET /api/prendas": () => respuesta({}, 401) });
  abrir("/armario");
  expect(await screen.findByRole("button", { name: "Volver a entrar" })).toBeVisible();
});

test("editar envía solo lo que cambia", async () => {
  const p = detalle(3, { nombre: "Polo", corte: "slim", talla: "L", estilos: ["old money"], temporadas: ["verano"] });
  const pedidas = servidor({ "GET /api/prendas/3": p, "PATCH /api/prendas/3": p });
  abrir("/prenda/3");
  await userEvent.click(await screen.findByRole("button", { name: "Editar" }));
  await screen.findByRole("option", { name: "boxy" });
  await userEvent.selectOptions(screen.getByLabelText("Corte"), "boxy");
  await userEvent.type(screen.getByLabelText("Nombre"), "s");
  await userEvent.type(screen.getByLabelText("Nombre"), "{Backspace}");
  await userEvent.click(screen.getByRole("button", { name: "otoño" }));
  await userEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
  await waitFor(() => expect(pedidas.find((x) => x.metodo === "PATCH")?.cuerpo).toEqual({ corte: "boxy", temporadas: ["verano", "otoño"] }));
});

test("comparar fotos no cambia nada hasta elegir", async () => {
  const p = detalle(4, { foto_id: 10, foto_procedencia: "tienda", fotos: [{ id: 10, clase: "plano", procedencia: "tienda" }, { id: 11, clase: "plano", procedencia: "ia" }] });
  const pedidas = servidor({ "GET /api/prendas/4": p, "POST /api/prendas/4/foto-principal": p });
  abrir("/prenda/4");
  expect(await screen.findByRole("button", { name: /De la tienda/ })).toHaveAttribute("aria-pressed", "true");
  await userEvent.click(screen.getByRole("button", { name: /Hecha con IA/ }));
  expect(pedidas.filter((x) => x.metodo === "POST")).toHaveLength(0);
  await userEvent.click(screen.getByRole("button", { name: "Usar esta en el armario" }));
  await waitFor(() => expect(pedidas.find((x) => x.metodo === "POST")?.cuerpo).toEqual({ foto_id: 11 }));
});
