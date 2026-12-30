"""Servidor: acceso, API y la web compilada."""
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from anyio import to_thread
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from . import acceso
from .api import MAX_SUBIDA, crear_rutas
from .config import RAIZ, Ajustes, cargar

SEGURAS = {"GET", "HEAD", "OPTIONS"}


def _de_otro_sitio(r: Request) -> bool:
    origen = r.headers.get("origin")
    return r.headers.get("sec-fetch-site") == "cross-site" or bool(origen and urlsplit(origen).netloc != r.headers.get("host"))


def crear_app(ajustes: Ajustes | None = None, web: Path = RAIZ / "web" / "dist") -> FastAPI:
    ajustes = ajustes or cargar()
    app = FastAPI(title="Closet OS", openapi_url=None)
    claves = acceso.claves(ajustes)

    @app.middleware("http")
    async def vigilar(r: Request, seguir):
        if not ajustes.sin_acceso:
            try:
                await to_thread.run_sync(acceso.validar, r.headers, ajustes, claves)
            except acceso.AccesoDenegado as e:
                return JSONResponse({"detail": e.motivo}, e.codigo)
        if r.method not in SEGURAS:
            if _de_otro_sitio(r):
                return JSONResponse({"detail": "Petición de otra web"}, 403)
            if int(r.headers.get("content-length") or 0) > MAX_SUBIDA + 100_000:
                return JSONResponse({"detail": "La foto pesa demasiado (máximo 25 MB)"}, 413)
        return await seguir(r)

    @app.exception_handler(ValueError)
    async def _malo(_, e: ValueError):
        return JSONResponse({"detail": str(e)}, 422)

    @app.exception_handler(LookupError)
    async def _no_esta(_, e: LookupError):
        return JSONResponse({"detail": str(e)}, 404)

    @app.exception_handler(httpx.HTTPError)
    async def _tienda_caida(_, e: httpx.HTTPError):
        return JSONResponse({"detail": "La tienda no responde ahora mismo"}, 502)

    app.include_router(crear_rutas(ajustes), prefix="/api")

    @app.get("/{ruta:path}")
    def estatico(ruta: str):
        if ruta.startswith("api/"):
            raise HTTPException(404, "No existe")
        fichero = (web / ruta).resolve()
        if ruta and fichero.is_file() and fichero.is_relative_to(web.resolve()):
            fijo = ruta.startswith("assets/")
            return FileResponse(fichero, headers={"Cache-Control": "public, max-age=31536000, immutable" if fijo else "no-cache"})
        if ruta.startswith("assets/") or not (web / "index.html").exists():
            raise HTTPException(404, "No existe")
        return FileResponse(web / "index.html", headers={"Cache-Control": "no-cache"})

    return app
