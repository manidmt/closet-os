/** ¿Me lo compro?, qué me falta y los estilos. Los nombres son los del servidor. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { pedir, type Papel, type Prenda } from "./api";

export type Valor = "si" | "depende" | "no" | "pendiente";
export type Nivel = "encaja" | "a medias" | "no";
export type Campo = "tipo" | "tono" | "tejido" | "corte" | "logo";
export type Reglas = Partial<Record<Campo, string[]>>;
export interface Encaje { nivel: Nivel; a_favor: string[]; en_contra: string[]; sin_saber: string[] }
export interface SiFuera { papel: Papel; tienes: number; cada: number; valor: "si" | "no" }
export interface Veredicto {
  valor: Valor; titulo: string; frase: string; motivos: string[]; cada: number | null; abre: number | null;
  pega: { papel: Papel; pegan: number[]; total: number }[];
  no_pega: { id: number; motivo: string }[];
  parecidas: { id: number; casi_igual: boolean; diferencias: string[] }[];
  rescata: number[]; ejemplos: number[][]; estilo: (Encaje & { pauta: string })[]; faltan: string[]; si_fuera: SiFuera[];
}
/** `prenda` no es de nadie: es un básico posible, con número negativo. */
export interface Hueco { prenda: Prenda; zona: string; porque: string; cada: number | null; ejemplos: number[][]; deseadas: number[]; ideas: Idea[]; busqueda: Busqueda }
export type Busqueda = "sin_buscar" | "buscando" | "listo" | "nada" | "fallo";
/** Un producto de una tienda. `plano_id`: versión hecha con IA, solo para los outfits. `sola`: la foto lo enseña sin modelo y sirve para dibujar outfits. `comprobada`: se ha abierto su ficha. */
export interface Idea { id: number; nombre: string; marca: string | null; tienda: string; precio: number | null; enlace: string | null; imagen: string | null; foto_id: number | null; plano_id: number | null; sola: boolean; comprobada: boolean; porque: string; vista: string }
export interface QueFalta { huecos: Hueco[]; servido: SiFuera[]; epocas: string[] }
export interface Pauta { nombre: string; texto: string; si: Reglas; no: Reglas; propuesta: boolean }
export interface MiEstilo { pauta: Pauta; tienes: (Encaje & { id: number })[]; falta: Hueco[] }

export const deCada = (n: number) => (n <= 1 ? "casi todos los días" : `uno de cada ${n} días`);
export const euros = (n: number) => `${n.toLocaleString("es-ES", { minimumFractionDigits: Number.isInteger(n) ? 0 : 2, maximumFractionDigits: 2 })} €`;
export const EN_ZONA: Record<Papel, [string, string]> = {
  abajo: ["un pantalón", "pantalones"], calzado: ["calzado", "pares de calzado"], arriba: ["algo de arriba", "partes de arriba"], capa: ["un abrigo", "abrigos y chaquetas"], accesorio: ["un accesorio", "accesorios"],
};

export const useDeseadas = () => useQuery({ queryKey: ["compras", "deseadas"], queryFn: () => pedir<{ id: number; valor: Valor; titulo: string }[]>("/api/compras") });
/** `version` cambia con los datos de la prenda: así el veredicto se rehace según se va completando. */
export const useVeredicto = (id: number, version: string) => useQuery({ queryKey: ["compras", id, version], queryFn: () => pedir<Veredicto>(`/api/compras/${id}`), placeholderData: (antes) => antes });
const mientrasBusque = (huecos?: Hueco[]) => (huecos?.some((h) => h.busqueda === "buscando") ? 5000 : false);
export const useQueFalta = () => useQuery({ queryKey: ["compras", "huecos"], queryFn: () => pedir<QueFalta>("/api/compras/huecos"), refetchInterval: (q) => mientrasBusque(q.state.data?.huecos) });
export function usePedirIdeas() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: ({ para, otras = false }: { para: string[]; otras?: boolean }) => Promise.all(para.map((x) => pedir("/api/compras/ideas", { json: { para: x, otras } }))),
    onSettled: () => Promise.all([cliente.invalidateQueries({ queryKey: ["compras", "huecos"] }), cliente.invalidateQueries({ queryKey: ["estilos"] })]),
  });
}
export const useEstilos = () => useQuery({ queryKey: ["estilos"], queryFn: () => pedir<Pauta[]>("/api/estilos") });
export const useMiEstilo = (nombre?: string) => useQuery({ queryKey: ["estilos", nombre], enabled: !!nombre, queryFn: () => pedir<MiEstilo>(`/api/estilos/${encodeURIComponent(nombre!)}`), placeholderData: (antes) => antes, refetchInterval: (q) => mientrasBusque(q.state.data?.falta) });
