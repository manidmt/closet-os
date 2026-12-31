# Closet OS: diseño

Fecha: 2026-12-30. Estado: **aprobado el 2026-12-30**. El plan de la fase 1 lleva cuatro cambios aceptados (Zara, Mango, recorte de fondo y Notion); en eso manda el plan.
Marcas: **[U]** lo pidió el usuario · **[P]** propuesta mía, corregible.

## 1. Para qué

Ver mi ropa en el móvil y el ordenador, planificar la semana, combinar mejor y decidir compras hablando con un agente. [U]

El intento anterior (un diario en Notion) se dejó por dos motivos: pereza de apuntar a mano y no ver para qué servía. [U] Cada decisión se mide contra esos dos motivos.

**Funciona si:**
- Registrar el día cuesta una foto y uno o dos toques.
- Dar de alta una prenda cuesta una referencia, un enlace o una foto; nunca un formulario.
- Es útil con 15 prendas metidas, no con 200.
- "¿Qué tengo old money y qué me falta?" se responde con mis prendas y sus fotos.

**No entra:** varios usuarios, red social, lavados, vender ropa, probarse ropa sobre mi cuerpo, comprar automáticamente. [P]

**Sería un fracaso aunque funcione:** que haya que registrar todos los días para que sirva; que exija una tarde entera metiendo ropa; que enseñe como mía una prenda deformada por la IA.

## 2. Enfoques

| | A favor | En contra |
|---|---|---|
| Partir de Wardrowbe | Detecta prendas, tablero de outfits, etiquetado | ~57.000 líneas, Postgres + Redis + workers; sin tiendas, casas ni semana |
| Partir de Libre Closet | Ligero, calendario con tiempo | Sin tejido, corte ni estilo; sin API para agentes; AGPL |
| **A medida (elegido [U])** | Encaja con foto diaria, referencias y agente | Hay que construirlo |

## 3. Qué aprendemos de Wardrowbe

Revisado el commit `c2bd67c` (MIT: si se copia código se conserva su aviso en `THIRD_PARTY.md`).

**Se aprovecha**
- `frontend/lib/studio/board-layout.ts`: coloca las prendas como un *flat lay* según su papel (arriba, capa, pantalón, calzado) y deja moverlas. Lo mejor de su interfaz.
- `frontend/lib/studio/cutout.ts`: quita fondos lisos sin IA, distinguiendo prenda clara de fondo claro. Justo el caso de las fotos de tienda.
- Vocabulario único en un JSON (tipos, papeles, materiales) del que salen los prompts, la validación y la interfaz.
- `item_scorer.py`: puntúa por tiempo, formalidad, temporada, repetición y uso, sin IA. Se adapta para preseleccionar.
- `user_edited_keys`: lo que corrijo a mano no lo pisa la IA.
- Pautas de sus prompts: la etiqueta de composición manda sobre el aspecto; un par de zapatos es una prenda.
- Cola de subidas que aguanta sin conexión y no duplica.
- Cuadrícula de prendas con el punto de color y ficha con usos.

