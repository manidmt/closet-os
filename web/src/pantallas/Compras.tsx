import { useMutation } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { pedir, type Prenda, type PrendaDetalle, type ResultadoAlta } from "../api";
import type { Mapa } from "../componentes/Conjunto";
import { EditorPrenda } from "../componentes/EditorPrenda";
import { FotosPorCopiar, PegarFoto } from "../componentes/PegarFoto";
import { Aviso, Cabecera, Cargando, FotoPrenda, Rejilla, Tono } from "../componentes/piezas";
import { Ejemplos, Propuesta } from "../componentes/Propuesta";
import { Silueta } from "../componentes/Silueta";
import { SubirFoto } from "../componentes/SubirFoto";
import { deCada, EN_ZONA, useDeseadas, usePedirIdeas, useQueFalta, useVeredicto, type Hueco, type SiFuera, type Valor, type Veredicto } from "../compras";
import { mayuscula, usePrenda, usePrendas, useRefrescar, useTraerFotos } from "../datos";
import { Estilo } from "./Estilo";

export interface BusquedaCompras { ver?: "falta" | "estilo"; prenda?: number; estilo?: string }
export const leerBusqueda = (s: Record<string, unknown>): BusquedaCompras => ({
  ...(s.ver === "falta" || s.ver === "estilo" ? { ver: s.ver } : {}), ...(Number(s.prenda) > 0 ? { prenda: Number(s.prenda) } : {}), ...(typeof s.estilo === "string" && s.estilo ? { estilo: s.estilo } : {}) });

const COLOR: Record<Valor, string> = { si: "text-si", depende: "text-duda", no: "text-tinta", pendiente: "text-tinta" };
const UNICO = { abajo: "tu único pantalón", calzado: "tu único par de calzado", arriba: "tu única parte de arriba", capa: "tu único abrigo", accesorio: "tu único accesorio" };
const lista = (l: string[]) => (l.length < 2 ? l.join("") : `${l.slice(0, -1).join(", ")} y ${l.at(-1)}`);

/** El armario más lo que aún no es de nadie, para poder dibujarlo junto. */
const conPosibles = (mapa: Mapa, huecos: Hueco[]): Mapa => new Map([...mapa, ...huecos.map((h): [number, Prenda] => [h.prenda.id, h.prenda])]);

/* --- Qué me falta --- */

const TITULO = { abajo: "Pantalones", calzado: "Calzado", arriba: "Arriba", capa: "Para encima", accesorio: "Accesorios" };
const SERVIDO = { abajo: "pantalones", calzado: "calzado", arriba: "la parte de arriba", capa: "abrigos", accesorio: "accesorios" };

function Falta({ mapa }: { mapa: Mapa }) {
  const { data, error } = useQueFalta();
  const todo = useMemo(() => conPosibles(mapa, data?.huecos ?? []), [mapa, data]);
  const { mutate: buscar } = usePedirIdeas();
  const pedidas = useRef(new Set<string>());  // una vez cada una: si falla, que no insista solo
  useEffect(() => {
    const para = (data?.huecos ?? []).filter((h) => h.busqueda === "sin_buscar").map((h) => h.prenda.nombre!).filter((n) => !pedidas.current.has(n));
    if (!para.length) return;
    para.forEach((n) => pedidas.current.add(n));
    buscar({ para });
  }, [data, buscar]);
  if (!data) return error ? <Aviso error={error} /> : <Cargando que="Mirando tu armario…" />;
  if (![...mapa.values()].some((p) => p.estado === "activa")) return <p>Todavía no hay ropa con la que calcularlo. <Link to="/alta" search={{}} className="underline">Añade la primera prenda</Link></p>;
  const zonas = [...new Set(data.huecos.map((h) => h.prenda.papel!))];
  return <>
    <p className="max-w-xl text-suave">{data.huecos.length ? `Lo que más te pondrías, por orden, contando ${lista(data.epocas)}. Toca un producto para verlo con tu ropa.` : "Con lo que tienes vas bien: nada de lo que se me ocurre saldría una vez por semana."}</p>
    {zonas.map((z) => { const suyos = data.huecos.filter((h) => h.prenda.papel === z); return (
      <section key={z} className="linea !gap-6"><div><h2 className="!text-lg">{TITULO[z]}</h2><p className="max-w-xl">{suyos[0].zona}</p></div>
        <ul className="flex flex-col gap-10">{suyos.map((h) => <Propuesta key={h.prenda.id} h={h} mapa={todo} />)}</ul></section>); })}
    {data.servido.map((s) => <section key={s.papel} className="linea"><h2 className="!text-lg">De {SERVIDO[s.papel]} vas servido</h2><p className="max-w-xl">Tienes {s.tienes}: una más saldría {deCada(s.cada)}.</p></section>)}
    <Link to="/compras" search={{}} className="sec self-start">Tengo algo visto: ¿me lo compro?</Link>
  </>;
}

