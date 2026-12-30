import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { pedir, urlFoto } from "../api";
import { aTexto, Conjunto, type Mapa } from "../componentes/Conjunto";
import { ElegirPrenda } from "../componentes/ElegirPrenda";
import { Aviso, Cabecera, Cargando, FotoPrenda } from "../componentes/piezas";
import { mayuscula, useCasas, usePrendas, useRefrescar } from "../datos";
import { esperaDe, llamar, useLook, type Look as TipoLook, type Nivel, type Pieza } from "../looks";

const NIVEL: Record<Nivel, [string, string]> = { igual: ["Clavado", "text-si"], parecida: ["Parecido", "text-suave"], falta: ["Te falta", "text-duda"], otra_casa: ["En otra casa", "text-duda"], no_se_ve: ["No se ve en la foto", "text-suave"] };
const NO_SE_VE = { capa: "Capa", arriba: "Arriba", abajo: "Abajo", calzado: "Calzado" };
const listar = (l: string[]) => (l.length > 1 ? `${l.slice(0, -1).join(", ")} y ${l.at(-1)}` : l[0]);

function Fila({ p, mapa, ocupado, elegir, buscar }: { p: Pieza; mapa: Mapa; ocupado: boolean; elegir: (id: number | null) => void; buscar: () => void }) {
  const [abierta, setAbierta] = useState(false);
  const mia = p.prenda_id !== null ? mapa.get(p.prenda_id) : undefined;
  const otras = p.opciones.filter((o) => mapa.has(o.prenda_id));
  const [nivel, color] = NIVEL[p.nivel];
  const que = p.vista ? mayuscula(llamar(p.vista)) : NO_SE_VE[p.zona];
  const difs = mia && p.diferencias.length ? listar(p.diferencias) : null;
  return (
    <section className="linea" aria-label={que}>
      <div className="grid grid-cols-[64px_1fr_auto] items-start gap-3.5">
        <span className="flex h-[72px] items-center justify-center">{mia ? <FotoPrenda p={mia} /> : <span className="dato grid h-full w-full place-items-center border border-dashed border-[#b9bab8]">Nada</span>}</span>
        <div className="min-w-0">
          <p className="dato">{que}</p>
          <h2 className="leading-tight">{mia ? mia.nombre ?? "Sin nombre" : p.opciones.length ? "Sin capa" : "No tienes nada para esto"}</h2>
          <p className="mt-0.5 text-sm"><span className={`font-semibold ${color}`}>{nivel}</span>{difs && <span className="text-suave">{p.nivel === "falta" ? `. Lo más cercano: ${difs}` : `: ${difs}`}</span>}</p>
          {p.nota && <p className="mt-1 text-sm">{p.nota}</p>}
        </div>
        {otras.length > 0 && <button className="-my-1 py-1 text-sm text-suave underline" aria-expanded={abierta} aria-label={`Cambiar ${que.toLowerCase()}`} onClick={() => setAbierta(!abierta)}>{abierta ? "Cerrar" : "Cambiar"}</button>}
      </div>
      {abierta && <>
        <ul className="grid grid-cols-3 gap-2 sm:grid-cols-4">{otras.map((o) => { const x = mapa.get(o.prenda_id)!; return (
          <li key={o.prenda_id}><button className="opcion h-full w-full" aria-pressed={o.prenda_id === p.prenda_id} disabled={ocupado} onClick={() => elegir(o.prenda_id)}><span className="mb-1.5 flex h-[82px] items-center justify-center"><FotoPrenda p={x} /></span>{x.nombre ?? "Sin nombre"}{o.casa && <span className="block text-duda">En {o.casa}</span>}</button></li>); })}</ul>
        <div className="flex flex-wrap gap-2.5"><button className="sec" onClick={buscar}>Otra</button>{p.zona === "capa" && <button className="sec" aria-pressed={p.prenda_id === null} disabled={ocupado} onClick={() => elegir(null)}>Sin capa</button>}</div>
      </>}
    </section>);
}

