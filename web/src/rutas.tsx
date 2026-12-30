import { QueryClient, useQueryClient } from "@tanstack/react-query";
import { createRootRoute, createRoute, createRouter, Link, Outlet, RouterProvider, type RouterHistory } from "@tanstack/react-router";
import { useEffect } from "react";
import { Rechazo, SesionCaducada } from "./api";
import { CAMPOS, type FiltrosArmario } from "./componentes/Filtros";
import { useFotosPendientes, useRefrescar } from "./datos";
import { Alta } from "./pantallas/Alta";
import { Armario } from "./pantallas/Armario";
import { Compras, leerBusqueda } from "./pantallas/Compras";
import { Confirmar } from "./pantallas/Confirmar";
import { Hoy } from "./pantallas/Hoy";
import { Look } from "./pantallas/Look";
import { Looks } from "./pantallas/Looks";
import { Maleta } from "./pantallas/Maleta";
import { Outfits, type BusquedaOutfits } from "./pantallas/Outfits";
import { Prenda } from "./pantallas/Prenda";
import { Resumen } from "./pantallas/Resumen";
import { Semana } from "./pantallas/Semana";
import { vaciarCola } from "./subidas";

/** Las fotos que quedaron sin enviar salen al abrir, al volver la conexión y al volver a la app. */
function useEnviarPendientes() {
  const cliente = useQueryClient();
  const refrescar = useRefrescar();
  useEffect(() => {
    const enviar = async () => {
      if (document.visibilityState === "hidden") return;
      const cola = await vaciarCola().catch(() => null);
      if (!cola) return;
      cliente.setQueryData(["cola"], cola);
      if (Object.keys(cola.hechas).length) await refrescar();
    };
    void enviar();
    addEventListener("online", enviar);
    document.addEventListener("visibilitychange", enviar);
    return () => { removeEventListener("online", enviar); document.removeEventListener("visibilitychange", enviar); };
  }, []);
}

function Marco() {
  useEnviarPendientes();
  useFotosPendientes();
  const enlace = "flex-1 py-3.5 text-center text-sm text-suave aria-[current=page]:font-semibold aria-[current=page]:text-tinta lg:flex-none lg:py-2 lg:text-left lg:text-base";
  return (
    <div className="flex min-h-dvh flex-col lg:grid lg:grid-cols-[170px_1fr]">
      <div className="flex min-w-0 flex-1 flex-col pb-[calc(3.5rem+env(safe-area-inset-bottom))] lg:order-2 lg:pb-0"><Outlet /></div>
      <nav className="fixed inset-x-0 bottom-0 z-10 flex border-t border-linea bg-fondo pb-[env(safe-area-inset-bottom)] lg:sticky lg:top-0 lg:h-dvh lg:flex-col lg:border-r lg:border-t-0 lg:pl-7 lg:pt-8">
        <span className="mb-5 hidden text-xl font-semibold [font-stretch:112%] lg:block">Closet</span>
        <Link to="/" activeOptions={{ exact: true }} className={enlace}>Hoy</Link><Link to="/outfits" search={{}} activeOptions={{ includeSearch: false }} className={enlace}>Outfits</Link><Link to="/alta" search={{}} activeOptions={{ includeSearch: false }} className={enlace}>Añadir</Link><Link to="/armario" search={{}} activeOptions={{ includeSearch: false }} className={enlace}>Armario</Link>
      </nav>
    </div>);
}

const unDia = (s: Record<string, unknown>): { dia?: string } => (/^\d{4}-\d{2}-\d{2}$/.test(String(s.dia ?? "")) ? { dia: String(s.dia) } : {});
const raiz = createRootRoute({ component: Marco, notFoundComponent: () => <main className="pantalla"><h1>Aquí no hay nada</h1><Link to="/" className="underline">Ir a Hoy</Link></main> });
const rutas = raiz.addChildren([
  createRoute({ getParentRoute: () => raiz, path: "/", component: Hoy }),
  createRoute({
    getParentRoute: () => raiz, path: "/armario", component: Armario,
    validateSearch: (s: Record<string, unknown>): FiltrosArmario => Object.fromEntries(CAMPOS.filter((c) => s[c] != null && s[c] !== "").map((c) => [c, String(s[c])])),
  }),
  createRoute({
    getParentRoute: () => raiz, path: "/outfits", component: Outfits,
    validateSearch: (s: Record<string, unknown>): BusquedaOutfits => ({
      ...(s.ver === "sugeridos" || s.ver === "llevados" ? { ver: s.ver } : {}), ...(/^\d+(-\d+)*$/.test(String(s.p ?? "")) ? { p: String(s.p) } : {}), ...unDia(s) }),
  }),
  createRoute({ getParentRoute: () => raiz, path: "/semana", component: Semana, validateSearch: unDia }),
  createRoute({ getParentRoute: () => raiz, path: "/maleta", component: Maleta }),
  createRoute({ getParentRoute: () => raiz, path: "/prenda/$id", component: Prenda }),
  createRoute({ getParentRoute: () => raiz, path: "/alta", component: Alta, validateSearch: (s: Record<string, unknown>): { prenda?: number } => (Number(s.prenda) > 0 ? { prenda: Number(s.prenda) } : {}) }),
  createRoute({ getParentRoute: () => raiz, path: "/compras", component: Compras, validateSearch: leerBusqueda }),
  createRoute({ getParentRoute: () => raiz, path: "/dia/$id", component: Confirmar }),
  createRoute({ getParentRoute: () => raiz, path: "/looks", component: Looks }),
  createRoute({ getParentRoute: () => raiz, path: "/look/$id", component: Look }),
  createRoute({ getParentRoute: () => raiz, path: "/resumen", component: Resumen, validateSearch: (s: Record<string, unknown>): { anio?: number } => (Number(s.anio) > 0 ? { anio: Number(s.anio) } : {}) }),
]);

export const crearRouter = (history?: RouterHistory) => createRouter({ routeTree: rutas, history, scrollRestoration: !history });
declare module "@tanstack/react-router" { interface Register { router: ReturnType<typeof crearRouter> } }

export const crearCliente = () => new QueryClient({
  defaultOptions: { queries: { staleTime: 10_000, retry: (veces, e) => veces < 2 && !(e instanceof SesionCaducada) && !(e instanceof Rechazo) } },
});
export const App = ({ router }: { router: ReturnType<typeof crearRouter> }) => <RouterProvider router={router} />;