/* --- ¿Me lo compro? --- */

function SiFuese({ filas }: { filas: SiFuera[] }) {
  if (!filas.length) return null;
  return <section className="linea"><h2>Mientras tanto, según lo que sea</h2><ul className="flex max-w-xl flex-col gap-2">{filas.map((f) => (
    <li key={f.papel}><span className={`font-semibold ${f.valor === "si" ? "text-si" : "text-duda"}`}>{mayuscula(EN_ZONA[f.papel][0])}: {f.valor === "si" ? "te vendría bien" : "tiene que encantarte"}.</span> Tienes {f.tienes} {EN_ZONA[f.papel][1]}, y uno más saldría {deCada(f.cada)}.</li>))}</ul></section>;
}

function Opinion({ v, mapa, id }: { v: Veredicto; mapa: Mapa; id: number }) {
  const choques = new Map<string, Prenda[]>();
  for (const x of v.no_pega) { const p = mapa.get(x.id); const motivo = x.motivo.split(":")[0].replace(/^.* es muy de deporte para .*$/, "Demasiada diferencia entre deporte y vestir"); if (p) choques.set(motivo, [...(choques.get(motivo) ?? []), p]); }
  return <>
    {v.ejemplos.length > 0 && <section className="linea"><h2>Con tu ropa</h2><Ejemplos ejemplos={v.ejemplos} mapa={mapa} abrir /><p className="dato">Toca uno para abrirlo en la ruleta y probar cambios.</p></section>}
    {v.parecidas.length > 0 && <section className="linea"><h2>{v.parecidas.some((x) => x.casi_igual) ? "Lo que ya tienes casi igual" : "Lo más parecido que tienes"}</h2>
      <ul className="grid max-w-xl grid-cols-3 gap-4 sm:grid-cols-4">{v.parecidas.map((x) => { const p = mapa.get(x.id); return p && <li key={x.id}><Link to="/prenda/$id" params={{ id: String(x.id) }} className="block">
        <span className="flex h-28 items-center justify-center"><FotoPrenda p={p} /></span><span className="mt-1.5 block text-[13px] font-semibold leading-tight">{p.nombre}</span>
        <span className="block text-[13px] leading-tight text-suave">{x.casi_igual && "Casi igual"}{x.casi_igual && x.diferencias.length > 0 && ". "}{x.diferencias.length ? `La tuya: ${x.diferencias.join(", ")}` : !x.casi_igual && "Mismo tipo"}</span></Link></li>; })}</ul></section>}
    {v.pega.length > 0 && <section className="linea"><h2>Con qué pega</h2><ul className="max-w-xl">{v.pega.map((x) => <li key={x.papel}>{x.total === 1 ? `${x.pegan.length ? "Con" : "No pega con"} ${UNICO[x.papel]}` : `${x.pegan.length === x.total ? "Con tus" : `Con ${x.pegan.length} de tus`} ${x.total} ${EN_ZONA[x.papel][1]}`}</li>)}</ul>
      {choques.size > 0 && <details className="max-w-xl"><summary className="underline">Con qué no, y por qué</summary><ul className="mt-2 flex flex-col gap-2">{[...choques].map(([motivo, ps]) => <li key={motivo}><span className="font-semibold">{motivo}.</span> {lista(ps.map((p) => p.nombre ?? "Sin nombre"))}</li>)}</ul></details>}</section>}
    {v.estilo.length > 0 && <section className="linea"><h2>Tu estilo</h2><ul className="max-w-xl">{v.estilo.map((e) => <li key={e.pauta}><Link to="/compras" search={{ ver: "estilo", estilo: e.pauta }} className="underline">{e.pauta}</Link>: {{ encaja: "encaja", "a medias": "encaja a medias", no: "no encaja" }[e.nivel]}{e.a_favor.length > 0 && `. A favor: ${lista(e.a_favor)}`}{e.en_contra.length > 0 && `. En contra: ${lista(e.en_contra)}`}.</li>)}</ul></section>}
    {v.valor !== "pendiente" && !v.ejemplos.length && <Link to="/outfits" search={{ p: String(id) }} className="sec self-start">Probarla en la ruleta</Link>}
  </>;
}