function Montado({ l, mapa, casa }: { l: TipoLook; mapa: Mapa; casa?: string }) {
  const cliente = useQueryClient();
  const [buscando, setBuscando] = useState<Pieza | null>(null);
  const cambiar = useMutation({
    mutationFn: (c: { zona: string; prenda_id: number | null }) => pedir<TipoLook>(`/api/looks/${l.id}/prenda`, { method: "PUT", json: c }),
    onSuccess: (n) => { cliente.setQueryData(["look", l.id], n); void cliente.invalidateQueries({ queryKey: ["looks"] }); },
  });
  const completo = ["arriba", "abajo", "calzado"].every((z) => l.piezas.some((p) => p.zona === z && p.prenda_id !== null));
  const debajo = l.extras.filter((e) => e.debajo), sueltos = l.extras.filter((e) => !e.debajo);
  const tuyos = (id: number | null) => (id !== null && mapa.get(id)?.nombre ? `: ${mapa.get(id)!.nombre}` : "");
  const [primera, ...resto] = l.frase.split(/(?<=\.) /);
  return <>
    <div>
      <p role="status"><span className={`block text-lg font-semibold leading-tight ${l.falta.length ? "text-duda" : ""}`}>{primera}</span>{resto.length > 0 && <span className="mt-1.5 block">{resto.join(" ")}</span>}</p>
      {l.aviso_personas && <p className="mt-1.5 text-suave">{l.aviso_personas}</p>}
      {l.avisos.map((a) => <p key={a.texto} className="mt-1.5 text-duda">{a.texto}</p>)}
    </div>
    {completo && <Link to="/outfits" search={{ p: aTexto(l.prendas) }} className="boton">Abrirlo en la ruleta</Link>}
    {l.falta.length > 0 && <p>¿Has visto algo así en una tienda? <Link to="/compras" search={{}} className="underline">Mira si te lo compras</Link></p>}
    <Aviso error={cambiar.error} />
    {l.piezas.map((p) => <Fila key={p.zona} p={p} mapa={mapa} ocupado={cambiar.isPending} elegir={(id) => cambiar.mutate({ zona: p.zona, prenda_id: id })} buscar={() => setBuscando(p)} />)}
    {l.extras.length > 0 && <section className="linea !gap-1.5">
      {debajo.map((e, i) => <p key={i}>Debajo asoma {llamar(e)}{e.prenda_id !== null ? tuyos(e.prenda_id) : ", y no tienes nada así"}.</p>)}
      {sueltos.length > 0 && <p>También lleva {listar(sueltos.map((e) => `${llamar(e)}${tuyos(e.prenda_id)}`))}.</p>}
    </section>}
    {buscando && <ElegirPrenda prendas={[...mapa.values()].filter((x) => x.papel === buscando.zona && x.estado === "activa" && (!casa || x.casa === casa))} papel={buscando.zona} elegir={(x) => { cambiar.mutate({ zona: buscando.zona, prenda_id: x.id }); setBuscando(null); }} cerrar={() => setBuscando(null)} />}
  </>;
}

export function Look() {
  const id = Number(useParams({ from: "/look/$id" }).id);
  const ir = useNavigate();
  const refrescar = useRefrescar();
  const { data: l, error } = useLook(id);
  const { data: prendas, error: falloPrendas } = usePrendas({ estado: "todas" });
  const { data: casas } = useCasas();
  const mapa = useMemo<Mapa>(() => new Map(prendas?.map((p) => [p.id, p])), [prendas]);
  const borrar = useMutation({ mutationFn: () => pedir(`/api/looks/${id}`, { method: "DELETE" }), onSuccess: async () => { await ir({ to: "/looks" }); await refrescar(); } });
  const reintentar = useMutation({ mutationFn: () => pedir(`/api/trabajos/${l!.trabajo_id}/reintentar`, { method: "POST" }), onSuccess: refrescar });
  const volver = <Link to="/looks" className="self-start py-2">← Looks</Link>;
  if (!l || !prendas) return <main className="pantalla">{volver}{(error ?? falloPrendas) ? <Aviso error={error ?? falloPrendas} /> : <Cargando />}</main>;
  const montado = l.prendas.length > 0;
  return (
    <main className="pantalla">
      {volver}
      <Cabecera titulo={l.procesado ? l.titulo ?? "Look" : l.agotado ? "No ha salido" : l.aviso ? "En espera" : "Mirando el look"} />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,460px)_minmax(0,1fr)] lg:gap-11">
        <div className={`grid items-start gap-3 lg:sticky lg:top-8 lg:self-start ${montado ? "grid-cols-2" : ""}`}>
          <figure><img src={urlFoto(l.foto_id, 960)} alt="La foto que quieres copiar" className={montado ? "max-h-[420px] w-full object-contain object-left-top" : "mx-auto max-h-[50vh] object-contain"} />
            {l.enlace && <figcaption className="dato mt-1 truncate"><a className="underline" href={l.enlace} target="_blank" rel="noreferrer">{new URL(l.enlace).hostname.replace(/^www\./, "")}</a></figcaption>}</figure>
          {montado && <figure><Conjunto ids={l.prendas} mapa={mapa} /><figcaption className="dato mt-1">Con tu ropa</figcaption></figure>}
        </div>
        <div className="flex max-w-xl flex-col gap-4">
          {l.procesado ? <Montado l={l} mapa={mapa} casa={casas?.actual} />
            : <p role="status">{esperaDe(l)} {!l.agotado && (l.aviso ? "Puedes irte: se queda guardada." : <>Tarda menos de un minuto. Puedes irte: te espera en <Link to="/looks" className="underline">Looks</Link>.</>)}</p>}
          {l.agotado && <button className="sec self-start" disabled={reintentar.isPending} onClick={() => reintentar.mutate()}>Probar otra vez</button>}
          <Aviso error={borrar.error ?? reintentar.error} />
          <button className="self-center p-2 text-suave" disabled={borrar.isPending} onClick={() => confirm("¿Borrar este look y su foto? No se puede recuperar.") && borrar.mutate()}>Borrar este look</button>
        </div>
      </div>
    </main>);
}
