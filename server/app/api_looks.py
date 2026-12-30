"""Rutas de «Cópiame este look» y de «Tu año en ropa»."""
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Form, Response, UploadFile
from pydantic import BaseModel, Field

from . import looks, resumen


class Enlace(BaseModel):
    url: str = Field(min_length=4, max_length=2000)


class Eleccion(BaseModel):
    zona: Literal["arriba", "capa", "abajo", "calzado"]
    prenda_id: int | None


def crear_rutas(Ctx, leer) -> APIRouter:
    r = APIRouter()

    @r.get("/looks")
    def listar(ctx: Ctx):
        return looks.listar(ctx.con)

    @r.post("/looks/foto")
    def subir(ctx: Ctx, foto: UploadFile, clave: Annotated[str, Form(min_length=1, max_length=100)]):
        return looks.recibir(ctx.con, leer(foto), clave)

    @r.post("/looks/enlace")
    def enlazar(ctx: Ctx, e: Enlace):
        return looks.recibir_enlace(ctx.con, e.url)

    @r.get("/looks/{lid}")
    def ver(ctx: Ctx, lid: int):
        return looks.obtener(ctx.con, lid)

    @r.put("/looks/{lid}/prenda")
    def elegir(ctx: Ctx, lid: int, e: Eleccion):
        return looks.elegir(ctx.con, lid, e.zona, e.prenda_id)

    @r.delete("/looks/{lid}", status_code=204)
    def borrar(ctx: Ctx, lid: int):
        looks.borrar(ctx.con, lid)
        return Response(status_code=204)

    @r.get("/resumen")
    def ver_resumen(ctx: Ctx, anio: int | None = None):
        return resumen.calcular(ctx.con, date.today(), anio)

    return r
