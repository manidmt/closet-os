import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { pedir, urlRecorte, type Papel, type Prenda } from "../api";
import { BuscarCiudad } from "../componentes/BuscarCiudad";
import type { Mapa } from "../componentes/Conjunto";
import { Dias } from "../componentes/Dias";
import { ElegirPrenda } from "../componentes/ElegirPrenda";
import { Aviso, Cabecera, Cargando, FotoPrenda } from "../componentes/piezas";
import { haceDias, hoy, useCasas, usePrendas, useRefrescar } from "../datos";
import { cuantas, cuantosDias, deFechaAFecha, useCiudades, useMaleta, usePonerCiudad, type Ciudad, type Maleta as Datos } from "../semana";

const prendasTexto = (n: number) => cuantas(n, "prenda", "prendas");

function Nueva({ actual, casas }: { actual: string; casas: string[] }) {
  const refrescar = useRefrescar();
  const { data: ciudades } = useCiudades();
  const [destino, setDestino] = useState<string | null>(null); // una casa, o «» para otra ciudad
  const [ciudad, setCiudad] = useState<Ciudad | null>(null);
  const [ida, setIda] = useState(haceDias(-1));
  const [vuelta, setVuelta] = useState(haceDias(-3));
  const poner = usePonerCiudad();
  const hacer = useMutation({
    mutationFn: () => pedir("/api/maleta", { json: { ida, vuelta, ...(destino ? { casa: destino } : { ciudad: { nombre: ciudad!.nombre, lat: ciudad!.lat, lon: ciudad!.lon } }) } }),
    onSuccess: refrescar,
  });
  const dias = ida && vuelta ? cuantosDias(ida, vuelta) : 0;
  const bien = destino !== null && (destino !== "" || ciudad) && dias > 0 && dias <= 31;
  return <div className="flex max-w-md flex-col gap-6">
    <section className="flex flex-col gap-3"><h2>¿A dónde vas?</h2>
      <div className="flex flex-wrap gap-2">
        {casas.filter((c) => c !== actual).map((c) => <button key={c} className="sec" aria-pressed={destino === c} onClick={() => setDestino(c)}>{c}{ciudades?.[c] && <span className="ml-1.5 text-suave">{ciudades[c]}</span>}</button>)}
        <button className="sec" aria-pressed={destino === ""} onClick={() => setDestino("")}>Otra ciudad</button>
      </div>
      {destino && ciudades && !ciudades[destino] && <><p>¿En qué ciudad está {destino}? Así cuento con el tiempo que hará. Puedes seguir sin decirlo.</p><Aviso error={poner.error} />
        <BuscarCiudad key={destino} ocupado={poner.isPending} alElegir={(c) => poner.mutate({ casa: destino, ciudad: c })} /></>}
      {destino === "" && (ciudad ? <p>{ciudad.nombre} <span className="dato">{ciudad.detalle}</span> <button className="ml-2 underline" onClick={() => setCiudad(null)}>Cambiar</button></p> : <BuscarCiudad alElegir={setCiudad} />)}
    </section>
    <section className="flex flex-col gap-3"><h2>¿Cuándo?</h2>
      <div className="grid grid-cols-2 gap-5">
        <label className="flex min-w-0 flex-col gap-1"><span className="dato">Ida</span><input type="date" className="campo" value={ida} min={hoy()} onChange={(e) => { const v = e.target.value; if (v && vuelta < v) setVuelta(v); setIda(v); }} /></label>
        <label className="flex min-w-0 flex-col gap-1"><span className="dato">Vuelta</span><input type="date" className="campo" value={vuelta} min={ida} onChange={(e) => setVuelta(e.target.value)} /></label>
      </div>
      <p className="dato">{dias > 31 ? "Como mucho, 31 días" : dias > 0 ? cuantas(dias, "día", "días") : "La vuelta tiene que ser después de la ida"}</p>
    </section>
    <Aviso error={hacer.error} />
    <button className="boton" disabled={!bien || hacer.isPending} onClick={() => hacer.mutate()}>{hacer.isPending ? "Eligiendo qué meter…" : "Hacer la maleta"}</button>
  </div>;
}

const Mini = ({ p }: { p: Prenda }) => (p.foto_outfit_id ? <img src={urlRecorte(p.foto_outfit_id)} alt="" loading="lazy" className="recortada max-h-full max-w-full object-contain" /> : <FotoPrenda p={p} />);

/** Una fila con su casilla, la foto y lo que se le puede hacer. */
function Fila({ p, marcada, alMarcar, ocupado, children }: { p: Prenda; marcada: boolean; alMarcar: (si: boolean) => void; ocupado?: boolean; children?: React.ReactNode }) {
  return <li className="flex items-center gap-2 border-b border-linea py-2">
    <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-3"><input type="checkbox" className="size-5 shrink-0 accent-tinta" aria-label={p.nombre ?? "Prenda"} checked={marcada} disabled={ocupado} onChange={(e) => alMarcar(e.target.checked)} />
      <span className="flex h-14 w-12 shrink-0 items-center justify-center"><Mini p={p} /></span><span className="min-w-0 leading-tight">{p.nombre ?? "Sin nombre"}</span></label>{children}</li>;
}

