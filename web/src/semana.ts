/** La semana con su tiempo y la maleta: tipos y consultas. Los nombres son los del servidor. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { pedir, type Outfit, type Papel } from "./api";
import { deISO, haceDias, hoy, mayuscula, useRefrescar } from "./datos";

export type Cielo = "sol" | "nubes" | "niebla" | "lluvia" | "nieve" | "tormenta";
export interface Tiempo { maxima: number; minima: number; cielo: Cielo; prob: number | null; llueve: boolean }
export interface DiaSemana {
  fecha: string; estado: "puesto" | "por_confirmar" | "plan" | "propuesta" | "nada"; outfit_id: number | null; prendas: number[]; titulo: string | null; motivo: string | null; avisos: string[];
  casa: string | null; ciudad: string | null; ropa: number[]; tiempo: Tiempo | null;
}
export interface EstadoTiempo { estado: "bien" | "pendiente" | "fallo" | "sin_ciudad"; pedir: boolean }
export interface Viaje { nombre: string; ida: string; vuelta: string; estado: "preparando" | "alli"; total: number; dentro: number }
export interface Semana {
  hoy: string; casa: string | null; ciudad: string | null; tiempo: EstadoTiempo; dias: DiaSemana[]; falta: Papel[]; sin_confirmar: { fecha: string; prendas: number[] }[]; viaje: Viaje | null;
}
export interface Maleta {
  id: number; casa: string | null; desde: string | null; nombre: string; ciudad: string | null; ida: string; vuelta: string; estado: "preparando" | "alli"; prendas: number[]; marcadas: number[]; alli: number[];
  outfits: number; dias: DiaSemana[]; tiempo: EstadoTiempo | null;
}
export interface Ciudad { nombre: string; detalle: string; lat: number; lon: number }

export const FALTA: Record<string, string> = { capa: "un abrigo", arriba: "algo de arriba", abajo: "un pantalón", calzado: "calzado" };
const fecha = (iso: string, op: Intl.DateTimeFormatOptions) => deISO(iso).toLocaleDateString("es-ES", op).replace(/[.,]/g, "");
/** «Mañana», «Vie 1» */
export const diaBreve = (iso: string) => (iso === hoy() ? "Hoy" : iso === haceDias(-1) ? "Mañana" : mayuscula(fecha(iso, { weekday: "short", day: "numeric" })));
/** «el viernes 1» */
export const elDia = (iso: string) => (iso === hoy() ? "hoy" : iso === haceDias(-1) ? "mañana" : iso === haceDias(1) ? "ayer" : `el ${fecha(iso, { weekday: "long", day: "numeric" })}`);
export const deFechaAFecha = (a: string, b: string) => { const f = (x: string) => fecha(x, { day: "numeric", month: "short" }); return a === b ? f(a) : `${f(a)} – ${f(b)}`; };
export const cuantosDias = (a: string, b: string) => Math.round((deISO(b).getTime() - deISO(a).getTime()) / 86_400_000) + 1;
export const cuantas = (n: number, una: string, varias: string) => `${n} ${n === 1 ? una : varias}`;

/** El tiempo se pide aparte: la pantalla ya está puesta y se retoca cuando llega. */
function usePedirTiempo(hacenFalta: boolean | undefined) {
  const cliente = useQueryClient();
  const pedido = useRef(false);
  useEffect(() => {
    if (!hacenFalta) { pedido.current = false; return; }
    if (pedido.current) return;
    pedido.current = true;
    void pedir("/api/semana/tiempo", { method: "POST" }).then(() => Promise.all(["semana", "maleta"].map((k) => cliente.invalidateQueries({ queryKey: [k] }))), () => {});
  }, [hacenFalta]);
}

export function useSemana() {
  const q = useQuery({ queryKey: ["semana"], queryFn: () => pedir<Semana>("/api/semana") });
  usePedirTiempo(q.data?.tiempo.pedir);
  return q;
}
export function useMaleta(activa = true) {
  const q = useQuery({ queryKey: ["maleta"], enabled: activa, queryFn: () => pedir<Maleta | null>("/api/maleta") });
  usePedirTiempo(q.data?.tiempo?.pedir);
  return q;
}
/** Un día de la semana o, si cae más lejos, del viaje. */
export function useDiaDe(iso: string | undefined) {
  const semana = useSemana();
  const cerca = semana.data?.dias.find((d) => d.fecha === iso);
  const maleta = useMaleta(!!iso && !!semana.data && !cerca);
  return { dia: cerca ?? maleta.data?.dias.find((d) => d.fecha === iso), error: semana.error ?? maleta.error, cargando: semana.isPending || (!!iso && !cerca && maleta.isPending) };
}

export const useCiudades = () => useQuery({ queryKey: ["ciudades"], queryFn: () => pedir<Record<string, string | null>>("/api/casas/ciudades"), staleTime: 60_000 });
export function usePonerCiudad(alPoner?: () => void) {
  const cliente = useQueryClient();
  const refrescar = useRefrescar();
  return useMutation({
    mutationFn: ({ casa, ciudad: { nombre, lat, lon } }: { casa: string; ciudad: Ciudad }) => pedir<Record<string, string | null>>(`/api/casas/${encodeURIComponent(casa)}/ciudad`, { method: "PUT", json: { nombre, lat, lon } }),
    onSuccess: async (c) => { cliente.setQueryData(["ciudades"], c); await refrescar(); alPoner?.(); },
  });
}

/** Apuntar lo puesto, dejar fijado un día o soltarlo. */
export function useApuntar() {
  const refrescar = useRefrescar();
  return useMutation({ mutationFn: (d: { fecha: string; prendas: number[] }) => pedir<Outfit>("/api/dias", { json: { prendas: d.prendas, fecha: d.fecha } }), onSuccess: refrescar });
}
export function useFijar() {
  const refrescar = useRefrescar();
  return useMutation({ mutationFn: (d: { fecha: string; prendas: number[] | null }) => pedir(`/api/semana/${d.fecha}`, d.prendas ? { method: "PUT", json: { prendas: d.prendas } } : { method: "DELETE" }), onSuccess: refrescar });
}
