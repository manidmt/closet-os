"""Genera N imágenes en plano seguidas y anota tiempo y errores. Uso: cupo_imagen.py <foto> [N]"""
import subprocess, sys, tempfile, time
from pathlib import Path

foto, n = Path(sys.argv[1]).resolve(), int(sys.argv[2]) if len(sys.argv) > 2 else 5
for i in range(n):
    with tempfile.TemporaryDirectory() as tmp:
        t = time.time()
        try:
            r = subprocess.run(
                ["codex", "exec", "--ephemeral", "--skip-git-repo-check", "-s", "workspace-write", "-C", tmp, "-i", str(foto), "--",
                 "Genera con tu herramienta de imágenes una foto de producto en plano, fondo gris claro liso, solo del pantalón de la foto, "
                 "con el mismo color, corte y detalles. Guarda el resultado como plano.png en el directorio actual."],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=240)
            hecho = Path(tmp, "plano.png")
            print(i + 1, "ok" if hecho.exists() else "SIN IMAGEN", f"{time.time() - t:.0f}s", hecho.stat().st_size if hecho.exists() else r.stderr[-600:], flush=True)
        except subprocess.TimeoutExpired:
            print(i + 1, "TIEMPO AGOTADO", flush=True)
