import { useEffect, useLayoutEffect, useRef, type PointerEvent } from "react";
import { urlRecorte, type Prenda } from "../api";
import { Silueta } from "./Silueta";

const PASO = 0.66; // radianes entre una prenda y la siguiente
export const duracionGiro = (turno: number) => (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ? 0 : 900 + turno * 260);
const resto = (a: number, n: number) => ((a % n) + n) % n;

const Candado = ({ cerrado }: { cerrado: boolean }) =>
  <svg viewBox="0 0 16 16" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.4" aria-hidden><rect x="3" y="7" width="10" height="7" rx="1" fill={cerrado ? "currentColor" : "none"} /><path d={cerrado ? "M5 7V5a3 3 0 0 1 6 0v2" : "M5 7V4.5a3 3 0 0 1 5.8-1"} /></svg>;

interface Props {
  nombre: string;
  prendas: (Prenda | null)[]; // null: no llevar nada en esa zona
  valor: number | null | undefined; // undefined: todavía no hay nada elegido
  turno: number; // las filas se paran una detrás de otra
  tirada: number; // al cambiar gira aunque le vuelva a tocar la misma, salvo que esté fija
  fija: boolean;
  alFijar: () => void;
  alElegir: (id: number | null) => void;
  className?: string;
}

/** Una fila de la ruleta: las prendas de una zona, en círculo. Se arrastra, se toca la de al lado o la gira la app. */
export function Rueda({ nombre, prendas, valor, turno, tirada, fija, alFijar, alElegir, className = "" }: Props) {
  const base = prendas.length;
  const total = base > 1 ? base * Math.ceil(5 / base) : base; // con menos de cinco se vería el hueco del círculo
  const caja = useRef<HTMLDivElement>(null);
  const nodos = useRef<(HTMLDivElement | null)[]>([]);
  const pos = useRef(0);
  const destino = useRef<number | null>(null);
  const marco = useRef(0);
  const dedo = useRef<{ x: number; y: number; desde: number; ultimo: number; cuando: number; ritmo: number; movido: boolean } | null>(null);

  const radio = () => Math.min(270, (caja.current?.clientWidth || 350) * 0.6);
  function pintar() {
    const r = radio();
    for (let i = 0; i < total; i++) {
      const nodo = nodos.current[i];
      if (!nodo) continue;
      let d = resto(i - pos.current, total);
      if (d > total / 2) d -= total;
      const a = d * PASO;
      const cerca = Math.abs(a) < Math.PI / 2 ? Math.cos(a) : 0;
      nodo.style.transform = `translateX(${Math.sin(a) * r}px) rotateY(${-a * 38}deg) scale(${0.45 + 0.55 * cerca})`;
      nodo.style.opacity = String(cerca ** 3);
      nodo.style.zIndex = String(Math.round(cerca * 100));
      nodo.style.visibility = cerca > 0.02 ? "visible" : "hidden";
    }
  }
  function irA(meta: number, ms: number) {
    cancelAnimationFrame(marco.current);
    destino.current = meta;
    const desde = pos.current, empieza = performance.now();
    const paso = (ahora: number) => {
      const t = ms ? Math.min(1, Math.max(0, (ahora - empieza) / ms)) : 1;
      pos.current = desde + (meta - desde) * (1 - (1 - t) ** 3);
      pintar();
      if (t < 1) marco.current = requestAnimationFrame(paso);
    };
    if (ms) marco.current = requestAnimationFrame(paso); else paso(empieza);
  }
  function elegir(meta: number, ms = 320) {
    irA(meta, duracionGiro(0) ? ms : 0);
    const p = prendas[resto(meta, base)];
    if ((p?.id ?? null) !== valor) alElegir(p?.id ?? null);
  }

  // Lo elegido puede cambiar desde fuera: «Otro outfit» la hace girar hasta la nueva; lo que se arrastra ya está en su sitio
  const ultima = useRef(tirada);
  const primera = useRef(true);
  useLayoutEffect(() => {
    const i = valor === undefined ? -1 : prendas.findIndex((p) => (p?.id ?? null) === valor);
    const alAbrir = primera.current;
    primera.current = false;
    const tocaGirar = ultima.current !== tirada && !fija;
    ultima.current = tirada;
    if (i < 0 || (!tocaGirar && destino.current !== null && resto(destino.current, base) === i)) return pintar();
    if (alAbrir) return irA(i, 0);
    const desde = Math.round(pos.current);
    let pasos = resto(i - desde, base);
    while (pasos < 6 && base > 1) pasos += base;
    irA(desde + pasos, duracionGiro(turno));
  }, [valor, prendas, tirada]);
  useEffect(() => {
    addEventListener("resize", pintar);
    return () => { removeEventListener("resize", pintar); cancelAnimationFrame(marco.current); };
  }, [total]);

  const largo = () => radio() * Math.sin(PASO);
  function bajar(e: PointerEvent) {
    if (base < 2 || e.button) return;
    cancelAnimationFrame(marco.current);
    dedo.current = { x: e.clientX, y: e.clientY, desde: pos.current, ultimo: e.clientX, cuando: e.timeStamp, ritmo: 0, movido: false };
  }
  function mover(e: PointerEvent) {
    const d = dedo.current;
    if (!d) return;
    if (!d.movido) {
      if (Math.abs(e.clientX - d.x) < 6) return;
      d.movido = true;
      caja.current?.setPointerCapture?.(e.pointerId);
    }
    const ms = Math.max(1, e.timeStamp - d.cuando);
    d.ritmo = 0.6 * d.ritmo + 0.4 * ((e.clientX - d.ultimo) / ms);
    d.ultimo = e.clientX; d.cuando = e.timeStamp;
    pos.current = d.desde - (e.clientX - d.x) / largo();
    pintar();
  }
  function soltar(e: PointerEvent, cancelado = false) {
    const d = dedo.current;
    if (!d) return;
    dedo.current = null;
    if (d.movido) {
      const impulso = cancelado || e.timeStamp - d.cuando > 80 ? 0 : (-d.ritmo * 190) / largo();
      return elegir(Math.round(pos.current + Math.max(-base, Math.min(base, impulso))), 320 + Math.min(500, Math.abs(impulso) * 90));
    }
    if (cancelado) return elegir(Math.round(pos.current));
    const c = caja.current!.getBoundingClientRect();
    const lado = e.clientX - (c.left + c.width / 2);
    elegir(Math.round(pos.current) + (Math.abs(lado) > largo() * 0.6 ? Math.sign(lado) : 0));
  }

  const actual = valor === undefined ? undefined : prendas.find((p) => (p?.id ?? null) === valor);
  const girar = (n: number) => elegir(Math.round(destino.current ?? pos.current) + n);
  const flecha = "absolute top-1/2 z-[110] grid size-10 -translate-y-1/2 place-items-center text-xl text-suave max-lg:pointer-events-none max-lg:opacity-0 max-lg:focus-visible:opacity-100";
  return (
    <div role="group" aria-label={nombre} className={`relative min-h-0 ${className}`}>
      <div ref={caja} onPointerDown={bajar} onPointerMove={mover} onPointerUp={soltar} onPointerCancel={(e) => soltar(e, true)}
        className={`absolute inset-0 touch-pan-y select-none overflow-x-clip [perspective:900px] ${base > 1 ? "cursor-grab active:cursor-grabbing" : ""}`}>
        {Array.from({ length: total }, (_, i) => {
          const p = prendas[i % base];
          return <div key={i} ref={(n) => { nodos.current[i] = n; }} aria-hidden className="absolute inset-0 grid place-items-center opacity-0 will-change-transform">
            {!p ? <span className="dato">Sin abrigo</span>
              : p.foto_outfit_id ? <img src={urlRecorte(p.foto_outfit_id)} alt="" draggable={false} className="recortada absolute inset-0 m-auto max-h-full max-w-[62%] object-contain" />
              : <Silueta p={p} className="absolute inset-0 m-auto max-h-full max-w-[42%]" />}
          </div>;
        })}
      </div>
      <span className="sr-only" aria-live="polite">{actual === undefined ? "" : actual?.nombre ?? "Sin abrigo"}</span>
      {base > 1 && <><button className={`${flecha} left-9`} aria-label={`${nombre}: anterior`} onClick={() => girar(-1)}>‹</button><button className={`${flecha} right-0`} aria-label={`${nombre}: siguiente`} onClick={() => girar(1)}>›</button></>}
      {actual && base > 1 && <button className={`absolute -left-2 top-1/2 z-[110] grid size-10 -translate-y-1/2 place-items-center rounded-full lg:left-0 ${fija ? "bg-tinta text-white" : "bg-fondo/80 text-suave"}`} aria-pressed={fija} aria-label={`Dejar fijo: ${actual.nombre ?? nombre}`} title={fija ? "Fija: no gira" : "Dejar fija"} onClick={alFijar}><Candado cerrado={fija} /></button>}
    </div>);
}
