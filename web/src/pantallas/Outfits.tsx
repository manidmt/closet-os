import { useMutation } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { useEffect, useMemo, useRef, useState } from "react";
import { pedir, urlFoto, urlRecorte, type Outfit, type Papel, type Prenda, type Sugerencia } from "../api";
import { Aviso, Cabecera, Cargando, Tono } from "../componentes/piezas";
import { duracionGiro, Rueda } from "../componentes/Rueda";
import { diaCorto, haceDias, hoy, mayuscula, useCasas, useDias, useMirada, usePrendas, useRefrescar, useSugerencias } from "../datos";

export interface BusquedaOutfits { ver?: "sugeridos" | "llevados"; p?: string }
type Zona = Exclude<Papel, "accesorio">;
type Puesto = Record<Zona, number | null>;
type Mapa = Map<number, Prenda>;

const ZONAS: [Zona, string, string][] = [["capa", "Abrigo", "flex-[30]"], ["arriba", "Arriba", "flex-[29]"], ["abajo", "Abajo", "flex-[34]"], ["calzado", "Calzado", "flex-[15]"]];
const FALTA: Record<Zona, string> = { capa: "un abrigo", arriba: "algo de arriba", abajo: "un pantalón", calzado: "calzado" };
const DEBAJO = ["camiseta", "camiseta de tirantes", "camisa", "polo"];
export const aTexto = (ids: number[]) => ids.join("-");
const deTexto = (p?: string) => (p ? p.split("-").map(Number) : []);

/** Una prenda por zona. Si un día llevaba dos arriba, la que se veía: la de fuera. */
function repartir(ids: number[], mapa: Mapa): Puesto {
  const de = (z: Zona) => ids.map((i) => mapa.get(i)).filter((p): p is Prenda => p?.papel === z).sort((a, b) => Number(DEBAJO.includes(a.tipo ?? "")) - Number(DEBAJO.includes(b.tipo ?? "")))[0]?.id ?? null;
  return { capa: de("capa"), arriba: de("arriba"), abajo: de("abajo"), calzado: de("calzado") };
}
const listaDe = (p: Puesto) => ZONAS.map(([z]) => p[z]).filter((i): i is number => i !== null);
const completo = (p: Puesto) => p.arriba !== null && p.abajo !== null && p.calzado !== null;

