import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { pedir, type Prenda, type PrendaDetalle } from "../api";
import { useCasas, useRefrescar, useVocabulario } from "../datos";
import { Aviso } from "./piezas";

type Campo = keyof Prenda;
const LISTAS: Campo[] = ["estilos"];
const TEXTOS: [Campo, string][] = [["talla", "Talla"], ["marca", "Marca"], ["referencia", "Referencia"], ["codigo_color", "Código de color"], ["composicion", "Composición"], ["estampado", "Estampado"], ["estilos", "Estilos, separados por comas"]];
const FORMALIDAD = ["Deporte", "Calle", "Arreglado informal", "Oficina", "Traje"];

const aTexto = (v: unknown) => (Array.isArray(v) ? v.join(", ") : v == null ? "" : String(v));
function aValor(campo: Campo, texto: string): unknown {
  const t = texto.trim();
  if (LISTAS.includes(campo)) return t ? t.split(",").map((x) => x.trim()).filter(Boolean) : [];
  if (!t) return null;
  return campo === "precio" ? Number(t.replace(",", ".")) : campo === "formalidad" ? Number(t) : t;
}

export function EditorPrenda({ prenda, cerrar }: { prenda: PrendaDetalle; cerrar: () => void }) {
  const { data: v } = useVocabulario();
  const { data: c } = useCasas();
  const refrescar = useRefrescar();
  const [cambios, setCambios] = useState<Partial<Record<Campo, unknown>>>({});
  const guardar = useMutation({
    mutationFn: () => pedir(`/api/prendas/${prenda.id}`, { method: "PATCH", json: cambios }),
    onSuccess: async () => { await refrescar(); cerrar(); },
  });
  const poner = (campo: Campo, valor: unknown) => setCambios(({ [campo]: _, ...resto }) =>
    JSON.stringify(valor) === JSON.stringify(prenda[campo] ?? null) ? resto : { ...resto, [campo]: valor });
  const actual = (campo: Campo) => (campo in cambios ? cambios[campo] : prenda[campo]);
  const texto = (campo: Campo, nombre: string, extra = {}) => <label key={campo} className="flex flex-col gap-1"><span className="dato">{nombre}</span>
    <input className="campo" defaultValue={aTexto(prenda[campo])} onChange={(e) => poner(campo, aValor(campo, e.target.value))} {...extra} /></label>;
  const lista = (campo: Campo, nombre: string, opciones: [string, string][]) => {
    const suyo = aTexto(prenda[campo]);
    const todas = suyo && !opciones.some(([o]) => o === suyo) ? [[suyo, suyo] as [string, string], ...opciones] : opciones;
    return <label className="flex flex-col gap-1"><span className="dato">{nombre}</span>
      <select className="campo" value={aTexto(actual(campo))} onChange={(e) => poner(campo, aValor(campo, e.target.value))}><option value="">Sin decir</option>{todas.map(([o, t]) => <option key={o} value={o}>{t}</option>)}</select></label>;
  };
  const iguales = (l: string[] = []) => l.map((x): [string, string] => [x, x]);
  const temporadas = (actual("temporadas") as string[]) ?? [];
  return (
    <form className="flex flex-col gap-5" onSubmit={(e: FormEvent) => { e.preventDefault(); if (Object.keys(cambios).length) guardar.mutate(); else cerrar(); }}>
      {texto("nombre", "Nombre")}
      <div className="grid grid-cols-2 gap-x-5 gap-y-4">
        {lista("tipo", "Tipo", iguales(v?.tipo))}{lista("tono", "Tono", iguales(Object.keys(v?.tonos ?? {})))}{lista("corte", "Corte", iguales(v?.corte))}{lista("largo", "Largo", iguales(v?.largo))}
        {lista("tejido", "Tejido", iguales(v?.tejido))}{lista("grosor", "Grosor", iguales(v?.grosor))}{lista("logo", "Logo", iguales(v?.logo))}{lista("casa", "Casa", iguales(c?.casas))}
        {lista("formalidad", "Formalidad", FORMALIDAD.map((f, i) => [String(i + 1), f]))}{texto("precio", "Precio (€)", { inputMode: "decimal", pattern: "\\d+([.,]\\d{1,2})?" })}{texto("fecha_compra", "Comprada el", { type: "date" })}
        {TEXTOS.map(([k, n]) => texto(k, n))}
      </div>
      <fieldset><legend className="dato mb-2">Temporadas</legend><div className="flex flex-wrap gap-2">{v?.temporadas.map((t) =>
        <button type="button" key={t} className="sec" aria-pressed={temporadas.includes(t)} onClick={() => poner("temporadas", v.temporadas.filter((x) => (x === t) !== temporadas.includes(x)))}>{t}</button>)}</div></fieldset>
      <label className="flex flex-col gap-1"><span className="dato">Notas</span><textarea className="campo" rows={2} defaultValue={prenda.notas ?? ""} onChange={(e) => poner("notas", aValor("notas", e.target.value))} /></label>
      <Aviso error={guardar.error} />
      <button className="boton" disabled={guardar.isPending}>Guardar cambios</button>
      <button type="button" className="self-center p-2" onClick={cerrar}>Cancelar</button>
    </form>);
}
