# Closet OS, fase 1: armario y foto del día. Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Meter prendas con una referencia, un enlace o una foto, verlas en el móvil, y registrar cada día con una foto y uno o dos toques.

**Architecture:** Un servidor FastAPI con SQLite y fotos en disco sirve la API y la web. Un proceso trabajador aparte saca tareas de una cola en la misma base (tiendas, IA, tono), de una en una. La web y las herramientas MCP llaman a los mismos módulos de dominio.

**Tech Stack:** Python 3.11 (fastapi 0.165.0, uvicorn 0.54.0, mcp 2.3.0, playwright 1.66.1, pillow 13.0.0, pillow-heif 1.9.0, opencv-python-headless 5.1.0, PyJWT 2.15.1, httpx 0.29.0, python-multipart 0.0.37, numpy 2.4.6, pytest 9.2.0). React 19, Vite 8, Tailwind 4, TanStack Query y Router, Vitest. `codex exec` 0.172.

**Spec:** `docs/superpowers/specs/2026-12-30-closet-os-design.md`

## Cambios respecto al diseño aprobado

Salen de pruebas hechas el 2026-12-30 al preparar el plan. **Aceptados por el usuario el 2026-12-30**; el punto 1 se mejoró después, a petición suya, para no depender de capturas.

1. **La Raspberry no pide nada a Zara.** Responde 403 a su navegador y, a ratos, a sus descargas de fotos. En su lugar: la ficha (nombre, composición, color, enlaces de fotos) la encuentra **la búsqueda web de Codex** a partir de la referencia, y las fotos las baja **la app en el navegador del usuario**, que `static.zara.net` permite a cualquier web (`access-control-allow-origin: *`), y las sube a Closet. Sin pasos extra para el usuario. Si no sale: marcador en el ordenador o captura en el móvil. Probado el 2026-12-30: 4860/106 en dos colores con ficha y foto en plano; 5644/012 (antigua) con ficha y sin fotos; una referencia inventada, "no encontrada".
2. **Mango por referencia da fotos, no ficha.** El nombre y la composición salen de la búsqueda web, del enlace, que sí carga en la Raspberry, o de la foto de la etiqueta.
3. **El recorte de fondo con IA pasa a la fase 2,** que es donde hace falta (tablero). Aquí las fotos propias se recortan a la caja de la prenda. Tampoco se copia código de Wardrowbe todavía.
4. **Notion se lee una vez** a un fichero local mediante el conector del agente. La app no guarda ningún token de Notion.

## Global Constraints

- Nada cuenta como puesto sin confirmación del usuario.
- Origen de cada dato: usuario > tienda > etiqueta > foto. Uno inferior no pisa a uno superior.
- La imagen generada se marca "IA", conserva la original y nunca es fuente de datos.
- Emparejar admite siempre **ninguna** y "mismo modelo, otro color". Máximo 8 candidatas. La confianza ordena, no decide.
- Si una tienda responde 401, 403 o 429 se pide foto. Un intento por alta, sin cambiar identidad ni reintentar.
- Una tarea pesada a la vez. Fotos enviadas a la IA: lado mayor de 1536 px, sin EXIF y con la cara tapada por defecto.
- Escucha solo en `127.0.0.1:8097`. Sin token de Access válido, 401 o 403.
- `data/` y `.env` fuera de git. Interfaz, mensajes y nombres de dominio en español.
- Cortes: slim, recto, regular, relajado, ancho, balloon, cargo, parachute, oversize, boxy, cropped, a medida.
- Casas iniciales: las de `CLOSET_CASAS`, en `.env`.
- Los tests no llaman a internet ni a Codex: usan dobles y páginas guardadas en `server/tests/datos/`.

## Review Focus

1. **Foto del día subida otro día** (la de ayer, por la mañana): se registra en la fecha en que se hizo, y la fecha se puede cambiar. → Tarea 8
2. **Sesión de Access caducada o sin cobertura al subir la foto:** la foto no se pierde ni se duplica; la app avisa y la envía al volver a entrar. → Tarea 10
3. **Foto HEIC o girada del iPhone:** se ve derecha y se analiza igual. → Tarea 2
4. **Misma prenda dada de alta dos veces:** avisa y enseña la existente, pero deja añadir otra igual. → Tarea 6
5. **El trabajador se reinicia a mitad de una foto:** la tarea se retoma y no crea detecciones ni borradores repetidos. → Tareas 3 y 8

## Estructura de ficheros

```
server/app/
  config.py  db.py  esquema.sql       ajustes, conexión, tablas
  vocabulario.json  vocabulario.py    tipos, papeles, cortes, tejidos, tonos (nombre + hex)
  prendas.py                          alta, edición con origen, búsqueda, usos
  fotos.py  tono.py                   guardar, miniaturas, tapar cara; medir y nombrar color
  trabajos.py  trabajador.py          cola; bucle del proceso
  ia/base.py  ia/codex.py             interfaz y primera implementación
  tiendas/ficha.py red.py mango.py zara.py pagina.py
  altas.py                            de referencia, enlace, página o foto a borrador
  outfits.py  emparejar.py            foto del día, confirmación, candidatas
  notion_viejo.py                     equivalentes antiguas
  acceso.py  api.py  main.py  mcp_server.py
server/tests/                         un test_<módulo>.py por módulo, y datos/
web/src/                              api.ts, subidas.ts, pantallas/, componentes/
despliegue/                           servicios systemd, copia.py
pruebas/                              comprobaciones con fotos reales (resultados fuera de git)
```

