import { useMutation } from "@tanstack/react-query";
import { Link, Navigate, useNavigate, useParams } from "@tanstack/react-router";
import { useState } from "react";
import { pedir, urlFoto, type Decision, type Deteccion, type Outfit, type Papel, type Prenda } from "../api";
import { ElegirPrenda } from "../componentes/ElegirPrenda";
import { Aviso, Cabecera, Cargando, FotoPrenda } from "../componentes/piezas";
import { hoy, mayuscula, useDia, useDias, usePrendas, useRefrescar } from "../datos";

type Eleccion = { accion: "mia"; prenda_id: number } | { accion: "nueva" | "saltar" };

/** El trozo de la foto del día donde está la prenda. */
function Recorte({ foto, caja }: { foto: number; caja: [number, number, number, number] }) {
  const [x, y, x2, y2] = caja, w = Math.max(x2 - x, 1), h = Math.max(y2 - y, 1);
  const sitio = (a: number, l: number) => (l >= 100 ? 0 : (a / (100 - l)) * 100);
  return <span role="img" aria-label="Recorte de la foto" className="block h-16 w-[58px] bg-cover" style={{ backgroundImage: `url("${urlFoto(foto, 960)}")`, backgroundSize: `${10000 / w}% ${10000 / h}%`, backgroundPosition: `${sitio(x, w)}% ${sitio(y, h)}%` }} />;
}

function Duda({ d, foto, prendas, eleccion, elegir, buscar }: { d: Deteccion; foto: number | null; prendas: Map<number, Prenda>; eleccion?: Eleccion; elegir: (e: Eleccion) => void; buscar: () => void }) {
  const [abierta, setAbierta] = useState(!d.marcada);
  const tapada = d.vista.visibilidad === "tapada";
  const suya = eleccion?.accion === "mia" ? prendas.get(eleccion.prenda_id) : undefined;
  const que = mayuscula([d.vista.tipo, d.vista.corte, d.vista.tono].filter(Boolean).join(" "));
  const opciones = d.candidatas.slice(0, 3).map((id) => prendas.get(id)).filter((p): p is Prenda => !!p);
  if (suya && !opciones.includes(suya)) opciones.splice(opciones.length < 3 ? opciones.length : 2, 1, suya);
  const puesta = (e: Eleccion) => { elegir(e); setAbierta(true); };
  return (
    <section className="linea" aria-label={tapada ? `${mayuscula(d.vista.tipo)} de debajo` : que}>
      <div className="grid grid-cols-[58px_1fr_auto] items-center gap-3">
        {foto && d.vista.caja ? <Recorte foto={foto} caja={d.vista.caja} /> : <span />}
        <div className={foto && d.vista.caja ? "" : "col-start-1 col-end-3"}><h2>{tapada ? `¿Qué ${d.vista.tipo} llevabas debajo?` : suya && !abierta ? suya.nombre : que}</h2>
          {!tapada && (suya && !abierta ? <span className="dato">{[suya.marca, suya.referencia].filter(Boolean).join(" ")}</span> : !eleccion && <span className="text-sm font-semibold text-duda">{d.propuesta_id ? "Creo que es la primera" : d.otro_color_de ? "Se parece a una tuya en otro color" : "No lo tengo claro"}</span>)}</div>
        {!abierta && <button className="text-sm font-semibold text-si" onClick={() => setAbierta(true)}>Es esta<span className="block font-normal text-suave underline">Cambiar</span></button>}
      </div>
      {abierta && <>
        {opciones.length > 0 && <div className="grid grid-cols-3 gap-2">{opciones.map((p) => (
          <button key={p.id} className="opcion" aria-pressed={suya?.id === p.id} onClick={() => puesta({ accion: "mia", prenda_id: p.id })}><span className="mb-1.5 flex h-[82px] items-center justify-center"><FotoPrenda p={p} /></span>{p.nombre ?? "Sin nombre"}</button>))}</div>}
        <div className="flex flex-wrap gap-2.5">
          <button className="sec" onClick={buscar}>Otra</button>
          {!tapada && <button className="sec" aria-pressed={eleccion?.accion === "nueva"} onClick={() => puesta({ accion: "nueva" })}>Es nueva</button>}
          <button className="sec" aria-pressed={eleccion?.accion === "saltar"} onClick={() => puesta({ accion: "saltar" })}>Saltar</button>
        </div></>}
    </section>);
}

