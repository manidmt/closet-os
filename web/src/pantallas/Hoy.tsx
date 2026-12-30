import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { pedir, urlFoto, type Casas, type Outfit, type Prenda } from "../api";
import { CiudadDeCasa } from "../componentes/BuscarCiudad";
import { aTexto, Conjunto, type Mapa } from "../componentes/Conjunto";
import { Dias } from "../componentes/Dias";
import { Aviso, Cabecera, Cargando, Rejilla } from "../componentes/piezas";
import { Tiempo } from "../componentes/Tiempo";
import { diaLargo, haceDias, hoy, inicial, useCasas, useDias, usePrendas, useRefrescar } from "../datos";
import { deFechaAFecha, elDia, FALTA, useApuntar, useFijar, useSemana, type Semana, type Viaje } from "../semana";
import { descartar, encolarFoto, useCola, vaciarCola } from "../subidas";

const cuantas = (n: number) => (n === 1 ? "1 foto" : `${n} fotos`);

function Cola() {
  const { data } = useCola();
  const cliente = useQueryClient();
  const refrescar = useRefrescar();
  if (!data) return null;
  const reintentar = async () => { cliente.setQueryData(["cola"], await vaciarCola()); await refrescar(); };
  return <>
    {data.pendientes > 0 && <p role="status" className="flex flex-wrap items-center gap-3 font-semibold text-duda">
      {data.motivo === "sesion" ? <>Vuelve a entrar para enviar {cuantas(data.pendientes)}<button className="sec text-tinta" onClick={() => location.reload()}>Entrar</button></>
        : data.motivo === "conexion" ? <>{cuantas(data.pendientes)} por enviar, sin conexión<button className="sec text-tinta" onClick={() => void reintentar()}>Reintentar</button></>
        : <>Enviando {cuantas(data.pendientes)}…</>}</p>}
    {data.rechazadas.map((r) => <p key={r.clave} role="alert" className="flex flex-wrap items-center gap-3 font-semibold text-duda">No se pudo enviar una foto: {r.motivo}
      <button className="sec text-tinta" onClick={async () => { await descartar(r.clave); await cliente.invalidateQueries({ queryKey: ["cola"] }); }}>Quitarla</button></p>)}
  </>;
}

function estadoDe(o: Outfit): [string, string] {
  if (o.aviso) return ["La IA no está disponible ahora. Se reintentará sola", "Elegir a mano"];
  if (!o.procesado) return ["Reconociendo la ropa…", "Ver"];
  const dudas = o.detecciones.filter((d) => !d.marcada).length;
  const claras = o.detecciones.length - dudas;
  return [o.detecciones.length ? `${claras} ${claras === 1 ? "reconocida" : "reconocidas"}, ${dudas} por decidir` : "No he reconocido nada", "Revisar"];
}

function UltimosDias({ dias, prendas }: { dias: Outfit[]; prendas: Map<number, Prenda> }) {
  return <div className="grid max-w-xl grid-cols-7 gap-1.5">{[6, 5, 4, 3, 2, 1, 0].map((n) => {
    const fecha = haceDias(n);
    const delDia = dias.filter((o) => o.fecha === fecha && o.estado !== "planificado");
    const o = delDia.find((x) => x.estado === "puesto") ?? delDia[0];
    const tonos = delDia.filter((x) => x.estado === "puesto").flatMap((x) => x.prendas).map((id) => prendas.get(id));
    const nombre = `${diaLargo(fecha)}: ${tonos.length ? tonos.map((p) => p?.nombre ?? "prenda").join(", ") : o ? "por confirmar" : "sin apuntar"}`;
    const dentro = <><span className={`flex h-[92px] w-full flex-col ${tonos.length ? "" : "border border-dashed border-[#b9bab8]"}`}>{tonos.map((p, i) => <i key={i} className="flex-1" style={{ background: p?.tono_hex ?? "#c9c9c6" }} />)}</span>{inicial(fecha)}</>;
    const clase = `flex flex-col items-center gap-1.5 text-[13px] ${n ? "text-suave" : "font-semibold"}`;
    return o ? <Link key={fecha} to="/dia/$id" params={{ id: String(o.id) }} aria-label={nombre} title={nombre} className={clase}>{dentro}</Link> : <div key={fecha} role="img" aria-label={nombre} title={nombre} className={clase}>{dentro}</div>;
  })}</div>;
}

