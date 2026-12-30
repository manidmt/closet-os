import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { SesionCaducada, urlFoto, type Prenda } from "../api";

export const Tono = ({ hex, grande }: { hex: string | null; grande?: boolean }) =>
  <span className={`inline-block shrink-0 shadow-[inset_0_0_0_1px_#0002] ${grande ? "size-3" : "size-[9px]"}`} style={hex ? { background: hex } : { background: "linear-gradient(135deg,#fff 45%,#999 45% 55%,#fff 55%)" }} aria-hidden />;

export function FotoPrenda({ p, ancho = 320, className = "" }: { p: Pick<Prenda, "foto_id" | "foto_procedencia" | "nombre" | "tipo">; ancho?: 320 | 960; className?: string }) {
  if (!p.foto_id) return <span className={`dato grid h-full min-h-14 w-full place-items-center border border-dashed border-[#b9bab8] p-1 text-center ${className}`}>Sin foto</span>;
  return <img src={urlFoto(p.foto_id, ancho)} alt={p.nombre ?? p.tipo ?? "Prenda"} loading="lazy" className={`max-h-full max-w-full object-contain ${p.foto_procedencia === "mia" ? "" : "fundida"} ${className}`} />;
}

export function Tarjeta({ p }: { p: Prenda }) {
  const contenido = <>
    <span className="relative flex h-[138px] items-center justify-center lg:h-44">
      <FotoPrenda p={p} />
      {p.foto_procedencia === "ia" && <span className="absolute right-0 top-0 bg-tinta px-1.5 py-0.5 text-[11px] font-semibold text-white" title="Foto generada con IA">IA</span>}
    </span>
    <span className="mt-1.5 flex items-baseline gap-1.5 text-[13px] leading-tight"><Tono hex={p.tono_hex} /><span className="min-w-0 break-words">{p.nombre ?? p.referencia ?? "Sin nombre"}</span></span>
  </>;
  return p.estado === "borrador"
    ? <Link to="/alta" search={{ prenda: p.id }} className="block">{contenido}</Link>
    : <Link to="/prenda/$id" params={{ id: String(p.id) }} className="block">{contenido}</Link>;
}

export const Rejilla = ({ prendas }: { prendas: Prenda[] }) =>
  <ul className="grid grid-cols-3 gap-x-2 gap-y-[22px] sm:grid-cols-4 lg:grid-cols-6 lg:gap-x-3.5 lg:gap-y-8">{prendas.map((p) => <li key={p.id} className="min-w-0"><Tarjeta p={p} /></li>)}</ul>;

export function Aviso({ error }: { error: unknown }) {
  if (!error) return null;
  if (error instanceof SesionCaducada) return <p role="alert" className="font-semibold text-duda">Tu sesión ha caducado. <button className="underline" onClick={() => location.reload()}>Volver a entrar</button></p>;
  const sinRed = error instanceof TypeError;
  return <p role="alert" className="font-semibold text-duda">{sinRed ? "No hay conexión con Closet." : error instanceof Error ? error.message : "Algo ha fallado"}</p>;
}

export const Cabecera = ({ titulo, children }: { titulo: ReactNode; children?: ReactNode }) =>
  <header className="flex items-center justify-between gap-3"><h1>{titulo}</h1>{children}</header>;

export const Cargando = ({ que = "Cargando…" }: { que?: string }) => <p className="dato" role="status">{que}</p>;
