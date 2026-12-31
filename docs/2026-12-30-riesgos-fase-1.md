# Fase 1: riesgos medidos

Fecha: 2026-12-30. Se completa según lleguen las fotos del usuario.

| Riesgo | Estado | Resultado |
|---|---|---|
| Emparejado con fotos reales | **Pendiente** (faltan ~10 fotos y 20 prendas) | Con una foto de tienda: pantalón correcto entre 4, foto completa en 21 s. No vale como medida |
| Zara desde la Raspberry | Resuelto de otra forma | La Raspberry recibe 403. La búsqueda web de Codex da la ficha (4860/106 en dos colores, 3152/007, 5644/012); las fotos las baja el navegador del usuario |
| Referencias antiguas de Zara | Parcial | 5644/012: ficha sí, fotos no. Hace falta probar con las del usuario: Zara podría reutilizar números |
| Bajar fotos de Zara desde la web | **Pendiente** de probar en un navegador real | El servidor de fotos permite cualquier web en sus cabeceras; se prueba al hacer la tarea 9 |
| Cupo de imágenes de Codex | Medido | 5 seguidas, 42-45 s cada una, sin agotarlo |
| Mango | Medido | Por referencia y color: fotos en ~6 s. Por enlace: ficha completa. La búsqueda web no encontró 47021359 |

`CLOSET_AUTOMARCAR` queda en 0 (no marca nada por su cuenta) hasta medir el emparejado: al menos 24 de 30 correctas y como mucho 2 inventadas.

## Mockups

`docs/mockups/fase-1.html` es la plantilla; `construir.py` le añade las fotos de prueba, que no van a git. **Pendientes del visto bueno del usuario**, y sin él no se programa la web (tareas 9 y 10).

## Otras tiendas, medidas con 13 prendas reales (2026-12-30)

| Tienda | Ficha por referencia (búsqueda de Codex) | Fotos |
|---|---|---|
| El Corte Inglés | 4 de 4, con composición | Enlaces encontrados. El servidor recibe 403; sin probar en el navegador, y su respuesta no trae permiso CORS |
| Massimo Dutti | 1 de 1, con precio | Enlaces encontrados. El servidor recibe 403; sin probar en el navegador, aunque sí permite CORS, como Zara |
| Pull&Bear | 0 de 8 (la sudadera 7551/501 apareció una vez y a la segunda no) | Ninguna. Hacen falta las del correo del pedido, capturas o fotos propias |

Las tres webs responden 403 a la Raspberry, así que el servidor no las visita. El color que da un pedido es provisional y cede ante el tono medido.