function Preparando({ m, mapa, prendas }: { m: Datos; mapa: Mapa; prendas: Prenda[] }) {
  const cliente = useQueryClient();
  const refrescar = useRefrescar();
  const [buscando, setBuscando] = useState<{ quitar?: number; papel?: Papel } | null>(null);
  const [saliendo, setSaliendo] = useState(false);
  const alLlegar = async (n: Datos | null) => { cliente.setQueryData(["maleta"], n); await refrescar(); };
  const marcar = useMutation({ mutationFn: ({ id, si }: { id: number; si: boolean }) => pedir<Datos>(`/api/maleta/${m.id}/prendas/${id}`, { method: "PUT", json: { dentro: si } }), onSuccess: alLlegar });
  const editar = useMutation({ mutationFn: (c: { quitar: number[]; poner: number[] }) => pedir<Datos>(`/api/maleta/${m.id}`, { method: "PATCH", json: c }), onSuccess: alLlegar });
  const llegar = useMutation({ mutationFn: (ids: number[]) => pedir<Datos>(`/api/maleta/${m.id}/llegar`, { json: { prendas: ids } }), onSuccess: async (n) => { await cliente.invalidateQueries({ queryKey: ["casas"] }); await alLlegar(n); } });
  const borrar = useMutation({ mutationFn: () => pedir(`/api/maleta/${m.id}`, { method: "DELETE" }), onSuccess: () => alLlegar(null) });
  const lleva = m.prendas.map((i) => mapa.get(i)).filter((p): p is Prenda => !!p);
  const alli = m.alli.map((i) => mapa.get(i)).filter((p): p is Prenda => !!p);
  const ocupado = editar.isPending || llegar.isPending;
  const toca = hoy() >= m.ida;
  const irme = () => (m.prendas.length && m.marcadas.length < m.prendas.length ? setSaliendo(true) : llegar.mutate(m.prendas));
  const salir = saliendo ? <div className="linea"><p className="font-semibold">{m.marcadas.length ? `Has marcado ${m.marcadas.length} de ${m.prendas.length}. ¿Qué te has llevado?` : "No has marcado nada. ¿Qué te has llevado?"}</p>
      <div className="flex flex-wrap gap-2"><button className="sec" disabled={ocupado} onClick={() => llegar.mutate(m.prendas)}>Todo</button>{m.marcadas.length > 0 ? <button className="sec" disabled={ocupado} onClick={() => llegar.mutate(m.marcadas)}>Solo lo marcado</button> : <button className="sec" disabled={ocupado} onClick={() => llegar.mutate([])}>Nada</button>}<button className="p-2 text-suave" onClick={() => setSaliendo(false)}>Todavía no</button></div></div>
      : <button className={toca ? "boton" : "sec justify-center"} disabled={ocupado} onClick={irme}>Ya estoy allí</button>;
  return <>
    <Aviso error={marcar.error ?? editar.error ?? llegar.error ?? borrar.error} />
    <div className="grid gap-8 lg:grid-cols-[minmax(0,420px)_minmax(0,1fr)] lg:gap-14">
      <section className="flex flex-col gap-3">
        <h2 className="text-lg">{prendasTexto(lleva.length)} {lleva.length === 1 ? "da" : "dan"} para {cuantas(m.outfits, "outfit", "outfits")}</h2>
        {toca && salir /* el día de la ida, lo primero */}
        <ul aria-label="Qué meter">{lleva.map((p) => <Fila key={p.id} p={p} marcada={m.marcadas.includes(p.id)} alMarcar={(si) => marcar.mutate({ id: p.id, si })}>
          <button className="p-2 text-sm text-suave underline" disabled={ocupado} aria-label={`Cambiar ${p.nombre ?? "prenda"}`} onClick={() => setBuscando({ quitar: p.id, papel: p.papel ?? undefined })}>Cambiar</button>
          <button className="grid size-10 shrink-0 place-items-center text-xl text-suave" disabled={ocupado} aria-label={`Quitar ${p.nombre ?? "prenda"}`} onClick={() => editar.mutate({ quitar: [p.id], poner: [] })}>×</button></Fila>)}</ul>
        <button className="sec self-start" disabled={ocupado} onClick={() => setBuscando({})}>Añadir prenda</button>
        {alli.length > 0 && <details><summary className="py-2">En {m.nombre} ya tienes {prendasTexto(alli.length)}</summary><ul className="grid grid-cols-4 gap-2 pt-2">{alli.map((p) => <li key={p.id} className="text-[13px] leading-tight"><span className="mb-1 flex h-20 items-center justify-center"><Mini p={p} /></span>{p.nombre}</li>)}</ul></details>}
        {!toca && salir}
        <p className="dato">{m.casa ? `Al llegar, lo que lleves pasa a estar en ${m.casa}.` : "La ropa no cambia de casa: solo te la llevas."}</p>
        <button className="self-center p-2 text-suave" disabled={borrar.isPending} onClick={() => confirm("¿Borrar esta maleta? La ropa no se toca.") && borrar.mutate()}>Borrar la maleta</button>
      </section>
      {m.dias.length > 0 ? <section className="flex flex-col gap-4"><h2>Un outfit para cada día</h2><Dias dias={m.dias} mapa={mapa} nombre="Un outfit para cada día" /></section>
        : <p>Estas fechas ya han pasado. Si no fuiste, borra la maleta.</p>}
    </div>
    {buscando && <ElegirPrenda papel={buscando.papel} cerrar={() => setBuscando(null)} prendas={prendas.filter((p) => p.estado === "activa" && !m.prendas.includes(p.id) && p.casa !== m.casa && (!buscando.papel || p.papel === buscando.papel))}
      elegir={(p) => { editar.mutate({ quitar: buscando.quitar ? [buscando.quitar] : [], poner: [p.id] }); setBuscando(null); }} />}
  </>;
}

