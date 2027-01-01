/** Tipos y llamadas a la API. Los nombres son los del servidor. */
export type Papel = "arriba" | "capa" | "abajo" | "calzado" | "accesorio";
export type Estado = "borrador" | "activa" | "deseada" | "archivada";
export type Siguiente = "esperar" | "bajar_fotos" | "elegir_color" | "pedir_foto" | "completa";

export interface Prenda {
  id: number;
  estado: Estado;
  nombre: string | null;
  tipo: string | null;
  papel: Papel | null;
  marca: string | null;
  referencia: string | null;
  codigo_color: string | null;
  enlace: string | null;
  talla: string | null;
  tono: string | null;
  tono_hex: string | null;
  colores_secundarios: string[];
  estampado: string | null;
  logo: string | null;
  corte: string | null;
  largo: string | null;
  composicion: string | null;
  tejido: string | null;
  grosor: string | null;
  formalidad: number | null;
  estilos: string[];
  temporadas: string[];
  casa: string | null;
  precio: number | null;
  fecha_compra: string | null;
  notas: string | null;
  origenes: Record<string, "usuario" | "tienda" | "etiqueta" | "foto">;
  foto_id: number | null;
  foto_procedencia: "tienda" | "mia" | "ia" | null;
  foto_outfit_id: number | null;
  fotos_pendientes: [string, string][];
  aviso: string | null;
  vieja_id: string | null;
  usos: number;
  ultimo_uso: string | null;
}

export interface Foto { id: number; clase: string; procedencia: "tienda" | "mia" | "ia" }
export interface PrendaDetalle extends Prenda { fotos: Foto[]; siguiente: Siguiente; enlace_tienda: string | null }
export interface ResultadoAlta { prenda: Prenda | null; siguiente: Siguiente; ya_existe: Prenda[]; enlace: string | null; colores: [string, string][] }
export interface PrendaVieja { id: string; nombre: string; papel: string | null; casa: string | null; usos: number }
export interface Vista { tipo: string; papel: Papel; tono: string; corte: string | null; visibilidad: "visible" | "parcial" | "tapada"; caja: [number, number, number, number] | null }
export interface Deteccion { id: number; vista: Vista; candidatas: number[]; propuesta_id: number | null; otro_color_de: number | null; marcada: boolean }
export interface Outfit {
  id: number; fecha: string; estado: "por_confirmar" | "puesto" | "planificado"; foto_id: number | null; procesado: boolean;
  ocasion: string | null; nota: string | null; aviso: string | null; prendas: number[]; detecciones: Deteccion[];
}
export interface Sugerencia { prendas: number[]; titulo: string | null; motivo: string | null; ocasion: string | null; origen: "ia" | "mia" | "reglas"; valor: "gusta" | "no" | null; de_temporada: boolean }
export interface Sugerencias { outfits: Sugerencia[]; pensando: boolean; aviso: string | null }
export interface Mirada { avisos: { texto: string; grave: boolean }[]; puesto: string | null; titulo: string | null; motivo: string | null; ocasion: string | null; valor: "gusta" | "no" | null }
export interface Decision { deteccion_id: number | null; accion: "mia" | "nueva" | "saltar"; prenda_id: number | null }
export interface Casas { casas: string[]; actual: string }
export interface Trabajo { id: number; tipo: string; estado: string; error: string | null; carga: Record<string, unknown> }
export type Vocabulario = Record<"tipo" | "papel" | "corte" | "tejido" | "logo" | "grosor" | "largo" | "temporadas", string[]> & { tonos: Record<string, string> };

/** Access ha caducado: hay que volver a entrar, no es un fallo de la app. */
export class SesionCaducada extends Error {
  constructor() { super("Tu sesión ha caducado"); }
}

/** El servidor ha entendido la petición y dice que no. Repetirla no sirve. */
export class Rechazo extends Error {
  constructor(mensaje: string, public codigo: number) { super(mensaje); }
}

export async function pedir<T>(ruta: string, opciones: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, ...resto } = opciones;
  if (json !== undefined) {
    resto.body = JSON.stringify(json);
    resto.headers = { ...resto.headers, "Content-Type": "application/json" };
    resto.method ??= "POST";
  }
  // redirect manual: Access contesta con una redirección a su página de entrada, en otro dominio
  const r = await fetch(ruta, { ...resto, redirect: "manual", credentials: "same-origin" });
  if (r.type === "opaqueredirect" || r.status === 401 || r.status === 403) throw new SesionCaducada();
  if (r.status === 204) return undefined as T;
  if (!r.ok) {
    const detalle = await r.json().then((d) => d?.detail, () => null);
    const mensaje = typeof detalle === "string" ? detalle : `El servidor ha fallado (${r.status})`;
    if (r.status < 500) throw new Rechazo(mensaje, r.status);
    throw new Error(mensaje);
  }
  return r.json() as Promise<T>;
}

export const urlFoto = (id: number, ancho: 320 | 960 = 320) => `/api/fotos/${id}?ancho=${ancho}`;

export const urlRecorte = (id: number, lado: 640 | 1280 = 640) => `/api/fotos/${id}/recorte?v=3&lado=${lado}`;  // el navegador la guarda un año: `v` cambia con el recorte

export function consulta(filtros: Record<string, string | undefined>): string {
  const q = new URLSearchParams(Object.entries(filtros).filter((par): par is [string, string] => !!par[1]));
  return q.size ? `?${q}` : "";
}