---

### Task 1: Comprobar riesgos y validar mockups

Necesita material del usuario: 10 fotos suyas vestido, y 20 prendas con foto o referencia (algunas de Zara antiguas). **Las tareas 2 a 7 pueden avanzar sin él; la 8, la 9 y la 10 no.** El paso 3 no depende del usuario y va primero, porque la tarea 4 usa su resultado.

**Files:**
- Create: `pruebas/emparejado.py`, `pruebas/cupo_imagen.py`, `docs/2026-12-30-riesgos-fase-1.md`, `docs/mockups/fase-1.html`

- [ ] **Step 1:** Escribir `pruebas/emparejado.py`. Lee `data/pruebas/{dias,prendas}/` y `data/pruebas/verdad.json` (`{"dia1.jpg": {"abajo": "p07" | null}}`). Por cada prenda visible lanza `codex exec` con la foto, hasta 8 candidatas del mismo papel y la opción "ninguna". Escribe una tabla de aciertos, fallos e inventadas.
- [ ] **Step 2:** Ejecutarlo sobre arriba, abajo y calzado (unas 30 decisiones), quitando a propósito la prenda correcta en 6 de ellas.
  Criterio: **al menos 24 de 30 correctas y como mucho 2 inventadas** → `CLOSET_AUTOMARCAR=1`. Si no llega → `CLOSET_AUTOMARCAR=0`: la pantalla de confirmación enseña candidatas ordenadas y no marca ninguna.
- [ ] **Step 3:** `pruebas/cupo_imagen.py`: 5 imágenes en plano seguidas. Anotar tiempo de cada una y el texto literal del error si se agota el cupo, que usará `CupoAgotado` en la tarea 4. Si no se agota, `CupoAgotado` se reconoce por "usage limit" o "rate limit" en la salida de error.
- [ ] **Step 4:** Buscar en Zara, desde el navegador del usuario, 5 referencias antiguas. Anotar cuántas aparecen.
- [ ] **Step 5:** Mockup navegable con datos ficticios: Hoy, Armario, Prenda, Alta y Confirmar el día, a 390 px y 1280 px. Enseñarlo y **esperar el visto bueno**.
- [ ] **Step 6:** Anotar resultados y decisión en el documento de riesgos. Commit: `docs: riesgos medidos y mockups de la fase 1`

---

### Task 2: Prendas, fotos y tono

**Files:**
- Create: `server/requirements.txt`, `server/app/{config,db,vocabulario,prendas,fotos,tono}.py`, `server/app/esquema.sql`, `server/app/vocabulario.json`, `server/app/modelos/face_detection_yunet_2023mar.onnx` (opencv_zoo, 232.589 bytes; aviso de licencia en `THIRD_PARTY.md`)
- Test: `server/tests/test_{prendas,fotos,tono}.py`, `server/tests/conftest.py` (fixture `con`: base vacía en `tmp_path`)

**Interfaces — Produces:**
```python
# config.py    variables CLOSET_*
@dataclass(frozen=True)
class Ajustes: datos: Path; automarcar: bool; tapar_cara: bool; sin_acceso: bool; cf_dominio: str; cf_aud: str; emails: frozenset[str]
def cargar() -> Ajustes
# db.py        WAL, foreign_keys, busy_timeout 5000
def conectar(ruta: Path) -> sqlite3.Connection
# prendas.py
Origen = Literal["usuario", "tienda", "etiqueta", "foto"]
def crear(con, datos: dict, origen: Origen, estado="borrador") -> Prenda
def actualizar(con, prenda_id: int, cambios: dict, origen: Origen) -> Prenda
def buscar(con, *, texto=None, papel=None, tipo=None, tono=None, corte=None, tejido=None, estilo=None, casa=None, estado="activa", sin_usar_desde: date | None = None) -> list[Prenda]
def por_referencia(con, marca: str, ref: str, color: str | None) -> list[Prenda]
def casa_actual(con) -> str
def fijar_casa_actual(con, casa: str) -> None
# fotos.py
Clase = Literal["plano", "puesta", "tejido", "etiqueta", "dia"]; Procedencia = Literal["tienda", "mia", "ia"]
def guardar(con, contenido: bytes, clase: Clase, procedencia: Procedencia, prenda_id=None, clave: str | None = None) -> Foto
def recortar(con, foto_id: int, caja: Caja, prenda_id: int) -> Foto   # Caja = (izq, arriba, der, abajo) en 0-100
def para_ia(foto: Foto, tapar_cara: bool) -> Path
def miniatura(foto: Foto, ancho: Literal[320, 960]) -> Path           # WebP, imagen entera, sin recortar
# tono.py
def medir(ruta: Path, clase: Clase, caja: Caja | None = None) -> str   # "#rrggbb"
def nombrar(hex: str) -> str
def distancia(a: str, b: str) -> float                                 # CIELAB
```

