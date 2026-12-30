import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { pedir, urlFoto } from "../api";
import { Conjunto } from "../componentes/Conjunto";
import { fotoCopiada } from "../componentes/PegarFoto";
import { Aviso, Cabecera, Cargando } from "../componentes/piezas";
import { usePrendas, useRefrescar } from "../datos";
import { esperaDe, useLooks, type Look } from "../looks";
import { encolarFoto, vaciarCola } from "../subidas";

function Traer() {
  const ir = useNavigate();
  const cliente = useQueryClient();
  const refrescar = useRefrescar();
  const [enlace, setEnlace] = useState("");
  const abrir = async (l: Look) => { await refrescar(); void ir({ to: "/look/$id", params: { id: String(l.id) } }); };
  const subir = useMutation({
    mutationFn: async (dar: () => Promise<Blob> | Blob) => {
      const foto = await dar();
      const clave = await encolarFoto(foto instanceof File ? foto : new File([foto], "look.png", { type: foto.type }), "look");
      const cola = await vaciarCola();
      cliente.setQueryData(["cola"], cola);
      const l = cola.hechas[clave] as Look | undefined;
      if (!l) throw new Error(cola.rechazos[clave] ?? "Guardada en este dispositivo. Se enviará al volver a entrar o recuperar la conexión.");
      return l;
    },
    onSuccess: abrir,
  });
  const enlazar = useMutation({ mutationFn: (url: string) => pedir<Look>("/api/looks/enlace", { json: { url } }), onSuccess: abrir });
  const ocupado = subir.isPending || enlazar.isPending;

  // En el ordenador basta con Ctrl+V en cualquier sitio de la pantalla
  useEffect(() => {
    const pegado = (e: ClipboardEvent) => {
      const foto = [...(e.clipboardData?.files ?? [])].find((f) => f.type.startsWith("image/"));
      if (!foto) return;
      e.preventDefault();
      enlazar.reset();
      subir.mutate(() => foto);
    };
    addEventListener("paste", pegado);
    return () => removeEventListener("paste", pegado);
  }, []);

  return (
    <section className="flex flex-col gap-3 lg:max-w-xl">
      <p>Una foto de Pinterest, de Twitter o de la calle, y te lo monto con tu ropa.</p>
      <div className="grid grid-cols-2 gap-2.5">
        <label className={`boton ${ocupado ? "opacity-50" : ""}`}>Subir foto<input type="file" accept="image/*" className="sr-only" disabled={ocupado} onChange={(e) => { const f = e.target.files?.[0]; if (f) { enlazar.reset(); subir.mutate(() => f); } e.target.value = ""; }} /></label>
        <button className="sec justify-center font-semibold" disabled={ocupado} onClick={() => { enlazar.reset(); subir.mutate(fotoCopiada); }}>Pegar foto</button>
      </div>
      <form className="flex items-end gap-2.5" onSubmit={(e: FormEvent) => { e.preventDefault(); if (enlace.trim()) { subir.reset(); enlazar.mutate(enlace); } }}>
        <input className="campo" type="text" inputMode="url" autoCapitalize="off" autoCorrect="off" aria-label="Enlace de la foto" placeholder="O pega su enlace" value={enlace} onChange={(e) => setEnlace(e.target.value)} />
        <button className="sec shrink-0" disabled={!enlace.trim() || ocupado}>Traer</button>
      </form>
      {ocupado && <p className="dato" role="status">{enlazar.isPending ? "Trayendo la foto…" : "Enviando la foto…"}</p>}
      <Aviso error={subir.error ?? enlazar.error} />
    </section>);
}

export function Looks() {
  const { data: looks, error } = useLooks();
  const { data: prendas, error: falloPrendas } = usePrendas({ estado: "todas" });
  const mapa = useMemo(() => new Map(prendas?.map((p) => [p.id, p])), [prendas]);
  return (
    <main className="pantalla">
      <Link to="/outfits" search={{}} className="self-start py-2">← Outfits</Link>
      <Cabecera titulo="Copiar un look" />
      <Traer />
      <Aviso error={error ?? falloPrendas} />
      {!looks || !prendas ? !(error ?? falloPrendas) && <Cargando /> : looks.length > 0 && <section className="linea">
        <h2>Guardados</h2>
        <ul className="grid gap-x-10 gap-y-7 sm:grid-cols-2 xl:grid-cols-3">{looks.map((l) => <li key={l.id}>
          <Link to="/look/$id" params={{ id: String(l.id) }} className="block">
            <span className="grid grid-cols-2 gap-3">
              <img src={urlFoto(l.foto_id, 960)} alt="La foto" loading="lazy" className="aspect-[4/5] w-full object-cover object-top" />
              {l.prendas.length ? <Conjunto ids={l.prendas} mapa={mapa} /> : <span className="dato grid place-items-center border border-dashed border-[#b9bab8] p-3 text-center">{l.procesado ? "Sin montar" : esperaDe(l)}</span>}
            </span>
            <span className="mt-2 block font-semibold leading-tight">{l.titulo ?? "Look"}</span>
            {l.procesado && <span className="dato">{l.falta.length ? `Te falta: ${l.falta.join(", ")}` : l.frase}</span>}
          </Link></li>)}</ul>
      </section>}
    </main>);
}
