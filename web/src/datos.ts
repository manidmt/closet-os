/** Consultas compartidas entre pantallas. */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { consulta, pedir, type Casas, type Mirada, type Outfit, type Prenda, type PrendaDetalle, type Sugerencias, type Vocabulario } from "./api";
import { bajarFotosDeTienda, haFallado } from "./fotosTienda";

export const hoy = () => aISO(new Date());
export const aISO = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const deISO = (s: string) => new Date(`${s}T12:00:00`);
export const haceDias = (n: number, desde = new Date()) => aISO(new Date(desde.getFullYear(), desde.getMonth(), desde.getDate() - n));
export const mayuscula = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const decir = (op: Intl.DateTimeFormatOptions) => (iso: string) => mayuscula(deISO(iso).toLocaleDateString("es-ES", op).replace(",", ""));
export const diaLargo = decir({ weekday: "long", day: "numeric" });
export const diaCorto = decir({ day: "numeric", month: "short", year: "numeric" });
export const inicial = (iso: string) => "DLMXJVS"[deISO(iso).getDay()];

export const useVocabulario = () => useQuery({ queryKey: ["vocabulario"], queryFn: () => pedir<Vocabulario>("/api/vocabulario"), staleTime: Infinity });
export const useCasas = () => useQuery({ queryKey: ["casas"], queryFn: () => pedir<Casas>("/api/casas"), staleTime: 60_000 });
export const usePrendas = (filtros: Record<string, string | undefined> = {}) =>
  useQuery({ queryKey: ["prendas", consulta(filtros)], queryFn: () => pedir<Prenda[]>(`/api/prendas${consulta(filtros)}`), placeholderData: (antes) => antes });
export const useDias = (desde: string, hasta: string) => useQuery({
  queryKey: ["dias", desde, hasta], queryFn: () => pedir<Outfit[]>(`/api/dias?desde=${desde}&hasta=${hasta}`),
  refetchInterval: (q) => (q.state.data?.some((o) => !o.procesado && !o.aviso) ? 4000 : false),
});
export const useDia = (id: number) => useQuery({
  queryKey: ["dia", id], queryFn: () => pedir<Outfit>(`/api/dias/${id}`), refetchInterval: (q) => (q.state.data && !q.state.data.procesado && q.state.data.estado === "por_confirmar" ? 2500 : false),
});
export const usePrenda = (id: number, vigilar = false) => useQuery({
  queryKey: ["prenda", id], queryFn: () => pedir<PrendaDetalle>(`/api/prendas/${id}`), refetchInterval: (q) => (vigilar || q.state.data?.siguiente === "esperar" ? 2500 : false),
});

export const useSugerencias = () => useQuery({ queryKey: ["sugerencias"], queryFn: () => pedir<Sugerencias>("/api/sugerencias"), refetchInterval: (q) => (q.state.data?.pensando ? 4000 : false) });
export const useMirada = (ids: number[]) => useQuery({ queryKey: ["mirada", ids], enabled: ids.length > 0, queryFn: () => pedir<Mirada>(`/api/outfits/mirar?${ids.map((i) => `prenda=${i}`).join("&")}`) });

/** Tras cualquier cambio en prendas o días, que todo lo que los enseñe se refresque. */
export function useRefrescar() {
  const cliente = useQueryClient();
  return () => Promise.all(["prendas", "prenda", "dias", "dia", "equivalentes", "sugerencias", "mirada", "semana", "maleta", "looks", "look", "resumen", "compras", "estilos"].map((k) => cliente.invalidateQueries({ queryKey: [k] })));
}

/** Trae las fotos que la tienda solo da al navegador. Devuelve si la tienda se ha negado. */
export function useTraerFotos(p?: PrendaDetalle) {
  const refrescar = useRefrescar();
  const [fallo, setFallo] = useState(false);
  useEffect(() => {
    if (p?.siguiente !== "bajar_fotos") return;
    if (haFallado(p)) return setFallo(true);
    let vivo = true;
    bajarFotosDeTienda(p).catch(() => 0).then(async (n) => { if (!vivo) return; if (n) await refrescar(); if (haFallado(p)) setFallo(true); });
    return () => { vivo = false; };
  }, [p?.siguiente, p?.fotos_pendientes.length]);
  return fallo;
}

/** Con la app abierta, baja en segundo plano las fotos que la tienda no da al servidor. */
export function useFotosPendientes() {
  const { data } = usePrendas({ estado: "todas" });
  const refrescar = useRefrescar();
  useEffect(() => {
    let vivo = true;
    void (async () => {
      for (const p of data ?? []) {
        if (!vivo) return;
        if (!p.fotos_pendientes.length || p.estado === "archivada" || haFallado(p)) continue;
        if (await bajarFotosDeTienda(p).catch(() => 0)) await refrescar();
      }
    })();
    return () => { vivo = false; };
  }, [data]);
}
