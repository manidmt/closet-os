"""Herramientas MCP de la semana y la maleta."""
from datetime import date, datetime

from mcp.types import ToolAnnotations

from . import maleta, outfits, prendas, semana, tiempo

LEE = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=True)  # piden el tiempo a Open-Meteo
ESCRIBE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True)


def registrar(s, abierta) -> None:
    def corta(con, ids: list[int]) -> list[dict]:
        return [{"id": i, "nombre": prendas.obtener(con, i).nombre} for i in ids]

    def dia(con, d: dict) -> dict:
        util = {k: v for k, v in d.items() if k not in ("ropa", "outfit_id") and v not in (None, [])}
        return {**util, "fecha": d["fecha"].isoformat(), "prendas": corta(con, d["prendas"])}

    def la_maleta(con) -> dict:
        m = semana.ver_maleta(con, tiempo.hoy(), datetime.now())
        if not m:
            return {"viaje": None}
        return {"id": m["id"], "destino": m["nombre"], "ciudad": m["ciudad"], "ida": m["ida"].isoformat(), "vuelta": m["vuelta"].isoformat(), "estado": m["estado"],
                "meter": corta(con, m["prendas"]), "ya_dentro": m["marcadas"], "ya_hay_alli": corta(con, m["alli"]), "outfits_posibles": m["outfits"], "dias": [dia(con, d) for d in m["dias"]]}

    @s.tool(annotations=LEE)
    def ver_semana() -> dict:
        """Los próximos siete días con su tiempo y un outfit para cada uno. estado: puesto (llevado), por_confirmar, plan (fijado por el usuario), propuesta (de la app) o nada."""
        with abierta() as con:
            semana.actualizar_tiempo(con, tiempo.hoy(), datetime.now())
            v = semana.ver(con, tiempo.hoy(), datetime.now())
            return {"casa": v["casa"], "ciudad": v["ciudad"], "tiempo": v["tiempo"]["estado"], "falta_ropa_de": v["falta"], "dias": [dia(con, d) for d in v["dias"]]}

    @s.tool(annotations=ESCRIBE)
    def planificar_outfit(fecha: date, prenda_ids: list[int]) -> dict:
        """Deja fijado lo que el usuario se quiere poner un día que está por venir. Sustituye al plan que hubiera y no cuenta como uso."""
        with abierta() as con:
            o = outfits.planificar(con, fecha, prenda_ids)
            return {"id": o.id, "fecha": o.fecha.isoformat(), "estado": o.estado}

    @s.tool(annotations=LEE)
    def ver_maleta() -> dict:
        """El viaje que se está preparando o en el que está: qué meter, qué hay ya allí y un outfit para cada día."""
        with abierta() as con:
            return la_maleta(con)

    @s.tool(annotations=ESCRIBE)
    def hacer_maleta(ida: date, vuelta: date, casa: str | None = None, ciudad: str | None = None) -> dict:
        """Prepara una maleta con pocas prendas que den para muchos outfits. Destino: una de sus casas (casa) u otra ciudad por su nombre (ciudad), nunca las dos. Solo hay un viaje a la vez."""
        with abierta() as con:
            sitio = None
            if ciudad:
                try:
                    encontradas = tiempo.buscar_ciudades(ciudad)
                except tiempo.SinTiempo as e:
                    raise ValueError(str(e)) from e
                if not encontradas:
                    raise ValueError(f"No encuentro la ciudad «{ciudad}»")
                sitio = tiempo.lugar(encontradas[0]["nombre"], encontradas[0]["lat"], encontradas[0]["lon"])
            semana.hacer_maleta(con, ida, vuelta, tiempo.hoy(), datetime.now(), casa=casa, ciudad=sitio)
            return la_maleta(con)