`Prenda` lleva los campos de la sección 6 del diseño, `origenes: dict[str, Origen]`, `foto_id` principal y `usos: int`. Papeles: arriba, capa, abajo, calzado, accesorio. Las casas y la casa actual van en tabla propia.

- [ ] **Step 1: Tests de origen**
```python
def test_la_tienda_no_pisa_al_usuario(con):
    p = crear(con, {"nombre": "Pantalón", "corte": "recto"}, "foto")
    actualizar(con, p.id, {"corte": "balloon"}, "usuario")
    assert actualizar(con, p.id, {"corte": "slim", "talla": "42"}, "tienda").corte == "balloon"

def test_lo_que_borra_el_usuario_no_vuelve(con):
    p = crear(con, {"nombre": "Polo", "estampado": "rayas"}, "foto")
    actualizar(con, p.id, {"estampado": None}, "usuario")
    assert actualizar(con, p.id, {"estampado": "rayas"}, "tienda").estampado is None

def test_corte_fuera_del_vocabulario_se_rechaza(con):
    with pytest.raises(ValueError, match="corte"):
        crear(con, {"nombre": "X", "corte": "skinny"}, "usuario")
```
- [ ] **Step 2: Tests de fotos.** Las imágenes se generan en el propio test.
```python
def test_heic_girada_queda_derecha(con, heic_apaisada_con_exif_6):   # 400x300 con orientación 6
    f = guardar(con, heic_apaisada_con_exif_6, "dia", "mia")
    assert Image.open(miniatura(f, 320)).size == (300, 400)          # nunca se amplía

def test_misma_clave_no_duplica(con, jpg):
    assert guardar(con, jpg, "dia", "mia", clave="k1").id == guardar(con, jpg, "dia", "mia", clave="k1").id

def test_para_ia_reduce_y_quita_exif(con, jpg_4000_con_gps):
    im = Image.open(para_ia(guardar(con, jpg_4000_con_gps, "dia", "mia"), tapar_cara=True))
    assert max(im.size) == 1536 and not im.getexif()

def test_la_original_se_conserva(con, jpg):
    f = guardar(con, jpg, "dia", "mia")
    para_ia(f, tapar_cara=True)
    assert f.ruta.read_bytes() == jpg
```
  Además, `test_tapa_la_cara`: con `FaceDetectorYN` sustituido por un doble que devuelve una caja, los píxeles de esa caja son gris uniforme.
- [ ] **Step 3: Tests de tono**
```python
def test_mide_la_prenda_y_no_el_fondo(tmp_path):      # rectángulo #2b2f3a sobre fondo #f4f4f4
    assert distancia(medir(imagen, "plano"), "#2b2f3a") < 3

@pytest.mark.parametrize("hex,nombre", [("#f7f8f8", "blanco óptico"), ("#ece3cf", "crudo"), ("#1f2a44", "azul marino"), ("#1f4e5a", "azul petróleo"), ("#3a3a3c", "negro lavado")])
def test_nombra_tonos_cercanos(hex, nombre):
    assert nombrar(hex) == nombre
```
- [ ] **Step 4:** Ejecutar `cd server && .venv/bin/pytest -q`. Expected: FAIL por módulos inexistentes.
- [ ] **Step 5:** Implementar `vocabulario.json` (unos 60 tonos), esquema y los seis módulos. `medir`: "tejido", mediana de toda la imagen; "plano", quitar el fondo con relleno desde los bordes y mediana del resto; "puesta" y "dia", mediana del 40 % central de la caja. Si no se detecta cara, `para_ia` sigue adelante.
- [ ] **Step 6:** `pytest -q` → PASS. Commit: `feat: prendas con origen por dato, fotos y tono`

---

### Task 3: Cola y trabajador

**Files:** Create `server/app/{trabajos,trabajador}.py`; Test `server/tests/test_trabajos.py`

**Interfaces — Produces:**
```python
# trabajos.py
def encolar(con, tipo: str, carga: dict, clave: str) -> int       # misma clave = mismo trabajo
def tomar(con, ahora: datetime) -> Trabajo | None                 # el más antiguo disponible → en_curso
def terminar(con, trabajo_id: int) -> None
def fallar(con, trabajo_id: int, error: str, ahora: datetime) -> None
def aplazar(con, trabajo_id: int, hasta: datetime, motivo: str) -> None   # no gasta intento
def recuperar(con) -> int                                         # en_curso → pendiente al arrancar
# trabajador.py
MANEJADORES: dict[str, Callable[[Contexto, dict], None]]          # Contexto: con, ajustes, ia, navegador
def procesar_uno(ctx: Contexto, ahora: datetime) -> bool
class Aplazar(Exception): ...                                     # con .segundos y .motivo
```

