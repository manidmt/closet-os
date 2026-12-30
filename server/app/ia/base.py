"""Lo que la aplicación espera de una IA, sea cual sea."""
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from ..fotos import Caja
from ..tiendas.ficha import FichaTienda, Referencia

Modo = Literal["dia", "prenda", "etiqueta", "captura", "look"]


@dataclass
class Vista:
    tipo: str
    papel: str
    tono: str
    corte: str | None = None
    largo: str | None = None
    tejido: str | None = None
    grosor: str | None = None
    estampado: str | None = None
    logo: str | None = None
    formalidad: int | None = None
    temporadas: list[str] | None = None
    visibilidad: Literal["visible", "parcial", "tapada"] = "visible"
    caja: Caja | None = None


@dataclass
class Analisis:
    vistas: list[Vista]
    marca: str | None = None
    referencia: str | None = None
    codigo_color: str | None = None
    talla: str | None = None
    composicion: str | None = None
    nombre: str | None = None
    personas: int | None = None  # solo en «look»


@dataclass
class Veredicto:
    prenda_id: int | None
    otro_color_de: int | None
    confianza: float
    orden: list[int]


@dataclass
class Propuesta:
    prendas: list[int]
    titulo: str
    motivo: str
    ocasion: str


@dataclass
class Producto:
    """Algo que se vende, según una búsqueda en la web."""
    nombre: str
    tienda: str
    porque: str
    marca: str | None = None
    precio: float | None = None
    url: str | None = None
    imagen: str | None = None


@dataclass
class Mirado:
    numero: int
    encaja: bool  # es lo que se buscaba
    sola: bool    # sin nadie que la lleve puesta


class FalloIA(Exception):
    pass


class CupoAgotado(FalloIA):
    pass


class MotorIA(Protocol):
    def analizar(self, foto: Path, modo: Modo) -> Analisis: ...
    def emparejar(self, dia: Path, vista: Vista, candidatas: list[tuple[int, Path]]) -> Veredicto: ...
    def generar_plano(self, fotos: list[Path], descripcion: str, salida: Path) -> None: ...
    def combinar(self, prendas: list[str], hoja: Path, evitar: list[list[int]], gustan: list[list[int]]) -> list[Propuesta]: ...
    def buscar_ficha(self, ref: Referencia, pista: str | None = None) -> FichaTienda | None: ...
    def buscar_productos(self, que: str, marcas: list[str], evitar: list[str], cerradas: list[str]) -> list[Producto]: ...
    def mirar_productos(self, hoja: Path, que: str, cuantos: int) -> list[Mirado]: ...
