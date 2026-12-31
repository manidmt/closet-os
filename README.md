# Closet OS

Un armario virtual para una sola persona: tu ropa con foto, qué ponerte cada día según el tiempo, la maleta y qué te compensa comprar. Se instala en tu máquina, tus datos se quedan en ella y se usa desde el móvil.

- **Armario.** Una prenda entra con una referencia de tienda, un enlace, una captura o una foto. El corte, el tejido y el tono exacto salen solos.
- **Foto del día.** Te haces una foto y reconoce qué llevas de lo tuyo. Nada cuenta sin que lo confirmes.
- **Outfits.** Una ruleta para probar, y sugerencias con reglas de color y formalidad.
- **Semana y maleta.** Un outfit por día según la previsión, y lo mínimo que meter para un viaje.
- **Compras.** «¿Me lo compro?» mira cuántas veces te lo pondrías y si ya tienes algo igual. «Qué me falta» calcula qué te vendría mejor y busca productos concretos en tiendas.
- **Copiar un look.** De una foto de otra persona, lo más parecido con tu ropa.

El diseño está en `docs/superpowers/specs/` y los límites medidos de cada tienda, en `docs/2026-12-30-riesgos-fase-1.md`.

## Lo tuyo no se sube

Toda la parte personal vive en **`data/`**: la base, las fotos y tus notas. Git ignora todo lo que hay dentro menos `data/LEEME.md`, que explica qué es cada cosa. Tus claves y tu correo van en `.env`, que tampoco se sube.

## Piezas

- `server/`: API (FastAPI y SQLite), trabajador con cola (tiendas e IA por `codex exec`) y herramientas MCP.
- `web/`: la interfaz (React y Vite). `web/dist` la sirve la API.
- `data/`: lo personal. No va al repositorio.
- `.env`: ajustes `CLOSET_*`. No va al repositorio; `.env.ejemplo` los explica.

## Instalar o actualizar

Hace falta Linux con systemd, Python 3.11, Node, Chromium y [Codex](https://github.com/openai/codex) con tu sesión: es la IA que mira las fotos y busca en las tiendas. Los servicios suponen el repositorio en `~/Desktop/closet-os`; si está en otro sitio, cambia la ruta en `despliegue/`.

    cp .env.ejemplo .env
    despliegue/instalar.sh

Compila la web y arranca tres unidades de usuario: `closet-web` (127.0.0.1:8097), `closet-trabajador` y `closet-copia.timer`. Registros: `journalctl --user -u closet-web -u closet-trabajador -f`.

## Acceso

Está pensada para publicarse por un túnel de Cloudflare con Access delante. La aplicación comprueba además el token de Access: sin `CLOSET_CF_DOMINIO`, `CLOSET_CF_AUD` y `CLOSET_EMAILS` lo rechaza todo. Tras crear la aplicación en Cloudflare Access, `despliegue/activar-acceso.sh <dominio>` copia su código y reinicia la web.

## Semana y maleta

Hoy propone un outfit para hoy y los seis días siguientes, sin IA (`server/app/vestir.py`). El tiempo es de Open-Meteo, sin clave: solo se le mandan coordenadas con dos decimales y, al buscar una ciudad, su nombre. Se guarda tres horas; si falla, se propone por la época del año.

## Productos para lo que falta

La IA busca ocho por cada hueco; el servidor abre la ficha de cada uno, descarta lo agotado o lo que ya no existe, corrige el precio y mira las fotos para quitar lo que no es (`server/app/ideas.py`). A las tiendas que no atienden al servidor no se las visita: su foto la pide tu navegador. Se guardan 30 días.

## Desarrollo

    cd server && CLOSET_SIN_ACCESO=1 CLOSET_DATOS=/ruta/a/una/copia .venv/bin/uvicorn --factory app.main:crear_app --port 8097
    cd web && npm run dev
    cd server && .venv/bin/pytest -q
    cd web && npx tsc --noEmit && npx vitest run

`CLOSET_SIN_ACCESO=1` quita la comprobación de identidad: solo en local y con una copia de los datos.

## Copias

Cada día a las 4:30, en `~/backups/closet-os` y en `/mnt/trabajo/closet-os` (otro disco): 14 copias de la base y todas las fotos. Las fotos borradas en la aplicación siguen en la copia. Si no tienes un segundo disco, quita esa línea de `despliegue/closet-copia.service`.

Para restaurar:

    systemctl --user stop closet-web closet-trabajador
    rm -f data/closet.db-wal data/closet.db-shm
    cp ~/backups/closet-os/closet-AAAA-MM-DD.db data/closet.db
    cp -n ~/backups/closet-os/fotos/* data/fotos/
    systemctl --user start closet-web closet-trabajador

## Herramientas para agentes (MCP)

    claude mcp add closet --env PYTHONPATH=$HOME/Desktop/closet-os/server -- $HOME/Desktop/closet-os/server/.venv/bin/python -m app.mcp_server

## Licencia

[MIT](LICENSE). Lo de terceros, en `THIRD_PARTY.md`.
