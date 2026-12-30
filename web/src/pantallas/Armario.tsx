import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { Aviso, Cabecera, Cargando, Rejilla } from "../componentes/piezas";
import { CAMPOS, Filtros, type FiltrosArmario } from "../componentes/Filtros";
import { usePrendas } from "../datos";

export function Armario() {
  const filtros = useSearch({ from: "/armario" }) as FiltrosArmario;
  const ir = useNavigate();
  const { data, error, isPending } = usePrendas({ ...filtros });
  const { data: borradores } = usePrendas({ estado: "borrador" });
  const filtrando = CAMPOS.some((c) => filtros[c]);
  return (
    <main className="pantalla">
      <Cabecera titulo="Armario"><span className="flex items-baseline gap-4">{data && <span className="dato">{data.length === 1 ? "1 prenda" : `${data.length} prendas`}</span>}<Link to="/resumen" search={{}} className="py-2 underline">Tu año</Link></span></Cabecera>
      <Link to="/compras" search={{ ver: "falta" }} className="-mt-3 self-start py-1 underline">Qué me falta y qué me compro</Link>
      <Filtros filtros={filtros} cambiar={(f) => void ir({ to: "/armario", search: { ...f }, replace: true })} />
      <Aviso error={error} />
      {isPending && !error && <Cargando />}
      {!!borradores?.length && !filtros.estado && <Link to="/armario" search={{ estado: "borrador" }} className="underline">{borradores.length === 1 ? "Hay 1 borrador por guardar" : `Hay ${borradores.length} borradores por guardar`}</Link>}
      {data && (data.length ? <Rejilla prendas={data} />
        : filtrando ? <p>Nada con esos filtros. <Link to="/armario" search={{}} className="underline">Quitarlos</Link></p>
        : <p>Aquí saldrá tu ropa. <Link to="/alta" search={{}} className="underline">Añade la primera prenda</Link></p>)}
    </main>);
}