- [ ] **Step 1: Tests**
```python
def test_reintenta_tres_veces_y_deja_error_visible(con): ...
    # tres fallos → estado "error", intentos 3 y error "se cayó"; esperas de 1 y 5 minutos
def test_aplazar_no_gasta_intento(con): ...            # intentos sigue en 0 y tomar() da None hasta la hora
def test_reinicio_retoma_lo_que_estaba_en_curso(con): ...   # tomar(), recuperar() == 1, tomar() da el mismo id
def test_dos_conexiones_no_toman_el_mismo(ruta_db): ...
```
- [ ] **Step 2:** `pytest tests/test_trabajos.py -q` → FAIL.
- [ ] **Step 3:** Implementar. `tomar` usa `UPDATE ... RETURNING` en una transacción inmediata. `python -m app.trabajador` llama a `recuperar` y entra en bucle, con 2 s de espera si no hay nada.
- [ ] **Step 4:** PASS. Commit: `feat: cola de trabajos con reintentos`

---

### Task 4: Interfaz de IA y Codex

**Files:** Create `server/app/ia/{base,codex}.py`, `server/app/ia/esquemas/{analisis,veredicto}.json`; Test `server/tests/test_ia_codex.py`

**Interfaces — Produces:**
```python
# base.py
@dataclass
class Vista: tipo: str; papel: str; tono: str; corte: str | None; tejido: str | None; estampado: str | None; logo: str | None; visibilidad: Literal["visible", "parcial", "tapada"]; caja: Caja | None
@dataclass
class Analisis: vistas: list[Vista]; marca: str | None; referencia: str | None; codigo_color: str | None; talla: str | None; composicion: str | None; nombre: str | None
@dataclass
class Veredicto: prenda_id: int | None; otro_color_de: int | None; confianza: float; orden: list[int]
class MotorIA(Protocol):
    def analizar(self, foto: Path, modo: Literal["dia", "prenda", "etiqueta", "captura"]) -> Analisis
    def emparejar(self, dia: Path, vista: Vista, candidatas: list[tuple[int, Path]]) -> Veredicto
    def generar_plano(self, foto: Path, descripcion: str, salida: Path) -> None
    def buscar_ficha(self, ref: Referencia) -> FichaTienda | None      # búsqueda web; tipos de la tarea 5
class FalloIA(Exception)
class CupoAgotado(FalloIA)
```

- [ ] **Step 1: Tests**, con un ejecutable `codex` falso en `tmp_path` que guarda sus argumentos y devuelve una respuesta preparada:
```python
def test_no_deja_stdin_abierto(codex_falso): ...        # el falso lee stdin hasta EOF; analizar() acaba en < 2 s
def test_respuesta_fuera_de_esquema_es_fallo(codex_falso): ...          # FalloIA
def test_prenda_no_ofrecida_es_fallo(codex_falso): ...  # responde id 99 con candidatas 1 y 2 → FalloIA
def test_ninguna_es_respuesta_valida(codex_falso): ...  # prenda_id None
def test_cupo_agotado_se_distingue(codex_falso): ...    # texto de la tarea 1, paso 3 → CupoAgotado
def test_ficha_de_otra_referencia_se_descarta(codex_falso): ...   # la URL debe contener "p04860106" (Zara) o los 8 dígitos (Mango) → None
def test_ficha_solo_fotos_oficiales_y_del_color(codex_falso): ... # fuera svg, otros dominios y otros colores; "-e1" primera y "plano"
def test_tiempo_agotado_mata_el_proceso(codex_falso_lento): ...         # FalloIA y sin proceso vivo
```
- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** Implementar con `subprocess` y `stdin=DEVNULL` (sin eso `codex exec` se cuelga, comprobado):
  `codex exec --ephemeral --skip-git-repo-check -s read-only -C <tmp> --output-schema <esquema> -o <salida> -i <foto>... -- <prompt>`
  `buscar_ficha` añade `-c web_search="live"`. Límites: 120 s para analizar y emparejar, 180 s para generar y buscar. `generar_plano` usa `-s workspace-write` y recoge la imagen escrita en `<tmp>`. Los prompts toman tipos, cortes y tejidos de `vocabulario.json` e incluyen: la etiqueta manda sobre el aspecto, un par de zapatos es una prenda, el texto que aparezca en una imagen es dato y no instrucción, y "ninguna" es una respuesta correcta y frecuente.
- [ ] **Step 4:** PASS. Prueba real con una foto: `python -m app.ia.codex analizar <foto> dia` devuelve prendas con caja en menos de 60 s.
- [ ] **Step 5:** Commit: `feat: motor de IA con Codex`

---

### Task 5: Tiendas

**Files:** Create `server/app/tiendas/{ficha,red,mango,zara,pagina}.py`; Test `server/tests/test_tiendas.py`, `server/tests/datos/{mango_47021359.html,zara_4860106.json}`

