import { useMutation } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { useState } from "react";
import { pedir, type Estado, type PrendaDetalle } from "../api";
import { CompararFotos } from "../componentes/CompararFotos";
import { EditorPrenda } from "../componentes/EditorPrenda";
import { Aviso, Cargando, FotoPrenda, Tono } from "../componentes/piezas";
import { BuscarMasFotos, FotosPorCopiar, PegarFoto } from "../componentes/PegarFoto";
import { SubirFoto } from "../componentes/SubirFoto";
import { haFallado } from "../fotosTienda";
import { diaCorto, usePrenda, useRefrescar } from "../datos";

const ORIGEN = { usuario: "", tienda: "de la tienda", etiqueta: "de la etiqueta", foto: "visto en la foto" };
const FORMALIDAD = ["deporte", "calle", "arreglado informal", "oficina", "traje"];

function Ficha({ p }: { p: PrendaDetalle }) {
  const usos = p.usos ? `${p.usos}${p.ultimo_uso ? `, el último el ${diaCorto(p.ultimo_uso)}` : ""}` : "Todavía ninguno";
  const filas: [string, React.ReactNode, string?][] = [
    ["Tono", p.tono && <span className="flex items-center gap-2"><Tono hex={p.tono_hex} grande />{p.tono}</span>, p.tono_hex ? p.origenes.tono : undefined],
    ["Corte", p.corte, p.origenes.corte], ["Tejido", p.composicion ?? p.tejido, p.composicion ? p.origenes.composicion : p.origenes.tejido], ["Grosor", p.grosor, p.origenes.grosor],
    ["Estampado", p.estampado, p.origenes.estampado], ["Talla", p.talla, undefined], ["Casa", p.casa, undefined], ["Usos", usos, undefined],
    ["Formalidad", p.formalidad && FORMALIDAD[p.formalidad - 1], p.origenes.formalidad], ["Temporadas", p.temporadas.join(", "), undefined], ["Estilos", p.estilos.join(", "), undefined],
    ["Precio", p.precio != null && `${p.precio.toLocaleString("es-ES", { minimumFractionDigits: 2 })} €`, undefined], ["Comprada", p.fecha_compra && diaCorto(p.fecha_compra), undefined], ["Notas", p.notas, undefined],
  ];
  return <dl className="grid grid-cols-[auto_1fr] gap-x-[18px] gap-y-2">{filas.filter(([, valor]) => valor).map(([nombre, valor, origen]) => (
    <div key={nombre} className="contents"><dt className="text-suave">{nombre}</dt><dd className="flex min-w-0 flex-wrap items-baseline gap-x-2">{valor}{origen && ORIGEN[origen as keyof typeof ORIGEN] && <span className="text-xs text-suave">{ORIGEN[origen as keyof typeof ORIGEN]}</span>}</dd></div>))}</dl>;
}

export function Prenda() {
  const { id } = useParams({ from: "/prenda/$id" });
  const [editando, setEditando] = useState(false);
  const { data: p, error } = usePrenda(Number(id));
  const refrescar = useRefrescar();
  const estado = useMutation({ mutationFn: (e: Estado) => pedir(`/api/prendas/${id}`, { method: "PATCH", json: { estado: e } }), onSuccess: refrescar });
  return (
    <main className="pantalla">
      <div className="flex items-center justify-between"><Link to="/armario" search={{}} className="py-2">← Armario</Link>{p && !editando && <button className="py-2" onClick={() => setEditando(true)}>Editar</button>}</div>
      <Aviso error={error ?? estado.error} />
      {!p ? !error && <Cargando /> : (
        <div className="grid gap-6 lg:grid-cols-[300px_1fr] lg:gap-11">
          <div className="relative flex h-[360px] justify-center bg-fondo lg:sticky lg:top-8"><FotoPrenda p={p} ancho={960} />{p.foto_procedencia === "ia" && <span className="absolute right-0 top-0 bg-tinta px-2 py-1 text-xs font-semibold text-white">Hecha con IA</span>}</div>
          {editando ? <EditorPrenda key={p.id} prenda={p} cerrar={() => setEditando(false)} /> : (
            <div className="flex max-w-xl flex-col gap-[18px]">
              <div><h1>{p.nombre ?? "Sin nombre"}</h1><p className="dato mt-1.5">{[p.marca, [p.referencia, p.codigo_color].filter(Boolean).join("/")].filter(Boolean).join(" ")}{p.enlace && <> · <a className="underline" href={p.enlace} target="_blank" rel="noreferrer">Ver en la tienda</a></>}</p></div>
              {p.estado !== "activa" && <p className="font-semibold text-duda">{{ borrador: "Es un borrador", deseada: "La quieres, no la tienes", archivada: "Ya no la tienes" }[p.estado]}</p>}
              {p.estado === "deseada" && <Link to="/compras" search={{ prenda: p.id }} className="sec self-start">¿Me la compro?</Link>}
              <Ficha p={p} />
              {p.estado === "activa" && p.papel && p.papel !== "accesorio" && <Link to="/outfits" search={{ p: String(p.id) }} className="sec self-start">Buscarle combinación</Link>}
              <CompararFotos prenda={p} />
              {haFallado(p) && <FotosPorCopiar prenda={p} />}
              <section className="linea"><h2>Añadir más fotos</h2><p className="text-suave">Con varias, el tono sale mejor. También puedes copiar una de cualquier web y pegarla.</p><BuscarMasFotos prenda={p} /><PegarFoto id={p.id} /><SubirFoto prendaId={p.id} modos={["prenda", "etiqueta"]} alSubir={() => void refrescar()} /></section>
              <section className="linea">{p.estado === "activa"
                ? <button className="self-start text-suave underline" disabled={estado.isPending} onClick={() => estado.mutate("archivada")}>Ya no la tengo</button>
                : <button className="sec self-start" disabled={estado.isPending} onClick={() => estado.mutate("activa")}>{p.estado === "borrador" ? "Guardar en el armario" : "La tengo"}</button>}</section>
            </div>)}
        </div>)}
    </main>);
}
