"""Prueba real de la foto del día. Uso, desde server/: dia_real.py <carpeta de datos> <foto del día> <foto>:<tipo> ..."""
import sys,time,dataclasses; sys.path.insert(0,'.')
from datetime import datetime,date
from pathlib import Path
from app import config,db,prendas,fotos,outfits,altas
from app.trabajador import Contexto,procesar_uno
from app.ia.codex import Codex
D=Path(sys.argv[1]); dia=Path(sys.argv[2])
aj=dataclasses.replace(config.cargar(),datos=D,tapar_cara=True,automarcar=True)
ctx=Contexto(db.conectar(aj.base),aj,Codex())
for a in sys.argv[3:]:
    ruta,tipo=a.split(':'); p=prendas.crear(ctx.con,{'nombre':Path(ruta).stem,'tipo':tipo,'casa':'Madrid'},'usuario',estado='activa')
    f=fotos.guardar(ctx.con,Path(ruta).read_bytes(),'puesta','tienda',p.id); prendas.anotar(ctx.con,p.id,{'foto_id':f.id}); altas._medir_tono(ctx,p.id)
t=time.time(); o=outfits.recibir_foto(ctx.con,dia.read_bytes(),'k',date.today())
while procesar_uno(ctx,datetime.now()): pass
o=outfits.obtener(ctx.con,o.id); print(o.procesado,o.aviso,round(time.time()-t),'s')
N={p.id:p.nombre for p in prendas.buscar(ctx.con)}
for d in o.detecciones: print(d.vista['tipo'],d.vista['tono'],d.vista['visibilidad'],'->',N.get(d.propuesta_id),'marcada' if d.marcada else '', 'otro color de '+N[d.otro_color_de] if d.otro_color_de else '', [N[i] for i in d.candidatas][:3])