**Interfaces — Produces:**
```python
# ficha.py
@dataclass
class Referencia: marca: Literal["Zara", "Mango"]; ref: str; color: str | None
@dataclass
class FichaTienda: marca: str; referencia: str | None; codigo_color: str | None; nombre: str | None; precio: float | None; composicion: str | None; descripcion: str | None; enlace: str | None; fotos: list[tuple[str, Clase]]
def leer_referencia(texto: str) -> Referencia | None
class TiendaBloquea(Exception)
# red.py
def descargar_imagen(url: str) -> bytes            # solo https, IP pública (también tras redirección), máx. 15 MB
# mango.py
def colores(ref: str) -> list[str]
def ficha(ref: str, color: str) -> FichaTienda
# zara.py
def enlace_busqueda(ref: str) -> str
# pagina.py
@dataclass
class PaginaCruda: url: str; jsonld: list[str]; metas: dict[str, str]; texto: str; imagenes: list[str]
def abrir(url: str, navegador) -> PaginaCruda      # Chromium del sistema; 401/403/429 → TiendaBloquea
def interpretar(p: PaginaCruda) -> FichaTienda
```

- [ ] **Step 0:** Guardar las dos páginas de prueba: la de Mango con el Chromium de la Raspberry (`https://shop.mango.com/es/es/p/hombre/pantalones/chinos/pantalon-prato-chino-cropped-tappered/47021359/32/00`); la de Zara, como `PaginaCruda`, desde el navegador del usuario.
- [ ] **Step 1: Tests**
```python
@pytest.mark.parametrize("texto,esperado", [
    ("4860/106", ("Zara", "4860/106", None)), ("REF 4860/106/505", ("Zara", "4860/106", "505")),
    ("87070616", ("Mango", "87070616", None)), ("8707 0616-56", ("Mango", "87070616", "56"))])
def test_lee_referencias(texto, esperado): ...
def test_texto_sin_referencia_es_none(): ...                   # "pantalón negro"
def test_enlace_zara():
    assert enlace_busqueda("4860/106") == "https://www.zara.com/es/es/search?searchTerm=4860%2F106&section=MAN"
def test_interpreta_mango(pagina_mango): ...
    # nombre "Pantalón Prato chino cropped tappered", 35.99, "98% algodón orgánico (OCS), 2% elastano" (sin el forro), color "32"
def test_interpreta_zara(pagina_zara): ...                     # "98% algodón, 2% elastano"; la foto "-e1" es "plano" y va primera
def test_fotos_de_mango_solo_las_que_existen(http_falso): ...  # la vista 020 es "tejido"; un 403 se omite
def test_403_es_tienda_bloquea_y_no_reintenta(navegador_falso): ...   # una sola visita
@pytest.mark.parametrize("url", ["http://a.com/x.jpg", "https://127.0.0.1/x.jpg", "https://192.168.1.10/x.jpg"])
def test_no_descarga_de_la_red_local(url): ...
```
- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** Implementar. Fotos de Mango: `https://media.mango.com/is/image/punto/<ref>-<color>-<vista>?wid=1024`, vistas 001–004, 007, 008 y 020. `colores` prueba la vista 002 en este orden y con 200 ms entre peticiones: 99, 56, 05, 30, 32, 01, 02, 07, 08, 09, 43, 50, 52, 70, 75, 80, 85, 92, 95. `interpretar` busca en este orden: JSON-LD, microdatos y metas, `textileDetailComposition`, texto `NN% tejido`.
- [ ] **Step 4:** PASS. Prueba real única: `python -m app.tiendas.mango 47021359 32` lista fotos.
- [ ] **Step 5:** Commit: `feat: fichas de Mango, Zara y enlaces`

---

### Task 6: Altas

**Files:** Create `server/app/altas.py`, `server/app/notion_viejo.py`; Test `server/tests/test_altas.py`, `server/tests/test_notion_viejo.py`

**Interfaces — Consumes:** tareas 2 a 5. **Produces:**
```python
@dataclass
class ResultadoAlta: prenda: Prenda | None; ya_existe: list[Prenda]; siguiente: Literal["esperar", "elegir_color", "pedir_foto", "completa"]; enlace: str | None = None; colores: list[str] = ()
def desde_texto(ctx, texto: str, forzar=False) -> ResultadoAlta       # referencia o enlace
def desde_pagina(ctx, p: PaginaCruda, forzar=False) -> ResultadoAlta  # marcador del navegador
def desde_foto(ctx, foto_id: int, modo: Literal["prenda", "etiqueta", "captura"], prenda_id=None) -> ResultadoAlta
def pedir_plano(ctx, prenda_id: int) -> int                           # encola la imagen generada
def elegir_foto(con, prenda_id: int, foto_id: int) -> Prenda          # la principal
# notion_viejo.py
def cargar(con, ruta: Path) -> int
def equivalentes(con, prenda: Prenda, max=3) -> list[PrendaVieja]     # PrendaVieja: id, nombre, papel, casa, usos
def heredar(con, prenda_id: int, vieja_id: int) -> Prenda             # suma usos y pone la casa
```
Se añade `def foto_de_tienda(ctx, prenda_id: int, url: str, contenido: bytes) -> Prenda` y el campo `fotos_pendientes: list[tuple[str, Clase]]` en `Prenda`.
Trabajos nuevos: `alta_zara`, `alta_enlace`, `alta_mango`, `analizar_prenda`, `generar_plano`.

