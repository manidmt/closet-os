"""Servidor MCP de Closet OS: el armario, para que un agente lo consulte y lo mantenga.

Se lanza por stdio, así que no abre puertos. Usa los mismos módulos que la web.
Arranque, desde server/:  .venv/bin/python -m app.mcp_server
"""
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date
from typing import Any

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import altas, compras, db, estilos, fotos, looks, mcp_semana, outfits, prendas, resumen, sugerencias
from .config import Ajustes, cargar
from .db import transaccion
from .trabajador import Contexto

LEE = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)
ESCRIBE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)
INTERNOS = {"origenes", "foto_id", "fotos_pendientes", "vieja_id", "tono_hex", "foto_procedencia", "foto_outfit_id"}


def _resumen(p: prendas.Prenda) -> dict:
    """La prenda sin datos internos ni campos vacíos."""
    return {k: v for k, v in asdict(p).items() if k not in INTERNOS and v not in (None, [], "")}


def crear_servidor(ajustes: Ajustes) -> MCPServer:
    s = MCPServer(name="closet-os", instructions=(
        "El armario real del usuario: prendas con tono, corte, tejido, casa y usos, y lo que se puso cada día. "
        "Busca antes de opinar y no inventes prendas. Escribe datos o confirma outfits solo con lo que el usuario haya dicho. "
        "Un tono o corte puede venir de la IA; si algo no cuadra con la foto, pregunta."))

    @contextmanager
    def abierta():
        con = db.conectar(ajustes.base)
        try:
            yield con
        except (ValueError, LookupError) as e:
            raise ToolError(str(e)) from e  # sin esto el agente solo ve «Error executing tool»
        finally:
            con.close()

    @s.tool(annotations=LEE)
    def buscar_prendas(texto: str | None = None, papel: str | None = None, tipo: str | None = None, tono: str | None = None, corte: str | None = None, tejido: str | None = None,
                       estilo: str | None = None, casa: str | None = None, estado: str = "activa", limite: int = 50) -> dict:
        """Busca prendas. papel: arriba, capa, abajo, calzado o accesorio. estado: borrador, activa, deseada, archivada o todas."""
        with abierta() as con:
            lista = prendas.buscar(con, texto=texto, papel=papel, tipo=tipo, tono=tono, corte=corte, tejido=tejido, estilo=estilo, casa=casa, estado=None if estado == "todas" else estado)
        return {"total": len(lista), "prendas": [_resumen(p) for p in lista[:limite]]}

    @s.tool(annotations=LEE, structured_output=False)
    def ver_prenda(prenda_id: int) -> list:
        """Todos los datos de una prenda y su foto."""
        with abierta() as con:
            p = prendas.obtener(con, prenda_id)
            if not p.foto_id:
                return [_resumen(p)]
            foto = fotos.obtener(con, p.foto_id)
            return [{**_resumen(p), "foto_generada_por_ia": foto.procedencia == "ia"}, Image(data=fotos.miniatura(foto, 960).read_bytes(), format="webp")]

    @s.tool(annotations=ESCRIBE)
    def crear_prenda(texto: str, forzar: bool = False, datos: dict[str, Any] | None = None, color: str | None = None) -> dict:
        """Da de alta una prenda como borrador a partir de una referencia (4860/106/505 de Zara, 87070616-56 de Mango, «Pull&Bear 7232/542», «Massimo Dutti 3701/525», 18 cifras de El Corte Inglés) o de un enlace de tienda.

        datos: lo que diga el usuario o su pedido (nombre, tipo, talla, fecha_compra, precio). color: el nombre que le da la tienda.
        Se completa sola en segundo plano; las fotos que la tienda no da al servidor se bajan cuando el usuario abre la prenda en la app.
        Si ya existe la devuelve en ya_existe; usa forzar solo si el usuario dice que tiene otra igual."""
        with abierta() as con:
            r = altas.desde_texto(Contexto(con, ajustes, None), texto, forzar, datos, color)
        return {"siguiente": r.siguiente, "prenda": r.prenda and _resumen(r.prenda), "ya_existe": [_resumen(p) for p in r.ya_existe], "colores": [c for c, _ in r.colores]}

    @s.tool(annotations=ESCRIBE)
    def editar_prenda(prenda_id: int, cambios: dict[str, Any]) -> dict:
        """Cambia datos de una prenda (nombre, corte, tono, casa, estilos, notas, estado...). Queda como dicho por el usuario, así que úsala solo con lo que haya dicho."""
        cambios = dict(cambios)
        estado = cambios.pop("estado", None)
        with abierta() as con, transaccion(con):
            p = prendas.actualizar(con, prenda_id, cambios, "usuario")
            return _resumen(prendas.cambiar_estado(con, prenda_id, estado) if estado else p)

    @s.tool(annotations=ESCRIBE)
    def registrar_outfit(fecha: date, prenda_ids: list[int], confirmado: bool = False) -> dict:
        """Apunta lo que se puso un día. confirmado=True solo si el usuario ha dicho que lo llevó; si no, queda por confirmar y no cuenta como uso."""
        with abierta() as con:
            o = outfits.registrar(con, fecha, prenda_ids, confirmado)
        return {"id": o.id, "fecha": o.fecha.isoformat(), "estado": o.estado}

    @s.tool(annotations=LEE)
    def outfits_sugeridos() -> dict:
        """Outfits pensados para la ropa de la casa actual, con su motivo y si le gustan al usuario (valor)."""
        with abierta() as con:
            nombres = {p.id: p.nombre for p in prendas.buscar(con)}
            return {"outfits": [{**asdict(o), "prendas": [{"id": i, "nombre": nombres.get(i)} for i in o.prendas]} for o in sugerencias.listar(con, date.today())], **sugerencias.estado(con)}

    @s.tool(annotations=ESCRIBE)
    def proponer_outfit(prenda_ids: list[int], titulo: str, motivo: str) -> dict:
        """Añade un outfit a los sugeridos: un arriba, un abajo, un calzado y, si acaso, una capa. motivo: una frase de por qué funciona. Rechaza lo que se pelea."""
        with abierta() as con:
            sugerencias.proponer(con, prenda_ids, titulo, motivo)
        return {"guardado": True}

    @s.tool(annotations=ESCRIBE)
    def me_lo_compro(texto: str | None = None, prenda_id: int | None = None) -> dict:
        """Si a una prenda que aún no tiene le sacaría partido: cada cuántos días saldría, con qué pega y si ya tiene algo casi igual.

        texto: referencia o enlace de tienda; la guarda como deseada y se completa sola, así que vuelve a preguntar con su prenda_id si faltan datos.
        «cada» es la medida que cuenta; el número de outfits a secas engaña. Un «no» es tan buena respuesta como un «sí»."""
        with abierta() as con:
            if (texto is None) == (prenda_id is None):
                raise ValueError("Hace falta texto o prenda_id, uno de los dos")
            if texto is not None:
                ctx = Contexto(con, ajustes, None)
                r = compras.desear_alta(ctx, altas.desde_texto(ctx, texto))
                if not r.prenda:
                    return {"ya_existe": [_resumen(p) for p in r.ya_existe], "colores": [c for c, _ in r.colores]}
                prenda_id = r.prenda.id
            v = compras.veredicto(con, prenda_id, date.today())
            nombres = {p.id: p.nombre for p in prendas.buscar(con, estado=None)}
            return {"prenda": _resumen(prendas.obtener(con, prenda_id)), **{c: getattr(v, c) for c in ("valor", "titulo", "frase", "motivos", "cada", "abre", "faltan")},
                    "parecidas": [{**asdict(x), "nombre": nombres.get(x.id)} for x in v.parecidas], "no_pega": [{**asdict(x), "nombre": nombres.get(x.id)} for x in v.no_pega],
                    "ejemplos": [[{"id": i, "nombre": nombres.get(i)} for i in e] for e in v.ejemplos], "estilo": [asdict(e) for e in v.estilo]}

    @s.tool(annotations=LEE)
    def que_me_falta() -> dict:
        """Las compras que más usaría con la ropa que tiene, por orden, y las zonas donde ya va servido. Sale de un catálogo de básicos; `productos` son ideas concretas de tiendas, si se han buscado desde la aplicación."""
        with abierta() as con:
            q = compras.que_falta(con, date.today())
        return {"huecos": [{"prenda": h.prenda.nombre, "zona": h.zona, "porque": h.porque, "cada": h.cada, "deseadas": h.deseadas,
                            "productos": [{"nombre": i.nombre, "marca": i.marca, "tienda": i.tienda, "precio": i.precio, "enlace": i.enlace, "visto": i.vista} for i in h.ideas]} for h in q.huecos], "servido": [asdict(x) for x in q.servido], "epocas": q.epocas}

    @s.tool(annotations=LEE)
    def ver_estilo(nombre: str = "Old money") -> dict:
        """Una pauta de estilo, qué prendas suyas encajan y por qué, y qué piezas le faltan. propuesta=true: es la de partida y el usuario aún no la ha hecho suya."""
        with abierta() as con:
            e = compras.mi_estilo(con, nombre, date.today())
            nombres = {p.id: p.nombre for p in prendas.buscar(con)}
            otros = [p.nombre for p in estilos.listar(con)]
        return {"pauta": asdict(e.pauta), "tienes": [{**asdict(x), "nombre": nombres.get(x.id)} for x in e.tienes],
                "falta": [{"prenda": h.prenda.nombre, "porque": h.porque, "cada": h.cada} for h in e.falta], "estilos": otros}

    @s.tool(annotations=ESCRIBE)
    def guardar_estilo(nombre: str, texto: str, si: dict[str, list[str]], no: dict[str, list[str]]) -> dict:
        """Escribe una pauta entera (sustituye la que hubiera). si y no: listas por tipo, tono, tejido, corte y logo, con el vocabulario de las prendas. Solo con lo que haya dicho el usuario."""
        with abierta() as con:
            return asdict(estilos.guardar(con, nombre, texto, si, no))

    @s.tool(annotations=LEE)
    def historial(desde: date, hasta: date) -> dict:
        """Lo que se puso entre dos fechas. Solo cuenta lo que tiene estado «puesto»; «planificado» es lo que pensaba ponerse."""
        with abierta() as con:
            return {"dias": [
                {"id": o.id, "fecha": o.fecha.isoformat(), "estado": o.estado, "ocasion": o.ocasion, "nota": o.nota,
                 "prendas": [{"id": p, "nombre": prendas.obtener(con, p).nombre} for p in o.prendas]} for o in outfits.historial(con, desde, hasta)]}

    @s.tool(annotations=LEE)
    def estadisticas(sin_usar_desde: date | None = None) -> dict:
        """Cuántas prendas hay por papel y casa, las más y menos usadas y, si se pide, las que no se usan desde una fecha."""
        with abierta() as con:
            lista = prendas.buscar(con)
            olvidadas = prendas.buscar(con, sin_usar_desde=sin_usar_desde) if sin_usar_desde else []
        corta = lambda p: {"id": p.id, "nombre": p.nombre, "usos": p.usos, "ultimo_uso": p.ultimo_uso}
        por_uso = sorted(lista, key=lambda p: -p.usos)
        return {"total": len(lista), "por_papel": dict(Counter(p.papel or "sin papel" for p in lista)), "por_casa": dict(Counter(p.casa or "sin casa" for p in lista)),
                "mas_usadas": [corta(p) for p in por_uso[:10]], "menos_usadas": [corta(p) for p in reversed(por_uso[-10:])], "sin_usar": [corta(p) for p in olvidadas]}

    mcp_semana.registrar(s, abierta)
    @s.tool(annotations=LEE)
    def looks_guardados() -> dict:
        """Fotos de otra gente que el usuario quiere copiar, montadas con su ropa de la casa actual: qué prenda hace cada papel, en qué se diferencia y qué falta. No son días ni prendas suyas."""
        with abierta() as con:
            nombres = {p.id: p.nombre for p in prendas.buscar(con)}
            return {"looks": [
                {"id": l.id, "titulo": l.titulo, "enlace": l.enlace, "mirado": l.procesado, "aviso": l.aviso, "resumen": l.frase, "falta": l.falta, "chirria": [a.texto for a in l.avisos],
                 "piezas": [{"zona": p.zona, "en_la_foto": p.vista and {k: p.vista[k] for k in ("tipo", "tono", "corte", "tejido", "grosor")}, "parecido": p.nivel, "prenda_id": p.prenda_id,
                             "nombre": nombres.get(p.prenda_id), "diferencias": p.diferencias, "nota": p.nota} for p in l.piezas]} for l in looks.listar(con)]}

    @s.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=True))
    def copiar_look(enlace: str) -> dict:
        """Guarda la foto de un enlace https (a la imagen o a su página) para montar ese look con la ropa del usuario. Tarda un minuto: el resultado sale en looks_guardados. Gasta cupo de IA, así que úsala solo si lo pide."""
        with abierta() as con:
            return {"id": looks.recibir_enlace(con, enlace).id}

    @s.tool(annotations=LEE)
    def resumen_de_ropa(anio: int | None = None) -> dict:
        """De los últimos doce meses o de un año: días apuntados, lo más puesto, lo que lleva meses sin salir (None si aún no se puede saber), coste por uso y colores. Con pocos días no saques conclusiones."""
        with abierta() as con:
            r = asdict(resumen.calcular(con, date.today(), anio))
            nombres = {p.id: p.nombre for p in prendas.buscar(con, estado=None)}
        nombrar = lambda l: l and [{**x, "nombre": nombres[x["prenda_id"]]} for x in l]
        return {**{k: v for k, v in r.items() if k not in ("calendario", "anios", "sin_precio")}, "mas_puestas": nombrar(r["mas_puestas"]), "olvidadas": nombrar(r["olvidadas"]), "coste": nombrar(r["coste"]),
                "familias": [{"nombre": f["nombre"], "prendas": len(f["prendas"]), "usos": f["usos"]} for f in r["familias"]], "sin_precio": len(r["sin_precio"])}

    return s


if __name__ == "__main__":
    crear_servidor(cargar()).run()
