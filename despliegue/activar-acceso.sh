#!/usr/bin/env bash
# Espera a que exista la aplicación de Cloudflare Access, copia su código (aud) en .env y reinicia la web.
# Uso: activar-acceso.sh [dominio] [minutos de espera]
set -euo pipefail
dominio="${1:-closet.example.com}"; fin=$((SECONDS + ${2:-110} * 60))
env="$(cd "$(dirname "$0")/.." && pwd)/.env"
equipo="$(sed -n 's/^CLOSET_CF_DOMINIO=//p' "$env")"
while [ $SECONDS -lt $fin ]; do
  destino="$(curl -s -o /dev/null -m 10 -w '%{redirect_url}' "https://$dominio/" || true)"
  # Solo vale el código que da la entrada de nuestro propio equipo de Access
  if [[ "$destino" == "https://$equipo/cdn-cgi/access/login/$dominio"* && "$destino" =~ [?\&]kid=([0-9a-f]{64}) ]]; then
    sed -i "s/^CLOSET_CF_AUD=.*/CLOSET_CF_AUD=${BASH_REMATCH[1]}/" "$env"
    systemctl --user restart closet-web.service
    echo "Acceso activado"; exit 0
  fi
  sleep 20
done
echo "Sigue sin haber aplicación de Access para $dominio"; exit 1
