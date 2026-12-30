import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { pedir, urlFoto, type Casas, type Outfit, type Prenda } from "../api";
import { Aviso, Cabecera, Rejilla } from "../componentes/piezas";
import { diaLargo, haceDias, hoy, inicial, useCasas, useDias, usePrendas, useRefrescar } from "../datos";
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

function Semana({ dias, prendas }: { dias: Outfit[]; prendas: Map<number, Prenda> }) {
  return <div className="grid max-w-xl grid-cols-7 gap-1.5">{[6, 5, 4, 3, 2, 1, 0].map((n) => {
    const fecha = haceDias(n);
    const delDia = dias.filter((o) => o.fecha === fecha);
    const o = delDia.find((x) => x.estado === "puesto") ?? delDia[0];
    const tonos = delDia.filter((x) => x.estado === "puesto").flatMap((x) => x.prendas).map((id) => prendas.get(id));
    const nombre = `${diaLargo(fecha)}: ${tonos.length ? tonos.map((p) => p?.nombre ?? "prenda").join(", ") : o ? "por confirmar" : "sin apuntar"}`;
    const dentro = <><span className={`flex h-[92px] w-full flex-col ${tonos.length ? "" : "border border-dashed border-[#b9bab8]"}`}>{tonos.map((p, i) => <i key={i} className="flex-1" style={{ background: p?.tono_hex ?? "#c9c9c6" }} />)}</span>{inicial(fecha)}</>;
    const clase = `flex flex-col items-center gap-1.5 text-[13px] ${n ? "text-suave" : "font-semibold"}`;
    return o ? <Link key={fecha} to="/dia/$id" params={{ id: String(o.id) }} aria-label={nombre} title={nombre} className={clase}>{dentro}</Link> : <div key={fecha} role="img" aria-label={nombre} title={nombre} className={clase}>{dentro}</div>;
  })}</div>;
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
  const mudar = useMutation({ mutationFn: (casa: string) => pedir<Casas>("/api/casas/actual", { method: "PUT", json: { casa } }), onSuccess: (c) => cliente.setQueryData(["casas"], c) });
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
  return (
    <main className="pantalla">
      <Cabecera titulo={diaLargo(hoy())}>{casas && <select className="sec" aria-label="Estoy en" value={casas.actual} onChange={(e) => mudar.mutate(e.target.value)}>{casas.casas.map((c) => <option key={c}>{c}</option>)}</select>}</Cabecera>
      <Cola />
      <Aviso error={fallo ?? dias.error ?? mudar.error} />
      <div className="grid gap-5 lg:grid-cols-[300px_1fr] lg:items-center lg:gap-11">
        <label className={`boton ${enviando ? "opacity-50" : ""}`}>{enviando ? "Enviando…" : "Foto de hoy"}<input type="file" accept="image/*" className="sr-only" disabled={enviando} onChange={(e) => { void subir(e.target.files?.[0]); e.target.value = ""; }} /></label>
        {porConfirmar.length > 0 && <ul className="flex flex-col gap-3">{porConfirmar.map((o) => { const [texto, accion] = estadoDe(o); return (
          <li key={o.id}><Link to="/dia/$id" params={{ id: String(o.id) }} className="grid grid-cols-[58px_1fr_auto] items-center gap-3">
            {o.foto_id ? <img src={urlFoto(o.foto_id)} alt="" className="mx-auto max-h-16 object-contain" /> : <span />}
            <span><span className="block font-semibold">{o.fecha === hoy() ? "Hoy" : diaLargo(o.fecha)} está por confirmar</span><span className="dato">{texto}</span></span><span className="text-sm font-semibold text-duda">{accion}</span></Link></li>); })}</ul>}
      </div>
      <section className="linea"><h2>Últimos siete días</h2><Semana dias={dias.data ?? []} prendas={new Map(todas?.map((p) => [p.id, p]))} /></section>
      {borradores.length > 0 && <section className="linea"><div className="flex items-center justify-between"><h2>Recién llegadas</h2><Link to="/armario" search={{ estado: "borrador" }} className="dato underline">{borradores.length === 1 ? "1 borrador" : `${borradores.length} borradores`}</Link></div><Rejilla prendas={borradores.slice(0, 6)} /></section>}
    </main>);
}
