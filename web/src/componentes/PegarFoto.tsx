import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { pedir, type PrendaDetalle, type Trabajo } from "../api";
import { useRefrescar } from "../datos";
import { Aviso } from "./piezas";

export async function fotoCopiada(): Promise<Blob> {
  let cosas: ClipboardItem[];
  try { cosas = await navigator.clipboard.read(); } catch { throw new Error("El navegador no me ha dejado leer lo copiado. Toca otra vez y acepta Pegar."); }
  for (const c of cosas) {
    const tipo = c.types.find((t) => t.startsWith("image/"));
    if (tipo) return c.getType(tipo);
  }
  throw new Error("No hay ninguna foto copiada. Mantén pulsada la foto y elige Copiar.");
}

/** Pega lo que haya copiado. Con `url`, es esa foto de la ficha; sin ella, una de cualquier web. */
export function PegarFoto({ id, url, texto = "Pegar foto", nombre }: { id: number; url?: string; texto?: string; nombre?: string }) {
  const refrescar = useRefrescar();
  const pegar = useMutation({
    mutationFn: async () => {
      const cuerpo = new FormData();
      if (url) { cuerpo.set("url", url); cuerpo.set("pegada", "true"); }
      cuerpo.set("foto", await fotoCopiada(), "tienda.png");
      await pedir(`/api/prendas/${id}/foto-tienda`, { method: "POST", body: cuerpo });
    },
    onSuccess: refrescar,
  });
  return (
    <div className="flex flex-col gap-2">
      <button className="sec self-start" aria-label={nombre} disabled={pegar.isPending} onClick={() => pegar.mutate()}>{pegar.isPending ? "Guardando…" : texto}</button>
      <Aviso error={pegar.error} />
    </div>);
}

/** Hay tiendas que enseñan sus fotos pero no dejan que otra web las lea: las copia el usuario, una a una. */
export function FotosPorCopiar({ prenda }: { prenda: Pick<PrendaDetalle, "id" | "marca" | "fotos_pendientes"> }) {
  const [vistas, setVistas] = useState<string[]>([]);
  const [rotas, setRotas] = useState<string[]>([]);
  const fotos = prenda.fotos_pendientes.map(([url]) => url);
  if (!fotos.length) return null;
  const hay = fotos.some((url) => vistas.includes(url));
  return (
    <section className={hay ? "linea" : "sr-only"} aria-hidden={!hay}>
      <h2>{fotos.length === 1 ? "Queda 1 foto por copiar" : `Quedan ${fotos.length} fotos por copiar`}</h2>
      <p>{prenda.marca ?? "La tienda"} deja verlas, pero no guardarlas. Mantén pulsada cada foto (o botón derecho), elige Copiar y toca su botón. Empieza por la de la prenda sola, sin modelo: la primera es la que se ve en el armario.</p>
      <ul className="grid grid-cols-2 gap-2.5 xl:grid-cols-3">{fotos.map((url, i) => (
        <li key={url} className="flex flex-col items-center gap-2">
          {rotas.includes(url)
            ? <a href={url} target="_blank" rel="noreferrer" aria-label={`Abrir foto ${i + 1}`} className="dato grid h-[190px] w-full place-items-center border border-dashed border-[#b9bab8] p-2 text-center underline">No se ha cargado. Ábrela aparte</a>
            : <img src={url} alt={`Foto ${i + 1} de la tienda`} referrerPolicy="no-referrer" className="fundida h-[190px] object-contain" onLoad={() => setVistas((v) => [...v, url])} onError={() => setRotas((r) => [...r, url])} />}
          <PegarFoto id={prenda.id} url={url} texto="Pegar" nombre={`Pegar foto ${i + 1}`} />
        </li>))}</ul>
    </section>);
}

const CON_BUSCADOR = ["Zara", "Mango", "Pull&Bear", "Massimo Dutti", "El Corte Inglés"];

/** Vuelve a mirar en la tienda. Lo hace el trabajador: puede tardar un par de minutos. */
export function BuscarMasFotos({ prenda }: { prenda: PrendaDetalle }) {
  const refrescar = useRefrescar();
  const [trabajo, setTrabajo] = useState<number | null>(null);
  const [habia, setHabia] = useState(0);
  const cuantas = prenda.fotos.length + prenda.fotos_pendientes.length;
  const buscar = useMutation({ mutationFn: () => pedir<{ trabajo_id: number }>(`/api/prendas/${prenda.id}/mas-fotos`, { method: "POST" }), onSuccess: (r) => { setHabia(cuantas); setTrabajo(r.trabajo_id); } });
  const { data: enMarcha } = useQuery({
    queryKey: ["trabajo", trabajo], enabled: trabajo !== null, refetchInterval: (q) => (q.state.data === null ? false : 4000),
    queryFn: async () => { const t = (await pedir<Trabajo[]>("/api/trabajos")).find((x) => x.id === trabajo) ?? null; if (!t) await refrescar(); return t; },
  });
  if (!prenda.referencia || !CON_BUSCADOR.includes(prenda.marca ?? "")) return null;
  const buscando = trabajo !== null && enMarcha !== null;
  return <>
    {buscando ? <p className="dato" role="status">{enMarcha?.error ? `De momento no ha salido: ${enMarcha.error}. Se reintentará sola.` : "Buscando más fotos. Puedes salir de aquí."}</p>
      : <button className="sec self-start" disabled={buscar.isPending} onClick={() => buscar.mutate()}>Buscar más fotos en {prenda.marca}</button>}
    {trabajo !== null && enMarcha === null && cuantas <= habia && <p className="dato" role="status">No hay más que las que ya tienes.</p>}
    <Aviso error={buscar.error} />
  </>;
}
