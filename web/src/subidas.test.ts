import { beforeEach, expect, test } from "vitest";
import { outfit, respuesta, servidor } from "./prueba/util";
import { descartar, encolarFoto, mirarCola, vaciarCola } from "./subidas";

const foto = () => new File(["jpg"], "hoy.jpg", { type: "image/jpeg" });
beforeEach(() => new Promise<void>((si) => { const r = indexedDB.deleteDatabase("closet"); r.onsuccess = () => si(); }));

test("sin conexión se queda guardada, y al volver sale una vez con la misma clave", async () => {
  let hayRed = false;
  const pedidas = servidor({ "POST /api/dias/foto": () => { if (!hayRed) throw new TypeError("Failed to fetch"); return outfit(1); } });
  const clave = await encolarFoto(foto(), "dia");
  expect(await vaciarCola()).toMatchObject({ pendientes: 1, motivo: "conexion", hechas: {} });
  hayRed = true;
  const [a, b] = await Promise.all([vaciarCola(), vaciarCola()]);
  expect(a.hechas[clave]).toMatchObject({ id: 1 });
  expect(b.hechas).toEqual({});
  expect(pedidas.map((p) => p.cuerpo.clave)).toEqual([clave, clave]);
  expect(await mirarCola()).toMatchObject({ pendientes: 0 });
});

test("con la sesión caducada no se pierde", async () => {
  servidor({ "POST /api/dias/foto": () => respuesta({}, 401) });
  await encolarFoto(foto(), "dia");
  expect(await vaciarCola()).toMatchObject({ pendientes: 1, motivo: "sesion" });
});

test("un fallo del servidor no la borra", async () => {
  servidor({ "POST /api/dias/foto": () => respuesta({}, 500) });
  await encolarFoto(foto(), "dia");
  expect(await vaciarCola()).toMatchObject({ pendientes: 1, motivo: "conexion" });
});

test("una foto que el servidor rechaza no atasca a las demás, y se puede quitar", async () => {
  servidor({ "POST /api/dias/foto": (c: { foto: File }) => (c.foto.name === "mala.txt" ? respuesta({ detail: "Eso no es una foto" }, 422) : outfit(2)) });
  const mala = await encolarFoto(new File(["x"], "mala.txt"), "dia");
  const buena = await encolarFoto(foto(), "dia");
  const cola = await vaciarCola();
  expect(cola).toMatchObject({ pendientes: 0, rechazadas: [{ clave: mala, motivo: "Eso no es una foto" }] });
  expect(cola.hechas[buena]).toBeTruthy();
  await descartar(mala);
  expect((await mirarCola()).rechazadas).toEqual([]);
});

test("las altas llevan su modo", async () => {
  const pedidas = servidor({ "POST /api/altas/foto": {} });
  await encolarFoto(foto(), "alta", { modo: "etiqueta", prenda_id: "4" });
  await vaciarCola();
  expect(pedidas[0].cuerpo).toMatchObject({ modo: "etiqueta", prenda_id: "4" });
});

test("la foto de algo que aún no se tiene va a compras, no al alta", async () => {
  const pedidas = servidor({ "POST /api/compras/foto": { prenda: null } });
  await encolarFoto(foto(), "compra", { modo: "captura" });
  expect(await vaciarCola()).toMatchObject({ pendientes: 0 });
  expect(pedidas).toMatchObject([{ ruta: "/api/compras/foto", cuerpo: { modo: "captura" } }]);
});
