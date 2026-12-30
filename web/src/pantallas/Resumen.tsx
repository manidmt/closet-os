import { useMutation } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { useMemo, useState, type FormEvent, type ReactNode } from "react";
import { pedir, type Papel, type Prenda } from "../api";
import { Conjunto, type Mapa } from "../componentes/Conjunto";
import { Aviso, Cabecera, Cargando, FotoPrenda } from "../componentes/piezas";
import { deISO, diaCorto, hoy, mayuscula, useCasas, usePrendas, useRefrescar } from "../datos";
import { euros, leerPrecio, meses, useResumen, type Coste, type Familia, type Resumen as Datos } from "../looks";

const GRIS = "#c9c9c6";
const ORDEN: Papel[] = ["capa", "arriba", "abajo", "calzado", "accesorio"];
const cuantos = (n: number, uno: string, varios: string) => `${n} ${n === 1 ? uno : varios}`;
const nombre = (p?: Prenda) => p?.nombre ?? p?.tipo ?? "Prenda";
const mesCorto = (mes: string) => deISO(`${mes}-01`).toLocaleDateString("es-ES", { month: "short" }).replace(".", "").slice(0, 3);
const mesLargo = (mes: string) => mayuscula(deISO(`${mes}-01`).toLocaleDateString("es-ES", { month: "long", year: "numeric" }));
const diaYMes = (iso: string) => deISO(iso).toLocaleDateString("es-ES", { day: "numeric", month: "long", ...(iso.slice(0, 4) !== hoy().slice(0, 4) && { year: "numeric" }) });

/** Una fila por mes y una casilla por día, pintada con lo que llevaba. Al tocar un día se ve entero. */
function Calendario({ r, mapa }: { r: Datos; mapa: Mapa }) {
  const pocos = r.dias < 5;
  const [dia, setDia] = useState(pocos ? r.calendario.at(-1)!.fecha : null);
  const cual = r.calendario.findIndex((d) => d.fecha === dia);
  const elegido = r.calendario[cual];
  const dias = new Map(r.calendario.map((d) => [d.fecha, d.prendas]));
  const primero = r.calendario[0].fecha;
  const fila = "grid grid-cols-[1.9rem_repeat(31,minmax(0,1fr))] gap-x-[2px]";
  return <>
    <div className="flex max-w-3xl flex-col gap-[3px]">
      <div className={`${fila} dato !text-[11px]`} aria-hidden><span />{Array.from({ length: 31 }, (_, i) => <span key={i} className="overflow-visible whitespace-nowrap">{i === 0 || (i + 1) % 10 === 0 ? i + 1 : ""}</span>)}</div>
      {meses(primero, r.hasta).map(({ mes, dias: delMes }) => (
        <div key={mes} role="group" aria-label={`${mesLargo(mes)}: ${cuantos(delMes.filter((d) => dias.has(d)).length, "día apuntado", "días apuntados")}`} className={`${fila} items-center`}>
          <span className="dato" aria-hidden>{mesCorto(mes)}</span>
          {delMes.map((d) => {
            const prendas = (dias.get(d) ?? []).map((i) => mapa.get(i)).filter((p): p is Prenda => !!p).sort((a, b) => ORDEN.indexOf(a.papel ?? "accesorio") - ORDEN.indexOf(b.papel ?? "accesorio"));
            const dentro = `${diaCorto(d)}: ${prendas.map(nombre).join(", ")}`;
            return prendas.length ? <button key={d} aria-label={dentro} aria-pressed={d === dia} title={dentro} onClick={() => setDia(d === dia ? null : d)} className="flex h-8 flex-col shadow-[0_0_0_1px_#0000000f] aria-pressed:outline-2 aria-pressed:outline-offset-1 aria-pressed:outline-tinta">{prendas.map((p) => <i key={p.id} className="w-full flex-1" style={{ background: p.tono_hex ?? GRIS }} />)}</button>
              : <span key={d} className="grid h-8 place-items-center" aria-hidden>{d >= primero && d <= r.hasta && <i className="size-[3px] rounded-full bg-[#b9bab8]" />}</span>;
          })}
        </div>))}
    </div>
    {elegido ? <div className="mt-2 grid grid-cols-[minmax(0,170px)_1fr] items-center gap-5" role="status"><Conjunto ids={elegido.prendas} mapa={mapa} />
      <div><p className="font-semibold">{mayuscula(diaYMes(elegido.fecha))}</p>{r.dias === 1 && <p>De momento, tu año es esto.</p>}
        <ul className="mt-1 text-sm text-suave">{elegido.prendas.map((i) => <li key={i}>{nombre(mapa.get(i))}</li>)}</ul>
        {/* En el móvil las casillas son estrechas: si no aciertas, te mueves desde aquí */}
        {r.calendario.length > 1 && <div className="mt-2 flex gap-2.5"><button className="sec" disabled={!cual} onClick={() => setDia(r.calendario[cual - 1].fecha)}>Anterior</button><button className="sec" disabled={cual === r.calendario.length - 1} onClick={() => setDia(r.calendario[cual + 1].fecha)}>Siguiente</button></div>}</div></div>
      : <p className="dato">Toca un día para ver qué llevabas.</p>}
  </>;
}

