import { QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory } from "@tanstack/react-router";
import { render } from "@testing-library/react";
import { vi } from "vitest";
import type { Outfit, Prenda, PrendaDetalle } from "../api";
import type { DiaSemana, Semana } from "../semana";
import { App, crearCliente, crearRouter } from "../rutas";

export const VOCABULARIO = {
  tipo: ["camiseta", "jersey", "pantalón", "chino", "zapatillas"], papel: ["arriba", "capa", "abajo", "calzado", "accesorio"], corte: ["slim", "balloon", "boxy"], tejido: ["algodón", "lana"],
  logo: ["ninguno", "discreto", "grande"], grosor: ["fino", "medio", "grueso"], largo: ["corto", "normal"], temporadas: ["primavera", "verano", "otoño", "invierno"], tonos: { crudo: "#ebe2ce", negro: "#1e1e20" },
};

export function prenda(id: number, d: Partial<Prenda> = {}): Prenda {
  return {
    id, estado: "activa", nombre: `Prenda ${id}`, tipo: null, papel: null, marca: null, referencia: null, codigo_color: null, enlace: null, talla: null, tono: null, tono_hex: null, colores_secundarios: [],
    estampado: null, logo: null, corte: null, largo: null, composicion: null, tejido: null, grosor: null, formalidad: null, estilos: [], temporadas: [], casa: "Madrid", precio: null, fecha_compra: null, notas: null,
    origenes: {}, foto_id: null, foto_procedencia: null, foto_outfit_id: null, fotos_pendientes: [], aviso: null, vieja_id: null, usos: 0, ultimo_uso: null, ...d,
  };
}
export const detalle = (id: number, d: Partial<PrendaDetalle> = {}): PrendaDetalle => ({ ...prenda(id, d), fotos: [], siguiente: "completa", enlace_tienda: null, ...d });
export const outfit = (id: number, d: Partial<Outfit> = {}): Outfit => ({ id, fecha: "2026-12-30", estado: "por_confirmar", foto_id: 90, procesado: true, ocasion: null, nota: null, aviso: null, prendas: [], detecciones: [], ...d });

export const diaSemana = (fecha: string, d: Partial<DiaSemana> = {}): DiaSemana => ({ fecha, estado: "propuesta", outfit_id: null, prendas: [], titulo: null, motivo: null, avisos: [], casa: "Madrid", ciudad: "Madrid", ropa: [], tiempo: null, ...d });
export const semana = (dias: DiaSemana[], d: Partial<Semana> = {}): Semana => ({ hoy: dias[0]?.fecha ?? "2026-12-30", casa: "Madrid", ciudad: "Madrid", tiempo: { estado: "bien", pedir: false }, dias, falta: [], sin_confirmar: [], viaje: null, ...d });

type Respuesta = unknown | ((cuerpo: any, url: URL) => unknown);
export const respuesta = (cuerpo: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(cuerpo), { status });

/** Servidor de mentira. Claves como "GET /api/prendas"; apunta todo lo que se le pide. */
export function servidor(rutas: Record<string, Respuesta>) {
  const pedidas: { metodo: string; ruta: string; cuerpo: any }[] = [];
  const base: Record<string, Respuesta> = {
    "GET /api/vocabulario": VOCABULARIO, "GET /api/casas": { casas: ["Pueblo", "Playa", "Madrid"], actual: "Madrid" }, "GET /api/prendas": [], "GET /api/dias": [], "GET /api/trabajos": [], "GET /api/sugerencias": { outfits: [], pensando: false, aviso: null }, "GET /api/semana": semana([]), "GET /api/maleta": null, "GET /api/casas/ciudades": { Pueblo: null, Playa: null, Madrid: "Madrid" }, ...rutas,
  };
  vi.stubGlobal("fetch", vi.fn(async (destino: string, op: RequestInit = {}) => {
    const url = new URL(destino, "http://localhost");
    const metodo = op.method ?? "GET";
    const cuerpo = op.body instanceof FormData ? Object.fromEntries(op.body) : op.body ? JSON.parse(op.body as string) : undefined;
    const ruta = url.origin === "http://localhost" ? url.pathname : url.href;
    pedidas.push({ metodo, ruta: ruta + (ruta === url.pathname ? url.search : ""), cuerpo });
    const r = base[`${metodo} ${ruta}`];
    if (r === undefined) return respuesta({ detail: `Sin preparar: ${metodo} ${ruta}` }, 404);
    const valor = typeof r === "function" ? await r(cuerpo, url) : r;
    return valor instanceof Response ? valor : respuesta(valor);
  }));
  return pedidas;
}

export function abrir(ruta: string) {
  const router = crearRouter(createMemoryHistory({ initialEntries: [ruta] }));
  const cliente = crearCliente();
  cliente.setDefaultOptions({ queries: { ...cliente.getDefaultOptions().queries, retry: false } });
  render(<QueryClientProvider client={cliente}><App router={router} /></QueryClientProvider>);
  return router;
}
