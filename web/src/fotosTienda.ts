/** Hay tiendas que no dan sus fotos al servidor, pero sí a cualquier navegador: las baja esta app y las sube. */
import { pedir, SesionCaducada, type Prenda } from "./api";

/** Las que ya han fallado mientras la app está abierta: a una tienda que dice que no, no se le insiste. */
const fallidas = new Set<string>();
const cerradas = new Set<string>(); // tiendas que no dejan leer ninguna

export const haFallado = (p: Prenda) => p.fotos_pendientes.some(([url]) => fallidas.has(url) || cerradas.has(new URL(url).origin));

const enMarcha = new Map<number, Promise<number>>();

/** Devuelve cuántas ha conseguido. */
export function bajarFotosDeTienda(p: Prenda): Promise<number> {
  const ya = enMarcha.get(p.id);
  if (ya) return ya;
  const tarea = bajar(p).finally(() => enMarcha.delete(p.id));
  enMarcha.set(p.id, tarea);
  return tarea;
}

async function bajar(p: Prenda): Promise<number> {
  let hechas = 0;
  for (const [url] of p.fotos_pendientes) {
    if (fallidas.has(url) || cerradas.has(new URL(url).origin)) continue;
    let foto: Blob;
    try {
      const r = await fetch(url, { credentials: "omit", referrerPolicy: "no-referrer" });
      if (!r.ok) throw new Error(String(r.status));
      foto = await r.blob();
    } catch (e) {
      fallidas.add(url);
      if (e instanceof TypeError && navigator.onLine) cerradas.add(new URL(url).origin);
      continue;
    }
    const cuerpo = new FormData();
    cuerpo.set("url", url);
    cuerpo.set("foto", foto, "tienda.jpg");
    try {
      await pedir(`/api/prendas/${p.id}/foto-tienda`, { method: "POST", body: cuerpo });
      hechas++;
    } catch (e) {
      if (e instanceof SesionCaducada) throw e;
      fallidas.add(url);
    }
  }
  return hechas;
}