/** Lo que está pasando con el alta mientras se completa sola. */
function Estado({ p, fallo }: { p: PrendaDetalle; fallo: boolean }) {
  const refrescar = useRefrescar();
  if (p.siguiente === "esperar") return <p role="status" className="dato">Buscando los datos{p.marca ? ` en ${p.marca}` : ""}. Tarda cerca de un minuto; puedes salir, se queda en Deseadas.</p>;
  if (p.siguiente === "bajar_fotos" && !fallo) return <Cargando que="Trayendo las fotos de la tienda…" />;
  if (p.foto_id && !fallo) return null;
  return <div className="flex flex-col gap-3">
    {!p.foto_id && <p className={p.papel && !fallo && !p.aviso ? "text-suave" : "font-semibold text-duda"}>{p.aviso ?? (fallo ? `${p.marca ?? "La tienda"} no me deja traer las fotos. Con una captura o una foto tuya basta.` : p.papel ? "La he dibujado porque no tengo foto. Con una captura afino el color." : "No tengo foto. Sube una captura, o dime a mano qué es en «Corregir datos».")}</p>}
    {fallo && <FotosPorCopiar prenda={p} />}
    <div className="flex flex-wrap items-start gap-2.5">{p.enlace_tienda && <a className="sec" href={p.enlace_tienda} target="_blank" rel="noreferrer">Abrir en {p.marca ?? "la tienda"}</a>}<PegarFoto id={p.id} /><SubirFoto prendaId={p.id} modos={["captura", "prenda"]} alSubir={() => void refrescar()} /></div>
  </div>;
}

