import { Link } from "@tanstack/react-router";
import { diaBreve, type DiaSemana } from "../semana";
import { Conjunto, type Mapa } from "./Conjunto";
import { Tiempo } from "./Tiempo";

/** Varios días de un vistazo: fecha, tiempo y outfit. Cada uno se abre. */
export function Dias({ dias, mapa, nombre, casa }: { dias: DiaSemana[]; mapa: Mapa; nombre: string; casa?: string | null }) {
  return <ul aria-label={nombre} className="grid grid-cols-3 gap-x-3 gap-y-6 lg:gap-x-8">{dias.map((d) => <li key={d.fecha} className="min-w-0">
    <Link to="/semana" search={{ dia: d.fecha }} className="block">
      <span className="block font-semibold leading-tight">{diaBreve(d.fecha)}</span>
      <span className="flex min-h-5 items-center">{d.tiempo ? <Tiempo t={d.tiempo} /> : <span className="dato">Sin previsión</span>}</span>
      {d.ciudad && casa !== undefined && d.casa !== casa && <span className="dato block truncate">En {d.ciudad}</span>}
      <span className="mt-2 block">{d.prendas.length ? <Conjunto ids={d.prendas} mapa={mapa} /> : <span className="dato grid aspect-[4/5] place-items-center border border-dashed border-[#b9bab8] p-1 text-center">Nada que proponer</span>}</span>
      {d.estado === "plan" && <span className={`mt-1 block text-[13px] font-semibold ${d.avisos.length ? "text-duda" : "text-si"}`}>{d.avisos.length ? "Fijado, revísalo" : "Fijado"}</span>}
    </Link></li>)}</ul>;
}
