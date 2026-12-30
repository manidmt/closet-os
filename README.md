# Closet OS

Armario virtual personal: ver la ropa, apuntar cada día con una foto y, más adelante, planificar la semana y decidir compras con ayuda de un agente.

Diseño en `docs/superpowers/specs/`, plan de la fase 1 en `docs/superpowers/plans/` y límites por tienda en `docs/2026-12-30-riesgos-fase-1.md`.

## Piezas

- `server/`: API (FastAPI y SQLite), trabajador con cola (tiendas e IA por `codex exec`) y herramientas MCP.
- `web/`: la interfaz (React y Vite). `web/dist` la sirve la API.
- `data/`: base de datos y fotos. No va al repositorio.
- `.env`: ajustes `CLOSET_*` (ver `server/app/config.py`). No va al repositorio.

## Instalar o actualizar

    despliegue/instalar.sh

Compila la web y arranca tres unidades de usuario: `closet-web` (127.0.0.1:8097), `closet-trabajador` y `closet-copia.timer`. Registros: `journalctl --user -u closet-web -u closet-trabajador -f`.

## Acceso

`closet.example.com` llega por el túnel de Cloudflare. La aplicación comprueba además el token de Access: sin `CLOSET_CF_DOMINIO`, `CLOSET_CF_AUD` y `CLOSET_EMAILS` lo rechaza todo. Tras crear la aplicación en Cloudflare Access, `despliegue/activar-acceso.sh` copia su código y reinicia la web.

## Semana y maleta

Hoy propone un outfit para hoy y los seis días siguientes, sin IA (`server/app/vestir.py`). El tiempo es de Open-Meteo, sin clave: solo se le mandan coordenadas con dos decimales y, al buscar una ciudad, su nombre. Se guarda tres horas; si falla, se propone por la época del año.

## Desarrollo

    cd server && CLOSET_SIN_ACCESO=1 CLOSET_DATOS=/ruta/a/una/copia .venv/bin/uvicorn --factory app.main:crear_app --port 8097
    cd web && npm run dev
    cd server && .venv/bin/pytest -q
    cd web && npx tsc --noEmit && npx vitest run

`CLOSET_SIN_ACCESO=1` quita la comprobación de identidad: solo en local y con una copia de los datos.

## Copias

Cada día a las 4:30, en `~/backups/closet-os` y en `/mnt/trabajo/closet-os` (otro disco): 14 copias de la base y todas las fotos. Las fotos borradas en la aplicación siguen en la copia.

Para restaurar:

    systemctl --user stop closet-web closet-trabajador
    rm -f data/closet.db-wal data/closet.db-shm
    cp ~/backups/closet-os/closet-AAAA-MM-DD.db data/closet.db
    cp -n ~/backups/closet-os/fotos/* data/fotos/
    systemctl --user start closet-web closet-trabajador

## Herramientas para agentes (MCP)

    claude mcp add closet --env PYTHONPATH=$HOME/Desktop/closet-os/server -- $HOME/Desktop/closet-os/server/.venv/bin/python -m app.mcp_server
