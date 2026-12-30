/** Una prenda sin foto, dibujada con su color: lo que aún no se tiene o lo que está por fotografiar. */
import type { ReactNode } from "react";
import type { Prenda } from "../api";

interface Dibujo { caja: string; forma: string; detalle?: ReactNode }
const MANGA_LARGA = "M31 11 L42 7 Q50 14 58 7 L69 11 L83 28 L93 78 L81 81 L72 46 V92 H28 V46 L19 81 L7 78 L17 28 Z";
const MANGA_CORTA = "M31 11 L42 7 Q50 14 58 7 L69 11 L92 31 L81 45 L72 38 V92 H28 V38 L19 45 L8 31 Z";
const CUELLO = "M42 7 L50 20 L58 7 M50 20 V92";
const SOLAPAS = "M42 7 L50 40 L58 7 M50 40 V92 M42 7 L36 24 L42 27 L50 40 L58 27 L64 24 L58 7";
const ABRIGO = "M24 9 L31 6 L36 12 L41 6 L48 9 L58 20 L67 66 L57 69 L52 42 V97 H20 V42 L15 69 L5 66 L14 20 Z";

const DIBUJOS: Record<string, Dibujo> = {
  camiseta: { caja: "0 0 100 98", forma: MANGA_CORTA, detalle: <path d="M39 8 Q50 20 61 8" /> },
  polo: { caja: "0 0 100 98", forma: MANGA_CORTA, detalle: <path d="M42 7 L46 19 L50 13 L54 19 L58 7 M50 13 V36" /> },
  camisa: { caja: "0 0 100 98", forma: MANGA_LARGA, detalle: <path d="M42 7 L45 20 L50 13 L55 20 L58 7 M50 13 V92 M57 38 H66 V49 H57 Z" /> },
  jersey: { caja: "0 0 100 98", forma: MANGA_LARGA, detalle: <path d="M39 8 Q50 21 61 8 M28 86 H72 M8.500 72 L20 75 M91.500 72 L80 75" /> },
  chaqueta: { caja: "0 0 100 98", forma: MANGA_LARGA, detalle: <path d={`${CUELLO} M34 64 H44 M56 64 H66`} /> },
  americana: { caja: "0 0 100 98", forma: MANGA_LARGA, detalle: <path d={`${SOLAPAS} M32 66 H43 M57 66 H68`} /> },
  abrigo: { caja: "0 0 72 102", forma: ABRIGO, detalle: <path d="M31 6 L36 38 L41 6 M36 38 V97 M25 60 H32 M40 60 H47" /> },
  pantalon: { caja: "0 0 60 100", forma: "M15 4 H45 L53 96 H36 L30 32 L24 96 H7 Z", detalle: <path d="M14.500 11 H45.500 M30 11 V32 M19 11 L16 24 M41 11 L44 24" /> },
  corto: { caja: "0 0 72 64", forma: "M15 6 H57 L67 56 H41 L36 32 L31 56 H5 Z", detalle: <path d="M13.500 13 H58.500 M36 13 V32" /> },
  zapatilla: { caja: "0 0 100 52", forma: "M7 38 V16 Q9 9 17 12 Q26 17 36 9 L41 8 Q50 20 66 24 Q90 27 94 38 Z", detalle: <><path d="M41 8 L33 18 M46 14 L38 23 M53 19 L46 27" /><path d="M5 38 H95 Q96 46 90 46 H10 Q5 46 5 38 Z" fill="#f8f7f4" stroke="#1c1d1f" strokeOpacity={.55} /></> },
  zapato: { caja: "0 0 100 50", forma: "M8 38 V15 Q10 9 18 12 Q28 16 37 9 Q48 19 64 23 Q91 27 94 38 Z", detalle: <><path d="M37 9 Q33 20 42 27 Q52 30 58 21.500 M71 25 Q66 31 68 38" /><path d="M6 38 H94 V42 H30 V45 H7 Z" fill="#2a2522" /></> },
  mocasin: { caja: "0 0 100 46", forma: "M8 34 V15 Q10 9 19 13 Q30 20 44 16 Q52 17 66 20 Q91 24 94 34 Z", detalle: <><path d="M44 16 Q41 26 50 29 Q64 31 70 21 M53 17.500 L50 29 M60 19 L58 30" /><path d="M6 34 H94 V38 H30 V41 H7 Z" fill="#2a2522" /></> },
  bota: { caja: "0 0 84 80", forma: "M12 6 H44 V34 Q52 42 66 45 Q78 49 79 66 H12 Z", detalle: <><path d="M44 12 L36 14 M44 20 L36 22 M44 28 L36 30 M36 8 V34 Q42 44 50 41" /><path d="M10 66 H80 V71 H34 V75 H11 Z" fill="#2a2522" /></> },
  sandalia: { caja: "0 0 100 44", forma: "M6 32 Q8 27 20 28 Q50 30 62 24 Q84 20 94 30 V37 H6 Z", detalle: <path d="M58 26 Q66 4 84 23 M12 28 Q16 6 32 12 L58 26" /> },
  otro: { caja: "0 0 80 80", forma: "M14 22 H66 L70 70 H10 Z", detalle: <path d="M28 22 Q28 8 40 8 Q52 8 52 22" /> },
};
const DE_TIPO: Record<string, string> = {
  camiseta: "camiseta", "camiseta de tirantes": "camiseta", polo: "polo", camisa: "camisa", jersey: "jersey", sudadera: "jersey", "cárdigan": "chaqueta", sobrecamisa: "chaqueta", chaleco: "chaqueta", cazadora: "chaqueta", "plumífero": "chaqueta",
  americana: "americana", abrigo: "abrigo", gabardina: "abrigo", "pantalón corto": "corto", "bañador": "corto", zapatillas: "zapatilla", zapatos: "zapato", mocasines: "mocasin", botas: "bota", sandalias: "sandalia",
};
const DE_PAPEL: Record<string, string> = { arriba: "jersey", capa: "chaqueta", abajo: "pantalon", calzado: "zapatilla" };

const oscuro = (hex: string) => { const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)); return r * .3 + g * .59 + b * .11 < 110; };

export function Silueta({ p, className = "" }: { p: Pick<Prenda, "nombre" | "tipo" | "papel" | "tono_hex">; className?: string }) {
  const d = DIBUJOS[DE_TIPO[p.tipo ?? ""] ?? DE_PAPEL[p.papel ?? ""] ?? "otro"];
  const color = p.tono_hex ?? "#cfcfcb";
  return (
    <svg viewBox={d.caja} role="img" aria-label={p.nombre ?? p.tipo ?? "Prenda"} className={className} strokeLinejoin="round" strokeLinecap="round">
      <path d={d.forma} fill={color} stroke="#1c1d1f" strokeOpacity={.55} strokeWidth={1.2} strokeDasharray="3 2.500" />
      <g fill="none" stroke={oscuro(color) ? "#fff" : "#1c1d1f"} strokeOpacity={.4} strokeWidth={1.1}>{d.detalle}</g>
    </svg>);
}