function Colores({ familias, mapa }: { familias: Familia[]; mapa: Mapa }) {
  return <ul className="flex max-w-xl flex-col gap-2">{familias.map((f) => (
    <li key={f.nombre} className="grid grid-cols-[6.6rem_1fr] items-center gap-3">
      <span className="text-sm leading-tight">{f.nombre}</span>
      <span className="flex min-w-0 items-center gap-[2px]">{f.prendas.map((i) => <Link key={i} to="/prenda/$id" params={{ id: String(i) }} aria-label={nombre(mapa.get(i))} title={nombre(mapa.get(i))} className="h-7 min-w-0 flex-[0_1_18px] shadow-[inset_0_0_0_1px_#0001]" style={{ background: mapa.get(i)?.tono_hex ?? GRIS }} />)}
        <span className="ml-1.5 text-sm font-semibold tabular-nums">{f.prendas.length}</span></span>
    </li>))}</ul>;
}

const Fotos = ({ children }: { children: ReactNode }) => <ul className="grid grid-cols-3 gap-x-3 gap-y-5 sm:grid-cols-4 lg:grid-cols-3">{children}</ul>;
const Foto = ({ p, dato, aviso }: { p: Prenda; dato: string; aviso?: string }) =>
  <li className="min-w-0"><Link to="/prenda/$id" params={{ id: String(p.id) }} className="block"><span className="flex h-[118px] items-center justify-center lg:h-36"><FotoPrenda p={p} /></span>
    <span className="mt-1.5 block font-semibold leading-tight">{dato}</span><span className="block break-words text-[13px] leading-tight text-suave">{nombre(p)}</span>{aviso && <span className="block text-[13px] text-duda">{aviso}</span>}</Link></li>;

function Costes({ coste, mapa }: { coste: Coste[]; mapa: Mapa }) {
  const [todas, setTodas] = useState(false);
  const vistas = coste.filter((c) => mapa.has(c.prenda_id));
  return <>
    <ul className="flex max-w-xl flex-col gap-3">{(todas ? vistas : vistas.slice(0, 5)).map((c) => { const p = mapa.get(c.prenda_id)!; return (
      <li key={p.id}><Link to="/prenda/$id" params={{ id: String(p.id) }} className="grid grid-cols-[52px_1fr_auto] items-center gap-3"><span className="flex h-14 items-center justify-center"><FotoPrenda p={p} /></span>
        <span className="min-w-0"><span className="block leading-tight">{nombre(p)}</span><span className="dato">{euros(c.precio)} en {cuantos(c.usos, "uso", "usos")}{c.de_antes > 0 && (c.de_antes === c.usos ? ", de tu registro antiguo" : `, ${c.de_antes} de tu registro antiguo`)}</span></span>
        <span className="font-semibold tabular-nums">{euros(c.por_uso)}</span></Link></li>); })}</ul>
    {vistas.length > 5 && <button className="sec self-start" aria-expanded={todas} onClick={() => setTodas(!todas)}>{todas ? "Ver menos" : `Ver las ${vistas.length}`}</button>}
  </>;
}