/** Qué tiempo hace, o por qué no se sabe. */
function TiempoDeHoy({ s }: { s: Semana }) {
  const [preguntar, setPreguntar] = useState(false);
  const t = s.dias[0]?.tiempo;
  return <div className="flex min-h-10 flex-wrap items-center gap-x-3 gap-y-2">
    {t && <Tiempo t={t} grande />}
    {s.tiempo.estado === "sin_ciudad" && s.casa ? <button className="sec text-left" onClick={() => setPreguntar(true)}>Decir en qué ciudad está {s.casa}</button>
      : s.ciudad && (s.casa ? <button className="py-2 text-suave underline decoration-linea underline-offset-4" title="Cambiar la ciudad de esta casa" onClick={() => setPreguntar(true)}>{s.ciudad}</button> : <span className="text-suave">{s.ciudad}</span>)}
    {s.tiempo.estado === "sin_ciudad" && <p className="dato w-full">Sin eso no sé qué tiempo hace: propongo por la época del año.</p>}
    {s.tiempo.estado === "fallo" && <p className="dato">No llega la previsión: propongo por la época del año.</p>}
    {preguntar && s.casa && <CiudadDeCasa casa={s.casa} cerrar={() => setPreguntar(false)} />}
  </div>;
}

function OutfitDeHoy({ s, mapa }: { s: Semana; mapa: Mapa }) {
  const d = s.dias[0];
  const apuntar = useApuntar();
  if (!d || d.estado === "por_confirmar") return null;
  if (!d.prendas.length) return s.falta.length
    ? <p>Para proponerte algo falta tener en {d.casa ?? s.ciudad} {new Intl.ListFormat("es").format(s.falta.map((z) => FALTA[z]))}. <Link to="/alta" search={{}} className="underline">Añadir ropa</Link></p>
    : <p>No encuentro nada que pegue para hoy. <Link to="/outfits" search={{}} className="underline">Prueba tú en la ruleta</Link></p>;
  const puesto = d.estado === "puesto";
  return <>
    <div className="mx-auto w-full max-w-[min(290px,36dvh)] lg:max-w-[340px]"><Conjunto ids={d.prendas} mapa={mapa} /></div>
    {puesto ? <p role="status" className="font-semibold text-si">Apuntado para hoy</p> : (d.titulo || d.motivo || d.avisos.length > 0) && <div>
      {d.titulo && <h2 className="text-lg leading-tight">{d.titulo}</h2>}{d.motivo && <p>{d.motivo}</p>}{d.avisos.map((a) => <p key={a} className="text-duda">{a}</p>)}</div>}
    <Aviso error={apuntar.error} />
    {!puesto && <button className="boton" disabled={apuntar.isPending || apuntar.isSuccess} onClick={() => apuntar.mutate({ fecha: d.fecha, prendas: d.prendas })}>Me lo pongo</button>}
  </>;
}

/** Lo que se dejó fijado y no se llegó a apuntar: un toque y fuera. */
function PlanesPasados({ s, mapa }: { s: Semana; mapa: Mapa }) {
  const apuntar = useApuntar();
  const quitar = useFijar();
  if (!s.sin_confirmar.length) return null;
  const ocupado = apuntar.isPending || quitar.isPending;
  return <><Aviso error={apuntar.error ?? quitar.error} /><ul className="flex flex-col gap-3">{s.sin_confirmar.map((d) => <li key={d.fecha} className="grid grid-cols-[58px_1fr_auto] items-center gap-3">
    <Conjunto ids={d.prendas} mapa={mapa} /><span className="font-semibold">¿Te pusiste esto {elDia(d.fecha)}?</span>
    <span className="flex gap-2"><button className="sec" disabled={ocupado} onClick={() => apuntar.mutate(d)}>Sí</button><button className="sec" disabled={ocupado} onClick={() => quitar.mutate({ fecha: d.fecha, prendas: null })}>No</button></span></li>)}</ul></>;
}

function ElViaje({ v }: { v: Viaje }) {
  const [titulo, detalle] = v.estado === "alli"
    ? hoy() >= v.vuelta ? [`¿Vuelves ya de ${v.nombre}?`, "Dilo y la ropa vuelve a su sitio"] : [`Estás en ${v.nombre}`, `Hasta el ${deFechaAFecha(v.vuelta, v.vuelta)}`]
    : hoy() >= v.ida ? [`¿Ya estás en ${v.nombre}?`, "Dilo y la ropa que llevas cambia de sitio"] : [`Maleta para ${v.nombre}`, `${deFechaAFecha(v.ida, v.vuelta)}, ${v.dentro} de ${v.total} dentro`];
  return <Link to="/maleta" className="flex items-center justify-between gap-3 border-y border-linea py-3"><span><span className="block font-semibold">{titulo}</span><span className="dato">{detalle}</span></span><span aria-hidden className="text-xl text-suave">›</span></Link>;
}

