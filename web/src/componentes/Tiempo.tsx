import type { ReactNode } from "react";
import type { Cielo, Tiempo as DatosTiempo } from "../semana";

const nube = <path d="M7 17h10a3.5 3.5 0 0 0 .6-6.95A5.5 5.5 0 0 0 7.1 9.5 3.8 3.8 0 0 0 7 17Z" />;
const alta = <g transform="translate(0 -3)">{nube}</g>;
const DIBUJOS: Record<Cielo, ReactNode> = {
  sol: <><circle cx="12" cy="12" r="4" /><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M18.4 5.6 17 7M7 17l-1.4 1.4" /></>,
  nubes: nube,
  niebla: <path d="M4 8h12M7 12h13M4 16h13" />,
  lluvia: <>{alta}<path d="m9 17-1 3M13 17l-1 3M17 17l-1 3" /></>,
  nieve: <>{alta}<path d="M8 18h.01M12 20h.01M16 18h.01M12 17h.01" strokeWidth="2.4" /></>,
  tormenta: <>{alta}<path d="m13 15-2.5 3.5h3L11 22" /></>,
};
const NOMBRES: Record<Cielo, string> = { sol: "Sol", nubes: "Nubes", niebla: "Niebla", lluvia: "Lluvia", nieve: "Nieve", tormenta: "Tormenta" };

/** Cielo, máxima y mínima. En grande dice también la probabilidad de lluvia. */
export function Tiempo({ t, grande }: { t: DatosTiempo; grande?: boolean }) {
  const moja = t.cielo === "lluvia" || t.cielo === "nieve" || t.cielo === "tormenta" || t.llueve;
  return <span className={`inline-flex items-center gap-1 whitespace-nowrap [font-variant-numeric:tabular-nums] ${grande ? "" : "text-[13px] text-suave"}`}>
    <svg viewBox="0 0 24 24" role="img" aria-label={NOMBRES[t.cielo]} className={grande ? "size-6" : "size-[18px]"} fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><title>{NOMBRES[t.cielo]}</title>{DIBUJOS[t.cielo]}</svg>
    <span>{t.maxima}° / {t.minima}°</span>
    {grande && moja && t.prob !== null && <span className="text-suave">· {t.prob} % de {t.cielo === "nieve" ? "nieve" : "lluvia"}</span>}
  </span>;
}