function PonerPrecio({ p }: { p: Prenda }) {
  const refrescar = useRefrescar();
  const [texto, setTexto] = useState("");
  const [malo, setMalo] = useState(false);
  const guardar = useMutation({ mutationFn: (precio: number) => pedir(`/api/prendas/${p.id}`, { method: "PATCH", json: { precio } }), onSuccess: refrescar });
  function enviar(e: FormEvent) {
    e.preventDefault();
    const precio = leerPrecio(texto);
    setMalo(precio === null);
    if (precio !== null) guardar.mutate(precio);
  }
  return (
    <li><form onSubmit={enviar} className="grid grid-cols-[52px_1fr_5.5rem_auto] items-center gap-3"><span className="flex h-14 items-center justify-center"><FotoPrenda p={p} /></span>
      <span className="min-w-0 leading-tight">{nombre(p)}</span>
      <input className="campo text-right" inputMode="decimal" aria-label={`Precio de ${nombre(p)}`} aria-invalid={malo} placeholder="0,00 €" value={texto} onChange={(e) => { setTexto(e.target.value); setMalo(false); }} />
      <button className="sec" disabled={!texto.trim() || guardar.isPending}>Poner</button></form>
      {malo && <p role="alert" className="mt-1 text-right text-sm text-duda">Escríbelo como 59,99</p>}<Aviso error={guardar.error} /></li>);
}

function SinPrecio({ ids, mapa }: { ids: number[]; mapa: Mapa }) {
  const [cuantas, setCuantas] = useState(3);
  const lista = ids.map((i) => mapa.get(i)).filter((p): p is Prenda => !!p);
  if (!lista.length) return null;
  return <div className="mt-2 flex max-w-xl flex-col gap-3">
    <h3 className="font-semibold">{lista.length === 1 ? "Falta el precio de 1 prenda" : `Falta el precio de ${lista.length} prendas`}</h3>
    <ul className="flex flex-col gap-3">{lista.slice(0, cuantas).map((p) => <PonerPrecio key={p.id} p={p} />)}</ul>
    {lista.length > cuantas && <button className="sec self-start" onClick={() => setCuantas(cuantas + 10)}>Ver más</button>}
  </div>;
}

const ZONAS_TEXTO: [Papel, string, string][] = [["arriba", "prenda de arriba", "prendas de arriba"], ["abajo", "pantalón", "pantalones"], ["capa", "capa", "capas"], ["calzado", "par de zapatos", "pares de zapatos"], ["accesorio", "accesorio", "accesorios"]];
function composicion(mapa: Mapa): string {
  const activas = [...mapa.values()].filter((p) => p.estado === "activa");
  const partes = ZONAS_TEXTO.map(([papel, uno, varios]) => { const n = activas.filter((p) => p.papel === papel).length; return n ? cuantos(n, uno, varios) : null; }).filter((x): x is string => !!x);
  return partes.length > 1 ? `${partes.slice(0, -1).join(", ")} y ${partes.at(-1)}` : partes[0] ?? "";
}