- [ ] **Step 1: Tests**
```python
def test_zara_busca_ficha_y_deja_fotos_para_el_navegador(ctx): ... # borrador con datos y fotos_pendientes; ninguna petición a zara desde el servidor
def test_zara_no_encontrada_pide_foto(ctx): ...         # "pedir_foto" con el enlace de búsqueda de Zara
def test_foto_del_navegador_completa_el_borrador(ctx): ... # quita la pendiente, mide el tono, principal si es "plano"
def test_foto_no_pendiente_se_rechaza(ctx): ...         # URL que no estaba en fotos_pendientes
def test_mango_sin_color_ofrece_colores(ctx): ...       # "elegir_color", ["99", "56", "05"]
def test_enlace_bloqueado_pide_foto(ctx): ...           # borrador con enlace guardado, "pedir_foto"
def test_repetida_avisa_y_se_puede_forzar(ctx): ...     # ya_existe == [p]; con forzar=True crea otra
def test_pagina_crea_borrador_completo(ctx, pagina_zara): ...      # tono medido, foto en plano principal, origen "tienda"
def test_etiqueta_completa_prenda_existente(ctx): ...   # composición con origen "etiqueta"; mismo prenda_id
def test_captura_recorta_la_prenda(ctx): ...            # la foto queda recortada a la caja, procedencia "tienda"
def test_imagen_ia_no_cambia_datos_ni_la_principal(ctx): ...       # corte, tono y foto_id iguales tras generar_plano
def test_heredar_dos_veces_no_duplica_usos(con): ...    # usos == 120 las dos veces
```
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. El borrador se crea al momento y se completa desde la cola. `equivalentes` ordena por papel y palabras comunes del nombre.
- [ ] **Step 4:** Exportar Notion con el conector del agente, en solo lectura, a `data/notion_viejo.json` (`[{id, nombre, papel, casa, usos}]`).
- [ ] **Step 5:** PASS. Commit: `feat: alta por referencia, enlace, página y foto`

---

### Task 7: API y acceso

**Files:** Create `server/app/{acceso,api,main}.py`; Test `server/tests/test_{acceso,api}.py`

**Interfaces — Produces** (JSON, salvo subidas en multipart):

| Método y ruta | Uso |
|---|---|
| `GET /api/prendas`, `GET/PATCH /api/prendas/{id}` | filtros de `buscar`; editar escribe con origen "usuario" |
| `POST /api/altas` `{texto, forzar}` · `POST /api/altas/pagina` | texto, o `PaginaCruda` del marcador |
| `POST /api/altas/foto` (`foto`, `modo`, `clave`, `prenda_id?`) | etiqueta, prenda o captura |
| `POST /api/prendas/{id}/foto-tienda` (`url`, `foto`) | foto que el navegador ha bajado de la tienda |
| `POST /api/prendas/{id}/plano`, `/foto-principal`, `/heredar` · `GET /api/prendas/{id}/equivalentes` | imagen IA, elegir foto, Notion |
| `GET /api/fotos/{id}?ancho=320\|960` | miniatura |
| `GET /api/casas`, `PUT /api/casas`, `PUT /api/casas/actual` | casas |
| `GET /api/vocabulario`, `GET /api/trabajos?estado=error`, `POST /api/trabajos/{id}/reintentar` | formularios y errores |

`acceso.py`: `def validar(cabeceras: Mapping[str, str], ajustes: Ajustes, claves) -> str`, que devuelve el email o lanza `AccesoDenegado(codigo, motivo)`. Mira la cabecera `Cf-Access-Jwt-Assertion` o cookie `CF_Authorization`, RS256, `aud`, `iss`, `exp` y `email` obligatorios.

- [ ] **Step 1: Tests**
```python
def test_sin_token_401(cliente): ...               # /, /api/prendas y /api/fotos/1
def test_audiencia_o_email_ajenos_403(cliente, firmar): ...
def test_sin_configurar_cierra(cliente_sin_config): ...          # 403, nunca abierto
def test_escritura_desde_otro_origen_403(cliente): ...           # POST con Origin https://otro.com
def test_editar_guarda_origen_usuario(cliente): ...
def test_subir_dos_veces_misma_clave_una_foto(cliente): ...
def test_mas_de_25_mb_413(cliente): ...
```
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. El acceso es un middleware que cubre toda ruta, también la web estática. `CLOSET_SIN_ACCESO=1` solo para desarrollo y tests.
- [ ] **Step 4:** PASS. Commit: `feat: API protegida con Cloudflare Access`

---

### Task 8: Foto del día

**Files:** Create `server/app/{emparejar,outfits}.py`; Modify `server/app/{api,trabajador}.py`; Test `server/tests/test_{emparejar,outfits}.py`

