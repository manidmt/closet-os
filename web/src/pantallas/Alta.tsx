import { useMutation } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { useEffect, useState, type FormEvent } from "react";
import { pedir, type ResultadoAlta } from "../api";
import { Borrador } from "../componentes/Borrador";
import { Aviso, Cabecera, Rejilla } from "../componentes/piezas";
import { SubirFoto } from "../componentes/SubirFoto";
import { useRefrescar } from "../datos";
import { descodificar, enlaceMarcador, type PaginaCruda } from "../marcador";

type Peticion = { texto: string } | PaginaCruda;

function nombreDe(p: PaginaCruda): string {
  try { return JSON.parse(p.jsonld[0]).name || p.metas["og:title"] || p.url; } catch { return p.metas["og:title"] || p.url; }
}

/** React no deja escribir enlaces javascript: en el JSX, y aquí es justo lo que hace falta: se arrastra a la barra, no se pulsa. */
const Marcador = () => <a className="sec self-start" draggable ref={(a) => { a?.setAttribute("href", enlaceMarcador(location.origin)); }} onClick={(e) => e.preventDefault()}>A mi Closet</a>;

export function Alta() {
  const { prenda } = useSearch({ from: "/alta" });
  const ir = useNavigate();
  const refrescar = useRefrescar();
  const [texto, setTexto] = useState("");
  const [pagina, setPagina] = useState(() => descodificar(location.hash));
  const [guardada, setGuardada] = useState(false);
  const alta = useMutation({
    mutationFn: ({ peticion, forzar }: { peticion: Peticion; forzar: boolean }) => pedir<ResultadoAlta>("texto" in peticion && !("url" in peticion) ? "/api/altas" : "/api/altas/pagina", { json: { ...peticion, forzar } }),
    onSuccess: (r) => { if (r.prenda) abrirBorrador(r); },
  });
  const mirar = useMutation({
    mutationFn: (p: PaginaCruda) => pedir<ResultadoAlta>("/api/compras/pagina", { json: p }),
    onSuccess: async (r) => { await refrescar(); const p = r.prenda ?? r.ya_existe[0]; if (p) void ir(r.prenda || p.estado === "deseada" ? { to: "/compras", search: { prenda: p.id }, hash: "" } : { to: "/prenda/$id", params: { id: String(p.id) }, hash: "" }); },
  });
  // Con la app ya abierta, pulsar otra vez el marcador solo cambia el fragmento
  useEffect(() => {
    const mirar = () => { const p = descodificar(location.hash); if (p) { alta.reset(); setPagina(p); } };
    addEventListener("hashchange", mirar);
    return () => removeEventListener("hashchange", mirar);
  }, []);

  function abrirBorrador(r: ResultadoAlta) {
    setTexto(""); setPagina(null); setGuardada(false); alta.reset();
    void refrescar();
    void ir({ to: "/alta", search: { prenda: r.prenda!.id }, hash: "" });
  }
  const enviar = (peticion: Peticion, forzar = false) => { setGuardada(false); alta.mutate({ peticion, forzar }); };
  const r = alta.data;

  if (prenda) return (
    <main className="pantalla">
      <Cabecera titulo="Revisa la prenda"><Link to="/alta" search={{}} className="py-2 underline">Añadir otra</Link></Cabecera>
      <Borrador key={prenda} id={prenda} alGuardar={() => { setGuardada(true); void ir({ to: "/alta", search: {} }); }} />
    </main>);
  return (
    <main className="pantalla">
      <Cabecera titulo="Añadir prenda" />
      {guardada && <p role="status" className="font-semibold text-si">Hecho. ¿Otra?</p>}
      {pagina ? (
        <section className="flex flex-col gap-4">
          <div className="flex items-start gap-4">{pagina.imagenes[0] && <img src={pagina.imagenes[0]} alt="" referrerPolicy="no-referrer" className="fundida h-[200px] w-[140px] object-contain" />}
            <div className="min-w-0"><h2 className="break-words">{nombreDe(pagina)}</h2><p className="dato">{new URL(pagina.url).hostname}</p></div></div>
          <button className="boton" disabled={alta.isPending} onClick={() => enviar(pagina)}>Guardar</button>
          <button className="sec self-center" disabled={mirar.isPending} onClick={() => mirar.mutate(pagina)}>Aún no la tengo: ¿me la compro?</button>
          <button className="self-center p-2" onClick={() => { setPagina(null); history.replaceState(history.state, "", "/alta"); }}>Cancelar</button>
        </section>
      ) : (
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); if (texto.trim()) enviar({ texto }); }} className="flex flex-col gap-3 lg:max-w-xl">
          <input className="campo !text-xl" value={texto} onChange={(e) => setTexto(e.target.value)} aria-label="Referencia o enlace" placeholder="4860/106/505" autoCapitalize="off" autoCorrect="off" enterKeyHint="search" />
          <p className="dato">Referencia de Zara, Mango o El Corte Inglés, «Pull&Bear 7232/542», o enlace de cualquier tienda</p>
          <button className="boton" disabled={!texto.trim() || alta.isPending}>{alta.isPending ? "Buscando…" : "Buscar"}</button>
        </form>)}
      <Aviso error={alta.error ?? mirar.error} />
      {!!r?.ya_existe.length && <section className="linea"><h2>{r.ya_existe.every((p) => p.estado === "deseada") ? "La tenías entre las deseadas" : "Ya la tienes"}</h2><Rejilla prendas={r.ya_existe} /><button className="sec self-start" disabled={alta.isPending} onClick={() => alta.variables && enviar(alta.variables.peticion, true)}>Añadir otra igual</button></section>}
      {!!r?.colores.length && <section className="linea"><h2>¿De qué color es la tuya?</h2><div className="grid grid-cols-3 gap-2 lg:grid-cols-6">{r.colores.map(([codigo, foto]) => (
        <button key={codigo} className="opcion" disabled={alta.isPending} onClick={() => { const v = alta.variables!.peticion; if ("texto" in v && !("url" in v)) enviar({ texto: `${v.texto.trim()}-${codigo}` }); }}><img src={foto} alt="" className="fundida mx-auto mb-1 h-28 object-contain" />Color {codigo}</button>))}</div></section>}
      <section className="linea"><h2>¿No tienes la referencia?</h2><SubirFoto alSubir={abrirBorrador} /></section>
      <section className="linea"><h2>¿Aún no la has comprado?</h2><p className="max-w-xl text-suave">Mira antes si te hace falta y con qué te la pondrías.</p><Link to="/compras" search={{}} className="sec self-start">¿Me lo compro?</Link></section>
      <section className="linea hidden lg:flex"><h2>Desde la web de una tienda</h2><p className="max-w-xl text-suave">Arrastra este botón a la barra de marcadores. Con una prenda abierta en cualquier tienda, púlsalo y llegará aquí.</p><Marcador /></section>
    </main>);
}
