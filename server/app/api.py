"""Rutas de la API. Solo traducen entre HTTP y los módulos de dominio."""
from dataclasses import asdict
from datetime import date, datetime
from typing import Annotated, Any, Iterator, Literal

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import altas, api_compras, api_looks, api_semana, db, fotos, notion_viejo, outfits, prendas, sugerencias, tiempo, trabajos
from .config import Ajustes
from .db import transaccion
from .outfits import Decision
from .tiendas.pagina import PaginaCruda
from .trabajador import Contexto
from .vocabulario import OPCIONES, TONOS

MAX_SUBIDA = 25 * 1024 * 1024


class Alta(BaseModel):
    texto: str = Field(max_length=2000)
    forzar: bool = False


class Pagina(BaseModel):
    url: str = Field(max_length=2000)
    jsonld: list[str] = Field(default=[], max_length=20)
    metas: dict[str, str] = {}
    texto: str = Field(default="", max_length=200_000)
    imagenes: list[str] = Field(default=[], max_length=50)
    forzar: bool = False


class FotoElegida(BaseModel):
    foto_id: int


class Vieja(BaseModel):
    vieja_id: str


class Casas(BaseModel):
    casas: list[tuple[str | None, str]]


class Casa(BaseModel):
    casa: str


class Dia(BaseModel):
    prendas: list[int] = Field(min_length=1, max_length=12)
    fecha: date | None = None


class Voto(BaseModel):
    prendas: list[int] = Field(min_length=1, max_length=12)
    valor: Literal["gusta", "no"] | None = None


class Tirada(BaseModel):
    fijas: list[int] = Field(default=[], max_length=12)
    vistos: list[list[int]] = Field(default=[], max_length=500)


class Confirmacion(BaseModel):
    decisiones: list[Decision] = Field(max_length=40)
    fecha: date | None = None
    ocasion: str | None = Field(default=None, max_length=100)
    nota: str | None = Field(default=None, max_length=1000)
    sustituye: list[int] = Field(default=[], max_length=20)


def leer(foto: UploadFile) -> bytes:
    contenido = foto.file.read(MAX_SUBIDA + 1)
    if len(contenido) > MAX_SUBIDA:
        raise HTTPException(413, "La foto pesa demasiado (máximo 25 MB)")
    return contenido


