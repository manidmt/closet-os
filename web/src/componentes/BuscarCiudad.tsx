import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { pedir } from "../api";
import { usePonerCiudad, type Ciudad } from "../semana";
import { Aviso } from "./piezas";

/** Se escribe, se espera un momento y se elige de la lista: hay muchos Santiagos. */
export function BuscarCiudad({ alElegir, ocupado }: { alElegir: (c: Ciudad) => void; ocupado?: boolean }) {
  const [texto, setTexto] = useState("");
  const [buscado, setBuscado] = useState("");
  useEffect(() => { const t = setTimeout(() => setBuscado(texto.trim()), 350); return () => clearTimeout(t); }, [texto]);
  const { data, error, isFetching } = useQuery({ queryKey: ["buscar-ciudad", buscado], enabled: buscado.length > 1, staleTime: Infinity, retry: false, queryFn: () => pedir<Ciudad[]>(`/api/ciudades?texto=${encodeURIComponent(buscado)}`) });
  return <div className="flex flex-col gap-3">
    <input type="search" className="campo" aria-label="Ciudad" placeholder="Escribe la ciudad o el pueblo" autoComplete="off" value={texto} onChange={(e) => setTexto(e.target.value)} />
    <Aviso error={error} />
    {isFetching && <p className="dato" role="status">Buscando…</p>}
    {data && !data.length && <p>No encuentro ese sitio.</p>}
    {!!data?.length && <ul>{data.map((c) => <li key={`${c.lat},${c.lon}`}><button className="flex w-full flex-wrap items-baseline gap-x-2 border-b border-linea py-3 text-left" disabled={ocupado} onClick={() => alElegir(c)}><span className="font-semibold">{c.nombre}</span><span className="dato">{c.detalle}</span></button></li>)}</ul>}
  </div>;
}

/** Pregunta en qué ciudad está una casa. */
export function CiudadDeCasa({ casa, cerrar }: { casa: string; cerrar: () => void }) {
  const caja = useRef<HTMLDialogElement>(null);
  useEffect(() => { caja.current?.showModal(); }, []);
  const poner = usePonerCiudad(cerrar);
  return <dialog ref={caja} onClose={cerrar} aria-label={`Ciudad de ${casa}`} className="m-0 h-dvh max-h-none w-full max-w-none bg-fondo p-[18px] text-tinta sm:m-auto sm:h-[70dvh] sm:max-w-md">
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-4"><h2 className="text-lg">¿En qué ciudad está {casa}?</h2><button className="p-2" onClick={cerrar}>Cerrar</button></div>
      <Aviso error={poner.error} />
      <BuscarCiudad ocupado={poner.isPending} alElegir={(ciudad) => poner.mutate({ casa, ciudad })} />
    </div>
  </dialog>;
}
