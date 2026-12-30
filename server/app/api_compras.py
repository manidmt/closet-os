"""Rutas de «¿Me lo compro?», «qué me falta» y los estilos."""
from datetime import date
from typing import Annotated, Any, Callable, Literal

from fastapi import APIRouter, Form, Response, UploadFile
from pydantic import BaseModel, Field

from . import altas, compras, estilos, fotos
from .tiendas.pagina import PaginaCruda


class Reglas(BaseModel):
    texto: str = Field(default="", max_length=1000)
    si: dict[str, list[str]] = {}
    no: dict[str, list[str]] = {}


def rutas(Ctx: Any, Alta: Any, Pagina: Any, leer: Callable[[UploadFile], bytes]) -> APIRouter:
    r = APIRouter()

    @r.get("/compras")
    def deseadas(ctx: Ctx):
        return compras.deseadas(ctx.con, date.today())

    @r.get("/compras/huecos")
    def huecos(ctx: Ctx):
        return compras.que_falta(ctx.con, date.today())

    @r.post("/compras")
    def mirar(ctx: Ctx, a: Alta):
        return compras.desear_alta(ctx, altas.desde_texto(ctx, a.texto, a.forzar))

    @r.post("/compras/pagina")
    def mirar_pagina(ctx: Ctx, p: Pagina):
        return compras.desear_alta(ctx, altas.desde_pagina(ctx, PaginaCruda(p.url, p.jsonld, p.metas, p.texto, p.imagenes), p.forzar))

    @r.post("/compras/foto")
    def mirar_foto(ctx: Ctx, foto: UploadFile, modo: Annotated[Literal["prenda", "etiqueta", "captura"], Form()], clave: Annotated[str, Form(min_length=1, max_length=100)]):
        f = fotos.guardar(ctx.con, leer(foto), "etiqueta" if modo == "etiqueta" else "puesta", "tienda" if modo == "captura" else "mia", clave=clave)
        return compras.desear_alta(ctx, altas.desde_foto(ctx, f.id, modo))

    @r.get("/compras/{pid}")
    def veredicto(ctx: Ctx, pid: int):
        return compras.veredicto(ctx.con, pid, date.today())

    @r.post("/compras/{pid}/desear")
    def desear(ctx: Ctx, pid: int):
        return compras.desear(ctx, pid)

    @r.post("/compras/{pid}/comprada")
    def comprada(ctx: Ctx, pid: int):
        return compras.comprada(ctx, pid, date.today())

    @r.post("/compras/{pid}/descartar")
    def descartar(ctx: Ctx, pid: int):
        return compras.descartar(ctx, pid)

    @r.get("/estilos")
    def ver_estilos(ctx: Ctx):
        return estilos.listar(ctx.con)

    @r.get("/estilos/{nombre}")
    def ver_estilo(ctx: Ctx, nombre: str):
        return compras.mi_estilo(ctx.con, nombre, date.today())

    @r.put("/estilos/{nombre}")
    def guardar_estilo(ctx: Ctx, nombre: str, reglas: Reglas):
        return estilos.guardar(ctx.con, nombre, reglas.texto, reglas.si, reglas.no)

    @r.delete("/estilos/{nombre}", status_code=204)
    def borrar_estilo(ctx: Ctx, nombre: str):
        estilos.borrar(ctx.con, nombre)
        return Response(status_code=204)

    return r
