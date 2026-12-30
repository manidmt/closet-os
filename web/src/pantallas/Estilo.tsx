import { useMutation } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useMemo, useState, type FormEvent } from "react";
import { pedir, type Prenda } from "../api";
import type { Mapa } from "../componentes/Conjunto";
import { Aviso, Cargando, FotoPrenda } from "../componentes/piezas";
import { Propuesta } from "../componentes/Propuesta";
import { useEstilos, useMiEstilo, type Campo, type Encaje, type Pauta, type Reglas } from "../compras";
import { mayuscula, useRefrescar, useVocabulario } from "../datos";

const CAMPOS: [Campo, string][] = [["tipo", "Prendas"], ["tono", "Tonos"], ["tejido", "Tejidos"], ["corte", "Cortes"], ["logo", "Logo"]];

/** Una lista de la pauta: se quita tocando y se añade eligiendo. */
function Fichas({ nombre, puestas, opciones, tonos, cambiar }: { nombre: string; puestas: string[]; opciones: string[]; tonos?: Record<string, string>; cambiar: (l: string[]) => void }) {
  return <div className="flex flex-wrap items-center gap-2">
    {puestas.map((x) => <button key={x} type="button" className="sec !min-h-9 gap-1.5 !py-1" aria-label={`Quitar ${x} de ${nombre}`} onClick={() => cambiar(puestas.filter((y) => y !== x))}>{tonos?.[x] && <i className="size-3 shadow-[inset_0_0_0_1px_#0002]" style={{ background: tonos[x] }} />}{x}<span aria-hidden className="text-suave">×</span></button>)}
    <select className="sec !min-h-9 !py-1 !text-base text-suave" aria-label={`Añadir a ${nombre}`} value="" onChange={(e) => e.target.value && cambiar([...puestas, e.target.value])}><option value="">Añadir</option>{opciones.map((o) => <option key={o}>{o}</option>)}</select>
  </div>;
}

function EditarPauta({ pauta, nueva, cerrar }: { pauta: Pauta; nueva?: boolean; cerrar: (nombre?: string) => void }) {
  const { data: v } = useVocabulario();
  const refrescar = useRefrescar();
  const [nombre, setNombre] = useState(pauta.nombre);
  const [texto, setTexto] = useState(pauta.texto);
  const [si, setSi] = useState<Reglas>(pauta.si);
  const [no, setNo] = useState<Reglas>(pauta.no);
  const guardar = useMutation({ mutationFn: () => pedir<Pauta>(`/api/estilos/${encodeURIComponent(nombre.trim())}`, { method: "PUT", json: { texto, si, no } }), onSuccess: async (p) => { await refrescar(); cerrar(p.nombre); } });
  const borrar = useMutation({ mutationFn: () => pedir(`/api/estilos/${encodeURIComponent(pauta.nombre)}`, { method: "DELETE" }), onSuccess: async () => { await refrescar(); cerrar(); } });
  const opciones = (c: Campo) => (c === "tono" ? Object.keys(v?.tonos ?? {}) : v?.[c] ?? []).filter((x) => !si[c]?.includes(x) && !no[c]?.includes(x));
  const deInicio = pauta.nombre === "Old money";
  return (
    <form className="flex max-w-2xl flex-col gap-6" onSubmit={(e: FormEvent) => { e.preventDefault(); guardar.mutate(); }}>
      {!nueva && <h2 className="!text-[25px] leading-tight">{pauta.nombre}</h2>}
      {nueva && <label className="flex flex-col gap-1"><span className="dato">Nombre</span><input className="campo" value={nombre} maxLength={40} required onChange={(e) => setNombre(e.target.value)} placeholder="Verano, oficina…" /></label>}
      <label className="flex flex-col gap-1"><span className="dato">En tus palabras</span><textarea className="campo [field-sizing:content]" rows={4} maxLength={1000} value={texto} onChange={(e) => setTexto(e.target.value)} /></label>
      <p className="text-suave">Con esto juzgo cada prenda. Lo que no esté en ninguna lista ni suma ni resta.</p>
      {CAMPOS.map(([c, titulo]) => <fieldset key={c} className="linea"><legend className="sr-only">{titulo}</legend><h2>{titulo}</h2>
        <div className="grid grid-cols-[2rem_1fr] items-baseline gap-x-2 gap-y-3"><span className="font-semibold text-si">Sí</span><Fichas nombre={`${titulo}, sí`} puestas={si[c] ?? []} opciones={opciones(c)} tonos={c === "tono" ? v?.tonos : undefined} cambiar={(l) => setSi({ ...si, [c]: l })} />
          <span className="font-semibold text-duda">No</span><Fichas nombre={`${titulo}, no`} puestas={no[c] ?? []} opciones={opciones(c)} tonos={c === "tono" ? v?.tonos : undefined} cambiar={(l) => setNo({ ...no, [c]: l })} /></div></fieldset>)}
      <Aviso error={guardar.error ?? borrar.error} />
      <button className="boton" disabled={guardar.isPending || !nombre.trim()}>Guardar mi pauta</button>
      <div className="flex justify-center gap-5"><button type="button" className="p-2" onClick={() => cerrar(nueva ? undefined : pauta.nombre)}>Cancelar</button>
        {!nueva && !pauta.propuesta && <button type="button" className="p-2 text-suave underline" disabled={borrar.isPending} onClick={() => confirm(deInicio ? "¿Volver a la pauta de partida? Se pierden tus cambios." : `¿Borrar la pauta «${pauta.nombre}»?`) && borrar.mutate()}>{deInicio ? "Volver a la de partida" : "Borrar"}</button>}</div>
    </form>);
}