**Se hace distinto**
- Solo 20 colores y 6 cortes (slim, regular, relaxed, oversized, tailored, cropped). No distingue tonos ni un balloon de un recto.
- Su prompt prohíbe ancho arriba y abajo a la vez. Aquí las reglas de estilo son mías y editables.
- Su portada son tarjetas de métricas. La nuestra abre en hoy y la semana.
- Su cuadrícula recorta prendas largas (#375) y hubo fotos giradas (#172): aquí se ven enteras y se corrige la orientación.

**Lo que le piden y aquí es central:** alta desde un enlace de tienda (#395, la incidencia con más comentarios de las revisadas), instalarla a pantalla completa (#420) y outfit desde una foto en la versión propia (#199).

## 4. Pantallas

Móvil primero; en ordenador, las mismas con más columnas. Aspecto: fondo claro neutro, la ropa como protagonista, casi sin cajas. [P] Los mockups se validan antes de programar la interfaz.

```
 HOY (inicio)                 ARMARIO                     PRENDA
┌──────────────────────┐    ┌──────────────────────┐    ┌──────────────────────┐
│ Miércoles 30 · 8° 🌧 │    │ [Buscar]   Madrid ▾  │    │      [foto]          │
│ ┌──────────────────┐ │    │ Todo Arriba Abajo ···│    │ ● plano ○ puesta ○tej│
│ │ outfit de hoy    │ │    │ ┌────┐┌────┐┌────┐   │    │ Pantalón balloon     │
│ │ (flat lay)       │ │    │ │    ││    ││    │   │    │ Zara · 4860/106/505  │
│ └──────────────────┘ │    │ └────┘└────┘└────┘   │    │ ■ caqui oscuro       │
│ [ 📷 Foto de hoy ]   │    │  ●kaki ●azul ●crudo  │    │ balloon · algodón 98%│
│ L M [X] J V S D      │    │ ┌────┐┌────┐┌────┐   │    │ Madrid · 12 usos     │
│ ▣ ▣  ▣  + + + +      │    │ └────┘└────┘└────┘   │    │ [Combinar] [Editar]  │
├──────────────────────┤    ├──────────────────────┤    ├──────────────────────┤
│ Hoy Semana [+] Armario│   │ Hoy Semana [+] Armario│   │ Hoy Semana [+] Armario│
└──────────────────────┘    └──────────────────────┘    └──────────────────────┘
```

- **Semana:** siete días con tiempo; toco un día, elijo prendas por zona y se colocan solas. Repetir o mover un outfit es arrastrarlo o copiarlo.
- **[+]:** foto de hoy · referencia o enlace · foto de prenda o etiqueta.
- **Filtros:** tipo, tono, corte, tejido, estilo, casa, sin usar desde.

## 5. Flujos

### Foto del día [U]
1. Hago o elijo la foto. Se guarda ya y se procesa detrás; puedo cerrar la app.
2. La IA lista las prendas visibles y lo que queda tapado.
3. Por prenda se preseleccionan hasta 8 candidatas (mismo papel, tono cercano, casa actual primero) y la IA compara fotos.
4. Respuesta por prenda: una mía, **ninguna**, o "mismo modelo, otro color".
5. Confirmo en una pantalla: lo reconocido viene marcado, lo dudoso enseña 3 opciones, lo tapado pregunta ("¿qué camiseta llevas debajo?") y se puede saltar.
6. Lo nuevo entra como **borrador** con el recorte de la foto; se completa con referencia cuando quiera.

Nada cuenta como puesto sin mi confirmación. Motivo: en la prueba, con la prenda ausente y sin opción "ninguna", la IA eligió otra con 0,92 de confianza. Con esa opción acertó en 2 de 2. Son pocas pruebas, así que el número de confianza ordena, no decide.

### Alta de prenda [U]
- **Zara por referencia:** navegador real (Playwright + Chromium, ya instalados), ficha, foto en plano, corte y composición.
- **Mango por referencia y color:** fotos directas de `media.mango.com`, incluida la muestra de tejido; si falta el color se prueban los códigos más comunes y elijo viendo las fotos. La ficha se intenta con navegador.
- **Enlace de cualquier tienda:** datos estructurados de la página e imagen principal.
- **Foto de la etiqueta:** la IA lee referencia, talla y composición y sigue por la vía anterior.
- **Foto de la prenda:** recorte; si solo hay foto puesta o mala, versión en plano generada.
- Si la tienda bloquea o la prenda no aparece, se pide foto. No se intenta esquivar bloqueos.

**Regla de la imagen generada:** se marca como "IA", se conserva la original y nunca es fuente de datos. En la prueba acertó color y bolsillos pero convirtió un balloon en recto. Se elige tras comparar las dos.

### Planificar y combinar [U]
Elijo prendas a mano, o fijo una y pido opciones. Reglas sin IA filtran por tiempo, casa y repetición; la IA propone 3 y explica por qué. Un plan no confirmado no cuenta como uso; al día siguiente se confirma con un toque o se ignora, sin insistir.

### Estilos y compras [U]
Se habla con el agente (Claude Code u otro con las herramientas de la sección 7).
- Un estilo es una **pauta escrita y editable** (tonos, tejidos, cortes, logos, calzado), no una etiqueta fija. "Old money" se evalúa contra los datos de cada prenda.
- Una posible compra entra como **deseada**: se puede combinar con lo que tengo antes de comprarla, y se avisa si ya hay algo casi igual.
- El agente busca tiendas y rebajas en el momento; no hay vigilancia automática de precios.

## 6. Datos

**Prenda:** nombre, tipo y papel, marca, referencia, código de color, enlace, talla, tono (nombre + hex), colores secundarios, estampado, logo (ninguno/discreto/grande), corte, largo, composición, tejido principal, grosor, formalidad (1-5), estilos, temporadas, casa, estado (borrador/activa/deseada/archivada), precio, fecha de compra, notas.

- Cada dato guarda su **origen**: usuario > ficha de tienda > etiqueta > foto. Uno inferior no pisa a uno superior.
- **Tono:** se mide de la imagen (muestra de tejido > foto en plano > foto puesta) y se nombra con una lista amplia en español (negro lavado, crudo, blanco óptico, azul marino, azul petróleo...).
- **Corte:** slim, recto, regular, relajado, ancho, balloon, cargo, parachute, oversize, boxy, cropped, a medida.
- **Casa:** una o varias, editables; la app sabe en cuál estoy porque lo elijo.

**Fotos:** varias por prenda, con clase (plano, puesta, tejido, etiqueta) y procedencia (tienda, mía, IA).
**Outfit:** fecha, estado (planificado/puesto), prendas con posición, foto del día, ocasión, nota opcional.
**Pautas de estilo:** nombre y texto.
**Trabajos:** cola con estado, intentos y error visible.

**Notion:** solo lectura y sin importación en bloque [P]. Al dar de alta una prenda se propone su equivalente antigua para heredar usos y casa. Las que nunca aparezcan se quedan fuera.

## 7. Cómo se construye

Decisiones mías. [P]

- **Servidor:** Python + FastAPI, **SQLite** y fotos en disco. Un proceso trabajador con cola en la misma base, una tarea pesada a la vez.
- **Web:** React + Vite + Tailwind, instalable en el móvil. Servida por FastAPI.
- **Herramientas para agentes (MCP):** buscar y ver prendas con foto, crear y editar, registrar y planificar outfits, historial y estadísticas, deseadas, pautas. Misma lógica que la web, sin acceso directo a la base.
- **IA:** interfaz única con tres operaciones: analizar, emparejar, generar plano. Primera implementación: `codex exec` con la sesión de ChatGPT, respuesta validada con esquema. Alternativa enchufable: Gemini / Nano Banana por API, de pago.
- **Si la IA falla o se agota el cupo:** la foto queda en cola y se pueden elegir prendas a mano.
- **Publicación:** servicios `systemd --user`, solo en `127.0.0.1`, tras el túnel de Cloudflare con Access. El servidor valida el token de Access.
- **Datos:** `data/`, fuera de git. Copia diaria de base y fotos, y una segunda en otro disco (por elegir).
- **Privacidad:** las fotos se guardan en la Raspberry, pero **las que se analizan se envían a OpenAI** (o Google). Se envían reducidas, y se puede recortar la cara antes; activado por defecto.

## 8. Fases

Cada una se usa de verdad antes de seguir, y tiene su propio plan.

1. **Armario y foto del día.** Alta por referencia, enlace, etiqueta y foto; cuadrícula y ficha; foto del día con confirmación; herramientas MCP básicas. *Hecha cuando* hay 15 prendas metidas en menos de 20 minutos de mi tiempo y 7 días registrados con menos de 30 segundos cada uno.
2. **Semana y combinar.** Planificador con tiempo, tablero, sugerencias. *Hecha cuando* planifico una semana entera desde el móvil.
3. **Estilo y compras.** Pautas, deseadas, huecos y duplicados, uso por prenda. *Hecha cuando* "old money" devuelve qué tengo y qué me falta con motivos que comparto.

## 9. Riesgos que se comprueban al empezar la fase 1

- **Emparejado con mis fotos reales** (espejo, poca luz, camisetas negras parecidas). Hasta ahora solo probado con fotos de tienda. Prueba: 10 fotos mías y 20 prendas. Si falla mucho, se eligen candidatas a mano con la lista ya filtrada.
- **Prendas antiguas de Zara:** la única referencia vieja probada no apareció.
- **Cupo de Codex** al generar imágenes: sin medir.
- **Recorte con IA en la Raspberry:** memoria y tiempo sin medir.

## 10. Queda a criterio de quien construya

Nombres de tablas y rutas, librerías menores, tamaños de miniatura, organización del código y la lista exacta de tonos.