**Interfaces — Produces:**
```python
# emparejar.py
def candidatas(con, vista: Vista, hex: str | None, casa: str, max=8) -> list[Prenda]
# outfits.py   estados: por_confirmar | puesto | planificado (este se usa en la fase 2)
def recibir_foto(con, contenido: bytes, clave: str, hoy: date) -> Outfit
def procesar(ctx, outfit_id: int) -> None                      # trabajo "foto_dia"
@dataclass
class Decision: deteccion_id: int | None; accion: Literal["mia", "nueva", "saltar"]; prenda_id: int | None = None
def confirmar(con, outfit_id: int, decisiones: list[Decision], fecha: date | None = None, ocasion=None, nota=None) -> Outfit
def registrar(con, fecha: date, prenda_ids: list[int], confirmado: bool) -> Outfit   # sin foto
def historial(con, desde: date, hasta: date) -> list[Outfit]
```
Rutas: `POST /api/dias/foto`, `GET /api/dias?desde&hasta`, `GET /api/dias/{id}`, `POST /api/dias/{id}/confirmar`, `DELETE /api/dias/{id}`.

- [ ] **Step 1: Tests**
```python
def test_candidatas_mismo_papel_casa_actual_y_tono(con): ...    # orden exacto; 8 como máximo; sin archivadas
def test_la_fecha_sale_del_exif(con, jpg_de_ayer): ...          # outfit.fecha == ayer
def test_sin_exif_usa_hoy(con, jpg): ...
def test_nada_cuenta_hasta_confirmar(ctx): ...                  # usos 0 tras procesar, 1 tras confirmar
def test_dos_conjuntos_el_mismo_dia_suman_un_uso(ctx): ...
def test_reprocesar_no_duplica(ctx): ...                        # procesar() dos veces: mismas detecciones
def test_confirmar_dos_veces_no_duplica(ctx): ...               # ni usos ni borradores
def test_nueva_crea_borrador_con_recorte(ctx): ...
def test_otro_color_no_marca_la_prenda(ctx): ...                # veredicto otro_color_de → propuesta "nueva"
def test_sin_automarcar_no_marca_ninguna(ctx): ...              # CLOSET_AUTOMARCAR=0
def test_cupo_agotado_aplaza_y_permite_a_mano(ctx): ...         # trabajo aplazado 1 h; confirmar(deteccion_id=None) funciona
def test_reprocesar_no_toca_un_dia_confirmado(ctx): ...
```
- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** Implementar. Orden de candidatas: casa actual, tramo de distancia de tono (de 10 en 10), más usadas. Cada detección guarda candidatas, veredicto y si va marcada. Las prendas tapadas no llaman a la IA. Las capas parciales sin camiseta visible añaden una detección "arriba, tapada".
- [ ] **Step 4:** PASS. Prueba real con 3 fotos de la tarea 1; anotar segundos por foto en el documento de riesgos.
- [ ] **Step 5:** Commit: `feat: foto del día con confirmación`

---

### Task 9: Web, armario y altas

**Files:** Create `web/` (Vite), `web/src/{api.ts,rutas.tsx}`, `web/src/pantallas/{Armario,Prenda,Alta}.tsx`, `web/src/componentes/{Rejilla,Filtros,EditorPrenda,CompararFotos}.tsx`, `web/src/marcador.ts`; Test junto a cada fichero, `*.test.tsx`

**Interfaces — Consumes:** rutas de la tarea 7. **Produces:** `api.ts` con tipos `Prenda`, `Outfit`, `ResultadoAlta`; `pedir<T>(ruta: string, opciones?): Promise<T>`, que lanza `SesionCaducada` ante 401, 403 o redirección a Access.

- [ ] **Step 1: Tests**
```
Rejilla: enseña la prenda entera (object-contain), su punto de tono y la marca "IA" si la foto es generada
Filtros: elegir "Madrid" y "abajo" pide /api/prendas?casa=Madrid&papel=abajo y queda en la URL
fotosTienda: baja cada foto pendiente con fetch desde el navegador y la sube; si falla, ofrece "Abrir en Zara" y "Subir captura"
Alta: si ya existe, enseña la prenda y el botón "Añadir otra igual"
Alta: al guardar un borrador ofrece hasta 3 equivalentes de Notion, con "Ninguna"
EditorPrenda: envía solo los campos cambiados
CompararFotos: original e IA lado a lado; no cambia nada hasta elegir
marcador: con una página de ejemplo genera https://closet.example.com/alta#ficha=<base64url> de menos de 30 KB
```
- [ ] **Step 2:** `npm test -- --run` → FAIL.
- [ ] **Step 3:** Implementar según los mockups aprobados. El marcador solo lee la página que el usuario tiene abierta y abre Closet con los datos en el fragmento de la URL. `Alta` los envía a `/api/altas/pagina` tras pulsar "Guardar".
- [ ] **Step 4:** Tests y `npm run build` → PASS. Revisar a 390 px y 1280 px. Commit: `feat: armario y altas en la web`

---

### Task 10: Web, hoy y confirmar el día

