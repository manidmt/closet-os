import { useEffect, useRef, useState } from "react";
import type { Papel, Prenda } from "../api";
import { FotoPrenda, Tono } from "./piezas";

const sinTildes = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

/** Todo el armario, con las del mismo papel primero. */
export function ElegirPrenda({ prendas, papel, elegir, cerrar }: { prendas: Prenda[]; papel?: Papel; elegir: (p: Prenda) => void; cerrar: () => void }) {
  const caja = useRef<HTMLDialogElement>(null);
  const [texto, setTexto] = useState("");
  useEffect(() => { caja.current?.showModal(); }, []);
  const palabras = sinTildes(texto).split(/\s+/).filter(Boolean);
  const lista = prendas.filter((p) => { const t = sinTildes([p.nombre, p.marca, p.referencia, p.tipo, p.tono, p.corte].filter(Boolean).join(" ")); return palabras.every((x) => t.includes(x)); })
    .sort((a, b) => Number(b.papel === papel) - Number(a.papel === papel) || b.usos - a.usos);
  return (
    <dialog ref={caja} onClose={cerrar} aria-label="Elige una prenda" className="m-0 h-dvh max-h-none w-full max-w-none bg-fondo p-[18px] text-tinta sm:m-auto sm:h-[80dvh] sm:max-w-2xl">
      <div className="flex h-full flex-col gap-4">
        <div className="flex items-center gap-4"><input type="search" className="campo" aria-label="Buscar en el armario" placeholder="Busca en tu armario" value={texto} onChange={(e) => setTexto(e.target.value)} /><button className="p-2" onClick={cerrar}>Cerrar</button></div>
        <ul className="grid min-h-0 flex-1 auto-rows-max grid-cols-3 gap-2 overflow-y-auto sm:grid-cols-4">{lista.map((p) => (
          <li key={p.id}><button className="opcion w-full" onClick={() => elegir(p)}><span className="mb-1.5 flex h-24 items-center justify-center"><FotoPrenda p={p} /></span><Tono hex={p.tono_hex} /> {p.nombre ?? "Sin nombre"}</button></li>))}
          {!lista.length && <li className="col-span-full">No hay ninguna así.</li>}</ul>
      </div>
    </dialog>);
}