function Alli({ m, mapa }: { m: Datos; mapa: Mapa }) {
  const cliente = useQueryClient();
  const refrescar = useRefrescar();
  const ir = useNavigate();
  const [seQuedan, setSeQuedan] = useState<number[]>([]);
  const volver = useMutation({ mutationFn: () => pedir(`/api/maleta/${m.id}/volver`, { json: { se_quedan: seQuedan } }), onSuccess: async () => { await cliente.invalidateQueries({ queryKey: ["casas"] }); await refrescar(); void ir({ to: "/" }); } });
  const lleva = m.prendas.map((i) => mapa.get(i)).filter((p): p is Prenda => !!p);
  return <div className="grid gap-8 lg:grid-cols-[minmax(0,420px)_minmax(0,1fr)] lg:gap-14">
    <section className="flex flex-col gap-3">
      <Aviso error={volver.error} />
      {m.casa && lleva.length > 0 && <><h2>Al volver, marca lo que se queda aquí</h2>
        <ul aria-label="Lo que has traído">{lleva.map((p) => <Fila key={p.id} p={p} marcada={seQuedan.includes(p.id)} alMarcar={(si) => setSeQuedan((l) => (si ? [...l, p.id] : l.filter((x) => x !== p.id)))} />)}</ul>
        <p className="text-suave">{seQuedan.length ? `${seQuedan.length} ${seQuedan.length === 1 ? "se queda" : "se quedan"} en ${m.casa}` : "Vuelve todo contigo"}</p></>}
      <button className="boton" disabled={volver.isPending} onClick={() => volver.mutate()}>Vuelvo{m.desde ? ` a ${m.desde}` : ""}</button>
    </section>
    {m.dias.length > 0 && <section className="flex flex-col gap-4"><h2>Lo que queda de viaje</h2><Dias dias={m.dias} mapa={mapa} nombre="Lo que queda de viaje" /></section>}
  </div>;
}

export function Maleta() {
  const { data: m, error, isPending } = useMaleta();
  const { data: casas, error: falloCasas } = useCasas();
  const { data: prendas, error: falloPrendas } = usePrendas({ estado: "todas" });
  const mapa = useMemo(() => new Map(prendas?.map((p) => [p.id, p])), [prendas]);
  const fallo = error ?? falloCasas ?? falloPrendas;
  return (
    <main className="pantalla">
      <Cabecera titulo={!m ? "Hacer la maleta" : m.estado === "alli" ? `Estás en ${m.nombre}` : `Maleta para ${m.nombre}`}><Link to="/" className="p-2 underline">Volver</Link></Cabecera>
      {m && <p className="-mt-3 text-suave">{[deFechaAFecha(m.ida, m.vuelta), cuantas(cuantosDias(m.ida, m.vuelta), "día", "días"), m.ciudad !== m.nombre && m.ciudad].filter(Boolean).join(", ")}</p>}
      {m?.tiempo && m.tiempo.estado !== "bien" && m.tiempo.estado !== "pendiente" && <p className="dato">{m.tiempo.estado === "fallo" ? "No llega la previsión: he elegido por la época del año." : "No sé en qué ciudad está: he elegido por la época del año."}</p>}
      <Aviso error={fallo} />
      {isPending || !casas || !prendas ? !fallo && <Cargando /> : m ? m.estado === "alli" ? <Alli m={m} mapa={mapa} /> : <Preparando m={m} mapa={mapa} prendas={prendas} /> : <Nueva actual={casas.actual} casas={casas.casas} />}
    </main>);
}