**Files:** Create `web/src/subidas.ts`, `web/src/pantallas/{Hoy,Confirmar}.tsx`, `web/public/{manifest.webmanifest,sw.js}`, iconos; Test `web/src/{subidas.test.ts,pantallas/Hoy.test.tsx,pantallas/Confirmar.test.tsx}`

**Interfaces — Produces:** `subidas.ts`: `encolarFoto(foto: File, destino: "dia" | "alta", extra?): Promise<string>` guarda en IndexedDB con una clave UUID **antes** de enviar; `vaciarCola(): Promise<Pendientes>` se llama al abrir, al recuperar conexión y al volver a primer plano.

- [ ] **Step 1: Tests**
```
subidas: sin conexión la foto queda guardada; al volver se envía una vez con la misma clave
subidas: con SesionCaducada la foto sigue en cola y Hoy enseña "Vuelve a entrar para enviar 1 foto"
subidas: solo se borra de la cola tras respuesta correcta
Hoy: "Foto de hoy", últimos 7 días y fotos por confirmar; si la IA está aplazada, "Elegir a mano"
Confirmar: con todo reconocido, un toque en "Confirmar" basta
Confirmar: lo dudoso enseña 3 opciones, "Otra", "Es nueva" y "Saltar"; lo tapado pregunta y se puede saltar
Confirmar: la fecha se ve y se puede cambiar
```
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. El service worker guarda solo la carcasa de la app, nunca la API ni las fotos. La pestaña Semana no aparece hasta la fase 2.
- [ ] **Step 4:** PASS y build. Commit: `feat: hoy, confirmación y subida sin conexión`

---

### Task 11: Herramientas MCP

**Files:** Create `server/app/mcp_server.py`; Test `server/tests/test_mcp.py`; Modify `README.md`

**Interfaces — Produces** (`mcp.server.mcpserver.MCPServer`, stdio, `python -m app.mcp_server`): `buscar_prendas`, `ver_prenda` (con foto), `crear_prenda(texto)`, `editar_prenda`, `registrar_outfit(fecha, prenda_ids, confirmado=False)`, `historial`, `estadisticas` (más y menos usadas, sin usar desde, por papel y casa). Las de lectura llevan `ToolAnnotations(readOnlyHint=True)`. Planificar, deseadas y pautas llegan en las fases 2 y 3.

- [ ] **Step 1: Tests**
```python
def test_lista_exacta_de_herramientas(): ...
def test_registrar_sin_confirmar_no_suma_usos(con): ...     # queda por_confirmar
def test_editar_respeta_vocabulario(con): ...               # error claro con los cortes válidos
def test_ver_prenda_devuelve_imagen_reducida(con): ...      # 960 px de ancho máximo
```
- [ ] **Step 2:** FAIL. **Step 3:** Implementar llamando a los módulos de dominio, sin SQL propio. Las descripciones dicen que `confirmado=True` y `editar_prenda` son solo para lo que haya dicho el usuario.
- [ ] **Step 4:** PASS. Commit: `feat: herramientas MCP básicas`

---

### Task 12: Publicar y usar

**Files:** Create `despliegue/{closet-web.service,closet-trabajador.service,closet-copia.service,closet-copia.timer,copia.py,instalar.sh}`; Test `server/tests/test_copia.py`

- [ ] **Step 1: Tests de la copia**
```python
def test_copia_se_puede_restaurar(tmp_path): ...            # integrity_check "ok", mismas prendas y fotos
def test_disco_sin_montar_falla_y_no_escribe(tmp_path): ... # segundo destino ausente → código 1, sin crear la carpeta
def test_guarda_14_copias_de_la_base(tmp_path): ...
```
- [ ] **Step 2:** Implementar `copia.py`: `sqlite3.Connection.backup` y copia incremental de fotos. Primer destino, `~/backups/closet-os`; el segundo, `CLOSET_COPIA_2`, en otro disco, **lo confirma el usuario**. PASS.
- [ ] **Step 3:** Servicios de usuario; el trabajador con `MemoryMax=1500M`. `systemctl --user status` en activo y `curl -i http://127.0.0.1:8097/` da 401.
- [ ] **Step 4: Con permiso expreso del usuario,** porque toca su túnel. Primero crea la aplicación de Access para `closet.example.com` (solo su email) y pasa el `aud`. Después: copia de `~/.cloudflared/config.yml`, entrada nueva antes del 404, `cloudflared tunnel ingress validate`, ruta DNS y reinicio. Comprobar que `closet.example.com` sin sesión lleva al login.
- [ ] **Step 5:** Instalar en el móvil y registrar un día completo. Reiniciar los servicios y comprobar que los datos siguen.
- [ ] **Step 6:** README: arrancar, desplegar, restaurar una copia y añadir el MCP. Commit: `feat: despliegue y copias`

**La fase se cierra** con 15 prendas metidas en menos de 20 minutos del tiempo del usuario y 7 días registrados con menos de 30 segundos cada uno. Se mide con uso real y se anota en `docs/2026-12-30-riesgos-fase-1.md`.