def crear_rutas(ajustes: Ajustes) -> APIRouter:
    r = APIRouter()

    def contexto() -> Iterator[Contexto]:
        con = db.conectar(ajustes.base)
        try:
            yield Contexto(con=con, ajustes=ajustes, ia=None)
        finally:
            con.close()

    Ctx = Annotated[Contexto, Depends(contexto)]

    def detalle(con, prenda_id: int) -> dict:
        s = altas.situacion(con, prenda_id)
        galeria = [{"id": f.id, "clase": f.clase, "procedencia": f.procedencia} for f in fotos.de_prenda(con, prenda_id)]
        return {**asdict(s.prenda), "fotos": galeria, "siguiente": s.siguiente, "enlace_tienda": s.enlace}

    def ver_casas(con) -> dict:
        return {"casas": prendas.casas(con), "actual": prendas.casa_actual(con)}

    @r.get("/prendas")
    def listar(ctx: Ctx, texto: str | None = None, papel: str | None = None, tipo: str | None = None, tono: str | None = None, corte: str | None = None,
               tejido: str | None = None, estilo: str | None = None, casa: str | None = None, estado: str = "activa", sin_usar_desde: date | None = None):
        return prendas.buscar(ctx.con, texto=texto, papel=papel, tipo=tipo, tono=tono, corte=corte, tejido=tejido, estilo=estilo, casa=casa,
                              estado=None if estado == "todas" else estado, sin_usar_desde=sin_usar_desde)

    @r.get("/prendas/{pid}")
    def ver(ctx: Ctx, pid: int):
        return detalle(ctx.con, pid)

    @r.patch("/prendas/{pid}")
    def editar(ctx: Ctx, pid: int, cambios: dict[str, Any]):
        estado = cambios.pop("estado", None)
        with transaccion(ctx.con):
            prendas.actualizar(ctx.con, pid, cambios, "usuario")
            if estado:
                prendas.cambiar_estado(ctx.con, pid, estado)
        return detalle(ctx.con, pid)

    @r.post("/altas")
    def alta(ctx: Ctx, a: Alta):
        return altas.desde_texto(ctx, a.texto, a.forzar)

    @r.post("/altas/pagina")
    def alta_pagina(ctx: Ctx, p: Pagina):
        return altas.desde_pagina(ctx, PaginaCruda(p.url, p.jsonld, p.metas, p.texto, p.imagenes), p.forzar)

    @r.post("/altas/foto")
    def alta_foto(ctx: Ctx, foto: UploadFile, modo: Annotated[Literal["prenda", "etiqueta", "captura"], Form()], clave: Annotated[str, Form(min_length=1, max_length=100)],
                  prenda_id: Annotated[int | None, Form()] = None):
        clase = "etiqueta" if modo == "etiqueta" else "puesta"
        f = fotos.guardar(ctx.con, leer(foto), clase, "tienda" if modo == "captura" else "mia", clave=clave)
        return altas.desde_foto(ctx, f.id, modo, prenda_id)

    @r.post("/prendas/{pid}/foto-tienda")
    def foto_tienda(ctx: Ctx, pid: int, foto: UploadFile, url: Annotated[str, Form()] = "", pegada: Annotated[bool, Form()] = False):
        return altas.foto_de_tienda(ctx, pid, url, leer(foto), pegada) if url else altas.foto_pegada(ctx, pid, leer(foto))

    @r.post("/prendas/{pid}/mas-fotos", status_code=202)
    def mas_fotos(ctx: Ctx, pid: int):
        return {"trabajo_id": altas.pedir_mas_fotos(ctx, pid)}

    @r.post("/prendas/{pid}/plano", status_code=202)
    def plano(ctx: Ctx, pid: int):
        return {"trabajo_id": altas.pedir_plano(ctx, pid)}

    @r.post("/prendas/{pid}/foto-principal")
    def foto_principal(ctx: Ctx, pid: int, f: FotoElegida):
        altas.elegir_foto(ctx.con, pid, f.foto_id)
        return detalle(ctx.con, pid)

    @r.get("/prendas/{pid}/equivalentes")
    def equivalentes(ctx: Ctx, pid: int):
        return notion_viejo.equivalentes(ctx.con, prendas.obtener(ctx.con, pid))

    @r.post("/prendas/{pid}/heredar")
    def heredar(ctx: Ctx, pid: int, v: Vieja):
        return notion_viejo.heredar(ctx.con, pid, v.vieja_id)

    @r.get("/fotos/{fid}")
    def foto(ctx: Ctx, fid: int, ancho: Literal["320", "960"] = "960"):
        ruta = fotos.miniatura(fotos.obtener(ctx.con, fid), int(ancho))
        return FileResponse(ruta, media_type="image/webp", headers={"Cache-Control": "private, max-age=31536000, immutable"})

    @r.get("/fotos/{fid}/recorte")
    def recorte(ctx: Ctx, fid: int, lado: Literal["640", "1280"] = "640"):
        return FileResponse(fotos.recorte(fotos.obtener(ctx.con, fid), int(lado)), media_type="image/webp", headers={"Cache-Control": "private, max-age=31536000, immutable"})

    @r.get("/sugerencias")
    def ver_sugerencias(ctx: Ctx):
        return {"outfits": sugerencias.listar(ctx.con, date.today()), **sugerencias.estado(ctx.con)}

    @r.post("/sugerencias/pensar", status_code=202)
    def pensar(ctx: Ctx):
        return {"trabajo_id": sugerencias.programar(ctx.con, datetime.now())}

    @r.put("/sugerencias/voto", status_code=204)
    def votar(ctx: Ctx, v: Voto):
        sugerencias.valorar(ctx.con, v.prendas, v.valor)
        return Response(status_code=204)

    @r.post("/outfits/otro")
    def otro(ctx: Ctx, t: Tirada):
        return sugerencias.otro(ctx.con, t.fijas, t.vistos, date.today())

    @r.get("/outfits/mirar")
    def mirar(ctx: Ctx, prenda: Annotated[list[int], Query(min_length=1, max_length=12)]):
        return sugerencias.mirar(ctx.con, prenda)

    @r.post("/dias")
    def apuntar(ctx: Ctx, d: Dia):
        return outfits.registrar(ctx.con, d.fecha or tiempo.hoy(), d.prendas, confirmado=True)

    @r.post("/dias/foto")
    def foto_del_dia(ctx: Ctx, foto: UploadFile, clave: Annotated[str, Form(min_length=1, max_length=100)]):
        return outfits.recibir_foto(ctx.con, leer(foto), clave, tiempo.hoy())

    @r.get("/dias")
    def dias(ctx: Ctx, desde: date, hasta: date):
        return outfits.historial(ctx.con, desde, hasta)

    @r.get("/dias/{oid}")
    def ver_dia(ctx: Ctx, oid: int):
        return outfits.obtener(ctx.con, oid)

    @r.post("/dias/{oid}/confirmar")
    def confirmar(ctx: Ctx, oid: int, c: Confirmacion):
        return outfits.confirmar(ctx.con, oid, c.decisiones, c.fecha, c.ocasion, c.nota, c.sustituye)

    @r.delete("/dias/{oid}", status_code=204)
    def borrar_dia(ctx: Ctx, oid: int):
        outfits.borrar(ctx.con, oid)
        return Response(status_code=204)

    @r.get("/casas")
    def casas(ctx: Ctx):
        return ver_casas(ctx.con)

    @r.put("/casas")
    def guardar_casas(ctx: Ctx, c: Casas):
        prendas.guardar_casas(ctx.con, c.casas)
        return ver_casas(ctx.con)

    @r.put("/casas/actual")
    def fijar_casa(ctx: Ctx, c: Casa):
        prendas.fijar_casa_actual(ctx.con, c.casa)
        return ver_casas(ctx.con)

    @r.get("/vocabulario")
    def vocabulario():
        return {**OPCIONES, "tonos": TONOS, "estado": prendas.ESTADOS}

    @r.get("/trabajos")
    def ver_trabajos(ctx: Ctx, estado: Literal["pendiente", "en_curso", "error"] | None = None):
        return trabajos.listar(ctx.con, estado)

    @r.post("/trabajos/{tid}/reintentar", status_code=204)
    def reintentar(ctx: Ctx, tid: int):
        trabajos.reintentar(ctx.con, tid)
        return Response(status_code=204)

    r.include_router(api_semana.crear_rutas(contexto))
    r.include_router(api_looks.crear_rutas(Ctx, leer))
    r.include_router(api_compras.rutas(Ctx, Alta, Pagina, leer))
    return r
