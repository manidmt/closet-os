import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";
import { haceDias, hoy } from "../datos";
import { abrir, outfit, prenda, respuesta, servidor } from "../prueba/util";
import { encolarFoto } from "../subidas";

beforeEach(() => new Promise<void>((si) => { const r = indexedDB.deleteDatabase("closet"); r.onsuccess = () => si(); }));
const foto = () => new File(["jpg"], "hoy.jpg", { type: "image/jpeg" });

test("foto de hoy, los siete días y lo que falta por confirmar", async () => {
  servidor({
    "GET /api/prendas": [prenda(1, { nombre: "Balloon", tono_hex: "#463f33" }), prenda(2, { nombre: "Nueva", estado: "borrador" })],
    "GET /api/dias": [outfit(1, { estado: "puesto", fecha: haceDias(2), prendas: [1] }), outfit(2, { fecha: haceDias(1), detecciones: [
      { id: 1, vista: { tipo: "chino", papel: "abajo", tono: "negro", corte: null, visibilidad: "visible", caja: null }, candidatas: [], propuesta_id: 1, otro_color_de: null, marcada: true }] })],
  });
  abrir("/");
  expect(screen.queryByLabelText("Foto de hoy") ?? (await screen.findByLabelText("Foto de hoy"))).toHaveAttribute("type", "file");
  expect(await screen.findByLabelText(/: Balloon$/)).toHaveAttribute("href", "/dia/1");
  expect(screen.getAllByLabelText(/: (sin apuntar|por confirmar|Balloon)$/)).toHaveLength(7);
  expect(screen.getByRole("link", { name: /está por confirmar.*1 reconocida, 0 por decidir.*Revisar/ })).toHaveAttribute("href", "/dia/2");
  expect(screen.getByRole("link", { name: /Nueva/ })).toHaveAttribute("href", "/alta?prenda=2");
});

test("con la IA aplazada se puede elegir a mano", async () => {
  servidor({ "GET /api/dias": [outfit(3, { fecha: hoy(), procesado: false, aviso: "Cupo de IA agotado" })], "GET /api/dias/3": outfit(3, { procesado: false, aviso: "Cupo de IA agotado" }), "GET /api/prendas": [prenda(1, { nombre: "Balloon" })] });
  abrir("/");
  await userEvent.click(await screen.findByRole("link", { name: /Elegir a mano/ }));
  expect(await screen.findByRole("button", { name: "Añadir prenda" })).toBeVisible();
});

test("con la sesión caducada pide volver a entrar y conserva la foto", async () => {
  servidor({ "POST /api/dias/foto": () => respuesta({}, 401) });
  await encolarFoto(foto(), "dia");
  abrir("/");
  expect(await screen.findByText(/Vuelve a entrar para enviar 1 foto/)).toBeVisible();
});

test("al enviar la foto abre ese día", async () => {
  servidor({ "POST /api/dias/foto": outfit(5, { procesado: false }), "GET /api/dias/5": outfit(5, { procesado: false }) });
  const router = abrir("/");
  await userEvent.upload(await screen.findByLabelText("Foto de hoy"), foto());
  await waitFor(() => expect(router.state.location.pathname).toBe("/dia/5"));
  expect(await screen.findByText("Reconociendo la ropa")).toBeVisible();
});
