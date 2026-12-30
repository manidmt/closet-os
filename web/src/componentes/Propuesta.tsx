/** Una compra posible: por qué, productos concretos de tiendas y cómo quedaría con la ropa que hay. */
import { useMutation } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { pedir, urlRecorte, type Prenda, type ResultadoAlta } from "../api";
import { deCada, euros, usePedirIdeas, type Hueco, type Idea } from "../compras";
import { diaCorto, useRefrescar } from "../datos";
import { aTexto, Conjunto, type Mapa } from "./Conjunto";
import { Aviso, FotoPrenda } from "./piezas";

export function Ejemplos({ ejemplos, mapa, abrir }: { ejemplos: number[][]; mapa: Mapa; abrir?: boolean }) {
  return <ul className="grid max-w-xl grid-cols-3 gap-4 lg:gap-8">{ejemplos.map((ids) => { const dibujo = <Conjunto ids={ids} mapa={mapa} />; return (
    <li key={aTexto(ids)}>{abrir ? <Link to="/outfits" search={{ p: aTexto(ids) }} aria-label={`Abrir en la ruleta: ${ids.map((i) => mapa.get(i)?.nombre).join(", ")}`} className="block">{dibujo}</Link> : dibujo}</li>); })}</ul>;
}

/** La foto que vale para colocarla en un outfit, si la hay. */
const paraDibujar = (i?: Idea) => (i?.sola ? i.foto_id : i?.plano_id) ?? null;
const comoPrenda = (i: Idea) => ({ foto_id: i.foto_id, foto_procedencia: "tienda" as const, fotos_pendientes: i.imagen ? [[i.imagen, "puesta"] as [string, string]] : [], nombre: i.nombre, tipo: null });

function Elegida({ i }: { i: Idea }) {
  const ir = useNavigate();
  const refrescar = useRefrescar();
  const querer = useMutation({
    mutationFn: () => pedir<ResultadoAlta>(`/api/compras/ideas/${i.id}/desear`, { method: "POST" }),
    onSuccess: async (r) => { await refrescar(); const p = r.prenda ?? r.ya_existe[0]; if (p) void ir(r.prenda ? { to: "/compras", search: { prenda: p.id } } : { to: "/prenda/$id", params: { id: String(p.id) } }); },
  });
  return (
    <div className="flex max-w-xl flex-col gap-2.5" role="status">
      <p><span className="font-semibold">{i.nombre}.</span> {i.porque}</p>
      {!i.comprobada && i.enlace && <p className="dato">{i.tienda} no me deja abrir la ficha: mira allí si queda y a qué precio.</p>}
      <div className="flex flex-wrap items-center gap-2.5">
        {i.enlace ? <a className="sec" href={i.enlace} target="_blank" rel="noreferrer">Ver en {i.tienda}</a> : <span className="dato">Sin enlace: búscala en {i.tienda}.</span>}
        <button className="sec" disabled={querer.isPending} onClick={() => querer.mutate()}>{querer.isPending ? "Guardando…" : "¿Me lo compro?"}</button>
      </div>
      <Aviso error={querer.error} />
    </div>);
}

export function Propuesta({ h, mapa }: { h: Hueco; mapa: Mapa }) {
  const quiere = h.deseadas.map((i) => mapa.get(i)).filter((p): p is Prenda => !!p);
  const buscar = usePedirIdeas();
  const [tocada, setTocada] = useState<number>();
  const elegida = h.ideas.find((i) => i.id === tocada) ?? h.ideas[0];
  const dibujable = paraDibujar(elegida) ? elegida : h.ideas.find(paraDibujar);
  const conFoto = useMemo<Mapa>(() => (dibujable ? new Map([...mapa, [h.prenda.id, { ...h.prenda, nombre: dibujable.nombre, foto_outfit_id: paraDibujar(dibujable) }]]) : mapa), [mapa, h.prenda, dibujable]);
  const buscando = h.busqueda === "buscando" || buscar.isPending;
  const pedirOtras = () => buscar.mutate({ para: [h.prenda.nombre!], otras: h.busqueda !== "sin_buscar" });
  return (
    <li className="flex min-w-0 flex-col gap-4">
      <div className="max-w-xl"><h3 className="text-lg font-semibold leading-tight">{h.prenda.nombre}</h3>
        {h.cada && !h.porque.includes("le tocaría salir") && <p>Le tocaría salir {deCada(h.cada)}.</p>}{h.porque && <p className="text-suave">{h.porque}</p>}
        {quiere.length > 0 && <p className="mt-1">Ya quieres <Link to="/compras" search={{ prenda: quiere[0].id }} className="underline">{quiere[0].nombre ?? "una así"}</Link>, que lo cubre.</p>}</div>
      {h.ideas.length > 0 && <>
        <ul aria-label={`Productos: ${h.prenda.nombre}`} className="-mx-[18px] flex gap-3 overflow-x-auto px-[18px] pb-1 lg:mx-0 lg:flex-wrap lg:px-0">{h.ideas.map((i) => (
          <li key={i.id} className="w-[132px] shrink-0 lg:w-[150px]">
            <button className="opcion flex h-full w-full flex-col !p-2 !text-left" aria-pressed={i === elegida} onClick={() => setTocada(i.id)}>
              <span className="mb-2 flex h-[128px] w-full items-center justify-center">{i.sola && i.foto_id ? <img src={urlRecorte(i.foto_id)} alt={i.nombre} loading="lazy" className="recortada max-h-full max-w-full object-contain" /> : <FotoPrenda p={comoPrenda(i)} />}</span>
              <span className="text-[15px] font-semibold">{i.precio != null ? euros(i.precio) : "Sin precio"}</span>
              <span className="break-words text-suave">{i.marca && i.marca !== i.tienda ? `${i.marca}, en ${i.tienda}` : i.tienda}</span>
            </button></li>))}</ul>
        {elegida && <Elegida key={elegida.id} i={elegida} />}
      </>}
      {buscando ? <p role="status" className="dato">{h.ideas.length ? "Buscando otros…" : "Buscando productos en tiendas…"} Tarda unos minutos; puedes salir.</p>
        : <p className="dato">{h.ideas.length > 0 ? `Precios vistos el ${diaCorto(h.ideas[0].vista)}. ` : h.busqueda === "nada" ? "No he encontrado ninguno que encaje. " : h.busqueda === "fallo" ? "La búsqueda ha fallado. " : ""}
          <button className="underline" onClick={pedirOtras}>{h.ideas.length ? "Buscar otros" : h.busqueda === "sin_buscar" ? "Buscar productos" : "Buscar otra vez"}</button></p>}
      <Aviso error={buscar.error} />
      {h.ejemplos.length > 0 && (dibujable || !buscando) && <div className="flex flex-col gap-2"><h4 className="font-semibold">Con tu ropa</h4>
        {dibujable && (dibujable !== elegida ? <p className="dato">Con el de {dibujable.tienda}: la foto del que miras lleva modelo.</p> : !dibujable.sola && <p className="dato">Aquí la prenda está hecha con IA a partir de la foto de la tienda, que lleva modelo.</p>)}
        <Ejemplos ejemplos={h.ejemplos} mapa={conFoto} /></div>}
    </li>);
}
