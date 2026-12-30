#!/usr/bin/env bash
# Compila la web, instala los servicios de usuario y los arranca. Se puede repetir para actualizar.
set -euo pipefail
raiz="$(cd "$(dirname "$0")/.." && pwd)"
servicios="$HOME/.config/systemd/user"

[ -x "$raiz/server/.venv/bin/python" ] || python3 -m venv "$raiz/server/.venv"
"$raiz/server/.venv/bin/pip" install -q -r "$raiz/server/requirements.txt"
(cd "$raiz/web" && npm ci --no-audit --no-fund && npm run build)

mkdir -p "$servicios" "$raiz/data"
chmod 700 "$raiz/data"
cp "$raiz"/despliegue/closet-*.{service,timer} "$servicios/"
systemctl --user daemon-reload
systemctl --user enable --now closet-web.service closet-trabajador.service closet-copia.timer
systemctl --user restart closet-web.service closet-trabajador.service
systemctl --user --no-pager --lines=0 status closet-web.service closet-trabajador.service
