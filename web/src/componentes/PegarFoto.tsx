import { useMutation } from "@tanstack/react-query";
import { pedir, type Prenda } from "../api";
import { useRefrescar } from "../datos";
import { Aviso } from "./piezas";

async function fotoCopiada(): Promise<Blob> {
  let cosas: ClipboardItem[];
  try { cosas = await navigator.clipboard.read(); } catch { throw new Error("El navegador no me ha dejado leer lo copiado. Toca otra vez y acepta Pegar."); }
  for (const c of cosas) {
    const tipo = c.types.find((t) => t.startsWith("image/"));
    if (tipo) return c.getType(tipo);
  }
  throw new Error("No hay ninguna foto copiada. Mantén pulsada la de arriba y elige Copiar.");
}

/** Para las tiendas que enseñan sus fotos pero no dejan que otra web las lea: las copia el usuario. */
export function PegarFoto({ prenda }: { prenda: Pick<Prenda, "id" | "marca" | "fotos_pendientes"> }) {
  const refrescar = useRefrescar();
  const pegar = useMutation({
    mutationFn: async () => {
      const cuerpo = new FormData();
      cuerpo.set("url", prenda.fotos_pendientes[0][0]);
      cuerpo.set("ultima", "true");
      cuerpo.set("foto", await fotoCopiada(), "tienda.png");
      await pedir(`/api/prendas/${prenda.id}/foto-tienda`, { method: "POST", body: cuerpo });
    },
    onSuccess: refrescar,
  });
  return (
    <div className="flex flex-col gap-2.5">
      <p>Esta foto se ve desde la web de {prenda.marca ?? "la tienda"}, que no me deja guardarla. Para medir el tono y reconocerla en tus fotos: mantenla pulsada (o botón derecho), elige Copiar y toca aquí.</p>
      <button className="sec self-start" disabled={pegar.isPending} onClick={() => pegar.mutate()}>{pegar.isPending ? "Guardando…" : "Pegar foto"}</button>
      <Aviso error={pegar.error} />
    </div>);
}
