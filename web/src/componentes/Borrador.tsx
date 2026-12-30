import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { pedir, urlFoto, type PrendaVieja } from "../api";
import { usePrenda, useRefrescar, useTraerFotos } from "../datos";
import { CompararFotos } from "./CompararFotos";
import { EditorPrenda } from "./EditorPrenda";
import { FotosPorCopiar, PegarFoto } from "./PegarFoto";
import { Aviso, Cargando, FotoPrenda, Tono } from "./piezas";
import { SubirFoto } from "./SubirFoto";

/** Un alta a medias: se va completando sola, y el usuario la revisa y la guarda. */
export function Borrador({ id, alGuardar }: { id: number; alGuardar: () => void }) {
  const { data: p, error } = usePrenda(id);
  const refrescar = useRefrescar();
  const [vieja, setVieja] = useState<string | null>(null);
  const [editando, setEditando] = useState(false);
  const fallo = useTraerFotos(p);
  const [seVe, setSeVe] = useState(false);
  const esperando = p?.siguiente === "esperar";
  const { data: viejas } = useQuery({ queryKey: ["equivalentes", id, p?.nombre, p?.tono, p?.papel], enabled: !!p && !esperando && !p.vieja_id, queryFn: () => pedir<PrendaVieja[]>(`/api/prendas/${id}/equivalentes`) });

  const guardar = useMutation({
    mutationFn: async () => {
      if (vieja) await pedir(`/api/prendas/${id}/heredar`, { json: { vieja_id: vieja } });
      await pedir(`/api/prendas/${id}`, { method: "PATCH", json: { estado: "activa" } });
    },
    onSuccess: async () => { await refrescar(); alGuardar(); },
  });
  const quitar = useMutation({ mutationFn: () => pedir(`/api/prendas/${id}`, { method: "PATCH", json: { estado: "archivada" } }), onSuccess: async () => { await refrescar(); alGuardar(); } });

  const ir = useNavigate();
  const desear = useMutation({ mutationFn: () => pedir(`/api/compras/${id}/desear`, { method: "POST" }), onSuccess: async () => { await refrescar(); void ir({ to: "/compras", search: { prenda: id } }); } });

  if (!p) return error ? <Aviso error={error} /> : <Cargando />;
  if (editando) return <EditorPrenda prenda={p} cerrar={() => setEditando(false)} />;
  const muestra = p.fotos.find((f) => f.clase === "tejido");
  const quieto = fallo || p.siguiente === "pedir_foto" || p.siguiente === "completa";
  return (
    <div className="grid gap-6 lg:grid-cols-2 lg:gap-11">
      <div className="flex items-start gap-4">
        <span className="flex h-[200px] w-[140px] shrink-0 items-center justify-center"><FotoPrenda p={p} ancho={960} alVerAjena={() => setSeVe(true)} /></span>
        <div className="flex min-w-0 flex-col gap-2">
          <h2>{p.nombre ?? [p.marca, p.referencia].filter(Boolean).join(" ") ?? "Prenda nueva"}</h2>
          {p.tono && <span className="flex items-center gap-2"><Tono hex={p.tono_hex} grande />{p.tono}{p.tono_hex === null && <span className="text-xs text-suave">sin medir</span>}</span>}
          {p.corte && <span>{p.corte}</span>}{(p.composicion ?? p.tejido) && <span>{p.composicion ?? p.tejido}</span>}
          <span className="dato">{[p.talla && `Talla ${p.talla}`, p.precio != null && `${p.precio.toLocaleString("es-ES", { minimumFractionDigits: 2 })} €`, p.casa].filter(Boolean).join(", ")}</span>
          {muestra && <img src={urlFoto(muestra.id)} alt="Tejido de cerca" className="size-12 object-cover" />}
          <button className="self-start underline" onClick={() => setEditando(true)}>Corregir datos</button>
        </div>
      </div>
      <div className="flex flex-col gap-4">
        {esperando && <Cargando que="Buscando los datos. Tarda cerca de un minuto y sigue aunque salgas de aquí." />}
        {p.siguiente === "bajar_fotos" && !fallo && <Cargando que="Trayendo las fotos de la tienda…" />}
        {p.aviso && !p.foto_id && <p className="font-semibold text-duda">{p.aviso}</p>}
        {fallo && !p.foto_id && !seVe && <p className="font-semibold text-duda">{p.marca ?? "La tienda"} no me deja traer las fotos. Con una captura o una foto tuya basta.</p>}
        {fallo && <FotosPorCopiar prenda={p} />}
        {quieto && <CompararFotos prenda={p} />}
        {quieto && <div className="flex flex-wrap items-start gap-2.5">{p.enlace_tienda && <a className="sec" href={p.enlace_tienda} target="_blank" rel="noreferrer">Abrir en {p.marca ?? "la tienda"}</a>}<PegarFoto id={id} texto="Pegar otra foto" /><SubirFoto prendaId={id} alSubir={() => void refrescar()} /></div>}
        {!!viejas?.length && <section className="linea"><h2>¿Es alguna de tu lista antigua?</h2><div className="flex flex-wrap gap-2.5">
          {viejas.map((v) => <button key={v.id} className="sec" aria-pressed={vieja === v.id} onClick={() => setVieja(v.id)}>{v.nombre}, {v.usos} {v.usos === 1 ? "uso" : "usos"}</button>)}
          <button className="sec" aria-pressed={vieja === null} onClick={() => setVieja(null)}>Ninguna</button></div></section>}
        <Aviso error={guardar.error ?? quitar.error ?? desear.error} />
        <button className="boton" disabled={guardar.isPending} onClick={() => guardar.mutate()}>Guardar en el armario</button>
        <button className="self-center p-2 underline" disabled={desear.isPending} onClick={() => desear.mutate()}>Aún no la tengo: ¿me la compro?</button>
        <button className="self-center p-2 text-suave" disabled={quitar.isPending} onClick={() => quitar.mutate()}>Descartar</button>
      </div>
    </div>);
}