function Contenido({ r, mapa, pasado, casa }: { r: Datos; mapa: Mapa; pasado: boolean; casa?: string }) {
  const ultimo = r.calendario.at(-1);
  const puestas = r.mas_puestas.filter((u) => mapa.has(u.prenda_id));
  const olvidadas = r.olvidadas?.filter((o) => mapa.has(o.prenda_id));
  const [mas, setMas] = useState(false);
  return <>
    <div className="max-w-2xl text-lg leading-snug">
      {r.dias === 1 && !pasado ? <p><strong>Un día apuntado</strong>, el {diaYMes(ultimo!.fecha)}. {r.usadas > 0 && <>Llevabas {r.usadas} de tus {cuantos(r.total, "prenda", "prendas")}.</>}</p>
        : r.dias ? <p><strong>{cuantos(r.dias, "día apuntado", "días apuntados")}</strong>{pasado ? "" : r.primer_dia! >= r.desde ? ` desde el ${diaYMes(r.primer_dia!)}` : " en los últimos doce meses"}. {r.usadas > 0 && <>{pasado ? "Llevaste" : "Has llevado"} {r.usadas} de tus {cuantos(r.total, "prenda", "prendas")}.</>}</p>
        : <p>{pasado ? "Ese año no apuntaste ningún día." : <>Todavía no hay ningún día apuntado{r.primer_dia ? " en los últimos doce meses" : ""}. Haz la foto de hoy en <Link to="/" className="underline">Hoy</Link> y esto empieza a llenarse.</>}</p>}
    </div>
    {ultimo && <section className="linea"><h2>Cada día, con sus colores</h2>
      <Calendario r={r} mapa={mapa} /></section>}
    <div className={`grid gap-5 ${pasado ? "" : "lg:grid-cols-2 lg:gap-x-14"}`}>
    <div className="flex min-w-0 flex-col gap-5">
    {(r.dias > 1 || pasado) && r.dias > 0 && <section className="linea"><h2>Lo más puesto</h2>
      {puestas.length ? <><Fotos>{(mas ? puestas : puestas.slice(0, 6)).map((u) => <Foto key={u.prenda_id} p={mapa.get(u.prenda_id)!} dato={`${u.dias} días`} />)}</Fotos>
        {puestas.length > 6 && <button className="sec self-start" aria-expanded={mas} onClick={() => setMas(!mas)}>{mas ? "Ver menos" : "Ver más"}</button>}</> : <p className="text-suave">Todavía no has repetido ninguna prenda.</p>}
    </section>}
    {!pasado && r.familias.length > 0 && <section className="linea"><h2>De qué está hecho tu armario</h2>
      <p>{mayuscula(composicion(mapa))}. {r.contraste}</p>
      <Colores familias={r.familias} mapa={mapa} /></section>}
    </div>
    <div className="flex min-w-0 flex-col gap-5">
    {!pasado && r.dias > 0 && <section className="linea"><h2>Sin salir en dos meses</h2>
      {!olvidadas ? <p className="max-w-xl text-suave">Todavía no puedo saberlo: hacen falta dos meses, y al menos quince días apuntados en ellos.</p>
        : !olvidadas.length ? <p className="text-suave">Nada. Todo lo de esta temporada ha salido.</p>
        : <Olvidadas lista={olvidadas} mapa={mapa} casa={casa} />}</section>}
    {!pasado && r.total > 0 && <section className="linea"><h2>Lo que te cuesta cada uso</h2>
      {r.coste.length > 0 ? <Costes coste={r.coste} mapa={mapa} /> : <p className="text-suave">Sale en cuanto una prenda tenga precio y algún uso apuntado.</p>}
      {r.con_precio_sin_usos > 0 && <p className="dato">{r.con_precio_sin_usos === 1 ? "Hay otra con precio y sin usos apuntados." : `Hay otras ${r.con_precio_sin_usos} con precio y sin usos apuntados.`}</p>}
      <SinPrecio ids={r.sin_precio} mapa={mapa} /></section>}
    </div>
    </div>
  </>;
}

function Olvidadas({ lista, mapa, casa }: { lista: { prenda_id: number; ultimo_uso: string | null }[]; mapa: Mapa; casa?: string }) {
  const [todas, setTodas] = useState(false);
  return <>
    <p className="max-w-xl text-suave">Solo lo que se puede llevar ahora.</p>
    <Fotos>{(todas ? lista : lista.slice(0, 6)).map((o) => { const p = mapa.get(o.prenda_id)!; return <Foto key={p.id} p={p} dato={o.ultimo_uso ? `Desde el ${diaYMes(o.ultimo_uso)}` : "Sin usos apuntados"} aviso={casa && p.casa && p.casa !== casa ? `En ${p.casa}` : undefined} />; })}</Fotos>
    {lista.length > 6 && <button className="sec self-start" aria-expanded={todas} onClick={() => setTodas(!todas)}>{todas ? "Ver menos" : `Ver las ${lista.length}`}</button>}
  </>;
}

export function Resumen() {
  const { anio } = useSearch({ from: "/resumen" });
  const ir = useNavigate();
  const { data: r, error } = useResumen(anio);
  const { data: prendas, error: falloPrendas } = usePrendas({ estado: "todas" });
  const { data: casas } = useCasas();
  const mapa = useMemo<Mapa>(() => new Map(prendas?.map((p) => [p.id, p])), [prendas]);
  const este = Number(hoy().slice(0, 4));
  return (
    <main className="pantalla">
      <Link to="/armario" search={{}} className="self-start py-2">← Armario</Link>
      <Cabecera titulo="Tu año en ropa">{!!r?.anios.length && <select className="sec" aria-label="Periodo" value={anio ?? ""} onChange={(e) => void ir({ to: "/resumen", search: e.target.value ? { anio: Number(e.target.value) } : {}, replace: true })}>
        <option value="">Últimos 12 meses</option>{r.anios.map((a) => <option key={a}>{a}</option>)}</select>}</Cabecera>
      <Aviso error={error ?? falloPrendas} />
      {!r || !prendas ? !(error ?? falloPrendas) && <Cargando />
        : !prendas.length ? <p>Aquí saldrá lo que te pones. <Link to="/alta" search={{}} className="underline">Añade la primera prenda</Link></p>
        : <Contenido key={anio ?? "ahora"} r={r} mapa={mapa} pasado={!!anio && anio < este} casa={casas?.actual} />}
    </main>);
}
