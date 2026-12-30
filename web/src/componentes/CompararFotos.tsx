import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { pedir, urlFoto, type Foto, type PrendaDetalle, type Trabajo } from "../api";
import { useRefrescar } from "../datos";
import { Aviso } from "./piezas";

const DE: Record<string, string> = { tienda: "De la tienda", mia: "Tuya", ia: "Hecha con IA" };

/** Todas las fotos de la prenda, lado a lado. Tocar una solo la señala: la principal no cambia hasta pulsar el botón. */
export function CompararFotos({ prenda }: { prenda: PrendaDetalle }) {
  const refrescar = useRefrescar();
  const [vista, setVista] = useState<number | null>(null);
  const [pedida, setPedida] = useState<{ trabajo: number; habia: number } | null>(null);
  const fotos = prenda.fotos.filter((f) => f.clase !== "etiqueta" && f.clase !== "tejido");
  const deIA = fotos.filter((f) => f.procedencia === "ia").length;
  const haciendose = !!pedida && deIA <= pedida.habia;
  const { data: trabajo } = useQuery({
    queryKey: ["trabajo", pedida?.trabajo], enabled: haciendose, refetchInterval: 4000,
    queryFn: async () => { const t = (await pedir<Trabajo[]>("/api/trabajos")).find((x) => x.id === pedida!.trabajo) ?? null; if (!t) await refrescar(); return t; },
  });
  const pedirla = useMutation({ mutationFn: () => pedir<{ trabajo_id: number }>(`/api/prendas/${prenda.id}/plano`, { method: "POST" }), onSuccess: (r) => setPedida({ trabajo: r.trabajo_id, habia: deIA }) });
  const usar = useMutation({ mutationFn: (foto_id: number) => pedir(`/api/prendas/${prenda.id}/foto-principal`, { json: { foto_id } }), onSuccess: async () => { await refrescar(); setVista(null); } });
  const real = fotos.some((f) => f.procedencia !== "ia");
  const elegida = vista ?? prenda.foto_id;
  if (!real) return null;
  const pie = (f: Foto) => (f.id === prenda.foto_id ? "La que se ve en el armario" : f.procedencia === "ia" ? "Ojo: puede cambiar el corte" : "");
  return (
    <section className="linea">
      <h2>{deIA ? "Compara antes de elegir" : "Fotos"}</h2>
      <div className="grid grid-cols-2 gap-2.5 xl:grid-cols-3">{fotos.map((f) => (
        <button key={f.id} className="opcion" aria-pressed={f.id === elegida} onClick={() => setVista(f.id)}>
          <img src={urlFoto(f.id)} alt="" className={`mx-auto mb-1.5 h-[190px] object-contain ${f.procedencia === "mia" ? "" : "fundida"}`} />{DE[f.procedencia]}<br /><span className="text-xs text-suave">{pie(f)}</span>
        </button>))}</div>
      {vista && vista !== prenda.foto_id && <button className="boton" disabled={usar.isPending} onClick={() => usar.mutate(vista)}>Usar esta en el armario</button>}
      {haciendose ? <p className="dato" role="status">{trabajo?.error ? `No ha salido: ${trabajo.error}` : "Haciendo la foto, tarda cerca de un minuto. Puedes salir de aquí."}</p>
        : <button className="sec self-start" disabled={pedirla.isPending} onClick={() => pedirla.mutate()}>{deIA ? "Hacer otra con IA" : "Hacer una en plano con IA"}</button>}
      <Aviso error={pedirla.error ?? usar.error} />
    </section>);
}
