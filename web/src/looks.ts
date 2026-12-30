/** «Cópiame este look» y «Tu año en ropa»: tipos y consultas. Los nombres son los del servidor. */
import { useQuery } from "@tanstack/react-query";
import { pedir, type Mirada } from "./api";
import type { Zona } from "./componentes/Conjunto";

export type Nivel = "igual" | "parecida" | "falta" | "otra_casa" | "no_se_ve";
export interface Opcion { prenda_id: number; diferencias: string[]; casa: string | null }
export interface VistaLook { tipo: string; tono: string; corte: string | null; caja: [number, number, number, number] | null }
export interface Pieza { zona: Zona; nivel: Nivel; vista: VistaLook | null; prenda_id: number | null; diferencias: string[]; nota: string | null; opciones: Opcion[] }
export interface Extra { tipo: string; tono: string; debajo: boolean; prenda_id: number | null }
export interface Look {
  id: number; foto_id: number; enlace: string | null; titulo: string | null; creado: string; procesado: boolean; aviso: string | null; agotado: boolean; trabajo_id: number | null;
  aviso_personas: string | null; frase: string; prendas: number[]; falta: string[]; piezas: Pieza[]; extras: Extra[]; avisos: Mirada["avisos"];
}

export interface Uso { prenda_id: number; dias: number }
export interface Coste { prenda_id: number; precio: number; usos: number; por_uso: number; de_antes: number }
export interface Familia { nombre: string; prendas: number[]; usos: number }
export interface DiaVestido { fecha: string; prendas: number[] }
export interface Resumen {
  desde: string; hasta: string; anios: number[]; primer_dia: string | null; dias: number; usadas: number; total: number; calendario: DiaVestido[]; mas_puestas: Uso[];
  olvidadas: { prenda_id: number; ultimo_uso: string | null }[] | null; familias: Familia[]; contraste: string | null; coste: Coste[]; con_precio_sin_usos: number; sin_precio: number[];
}

const mirando = (l: Look) => !l.procesado && !l.agotado;
export const useLooks = () => useQuery({ queryKey: ["looks"], queryFn: () => pedir<Look[]>("/api/looks"), refetchInterval: (q) => (q.state.data?.some(mirando) ? 4000 : false) });
export const useLook = (id: number) => useQuery({ queryKey: ["look", id], queryFn: () => pedir<Look>(`/api/looks/${id}`), refetchInterval: (q) => (q.state.data && mirando(q.state.data) ? 2500 : false) });
export const useResumen = (anio?: number) => useQuery({ queryKey: ["resumen", anio ?? null], queryFn: () => pedir<Resumen>(`/api/resumen${anio ? `?anio=${anio}` : ""}`), placeholderData: (antes) => antes });

export const llamar = (v: { tipo: string; tono: string }) => (!v.tono ? v.tipo : v.tono.startsWith(v.tipo) ? v.tono : `${v.tipo} en ${v.tono}`);

/** Por qué no está listo todavía, dicho para quien espera. */
export const esperaDe = (l: Look) => l.agotado ? "No he podido mirarla." : !l.aviso ? "Mirando la ropa…" : /cupo/i.test(l.aviso) ? "La IA no tiene cupo ahora. Lo vuelvo a intentar cada hora." : "Ha fallado. Lo vuelvo a intentar en unos minutos.";

/** «59,99», «59.99 €» o «1.200,50». Null si no es un precio. */
export function leerPrecio(texto: string): number | null {
  const t = texto.replace(/[€\s]/g, "");
  const n = Number(t.includes(",") ? t.replaceAll(".", "").replace(",", ".") : t);
  return /^[\d.,]+$/.test(t) && Number.isFinite(n) ? n : null;
}
export const euros = (n: number) => `${n.toLocaleString("es-ES", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} €`;

/** Un año de días en filas de mes, desde el primero que hay hasta el último. */
export function meses(desde: string, hasta: string): { mes: string; dias: string[] }[] {
  const r: { mes: string; dias: string[] }[] = [];
  let [a, m] = desde.split("-").map(Number);
  const fin = hasta.slice(0, 7);
  for (let mes = desde.slice(0, 7); mes <= fin; mes = `${a}-${String(m).padStart(2, "0")}`) {
    r.push({ mes, dias: Array.from({ length: new Date(a, m, 0).getDate() }, (_, i) => `${mes}-${String(i + 1).padStart(2, "0")}`) });
    if (++m > 12) { m = 1; a++; }
  }
  return r;
}
