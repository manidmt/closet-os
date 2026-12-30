import { expect, test } from "vitest";
import { bajarFotosDeTienda, haFallado } from "./fotosTienda";
import { prenda, respuesta, servidor } from "./prueba/util";

const zara = (n: number) => `https://static.zara.net/${n}.jpg`;

test("baja cada foto con el navegador y la sube", async () => {
  const pedidas = servidor({ [`GET ${zara(1)}`]: () => new Response(new Blob(["a"])), [`GET ${zara(2)}`]: () => new Response(new Blob(["b"])), "POST /api/prendas/7/foto-tienda": {} });
  const p = prenda(7, { fotos_pendientes: [[zara(1), "plano"], [zara(2), "puesta"]] });
  expect(await bajarFotosDeTienda(p)).toBe(2);
  expect(pedidas.filter((x) => x.metodo === "POST").map((x) => x.cuerpo.url)).toEqual([zara(1), zara(2)]);
  expect(haFallado(p)).toBe(false);
});

test("si la tienda dice que no, no insiste", async () => {
  const pedidas = servidor({ [`GET ${zara(3)}`]: () => respuesta({}, 403) });
  const p = prenda(8, { fotos_pendientes: [[zara(3), "plano"]] });
  expect(await bajarFotosDeTienda(p)).toBe(0);
  expect(await bajarFotosDeTienda(p)).toBe(0);
  expect(pedidas).toHaveLength(1);
  expect(haFallado(p)).toBe(true);
});

test("dos pantallas a la vez no la bajan dos veces", async () => {
  const pedidas = servidor({ [`GET ${zara(4)}`]: () => new Response(new Blob(["a"])), "POST /api/prendas/9/foto-tienda": {} });
  const p = prenda(9, { fotos_pendientes: [[zara(4), "plano"]] });
  await Promise.all([bajarFotosDeTienda(p), bajarFotosDeTienda(p)]);
  expect(pedidas).toHaveLength(2);
});
