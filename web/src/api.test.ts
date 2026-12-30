import { expect, test, vi } from "vitest";
import { pedir, Rechazo, SesionCaducada } from "./api";
import { respuesta } from "./prueba/util";

const contesta = (r: unknown) => vi.stubGlobal("fetch", vi.fn(async () => r));

test.each([[respuesta({}, 401)], [respuesta({}, 403)], [{ type: "opaqueredirect", status: 0, ok: false }]])("sesión caducada se distingue", async (r) => {
  contesta(r);
  await expect(pedir("/api/prendas")).rejects.toBeInstanceOf(SesionCaducada);
});

test("un rechazo trae el motivo del servidor", async () => {
  contesta(respuesta({ detail: "corte: «skinny» no vale" }, 422));
  await expect(pedir("/api/prendas/1")).rejects.toThrow(new Rechazo("corte: «skinny» no vale", 422));
});

test("un fallo del servidor no es un rechazo", async () => {
  contesta(respuesta({}, 502));
  await expect(pedir("/api/prendas")).rejects.not.toBeInstanceOf(Rechazo);
});
