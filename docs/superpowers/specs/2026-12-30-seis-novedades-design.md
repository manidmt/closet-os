# Seis novedades: semana, maleta, compras, huecos, looks y tu año

Fecha: 2026-12-30. Estado: el usuario ha aprobado las seis ideas y ha pedido hacerlas en tres subchats paralelos (1+2, 4+5, 6+7). La 3 (aviso por la mañana) se queda fuera. Lo marcado [P] es decisión nuestra, no suya: se puede corregir.

Amplía `2026-12-30-closet-os-design.md`, que sigue mandando: cada cosa se mide contra **la pereza de apuntar** y **no ver para qué sirve**. Tiene que servir hoy, con pocas prendas y un solo día apuntado.

## A. Semana con el tiempo y maleta

**Semana.** «Abres la app y ves siete días con su previsión y un outfit propuesto para cada uno. Cambias el que no te guste con la ruleta. Evita repetir y no te saca el ante si llueve.»
- En **Hoy**, lo primero es el outfit de hoy con el tiempo y «Me lo pongo» de un toque; debajo, la semana. [P] La foto del día y lo que esté por confirmar siguen ahí.
- Propone con lo que gusta y lo sugerido y, si no llega, con las reglas. Tiene en cuenta frío y calor (grosor, temporadas, si hace falta capa), lluvia (nada de ante; mejor lo impermeable), lo puesto hace poco y lo ya planificado. No repite outfit en la semana ni pantalón o parte de arriba dos días seguidos si hay alternativa.
- La propuesta es estable: recargar no la cambia. Solo se guarda (`outfits.estado = 'planificado'`) si el usuario la fija o la cambia. Un plan no cuenta como uso; pasado el día, se confirma con un toque o se ignora.
- Tiempo: Open-Meteo, sin clave. Se le mandan solo coordenadas con dos decimales. Cada casa tiene una ciudad que elige el usuario. Se guarda unas horas. Si falla o falta la ciudad, la semana funciona sin tiempo y lo dice.

**Maleta.** «Me voy cinco días»: qué meter para que salgan más outfits con menos prendas, y qué hay ya allí. Al volver, la ropa cambia de casa con un toque.
- Destino: una casa, u otra ciudad [P: en ese caso no se mueve ropa, solo hay lista]. Fechas y previsión del destino.
- Lista con casillas, pocas prendas, y los outfits que salen de ella; se puede quitar o cambiar una y se recalcula. «Ya estoy allí» mueve lo marcado y cambia la casa actual; «Vuelvo» deshace el viaje eligiendo qué se queda.

## B. ¿Me lo compro? y qué me falta

**¿Me lo compro?** Un enlace, una referencia, una captura o una foto; responde cuántos outfits abre, con qué pega y si ya hay algo casi igual.
- Usa las altas que ya existen, pero acaba en estado `deseada`. Una deseada nunca sale en sugerencias, ruleta, semana ni recuentos como si fuera del usuario; sí se puede abrir a propósito en la ruleta.
- El número de outfits por sí solo engaña (cualquier pantalón abre muchos): se compara con lo que ya tiene en esa zona, se dice qué prendas olvidadas rescata y qué parecidas hay. Veredicto en una frase, con motivos concretos, también cuando es «no».
- «La he comprado» la pasa al armario; «Descartar» la archiva.

**Qué me falta.** Qué prenda desbloquea más, calculado sobre un catálogo corto de básicos posibles con la misma cuenta. Pocas propuestas, cada una con el porqué y ejemplos dibujados con su ropa.
- Estilos: una pauta escrita y editable (tonos, tejidos, cortes, tipos, logos), no una etiqueta. Viene «old money» de partida: qué tiene ya, por qué encaja o por qué no, y qué falta.
- Sin vigilar precios ni comprar nada.

## C. Cópiame este look y tu año

**Cópiame este look.** Una foto de Pinterest, Twitter o la calle, y lo monta con lo más parecido del armario diciendo qué falta.
- Subir, pegar o dar un enlace. Si la web no deja, lo dice y pide pegar la imagen; nunca se esquiva un bloqueo.
- Por cada pieza: la mejor del armario, alternativas y, si no hay nada cercano, «te falta». «Parecido» mira tipo, tono, corte y grosor, y se dice en qué se diferencia. El resultado se abre en la ruleta y se queda guardado.
- La foto de otra persona es solo referencia: se tapa la cara antes de mandarla a la IA, como en las demás, y no cuenta como día ni como prenda.

**Tu año en ropa.** Lo más puesto, lo que lleva meses sin salir, coste por uso y colores. Con pocos datos no saca conclusiones: enseña lo que ya se puede decir (por ejemplo, de qué está hecho el armario) y desde cuándo cuenta. Sin precio no hay coste por uso y se puede poner ahí mismo.

## Reglas comunes

- **Código propio en ficheros propios**: módulo en `server/app/`, rutas en `server/app/api_<tema>.py` enganchadas con una línea en `api.py`, pantalla en `web/src/pantallas/`, tipos y consultas en `web/src/<tema>.ts`. Los ficheros compartidos se tocan lo mínimo.
- **Base de datos**: solo tablas nuevas, con `CREATE TABLE IF NOT EXISTS`, al final de `esquema.sql`. Nada de columnas nuevas en tablas que ya existen ni de cambiar `VERSION` en `db.py`: se sube una vez, al juntar. Una base ya abierta en versión 5 no recoge tablas nuevas: vuelve a copiar la de verdad.
- **Se reutiliza**: `sugerencias.combinaciones`, `disponibles`, `estilo.avisos`, `emparejar.candidatas`, `tono`; `componentes/Conjunto.tsx` (`Conjunto`, `repartir`), `piezas.tsx` y las clases de `estilo.css`.
- **Menú**: siguen siendo cuatro pestañas. A cuelga de Hoy; B, de Armario y Añadir; C (looks), de Outfits; tu año, de Armario.
- **Aspecto y texto**: como lo que hay. Fondo claro, la ropa manda, casi sin cajas, frases cortas en español y sin publicidad. Móvil primero (390 px), y bien en ordenador.
- **IA**: solo por `MotorIA`, en trabajos de la cola, y solo si las reglas no bastan. El cupo es el mismo que el del reconocimiento diario.
- Cada tema añade sus herramientas MCP cuando ayuden a un agente.