function Probar({ prendas, mapa, casa }: { prendas: Prenda[]; mapa: Mapa; casa: string }) {
  const { p } = useSearch({ from: "/outfits" });
  const ir = useNavigate();
  const refrescar = useRefrescar();
  const pedidas = useMemo(() => repartir(deTexto(p), mapa), [p, mapa]);
  const listo = completo(pedidas);
  const ids = listo ? listaDe(pedidas) : [];
  const [fijas, setFijas] = useState<Zona[]>(() => (listo ? [] : ZONAS.map(([z]) => z).filter((z) => pedidas[z] !== null)));
  const vistos = useRef<number[][]>([]);
  const [girando, setGirando] = useState(false);
  const [tirada, setTirada] = useState(0);
  const reloj = useRef<ReturnType<typeof setTimeout>>(undefined);

  // Lo que está en esta casa, más lo que se haya abierto a propósito aunque esté en otra
  const ruedas = useMemo(() => Object.fromEntries(ZONAS.map(([z]) => {
    const suyas = prendas.filter((x) => x.papel === z && x.estado === "activa" && x.casa === casa);
    const extra = pedidas[z] !== null && !suyas.some((x) => x.id === pedidas[z]) ? [mapa.get(pedidas[z])!] : [];
    return [z, [...(z === "capa" ? [null] : []), ...suyas, ...extra]];
  })) as Record<Zona, (Prenda | null)[]>, [prendas, mapa, casa, pedidas]);
  const faltan = ZONAS.filter(([z]) => !ruedas[z].length).map(([z]) => FALTA[z]);

  const poner = (n: Puesto) => void ir({ to: "/outfits", search: { p: aTexto(listaDe(n)) }, replace: true, resetScroll: false });
  const otro = useMutation({
    mutationFn: async () => {
      if (listo) vistos.current.push(ids);
      const pide = () => pedir<Sugerencia | null>("/api/outfits/otro", { json: { fijas: fijas.map((z) => pedidas[z]).filter((i) => i !== null), vistos: vistos.current.slice(-300) } });
      const s = await pide();
      if (s || !vistos.current.length) return s;
      vistos.current = listo ? [ids] : []; // se han visto todos: se empieza otra vez
      return pide();
    },
    onSuccess: (s) => {
      if (!s) return;
      setGirando(true);
      setTirada((n) => n + 1);
      clearTimeout(reloj.current);
      reloj.current = setTimeout(() => setGirando(false), duracionGiro(ZONAS.length - 1));
      poner(repartir(s.prendas, mapa));
    },
  });
  const pedido = useRef<string | null>(null);
  useEffect(() => {
    if (listo) pedido.current = null;
    if (listo || faltan.length || pedido.current === (p ?? "")) return;
    pedido.current = p ?? "";
    otro.mutate();
  }, [p, listo, faltan.length]);
  useEffect(() => () => clearTimeout(reloj.current), []);

  const { data: mirada, error } = useMirada(ids);
  const votar = useMutation({
    mutationFn: (valor: "gusta" | "no" | null) => pedir("/api/sugerencias/voto", { method: "PUT", json: { prendas: ids, valor } }),
    onSuccess: async (_, valor) => { await refrescar(); if (valor === "no") otro.mutate(); },
  });
  const apuntar = useMutation({ mutationFn: () => pedir<Outfit>("/api/dias", { json: { prendas: ids } }), onSuccess: refrescar });

  if (faltan.length) return <p>Para combinar te falta tener en {casa} {faltan.join(" y ")}. <Link to="/alta" search={{}} className="underline">Añadir ropa</Link></p>;
  const deHoy = mirada?.puesto === hoy();
  const gusta = mirada?.valor === "gusta";
  const grave = mirada?.avisos.some((a) => a.grave);
  const titulo = mirada && (mirada.titulo ?? (grave ? "Esto no pega" : mirada.avisos.length ? "Puede valer" : "Nada desentona"));
  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,560px)_minmax(260px,1fr)] lg:items-center lg:gap-14">
      <div className="flex flex-col gap-3">
        <div className="-mx-[18px] flex h-[calc(100dvh-23rem)] max-h-[760px] min-h-[380px] flex-col gap-1 px-[18px] lg:mx-0 lg:h-[calc(100dvh-13rem)] lg:px-0">
          {ZONAS.map(([z, nombre, alto], i) => <Rueda key={z} nombre={nombre} prendas={ruedas[z]} valor={listo ? pedidas[z] : undefined} turno={i} tirada={tirada} className={alto} fija={fijas.includes(z) && pedidas[z] !== null}
            alFijar={() => setFijas((f) => (f.includes(z) ? f.filter((x) => x !== z) : [...f, z]))} alElegir={(id) => poner({ ...pedidas, [z]: id })} />)}
        </div>
        <button className="boton" disabled={otro.isPending || girando} onClick={() => otro.mutate()}>Otro outfit</button>
      </div>
      <div className="flex min-h-24 flex-col gap-4">
        <Aviso error={otro.error ?? error ?? votar.error ?? apuntar.error} />
        {otro.isSuccess && !otro.data && <p className="font-semibold text-duda">No encuentro nada que pegue con lo que has dejado fijo.</p>}
        {listo && <div className={`flex flex-col gap-4 transition-opacity duration-300 ${girando || !mirada ? "opacity-0" : ""}`}>
          <div role="status">
            <h2 className={`text-lg leading-tight ${grave ? "text-duda" : ""}`}>{titulo}</h2>
            {mirada?.motivo && <p className="mt-1">{mirada.motivo}</p>}
            {mirada?.avisos.map((a) => <p key={a.texto} className="mt-1 text-duda">{a.texto}</p>)}
            {mirada?.puesto && !deHoy && <p className="dato mt-1">Te lo pusiste el {diaCorto(mirada.puesto)}</p>}
          </div>
          <div className="flex flex-wrap gap-2">
            <button className="sec" disabled={apuntar.isPending || deHoy || girando} onClick={() => apuntar.mutate()}>{deHoy ? "Apuntado para hoy" : "Me lo pongo hoy"}</button>
            <button className="sec" aria-pressed={gusta} disabled={votar.isPending || girando} onClick={() => votar.mutate(gusta ? null : "gusta")}>Me gusta</button>
            <button className="sec" disabled={votar.isPending || girando} onClick={() => votar.mutate("no")}>No me convence</button>
          </div>
          <ul className="flex flex-col">{ids.map((i) => mapa.get(i)!).map((x) => <li key={x.id}><Link to="/prenda/$id" params={{ id: String(x.id) }} className="flex items-baseline gap-2 py-1.5"><Tono hex={x.tono_hex} /><span>{x.nombre ?? "Sin nombre"}</span></Link></li>)}</ul>
        </div>}
      </div>
    </div>);
}

