import { useState } from "react";
import { useCasas, useVocabulario } from "../datos";

export interface FiltrosArmario { texto?: string; papel?: string; casa?: string; tono?: string; corte?: string; tejido?: string; estado?: string }
export const CAMPOS = ["texto", "papel", "casa", "tono", "corte", "tejido", "estado"] as const;
const PAPELES: [string | undefined, string][] = [[undefined, "Todo"], ["arriba", "Arriba"], ["capa", "Capa"], ["abajo", "Abajo"], ["calzado", "Calzado"], ["accesorio", "Accesorios"]];
const ESTADOS: [string, string][] = [["borrador", "Borradores"], ["deseada", "Deseadas"], ["archivada", "Ya no las tengo"]];

export function Filtros({ filtros, cambiar }: { filtros: FiltrosArmario; cambiar: (f: FiltrosArmario) => void }) {
  const { data: v } = useVocabulario();
  const { data: c } = useCasas();
  const extra = (["casa", "tono", "corte", "tejido", "estado"] as const).filter((k) => filtros[k]).length;
  const [abierto, setAbierto] = useState(extra > 0);
  const elegir = (k: keyof FiltrosArmario, nombre: string, opciones: [string, string][]) => (
    <label className="flex flex-col gap-1"><span className="dato">{nombre}</span>
      <select className="campo" value={filtros[k] ?? ""} onChange={(e) => cambiar({ ...filtros, [k]: e.target.value || undefined })}>
        <option value="">{k === "estado" ? "En uso" : "Todos"}</option>{opciones.map(([valor, texto]) => <option key={valor} value={valor}>{texto}</option>)}
      </select></label>);
  const iguales = (l: string[] = []) => l.map((x): [string, string] => [x, x]);
  return (
    <div className="flex flex-col gap-4">
      <input type="search" className="campo" aria-label="Buscar" placeholder="Busca: balloon, crudo, 4860/106…" defaultValue={filtros.texto ?? ""} onChange={(e) => cambiar({ ...filtros, texto: e.target.value || undefined })} />
      <div className="-mx-[18px] flex gap-[18px] overflow-x-auto px-[18px] text-suave [scrollbar-width:none] lg:mx-0 lg:px-0">
        {PAPELES.map(([valor, nombre]) => (
          <button key={nombre} aria-pressed={filtros.papel === valor} onClick={() => cambiar({ ...filtros, papel: valor })}
            className="shrink-0 border-b-2 border-transparent py-2 aria-pressed:border-tinta aria-pressed:font-semibold aria-pressed:text-tinta">{nombre}</button>))}
        <button className="shrink-0 py-2" aria-expanded={abierto} onClick={() => setAbierto(!abierto)}>{extra ? `Más filtros (${extra})` : "Más filtros"}</button>
      </div>
      {abierto && <div className="grid grid-cols-2 gap-x-5 gap-y-3 lg:grid-cols-5">
        {elegir("casa", "Casa", iguales(c?.casas))}{elegir("tono", "Tono", iguales(Object.keys(v?.tonos ?? {})))}{elegir("corte", "Corte", iguales(v?.corte))}{elegir("tejido", "Tejido", iguales(v?.tejido))}{elegir("estado", "Estado", ESTADOS)}
      </div>}
    </div>);
}