function Compra({ id, mapa }: { id: number; mapa: Mapa }) {
  const ir = useNavigate();
  const refrescar = useRefrescar();
  const { data: p, error } = usePrenda(id);
  const fallo = useTraerFotos(p);
  const [editando, setEditando] = useState(false);
  const { data: v, error: falloVeredicto } = useVeredicto(id, p ? [p.nombre, p.tipo, p.papel, p.tono, p.tono_hex, p.corte, p.formalidad, p.siguiente].join("|") : "");
  const comprar = useMutation({ mutationFn: () => pedir(`/api/compras/${id}/comprada`, { method: "POST" }), onSuccess: async () => { await refrescar(); void ir({ to: "/prenda/$id", params: { id: String(id) } }); } });
  const descartar = useMutation({ mutationFn: () => pedir(`/api/compras/${id}/descartar`, { method: "POST" }), onSuccess: async () => { await refrescar(); void ir({ to: "/compras", search: {} }); } });
  const todo = useMemo(() => (p ? new Map([...mapa, [p.id, p as Prenda] as const]) : mapa), [mapa, p]);
  if (!p) return error ? <Aviso error={error} /> : <Cargando />;
  if (editando) return <EditorPrenda prenda={p} cerrar={() => setEditando(false)} />;
  const espera = p.siguiente === "esperar" || (p.siguiente === "bajar_fotos" && !fallo);
  return (
    <div className="flex flex-col gap-5">
      <div className="grid gap-5 lg:grid-cols-[auto_minmax(0,1fr)] lg:gap-11">
        <div className="flex items-start gap-4 lg:w-[340px]">
          <span className="flex h-[170px] w-[120px] shrink-0 items-center justify-center">{p.foto_id || p.fotos_pendientes.length ? <FotoPrenda p={p} ancho={960} /> : p.papel ? <Silueta p={p} className="h-full w-full" /> : <FotoPrenda p={p} />}</span>
          <div className="flex min-w-0 flex-col gap-1.5"><h2 className="break-words">{p.nombre ?? ([p.marca, p.referencia].filter(Boolean).join(" ") || "Prenda nueva")}</h2>
            {p.tono && <span className="flex items-center gap-2"><Tono hex={p.tono_hex} grande />{p.tono}</span>}
            <span className="dato">{[p.nombre && p.marca, p.precio != null && `${p.precio.toLocaleString("es-ES", { minimumFractionDigits: 2 })} €`].filter(Boolean).join(", ")}</span>
            {p.enlace && <a className="dato underline" href={p.enlace} target="_blank" rel="noreferrer">Ver en la tienda</a>}
            <button className="self-start text-sm underline" onClick={() => setEditando(true)}>Corregir datos</button></div>
        </div>
        <div className="flex max-w-xl flex-col gap-4">
          <Aviso error={falloVeredicto ?? comprar.error ?? descartar.error} />
          {v ? <div role="status"><h2 className={`!text-[25px] leading-tight ${COLOR[v.valor]}`}>{v.titulo}</h2><p className="mt-1.5 text-base">{v.frase}</p>
            {v.motivos.map((m) => <p key={m} className="mt-1.5 text-suave">{m}</p>)}
            {espera && p.papel && v.valor !== "pendiente" && <p className="mt-1.5 text-suave">Es lo que veo de momento: puede cambiar cuando tenga la foto.</p>}</div> : !falloVeredicto && <Cargando que="Comparando con tu ropa…" />}
          <Estado p={p} fallo={fallo} />
          {p.estado === "deseada" ? <div className="flex flex-wrap items-center gap-x-5 gap-y-2"><button className="boton !w-auto" disabled={comprar.isPending} onClick={() => comprar.mutate()}>La he comprado</button><button className="p-2 text-suave underline" disabled={descartar.isPending} onClick={() => descartar.mutate()}>Descartar</button></div>
            : <Link to="/prenda/$id" params={{ id: String(id) }} className="underline">{p.estado === "activa" ? "Ya está en tu armario" : "La descartaste. Ver su ficha"}</Link>}
        </div>
      </div>
      {v && <><SiFuese filas={v.si_fuera} /><Opinion v={v} mapa={todo} id={id} /></>}
    </div>);
}

