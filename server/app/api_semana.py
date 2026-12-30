"""Rutas de la semana, el tiempo y la maleta."""
from datetime import date, datetime
from typing import Annotated, Callable

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from . import maleta, outfits, prendas, semana, tiempo
from .trabajador import Contexto

Ids = Annotated[list[int], Field(max_length=200)]


class Plan(BaseModel):
    prendas: list[int] = Field(min_length=1, max_length=12)


class Tirada(BaseModel):
    fijas: list[int] = Field(default=[], max_length=12)
    vistos: list[list[int]] = Field(default=[], max_length=500)


class Ciudad(BaseModel):
    nombre: str = Field(max_length=100)
    lat: float
    lon: float


class NuevaMaleta(BaseModel):
    ida: date
    vuelta: date
    casa: str | None = None
    ciudad: Ciudad | None = None


class Cambios(BaseModel):
    quitar: Ids = []
    poner: Ids = []


class Dentro(BaseModel):
    dentro: bool


class Llevo(BaseModel):
    prendas: Ids


class Vuelta(BaseModel):
    se_quedan: Ids = []


def crear_rutas(contexto: Callable) -> APIRouter:
    r = APIRouter()
    Ctx = Annotated[Contexto, Depends(contexto)]

    def ver_maleta(con) -> dict | None:
        return semana.ver_maleta(con, tiempo.hoy(), datetime.now())

    def ciudades_de_casas(con) -> dict[str, str | None]:
        return {c: l.nombre if (l := tiempo.ciudad_de(con, c)) else None for c in prendas.casas(con)}

    @r.get("/semana")
    def ver(ctx: Ctx):
        return semana.ver(ctx.con, tiempo.hoy(), datetime.now())

    @r.post("/semana/tiempo")
    def pedir_tiempo(ctx: Ctx):
        return {"nuevo": semana.actualizar_tiempo(ctx.con, tiempo.hoy(), datetime.now())}

    @r.put("/semana/{fecha}")
    def fijar(ctx: Ctx, fecha: date, p: Plan):
        return outfits.planificar(ctx.con, fecha, p.prendas)

    @r.delete("/semana/{fecha}", status_code=204)
    def soltar(ctx: Ctx, fecha: date):
        outfits.quitar_plan(ctx.con, fecha)
        return Response(status_code=204)

    @r.post("/semana/{fecha}/otro")
    def otro(ctx: Ctx, fecha: date, t: Tirada):
        return semana.otro(ctx.con, fecha, t.fijas, t.vistos, tiempo.hoy(), datetime.now())

    @r.get("/ciudades")
    def ciudades(texto: str = ""):
        try:
            return tiempo.buscar_ciudades(texto[:80])
        except tiempo.SinTiempo as e:
            raise HTTPException(502, str(e))

    @r.get("/casas/ciudades")
    def ver_ciudades(ctx: Ctx):
        return ciudades_de_casas(ctx.con)

    @r.put("/casas/{casa}/ciudad")
    def poner_ciudad(ctx: Ctx, casa: str, c: Ciudad):
        tiempo.poner_ciudad(ctx.con, casa, c.nombre, c.lat, c.lon)
        return ciudades_de_casas(ctx.con)

    @r.get("/maleta")
    def maleta_viva(ctx: Ctx):
        return ver_maleta(ctx.con)

    @r.post("/maleta")
    def hacer(ctx: Ctx, m: NuevaMaleta):
        semana.hacer_maleta(ctx.con, m.ida, m.vuelta, tiempo.hoy(), datetime.now(), casa=m.casa, ciudad=m.ciudad and tiempo.lugar(m.ciudad.nombre, m.ciudad.lat, m.ciudad.lon))
        return ver_maleta(ctx.con)

    @r.patch("/maleta/{vid}")
    def editar(ctx: Ctx, vid: int, c: Cambios):
        semana.editar_maleta(ctx.con, vid, quitar=c.quitar, poner=c.poner)
        return ver_maleta(ctx.con)

    @r.put("/maleta/{vid}/prendas/{pid}")
    def marcar(ctx: Ctx, vid: int, pid: int, d: Dentro):
        maleta.marcar(ctx.con, vid, pid, d.dentro)
        return ver_maleta(ctx.con)

    @r.post("/maleta/{vid}/llegar")
    def llegar(ctx: Ctx, vid: int, l: Llevo):
        maleta.llegar(ctx.con, vid, l.prendas)
        return ver_maleta(ctx.con)

    @r.post("/maleta/{vid}/volver", status_code=204)
    def volver(ctx: Ctx, vid: int, v: Vuelta):
        maleta.volver(ctx.con, vid, v.se_quedan)
        return Response(status_code=204)

    @r.delete("/maleta/{vid}", status_code=204)
    def borrar(ctx: Ctx, vid: int):
        maleta.borrar(ctx.con, vid)
        return Response(status_code=204)

    return r