/** Las prendas de un outfit, colocadas como sobre la cama. */
function Conjunto({ ids, mapa }: { ids: number[]; mapa: Mapa }) {
  const p = repartir(ids, mapa);
  const sitios: Record<Zona, string> = p.capa
    ? { capa: "left-0 top-0 h-[58%] w-[54%]", arriba: "right-0 top-[3%] h-[44%] w-[50%]", abajo: "right-[3%] bottom-0 h-[54%] w-[44%]", calzado: "left-[4%] bottom-[3%] h-[25%] w-[42%]" }
    : { capa: "", arriba: "left-0 top-0 h-[54%] w-[66%]", abajo: "right-0 bottom-0 h-[64%] w-[46%]", calzado: "left-[4%] bottom-[4%] h-[26%] w-[44%]" };
  return <span className="relative block aspect-[4/5] w-full">{(["abajo", "arriba", "capa", "calzado"] as Zona[]).map((z) => {
    const x = p[z] !== null && mapa.get(p[z]);
    return x && x.foto_outfit_id ? <img key={z} src={urlRecorte(x.foto_outfit_id)} alt={x.nombre ?? ""} loading="lazy" className={`recortada absolute object-contain ${sitios[z]}`} /> : null;
  })}</span>;
}
const rejilla = "grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3 lg:grid-cols-4 lg:gap-x-10 xl:grid-cols-5";

