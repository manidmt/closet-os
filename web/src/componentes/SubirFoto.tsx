import { useState } from "react";
import type { ResultadoAlta } from "../api";
import { encolarFoto, vaciarCola } from "../subidas";

type Modo = "etiqueta" | "prenda" | "captura";
const NOMBRES: Record<Modo, string> = { etiqueta: "Foto de la etiqueta", prenda: "Foto de la prenda", captura: "Captura de la tienda" };

export function SubirFoto({ prendaId, alSubir, modos = ["etiqueta", "prenda", "captura"], destino = "alta" }: { prendaId?: number; destino?: "alta" | "compra"; alSubir: (r: ResultadoAlta) => void; modos?: Modo[] }) {
  const [estado, setEstado] = useState<string | null>(null);
  async function subir(foto: File | undefined, modo: Modo) {
    if (!foto) return;
    setEstado("Enviando la foto…");
    try {
      const clave = await encolarFoto(foto, destino, { modo, ...(prendaId ? { prenda_id: String(prendaId) } : {}) });
      const cola = await vaciarCola();
      const r = cola.hechas[clave] as ResultadoAlta | undefined;
      setEstado(r ? null : cola.rechazos[clave] ?? "Guardada en este dispositivo. Se enviará al volver a entrar o recuperar la conexión.");
      if (r) alSubir(r);
    } catch (e) {
      setEstado(e instanceof Error ? e.message : "No se ha podido guardar la foto");
    }
  }
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap gap-2.5">{modos.map((m) => (
        <label key={m} className="sec">{NOMBRES[m]}<input type="file" accept="image/*" className="sr-only" onChange={(e) => { void subir(e.target.files?.[0], m); e.target.value = ""; }} /></label>))}</div>
      {estado && <p role="status" className="dato">{estado}</p>}
    </div>);
}
