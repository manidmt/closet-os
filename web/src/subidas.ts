/** Cola de fotos: se guardan en el dispositivo antes de enviarlas y solo se borran cuando el servidor las tiene. */
import { useQuery } from "@tanstack/react-query";
import { pedir, Rechazo, SesionCaducada } from "./api";

type Destino = "dia" | "alta" | "look" | "compra";
interface EnCola { clave: string; destino: Destino; datos: ArrayBuffer; tipo: string; nombre: string; extra: Record<string, string>; creada: number; rechazo?: string }
export interface Pendientes {
  pendientes: number;
  rechazadas: { clave: string; motivo: string }[];
  motivo: "sesion" | "conexion" | null;
  hechas: Record<string, unknown>;
  rechazos: Record<string, string>;
}

const RUTAS: Record<Destino, string> = { dia: "/api/dias/foto", alta: "/api/altas/foto", look: "/api/looks/foto", compra: "/api/compras/foto" };
const ALMACEN = "fotos";

function abrir(): Promise<IDBDatabase> {
  return new Promise((si, no) => {
    const r = indexedDB.open("closet", 1);
    r.onupgradeneeded = () => r.result.createObjectStore(ALMACEN, { keyPath: "clave" });
    r.onsuccess = () => si(r.result);
    r.onerror = () => no(new Error("Este navegador no deja guardar la foto"));
  });
}

async function usar<T>(modo: IDBTransactionMode, hacer: (a: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const bd = await abrir();
  try {
    return await new Promise<T>((si, no) => {
      const t = bd.transaction(ALMACEN, modo);
      const r = hacer(t.objectStore(ALMACEN));
      t.oncomplete = () => si(r.result);
      t.onabort = t.onerror = () => no(new Error("No se ha podido guardar la foto en este dispositivo"));
    });
  } finally {
    bd.close();
  }
}

const todas = async () => (await usar<EnCola[]>("readonly", (a) => a.getAll())).sort((a, b) => a.creada - b.creada);

export async function encolarFoto(foto: File, destino: Destino, extra: Record<string, string> = {}): Promise<string> {
  // randomUUID solo existe con https; en local por http hace falta la otra vía
  const clave = crypto.randomUUID?.() ?? Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
  const datos = await new Response(foto).arrayBuffer();
  await usar("readwrite", (a) => a.put({ clave, destino, datos, tipo: foto.type, nombre: foto.name || "foto.jpg", extra, creada: Date.now() } satisfies EnCola));
  return clave;
}

export const descartar = (clave: string) => usar("readwrite", (a) => a.delete(clave));

const resumen = (cola: EnCola[], motivo: Pendientes["motivo"], hechas: Record<string, unknown>): Pendientes => {
  const malas = cola.filter((f) => f.rechazo).map((f) => ({ clave: f.clave, motivo: f.rechazo! }));
  return { pendientes: cola.length - malas.length, rechazadas: malas, motivo, hechas, rechazos: Object.fromEntries(malas.map((m) => [m.clave, m.motivo])) };
};
export const mirarCola = async () => resumen(await todas(), null, {});

let turno: Promise<unknown> = Promise.resolve();

/** Envía lo que haya, de una en una. Las llamadas a la vez esperan su turno, así ninguna foto sale dos veces. */
export function vaciarCola(): Promise<Pendientes> {
  const mia = turno.then(enviar, enviar);
  turno = mia.catch(() => undefined);
  return mia;
}

async function enviar(): Promise<Pendientes> {
  const hechas: Record<string, unknown> = {};
  let motivo: Pendientes["motivo"] = null;
  for (const f of await todas()) {
    if (f.rechazo) continue;
    const cuerpo = new FormData();
    cuerpo.set("clave", f.clave);
    for (const [k, v] of Object.entries(f.extra)) cuerpo.set(k, v);
    cuerpo.set("foto", new Blob([f.datos], { type: f.tipo }), f.nombre);
    try {
      hechas[f.clave] = await pedir(RUTAS[f.destino], { method: "POST", body: cuerpo });
      await descartar(f.clave);
    } catch (e) {
      if (e instanceof Rechazo) {
        await usar("readwrite", (a) => a.put({ ...f, rechazo: e.message }));
        continue;
      }
      motivo = e instanceof SesionCaducada ? "sesion" : "conexion";
      break;
    }
  }
  return resumen(await todas(), motivo, hechas);
}

/** Lo que queda por enviar. Lo refresca la app al abrirse, al recuperar la conexión y al volver a primer plano. */
export const useCola = () => useQuery({ queryKey: ["cola"], queryFn: mirarCola, networkMode: "always", staleTime: Infinity });
