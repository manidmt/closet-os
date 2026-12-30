import { Link, useSearch } from "@tanstack/react-router";
import { useMemo } from "react";
import { aTexto, Conjunto } from "../componentes/Conjunto";
import { Aviso, Cabecera, Cargando, Tono } from "../componentes/piezas";
import { Tiempo } from "../componentes/Tiempo";
import { diaLargo, haceDias, hoy, usePrendas } from "../datos";
import { useDiaDe, useFijar } from "../semana";

/** Un día que está por venir: su outfit entero, por qué ese, y fijarlo o cambiarlo. */
export function Semana() {
  const { dia: pedido } = useSearch({ from: "/semana" });
  const fecha = pedido ?? haceDias(-1);
  const { dia: d, error, cargando } = useDiaDe(fecha);
  const { data: prendas } = usePrendas({ estado: "todas" });
  const mapa = useMemo(() => new Map(prendas?.map((x) => [x.id, x])), [prendas]);
  const fijar = useFijar();
  return (
    <main className="pantalla">
      <Cabecera titulo={diaLargo(fecha)}><Link to="/" className="p-2 underline">Volver</Link></Cabecera>
      <Aviso error={fijar.error ?? error} />
      {!d ? !error && (cargando ? <Cargando /> : <p>Ese día queda fuera de la semana.</p>) : <div className="grid gap-5 lg:grid-cols-[minmax(0,380px)_minmax(260px,1fr)] lg:items-center lg:gap-14">
        <div className="flex flex-col gap-4">
          <p className="flex flex-wrap items-center gap-x-3">{d.tiempo ? <Tiempo t={d.tiempo} grande /> : <span className="text-suave">Sin previsión</span>}{d.ciudad && <span className="text-suave">{d.ciudad}</span>}</p>
          {d.prendas.length > 0 && <div className="mx-auto w-full max-w-[290px] lg:max-w-none"><Conjunto ids={d.prendas} mapa={mapa} /></div>}
        </div>
        <div className="flex flex-col gap-4">
          {d.prendas.length > 0 ? <div>{d.titulo && <h2 className="text-lg leading-tight">{d.titulo}</h2>}{d.motivo && <p className="mt-1">{d.motivo}</p>}{d.avisos.map((a) => <p key={a} className="mt-1 text-duda">{a}</p>)}</div>
            : <p>No encuentro nada que pegue para ese día con la ropa que habrá allí.</p>}
          {(d.estado === "propuesta" || d.estado === "plan") && <>
            {d.estado === "propuesta" ? <button className="boton lg:max-w-sm" disabled={fijar.isPending} onClick={() => fijar.mutate({ fecha, prendas: d.prendas })}>Fijar este outfit</button> : <p className="font-semibold text-si">Fijado para este día</p>}
            <div className="flex flex-wrap gap-2"><Link to="/outfits" search={{ p: aTexto(d.prendas), dia: fecha }} className="sec">Cambiar</Link>
              {d.estado === "plan" && <button className="sec" disabled={fijar.isPending} onClick={() => fijar.mutate({ fecha, prendas: null })}>Soltar</button>}</div></>}
          {d.outfit_id !== null && fecha <= hoy() && <Link to="/dia/$id" params={{ id: String(d.outfit_id) }} className="sec self-start">Ver lo apuntado</Link>}
          <ul className="flex flex-col">{d.prendas.map((i) => mapa.get(i)).map((x) => x && <li key={x.id}><Link to="/prenda/$id" params={{ id: String(x.id) }} className="flex items-baseline gap-2 py-1.5"><Tono hex={x.tono_hex} /><span>{x.nombre ?? "Sin nombre"}</span></Link></li>)}</ul>
        </div>
      </div>}
    </main>);
}
