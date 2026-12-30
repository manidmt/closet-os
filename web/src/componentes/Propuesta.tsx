/** Una compra posible: qué es, por qué y cómo quedaría con la ropa que hay. */
import { Link } from "@tanstack/react-router";
import type { Prenda } from "../api";
import { deCada, type Hueco } from "../compras";
import { aTexto, Conjunto, type Mapa } from "./Conjunto";
import { Silueta } from "./Silueta";

export function Ejemplos({ ejemplos, mapa, abrir }: { ejemplos: number[][]; mapa: Mapa; abrir?: boolean }) {
  return <ul className="grid max-w-xl grid-cols-3 gap-4 lg:gap-8">{ejemplos.map((ids) => { const dibujo = <Conjunto ids={ids} mapa={mapa} />; return (
    <li key={aTexto(ids)}>{abrir ? <Link to="/outfits" search={{ p: aTexto(ids) }} aria-label={`Abrir en la ruleta: ${ids.map((i) => mapa.get(i)?.nombre).join(", ")}`} className="block">{dibujo}</Link> : dibujo}</li>); })}</ul>;
}

export function Propuesta({ h, mapa }: { h: Hueco; mapa: Mapa }) {
  const quiere = h.deseadas.map((i) => mapa.get(i)).filter((p): p is Prenda => !!p);
  return (
    <li className="grid gap-4 lg:grid-cols-[minmax(0,320px)_1fr] lg:items-center lg:gap-10">
      <div className="flex items-center gap-4"><Silueta p={h.prenda} className="h-20 w-16 shrink-0" />
        <div className="min-w-0"><h3 className="font-semibold leading-tight">{h.prenda.nombre}</h3>
          {h.cada && !h.porque.includes("le tocaría salir") && <p>Le tocaría salir {deCada(h.cada)}.</p>}{h.porque && <p className="text-suave">{h.porque}</p>}
          {quiere.length > 0 && <p className="mt-1">Ya quieres <Link to="/compras" search={{ prenda: quiere[0].id }} className="underline">{quiere[0].nombre ?? "una así"}</Link>, que lo cubre.</p>}</div></div>
      {h.ejemplos.length > 0 && <Ejemplos ejemplos={h.ejemplos} mapa={mapa} />}
    </li>);
}
