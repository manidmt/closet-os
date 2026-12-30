/** Un outfit como dibujo: qué prenda va en cada sitio y cómo se coloca. */
import { urlRecorte, type Papel, type Prenda } from "../api";
import { Silueta } from "./Silueta";

export type Zona = Exclude<Papel, "accesorio">;
export type Puesto = Record<Zona, number | null>;
export type Mapa = Map<number, Prenda>;


export const ZONAS: [Zona, string, string][] = [["capa", "Abrigo", "flex-[30]"], ["arriba", "Arriba", "flex-[29]"], ["abajo", "Abajo", "flex-[34]"], ["calzado", "Calzado", "flex-[15]"]];
const DEBAJO = ["camiseta", "camiseta de tirantes", "camisa", "polo"];
export const aTexto = (ids: number[]) => ids.join("-");
export const deTexto = (p?: string) => (p ? p.split("-").map(Number) : []);

/** Una prenda por zona. Si un día llevaba dos arriba, la que se veía: la de fuera. */
export function repartir(ids: number[], mapa: Mapa): Puesto {
  const de = (z: Zona) => ids.map((i) => mapa.get(i)).filter((p): p is Prenda => p?.papel === z).sort((a, b) => Number(DEBAJO.includes(a.tipo ?? "")) - Number(DEBAJO.includes(b.tipo ?? "")))[0]?.id ?? null;
  return { capa: de("capa"), arriba: de("arriba"), abajo: de("abajo"), calzado: de("calzado") };
}
export const listaDe = (p: Puesto) => ZONAS.map(([z]) => p[z]).filter((i): i is number => i !== null);

/** Las prendas de un outfit, colocadas como sobre la cama. */
export function Conjunto({ ids, mapa }: { ids: number[]; mapa: Mapa }) {
  const p = repartir(ids, mapa);
  const sitios: Record<Zona, string> = p.capa
    ? { capa: "left-0 top-0 h-[58%] w-[54%]", arriba: "right-0 top-[3%] h-[44%] w-[50%]", abajo: "right-[3%] bottom-0 h-[54%] w-[44%]", calzado: "left-[4%] bottom-[3%] h-[25%] w-[42%]" }
    : { capa: "", arriba: "left-0 top-0 h-[54%] w-[66%]", abajo: "right-0 bottom-0 h-[64%] w-[46%]", calzado: "left-[4%] bottom-[4%] h-[26%] w-[44%]" };
  return <span className="relative block aspect-[4/5] w-full">{(["abajo", "arriba", "capa", "calzado"] as Zona[]).map((z) => {
    const x = p[z] !== null && mapa.get(p[z]);
    if (!x) return null;
    return x.foto_outfit_id ? <img key={z} src={urlRecorte(x.foto_outfit_id)} alt={x.nombre ?? ""} loading="lazy" className={`recortada absolute object-contain ${sitios[z]}`} /> : <Silueta key={z} p={x} className={`absolute ${sitios[z]}`} />;
  })}</span>;
}