function Sugeridos({ mapa }: { mapa: Mapa }) {
  const refrescar = useRefrescar();
  const { data, error } = useSugerencias();
  const [ocasion, setOcasion] = useState<string | null>(null);
  const pensar = useMutation({ mutationFn: () => pedir("/api/sugerencias/pensar", { method: "POST" }), onSuccess: refrescar });
  if (!data) return error ? <Aviso error={error} /> : <Cargando />;
  const ocasiones = [...new Set(data.outfits.map((o) => o.ocasion).filter((o): o is string => !!o))];
  const activa = ocasion && ocasiones.includes(ocasion) ? ocasion : null;
  const pensando = data.pensando || pensar.isPending;
  return <>
    <Aviso error={pensar.error ?? error} />
    <div className="flex flex-wrap items-center gap-2">
      {ocasiones.length > 1 && [null, ...ocasiones].map((o) => <button key={o ?? "todos"} className="sec" aria-pressed={activa === o} onClick={() => setOcasion(o)}>{o ? mayuscula(o) : "Todos"}</button>)}
      <button className="min-h-10 py-2 text-sm underline disabled:no-underline sm:ml-auto" disabled={pensando} onClick={() => pensar.mutate()}>{pensando ? "Pensando outfits con tu ropa…" : data.outfits.length ? "Pensar otros" : "Pensar outfits con mi ropa"}</button>
    </div>
    {data.aviso && !pensando && <p className="font-semibold text-duda">La IA no está disponible ahora. Se reintentará sola.</p>}
    {!data.outfits.length && !pensando && <p className="text-suave">Todavía no hay sugerencias. Salen solas unos minutos después de añadir ropa.</p>}
    <ul className={rejilla}>{data.outfits.filter((o) => !activa || o.ocasion === activa).map((o) => <li key={aTexto(o.prendas)}>
      <Link to="/outfits" search={{ p: aTexto(o.prendas) }} className="block"><Conjunto ids={o.prendas} mapa={mapa} />
        <span className="mt-2 block font-semibold leading-tight">{o.titulo ?? "Tuyo"}</span>
        <span className="dato">{[o.valor === "gusta" && "Te gusta", o.ocasion && mayuscula(o.ocasion), !o.de_temporada && "Fuera de temporada"].filter(Boolean).join(", ")}</span></Link></li>)}</ul>
  </>;
}

function Llevados({ mapa }: { mapa: Mapa }) {
  const { data, error } = useDias(haceDias(730), hoy());
  if (!data) return error ? <Aviso error={error} /> : <Cargando />;
  const puestos = data.filter((o) => o.estado === "puesto" && o.prendas.length);
  if (!puestos.length) return <p className="text-suave">Aquí saldrá lo que te pongas. Haz la foto del día en <Link to="/" className="underline">Hoy</Link>, o elige un outfit y pulsa «Me lo pongo hoy».</p>;
  return <ul className={rejilla}>{puestos.map((o) => <li key={o.id}>
    <Link to="/dia/$id" params={{ id: String(o.id) }} className="block">{o.foto_id ? <img src={urlFoto(o.foto_id, 960)} alt="" loading="lazy" className="aspect-[4/5] w-full object-cover" /> : <Conjunto ids={o.prendas} mapa={mapa} />}<span className="mt-2 block font-semibold">{diaCorto(o.fecha)}</span></Link>
    <Link to="/outfits" search={{ p: aTexto(o.prendas) }} className="dato inline-block py-1 underline">Probar cambios</Link></li>)}</ul>;
}

export function Outfits() {
  const { ver, p } = useSearch({ from: "/outfits" });
  const { data: casas, error: falloCasas } = useCasas();
  const { data: prendas, error } = usePrendas({ estado: "todas" });
  const mapa = useMemo(() => new Map(prendas?.map((x) => [x.id, x])), [prendas]);
  const pestana = "border-b-2 border-transparent py-2 text-suave aria-[current=page]:border-tinta aria-[current=page]:font-semibold aria-[current=page]:text-tinta";
  return (
    <main className="pantalla">
      <Cabecera titulo="Outfits" />
      <nav aria-label="Outfits" className="-mt-2 flex gap-6">{([[undefined, "Probar"], ["sugeridos", "Sugeridos"], ["llevados", "Llevados"]] as const).map(([v, texto]) =>
        <Link key={texto} to="/outfits" search={{ ...(v && { ver: v }), ...(p && { p }) }} replace activeOptions={{ exact: true, includeSearch: true }} aria-current={ver === v ? "page" : undefined} className={pestana}>{texto}</Link>)}</nav>
      <Aviso error={error ?? falloCasas} />
      {!prendas || !casas ? !(error ?? falloCasas) && <Cargando /> : ver === "sugeridos" ? <Sugeridos mapa={mapa} /> : ver === "llevados" ? <Llevados mapa={mapa} /> : <Probar prendas={prendas} mapa={mapa} casa={casas.actual} />}
    </main>);
}