function Dia({ o, prendas }: { o: Outfit; prendas: Prenda[] }) {
  const ir = useNavigate();
  const refrescar = useRefrescar();
  const mapa = new Map(prendas.map((p) => [p.id, p]));
  // Un día ya confirmado, o sin nada reconocido, se edita como una lista
  const aMano = o.estado !== "por_confirmar" || !o.detecciones.length;
  const [elecciones, setElecciones] = useState<Record<number, Eleccion>>(() => Object.fromEntries(o.detecciones.flatMap((d): [number, Eleccion][] =>
    d.marcada && d.propuesta_id ? [[d.id, { accion: "mia", prenda_id: d.propuesta_id }]] : d.vista.visibilidad === "tapada" || (d.vista.papel === "accesorio" && !d.candidatas.length) ? [[d.id, { accion: "saltar" }]] : [])));
  const [sueltas, setSueltas] = useState<number[]>(o.prendas);
  const [fecha, setFecha] = useState(o.fecha);
  const [nota, setNota] = useState(o.nota ?? "");
  const [buscando, setBuscando] = useState<{ deteccion?: Deteccion; papel?: Papel } | null>(null);
  // Si por la mañana se dijo «Me lo pongo», la foto cuenta lo mismo otra vez
  const { data: delDia } = useDias(fecha, fecha);
  const [quitar, setQuitar] = useState(true);
  const yaApuntados = o.foto_id ? (delDia ?? []).filter((x) => x.id !== o.id && x.estado === "puesto" && !x.foto_id).map((x) => x.id) : [];
  const faltan = aMano ? 0 : o.detecciones.filter((d) => !elecciones[d.id]).length;
  const alguna = sueltas.length > 0 || (!aMano && Object.values(elecciones).some((e) => e.accion !== "saltar"));

  const confirmar = useMutation({
    mutationFn: () => {
      const decisiones: Decision[] = aMano ? [] : o.detecciones.map((d) => { const e = elecciones[d.id]; return { deteccion_id: d.id, accion: e.accion, prenda_id: e.accion === "mia" ? e.prenda_id : null }; });
      return pedir(`/api/dias/${o.id}/confirmar`, { json: { decisiones: [...decisiones, ...sueltas.map((id) => ({ deteccion_id: null, accion: "mia", prenda_id: id }))], fecha, nota, ...(quitar && yaApuntados.length ? { sustituye: yaApuntados } : {}) } });
    },
    onSuccess: async () => { await refrescar(); void ir({ to: "/" }); },
  });
  const borrar = useMutation({ mutationFn: () => pedir(`/api/dias/${o.id}`, { method: "DELETE" }), onSuccess: async () => { await refrescar(); void ir({ to: "/" }); } });
  function elegida(p: Prenda) {
    const d = buscando?.deteccion;
    if (d) setElecciones((e) => ({ ...e, [d.id]: { accion: "mia", prenda_id: p.id } }));
    else setSueltas((s) => (s.includes(p.id) ? s : [...s, p.id]));
    setBuscando(null);
  }
  return (
    <main className="pantalla">
      <Cabecera titulo={o.estado === "puesto" ? "Lo que llevabas" : o.estado === "planificado" ? "Lo que pensabas ponerte" : "¿Qué llevabas?"}><input type="date" aria-label="Fecha" className="sec" value={fecha} max={hoy()} required onChange={(e) => e.target.value && setFecha(e.target.value)} /></Cabecera>
      <div className="grid gap-5 lg:grid-cols-[300px_1fr] lg:gap-11">
        {o.foto_id && <img src={urlFoto(o.foto_id, 960)} alt="Foto del día" className="mx-auto h-[210px] object-contain lg:sticky lg:top-8 lg:h-auto lg:max-h-[80vh]" />}
        <div className="flex max-w-xl flex-col gap-4">
          {aMano && o.estado === "por_confirmar" && <p>{o.aviso ? "La IA no está disponible ahora. Elige a mano o espera: se reintentará sola." : "No he reconocido ninguna prenda. Elígelas a mano."}</p>}
          {!aMano && o.detecciones.map((d) => <Duda key={d.id} d={d} foto={o.foto_id} prendas={mapa} eleccion={elecciones[d.id]} elegir={(e) => setElecciones((x) => ({ ...x, [d.id]: e }))} buscar={() => setBuscando({ deteccion: d, papel: d.vista.papel })} />)}
          {sueltas.length > 0 && <ul className="linea">{sueltas.map((id) => { const p = mapa.get(id); return (
            <li key={id} className="grid grid-cols-[58px_1fr_auto] items-center gap-3"><span className="flex h-16 items-center justify-center">{p && <FotoPrenda p={p} />}</span><span className="font-semibold">{p?.nombre ?? "Prenda"}</span><button className="p-2 text-suave underline" onClick={() => setSueltas(sueltas.filter((x) => x !== id))}>Quitar</button></li>); })}</ul>}
          <button className="sec self-start" onClick={() => setBuscando({})}>{aMano ? "Añadir prenda" : "Llevaba algo más"}</button>
          <label className="flex flex-col gap-1"><span className="dato">Nota, si quieres</span><input className="campo" value={nota} maxLength={1000} onChange={(e) => setNota(e.target.value)} placeholder="Cena, oficina, hacía frío…" /></label>
          {yaApuntados.length > 0 && <label className="flex items-center gap-3"><input type="checkbox" className="size-5 shrink-0 accent-tinta" checked={quitar} onChange={(e) => setQuitar(e.target.checked)} />Quitar lo que ya habías apuntado ese día sin foto</label>}
          <Aviso error={confirmar.error ?? borrar.error} />
          <button className="boton" disabled={faltan > 0 || !alguna || confirmar.isPending} onClick={() => confirmar.mutate()}>{faltan ? (faltan === 1 ? "Falta 1 por decidir" : `Faltan ${faltan} por decidir`) : o.estado === "puesto" ? "Guardar cambios" : o.estado === "planificado" ? "Me lo puse" : "Confirmar"}</button>
          <button className="self-center p-2 text-suave" disabled={borrar.isPending} onClick={() => confirm("¿Borrar este día y su foto? No se puede recuperar.") && borrar.mutate()}>Borrar este día</button>
        </div>
      </div>
      {buscando && <ElegirPrenda prendas={prendas.filter((p) => p.estado === "activa" || p.estado === "borrador")} papel={buscando.papel} elegir={elegida} cerrar={() => setBuscando(null)} />}
    </main>);
}

export function Confirmar() {
  const id = Number(useParams({ from: "/dia/$id" }).id);
  const { data: o, error } = useDia(id);
  const { data: prendas } = usePrendas({ estado: "todas" });
  if (!o || !prendas) return <main className="pantalla">{error ? <Aviso error={error} /> : <Cargando />}</main>;
  if (o.estado === "planificado" && o.fecha > hoy()) return <Navigate to="/semana" search={{ dia: o.fecha }} replace />;
  if (!o.procesado && !o.aviso && o.estado === "por_confirmar") return (
    <main className="pantalla"><Cabecera titulo="Reconociendo la ropa" />{o.foto_id && <img src={urlFoto(o.foto_id, 960)} alt="Foto del día" className="mx-auto max-h-[50vh] object-contain" />}
      <p role="status">Tarda menos de un minuto. Puedes cerrar: te espera en <Link to="/" className="underline">Hoy</Link>.</p></main>);
  return <Dia key={`${o.id}-${o.procesado}-${o.estado}`} o={o} prendas={prendas} />;
}