export function Hoy() {
  const cliente = useQueryClient();
  const refrescar = useRefrescar();
  const ir = useNavigate();
  const { data: casas } = useCasas();
  const dias = useDias(haceDias(60), hoy());
  const { data: todas } = usePrendas({ estado: "todas" });
  const [fallo, setFallo] = useState<unknown>(null);
  const [enviando, setEnviando] = useState(false);
  const semana = useSemana();
  const s = semana.data;
  const mapa = useMemo(() => new Map(todas?.map((p) => [p.id, p])), [todas]);
  const mudar = useMutation({ mutationFn: (casa: string) => pedir<Casas>("/api/casas/actual", { method: "PUT", json: { casa } }), onSuccess: async (c) => { cliente.setQueryData(["casas"], c); await refrescar(); } });
  const porConfirmar = dias.data?.filter((o) => o.estado === "por_confirmar") ?? [];
  const borradores = todas?.filter((p) => p.estado === "borrador") ?? [];

  async function subir(foto?: File) {
    if (!foto) return;
    setFallo(null); setEnviando(true);
    try {
      const clave = await encolarFoto(foto, "dia");
      const cola = await vaciarCola();
      cliente.setQueryData(["cola"], cola);
      await refrescar();
      const o = cola.hechas[clave] as Outfit | undefined;
      if (o) void ir({ to: "/dia/$id", params: { id: String(o.id) } });
    } catch (e) { setFallo(e); } finally { setEnviando(false); }
  }
  const hayDias = !!todas && !!s?.dias.slice(1).some((d) => d.prendas.length);
  const maleta = <Link to="/maleta" className="py-1 text-sm underline">Hacer la maleta</Link>;
  return (
    <main className="pantalla">
      <Cabecera titulo={diaLargo(hoy())}>{casas && <select className="sec" aria-label="Estoy en" value={casas.actual} onChange={(e) => mudar.mutate(e.target.value)}>{casas.casas.map((c) => <option key={c}>{c}</option>)}</select>}</Cabecera>
      <Cola />
      <Aviso error={fallo ?? dias.error ?? semana.error ?? mudar.error} />
      <div className="grid gap-7 lg:grid-cols-[340px_minmax(0,1fr)] lg:gap-14">
        <section aria-label="Outfit de hoy" className="flex flex-col gap-3">
          {s && todas ? <><TiempoDeHoy s={s} /><OutfitDeHoy key={s.dias[0]?.fecha} s={s} mapa={mapa} /></> : !semana.error && <Cargando />}
          <div className="flex gap-2">
            {s?.dias[0]?.prendas.length && s.dias[0].estado !== "por_confirmar" ? s.dias[0].estado === "puesto" ? <Link to="/dia/$id" params={{ id: String(s.dias[0].outfit_id) }} className="sec flex-1 justify-center">Corregir</Link>
              : <Link to="/outfits" search={{ p: aTexto(s.dias[0].prendas), dia: s.dias[0].fecha }} className="sec flex-1 justify-center">Cambiar</Link> : null}
            <label className={`sec flex-1 justify-center ${enviando ? "opacity-50" : ""}`}>{enviando ? "Enviando…" : "Foto de hoy"}<input type="file" accept="image/*" className="sr-only" disabled={enviando} onChange={(e) => { void subir(e.target.files?.[0]); e.target.value = ""; }} /></label>
          </div>
        </section>
        <div className="flex min-w-0 flex-col gap-6">
          {s && <PlanesPasados s={s} mapa={mapa} />}
          {porConfirmar.length > 0 && <ul className="flex flex-col gap-3">{porConfirmar.map((o) => { const [texto, accion] = estadoDe(o); return (
            <li key={o.id}><Link to="/dia/$id" params={{ id: String(o.id) }} className="grid grid-cols-[58px_1fr_auto] items-center gap-3">
              {o.foto_id ? <img src={urlFoto(o.foto_id)} alt="" className="mx-auto max-h-16 object-contain" /> : <span />}
              <span><span className="block font-semibold">{o.fecha === hoy() ? "Hoy" : diaLargo(o.fecha)} está por confirmar</span><span className="dato">{texto}</span></span><span className="text-sm font-semibold text-duda">{accion}</span></Link></li>); })}</ul>}
          {s?.viaje && <ElViaje v={s.viaje} />}
          {s && hayDias && <section className="flex flex-col gap-4"><div className="flex items-baseline justify-between"><h2>Los próximos días</h2>{!s.viaje && maleta}</div>
            <Dias dias={s.dias.slice(1)} mapa={mapa} nombre="Los próximos días" casa={s.dias[0].casa} /></section>}
          {s && !hayDias && !s.viaje && !!todas?.length && <p>{maleta}</p>}
        </div>
      </div>
      <section className="linea"><h2>Últimos siete días</h2><UltimosDias dias={dias.data ?? []} prendas={mapa} /></section>
      {borradores.length > 0 && <section className="linea"><div className="flex items-center justify-between"><h2>Recién llegadas</h2><Link to="/armario" search={{ estado: "borrador" }} className="dato underline">{borradores.length === 1 ? "1 borrador" : `${borradores.length} borradores`}</Link></div><Rejilla prendas={borradores.slice(0, 6)} /></section>}
    </main>);
}