function Grupo({ titulo, lista, mapa, porque, abierto }: { titulo: string; lista: (Encaje & { id: number })[]; mapa: Mapa; porque: (e: Encaje) => string; abierto?: boolean }) {
  if (!lista.length) return null;
  return <details className="linea" open={abierto}><summary className="font-semibold">{titulo}, {lista.length}</summary>
    <ul className="mt-4 grid grid-cols-3 gap-x-3 gap-y-6 sm:grid-cols-4 lg:grid-cols-6">{lista.map((e) => { const p = mapa.get(e.id); return p && <li key={e.id} className="min-w-0"><Link to="/prenda/$id" params={{ id: String(e.id) }} className="block">
      <span className="flex h-[110px] items-center justify-center lg:h-36"><FotoPrenda p={p} /></span><span className="mt-1.5 block break-words text-[13px] font-semibold leading-tight">{p.nombre ?? "Sin nombre"}</span><span className="block text-[13px] leading-tight text-suave">{mayuscula(porque(e))}</span></Link></li>; })}</ul></details>;
}

const VACIA: Pauta = { nombre: "", texto: "", si: {}, no: {}, propuesta: false };

export function Estilo({ nombre, mapa }: { nombre?: string; mapa: Mapa }) {
  const ir = useNavigate();
  const { data: todos, error: fallo } = useEstilos();
  const elegido = todos?.find((e) => e.nombre === nombre)?.nombre ?? todos?.[0]?.nombre;
  const { data, error } = useMiEstilo(elegido);
  const [editando, setEditando] = useState<"esta" | "nueva" | null>(null);
  const posibles = useMemo<Mapa>(() => new Map([...mapa, ...(data?.falta ?? []).map((h): [number, Prenda] => [h.prenda.id, h.prenda])]), [mapa, data]);
  if (!data || !todos) return (error ?? fallo) ? <Aviso error={error ?? fallo} /> : <Cargando que="Mirando tu ropa…" />;
  const abrir = (n?: string) => { setEditando(null); void ir({ to: "/compras", search: { ver: "estilo", ...(n && { estilo: n }) }, replace: true }); };
  if (editando) return <EditarPauta key={editando} pauta={editando === "nueva" ? VACIA : data.pauta} nueva={editando === "nueva"} cerrar={abrir} />;
  const de = (n: Encaje["nivel"]) => data.tienes.filter((e) => e.nivel === n);
  const { pauta } = data;
  return <>
    {todos.length > 1 && <div className="flex flex-wrap gap-2">{todos.map((e) => <button key={e.nombre} className="sec" aria-pressed={e.nombre === elegido} onClick={() => abrir(e.nombre)}>{e.nombre}</button>)}</div>}
    <section className="flex max-w-2xl flex-col gap-3"><h2 className="!text-[25px] leading-tight">{pauta.nombre}</h2>{pauta.texto && <p>{pauta.texto}</p>}
      {pauta.propuesta && <p className="font-semibold text-duda">Esta pauta la he escrito yo para empezar. El estilo es tuyo: cámbiala y lo de abajo se rehace.</p>}
      <div className="flex flex-wrap gap-2"><button className="sec" onClick={() => setEditando("esta")}>Cambiar la pauta</button><button className="sec" onClick={() => setEditando("nueva")}>Escribir otro estilo</button></div>
      <details><summary className="underline">Qué cuenta y qué no</summary><dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-2">{CAMPOS.filter(([c]) => pauta.si[c]?.length || pauta.no[c]?.length).map(([c, titulo]) => <div key={c} className="contents"><dt className="text-suave">{titulo}</dt><dd>{pauta.si[c]?.join(", ")}{!!pauta.no[c]?.length && <span className="block text-duda">No: {pauta.no[c].join(", ")}</span>}</dd></div>)}</dl></details>
    </section>
    <Grupo titulo="Ya tienes" lista={de("encaja")} mapa={mapa} abierto porque={(e) => e.a_favor.join(", ")} />
    {data.falta.length > 0 && <section className="linea !gap-6"><h2>Te falta</h2><ul className="flex flex-col gap-8">{data.falta.map((h) => <Propuesta key={h.prenda.id} h={h} mapa={posibles} />)}</ul></section>}
    <Grupo titulo="Ni sí ni no" lista={de("a medias")} mapa={mapa} porque={(e) => (e.en_contra.length ? `en contra: ${e.en_contra.join(", ")}` : e.a_favor.length ? `solo ${e.a_favor.join(", ")}` : e.sin_saber.length ? `no sé su ${e.sin_saber.join(" ni su ")}` : "nada a favor ni en contra")} />
    <Grupo titulo="No encaja" lista={de("no")} mapa={mapa} porque={(e) => e.en_contra.join(", ")} />
  </>;
}