function Mirar({ prendas }: { prendas: Prenda[] }) {
  const ir = useNavigate();
  const refrescar = useRefrescar();
  const [texto, setTexto] = useState("");
  const { data: opiniones } = useDeseadas();
  const abrir = (r: ResultadoAlta) => { if (r.prenda) { void refrescar(); void ir({ to: "/compras", search: { prenda: r.prenda.id } }); } };
  const alta = useMutation({ mutationFn: (x: { texto: string; forzar?: boolean }) => pedir<ResultadoAlta>("/api/compras", { json: x }), onSuccess: abrir });
  const r = alta.data;
  const deseadas = prendas.filter((p) => p.estado === "deseada");
  const quiere = r?.ya_existe.find((p) => p.estado === "deseada");
  return <>
    <form onSubmit={(e: FormEvent) => { e.preventDefault(); if (texto.trim()) alta.mutate({ texto }); }} className="flex flex-col gap-3 lg:max-w-xl">
      <p>Dame algo que hayas visto y te digo si te lo pondrías, con qué y si ya tienes algo igual.</p>
      <input className="campo !text-xl" value={texto} onChange={(e) => setTexto(e.target.value)} aria-label="Enlace o referencia" placeholder="Pega un enlace o una referencia" autoCapitalize="off" autoCorrect="off" enterKeyHint="search" />
      <button className="boton" disabled={!texto.trim() || alta.isPending}>{alta.isPending ? "Buscando…" : "¿Me lo compro?"}</button>
      <SubirFoto destino="compra" modos={["captura", "prenda", "etiqueta"]} alSubir={abrir} />
    </form>
    <Aviso error={alta.error} />
    {!!r?.ya_existe.length && <section className="linea"><h2>{quiere ? "Ya la habías mirado" : "Es esta misma: ya la tienes"}</h2><Rejilla prendas={r.ya_existe} />{!quiere && <button className="sec self-start" disabled={alta.isPending} onClick={() => alta.mutate({ texto: alta.variables!.texto, forzar: true })}>Mirar otra igual</button>}</section>}
    {!!r?.colores.length && <section className="linea"><h2>¿De qué color?</h2><div className="grid grid-cols-3 gap-2 lg:grid-cols-6">{r.colores.map(([codigo, foto]) => (
      <button key={codigo} className="opcion" disabled={alta.isPending} onClick={() => alta.mutate({ texto: `${alta.variables!.texto.trim()}-${codigo}` })}><img src={foto} alt="" className="fundida mx-auto mb-1 h-28 object-contain" />Color {codigo}</button>))}</div></section>}
    {deseadas.length > 0 && <section className="linea"><h2>Deseadas</h2><ul className="grid grid-cols-3 gap-x-3 gap-y-6 sm:grid-cols-4 lg:grid-cols-6">{deseadas.map((p) => { const o = opiniones?.find((x) => x.id === p.id); return (
      <li key={p.id} className="min-w-0"><Link to="/compras" search={{ prenda: p.id }} className="block"><span className="flex h-[138px] items-center justify-center">{p.foto_id || p.fotos_pendientes.length || !p.papel ? <FotoPrenda p={p} /> : <Silueta p={p} className="h-full w-full" />}</span>
        <span className="mt-1.5 block break-words text-[13px] leading-tight">{p.nombre ?? p.referencia ?? "Sin nombre"}</span>{o && <span className={`block text-[13px] font-semibold leading-tight ${COLOR[o.valor]}`}>{o.titulo}</span>}</Link></li>); })}</ul></section>}
  </>;
}

export function Compras() {
  const { ver, prenda, estilo } = useSearch({ from: "/compras" });
  const { data: prendas, error } = usePrendas({ estado: "todas" });
  const mapa = useMemo<Mapa>(() => new Map(prendas?.map((x) => [x.id, x])), [prendas]);
  if (prenda) return (
    <main className="pantalla"><Cabecera titulo="¿Me lo compro?"><Link to="/compras" search={{}} className="py-2 underline">Mirar otra</Link></Cabecera><Compra key={prenda} id={prenda} mapa={mapa} /></main>);
  const pestana = "border-b-2 border-transparent py-2 text-suave aria-[current=page]:border-tinta aria-[current=page]:font-semibold aria-[current=page]:text-tinta";
  return (
    <main className="pantalla">
      <Cabecera titulo="Compras"><Link to="/armario" search={{}} className="py-2">← Armario</Link></Cabecera>
      <nav aria-label="Compras" className="-mt-2 flex gap-5">{([[undefined, "¿Me lo compro?"], ["falta", "Qué me falta"], ["estilo", "Mi estilo"]] as const).map(([v, texto]) =>
        <Link key={texto} to="/compras" search={v ? { ver: v } : {}} replace activeOptions={{ exact: true, includeSearch: true }} aria-current={ver === v ? "page" : undefined} className={pestana}>{texto}</Link>)}</nav>
      <Aviso error={error} />
      {!prendas ? !error && <Cargando /> : ver === "falta" ? <Falta mapa={mapa} /> : ver === "estilo" ? <Estilo nombre={estilo} mapa={mapa} /> : <Mirar prendas={prendas} />}
    </main>);
}
