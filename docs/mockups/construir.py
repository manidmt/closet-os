#!/usr/bin/env python3
"""Une la plantilla con las fotos de prueba (que no van a git). Uso: server/.venv/bin/python docs/mockups/construir.py"""
import base64, io, re
from pathlib import Path
from PIL import Image

AQUI = Path(__file__).parent
PRUEBAS = AQUI.parents[1] / "data" / "pruebas"
M = PRUEBAS / "m"
# nombre: fichero, recorte en % (izq, arriba, der, abajo), ancho
FOTOS = {
    "balloon": ("zara-caqui.jpg", None, 420), "balloon_negro": ("zara-negro.jpg", None, 420), "ia": ("ia.png", None, 420),
    "chino_marron": ("47021359-30-002.jpg", (15, 12, 85, 100), 300), "chino_choco": ("47021359-32-002.jpg", (15, 15, 85, 100), 300),
    "chino_negro": ("27001196-99-002.jpg", (15, 15, 85, 100), 300), "pant_marino": ("87070616-56-002.jpg", (15, 15, 85, 100), 300),
    "polo_gris": ("27001196-99-001.jpg", (28, 14, 74, 50), 300), "polo_crudo": ("37014411-99-001.jpg", (28, 18, 74, 50), 300),
    "jersey_visón": ("47021359-30-001.jpg", (28, 16, 74, 52), 300), "cazadora": ("47021359-32-001.jpg", (24, 14, 78, 52), 300),
    "chaqueta": ("87070616-56-001.jpg", (24, 14, 78, 54), 300),
    "dia": ("dia-ref.jpg", (15, 5, 85, 100), 520), "d_jersey": ("dia-ref.jpg", (28, 20, 73, 45), 220), "d_pant": ("dia-ref.jpg", (32, 42, 68, 93), 220),
    "d_bufanda": ("dia-ref.jpg", (38, 16, 60, 39), 220), "d_zapato": ("dia-ref.jpg", (38, 87, 74, 97), 220),
}

def uri(nombre):
    f, caja, ancho = FOTOS[nombre]
    im = Image.open(M / f).convert("RGB")
    if caja:
        w, h = im.size
        im = im.crop((int(caja[0] * w / 100), int(caja[1] * h / 100), int(caja[2] * w / 100), int(caja[3] * h / 100)))
    im.thumbnail((ancho, 2000))
    b = io.BytesIO()
    im.save(b, "WEBP", quality=72)
    return "data:image/webp;base64," + base64.b64encode(b.getvalue()).decode()

html = (AQUI / "fase-1.html").read_text()
html = html.replace("/*FOTOS*/", "const F={" + ",".join(f'"{n}":"{uri(n)}"' for n in FOTOS) + "};")
html = html.replace("FUENTE", "data:font/woff2;base64," + base64.b64encode((M / "archivo.woff2").read_bytes()).decode())
for modo in ("movil", "escritorio", "navegable"):
    (PRUEBAS / f"mockup-{modo}.html").write_text(html.replace("MODO", modo))
    print(modo, len(html) // 1024, "KB")
