CREATE TABLE IF NOT EXISTS casas (
  nombre TEXT PRIMARY KEY,
  orden INTEGER NOT NULL,
  actual INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS prendas (
  id INTEGER PRIMARY KEY,
  estado TEXT NOT NULL DEFAULT 'borrador' CHECK (estado IN ('borrador','activa','deseada','archivada')),
  nombre TEXT, tipo TEXT, papel TEXT, marca TEXT, referencia TEXT, codigo_color TEXT, enlace TEXT, talla TEXT,
  tono TEXT, tono_hex TEXT, colores_secundarios TEXT NOT NULL DEFAULT '[]', estampado TEXT, logo TEXT,
  corte TEXT, largo TEXT, composicion TEXT, tejido TEXT, grosor TEXT, formalidad INTEGER,
  estilos TEXT NOT NULL DEFAULT '[]', temporadas TEXT NOT NULL DEFAULT '[]',
  casa TEXT REFERENCES casas(nombre) ON UPDATE CASCADE,
  precio REAL, fecha_compra TEXT, notas TEXT,
  origenes TEXT NOT NULL DEFAULT '{}',
  foto_id INTEGER REFERENCES fotos(id) ON DELETE SET NULL,
  fotos_pendientes TEXT NOT NULL DEFAULT '[]', aviso TEXT,
  vieja_id TEXT, usos_previos INTEGER NOT NULL DEFAULT 0,
  creada TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS prendas_ref ON prendas(marca, referencia);
CREATE TABLE IF NOT EXISTS fotos (
  id INTEGER PRIMARY KEY AUTOINCREMENT, -- un número borrado no vuelve: el móvil guarda las fotos por número
  prenda_id INTEGER REFERENCES prendas(id) ON DELETE CASCADE,
  clase TEXT NOT NULL, procedencia TEXT NOT NULL, fichero TEXT NOT NULL,
  clave TEXT UNIQUE,
  creada TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  tono_hex TEXT, visto TEXT -- color medido en esta foto y nombre que le da la IA
);
CREATE INDEX IF NOT EXISTS fotos_prenda ON fotos(prenda_id);
CREATE TABLE IF NOT EXISTS outfits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  fecha TEXT NOT NULL,
  estado TEXT NOT NULL CHECK (estado IN ('por_confirmar','puesto','planificado')),
  foto_id INTEGER UNIQUE REFERENCES fotos(id) ON DELETE SET NULL,
  procesado INTEGER NOT NULL DEFAULT 0,
  ocasion TEXT, nota TEXT
);
CREATE INDEX IF NOT EXISTS outfits_fecha ON outfits(fecha);
CREATE TABLE IF NOT EXISTS outfit_prendas (
  outfit_id INTEGER NOT NULL REFERENCES outfits(id) ON DELETE CASCADE,
  prenda_id INTEGER NOT NULL REFERENCES prendas(id) ON DELETE CASCADE,
  orden INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (outfit_id, prenda_id)
);
CREATE TABLE IF NOT EXISTS detecciones (
  id INTEGER PRIMARY KEY,
  outfit_id INTEGER NOT NULL REFERENCES outfits(id) ON DELETE CASCADE,
  orden INTEGER NOT NULL,
  vista TEXT NOT NULL, tono_hex TEXT,
  candidatas TEXT NOT NULL DEFAULT '[]',
  propuesta_id INTEGER, otro_color_de INTEGER, confianza REAL,
  marcada INTEGER NOT NULL DEFAULT 0,
  resuelta INTEGER NOT NULL DEFAULT 0,
  creada_id INTEGER REFERENCES prendas(id) ON DELETE SET NULL, -- borrador que salió de esta detección
  UNIQUE (outfit_id, orden)
);
CREATE TABLE IF NOT EXISTS trabajos (
  id INTEGER PRIMARY KEY,
  tipo TEXT NOT NULL, carga TEXT NOT NULL, clave TEXT NOT NULL UNIQUE,
  estado TEXT NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente','en_curso','hecho','error')),
  intentos INTEGER NOT NULL DEFAULT 0, error TEXT,
  disponible TEXT NOT NULL DEFAULT '', creado TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS prendas_viejas (
  id TEXT PRIMARY KEY, nombre TEXT NOT NULL, papel TEXT, casa TEXT, usos INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sugerencias (
  clave TEXT PRIMARY KEY, -- ids de las prendas, de menor a mayor: «3,16,31»
  titulo TEXT, motivo TEXT, ocasion TEXT,
  origen TEXT NOT NULL DEFAULT 'ia' CHECK (origen IN ('ia','mia')),
  valor TEXT CHECK (valor IN ('gusta','no')),
  creada TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- Semana con el tiempo y maleta
CREATE TABLE IF NOT EXISTS casa_ciudades (
  casa TEXT PRIMARY KEY REFERENCES casas(nombre) ON UPDATE CASCADE ON DELETE CASCADE,
  ciudad TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS previsiones (
  punto TEXT PRIMARY KEY, -- «40.42,-3.70»
  datos TEXT, pedida TEXT, -- la última que llegó bien y cuándo
  fallo TEXT -- cuándo falló por última vez, si fue después
);
CREATE TABLE IF NOT EXISTS semana_propuestas ( -- lo que se ha enseñado, para que no cambie al recargar; no es un plan
  fecha TEXT PRIMARY KEY,
  clave TEXT NOT NULL, lugar TEXT NOT NULL,
  con_tiempo INTEGER NOT NULL,
  pegas TEXT NOT NULL DEFAULT '', -- lo que no se pudo evitar al elegirla
  armario TEXT NOT NULL -- de qué ropa salió
);
CREATE TABLE IF NOT EXISTS viajes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  casa TEXT REFERENCES casas(nombre) ON UPDATE CASCADE ON DELETE SET NULL, -- vacía si se va a otra ciudad
  desde TEXT REFERENCES casas(nombre) ON UPDATE CASCADE ON DELETE SET NULL,
  ciudad TEXT, lat REAL, lon REAL, -- solo si no se va a una casa
  ida TEXT NOT NULL, vuelta TEXT NOT NULL,
  estado TEXT NOT NULL DEFAULT 'preparando' CHECK (estado IN ('preparando','alli','terminado'))
);
CREATE TABLE IF NOT EXISTS viaje_prendas (
  viaje_id INTEGER NOT NULL REFERENCES viajes(id) ON DELETE CASCADE,
  prenda_id INTEGER NOT NULL REFERENCES prendas(id) ON DELETE CASCADE,
  marcada INTEGER NOT NULL DEFAULT 0, -- ya está dentro de la maleta
  llevada INTEGER NOT NULL DEFAULT 0, -- se fue de verdad
  PRIMARY KEY (viaje_id, prenda_id)
);
-- Fotos de otra gente que se quieren copiar: ni días ni prendas. Se guarda lo que se vio; el parecido se calcula al mirar, con la ropa que haya
CREATE TABLE IF NOT EXISTS looks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  foto_id INTEGER NOT NULL UNIQUE REFERENCES fotos(id),
  enlace TEXT, titulo TEXT, personas INTEGER,
  procesado INTEGER NOT NULL DEFAULT 0,
  vistas TEXT NOT NULL DEFAULT '[]', -- cada pieza que se ve, con su tono medido
  elegidas TEXT NOT NULL DEFAULT '{}', -- lo que ha cambiado el usuario: zona -> prenda, o null para no llevar nada
  creado TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS pautas (
  nombre TEXT PRIMARY KEY, texto TEXT NOT NULL DEFAULT '',
  reglas TEXT NOT NULL -- {"si": {"tono": [...], ...}, "no": {...}}
);
-- Productos de tiendas para lo que falta: `para` es el nombre de la compra posible
CREATE TABLE IF NOT EXISTS ideas (
  id INTEGER PRIMARY KEY AUTOINCREMENT, -- un número borrado no vuelve: la pantalla puede tener abiertas las de antes
  para TEXT NOT NULL,
  nombre TEXT NOT NULL, marca TEXT, tienda TEXT NOT NULL, precio REAL, enlace TEXT, imagen TEXT,
  foto_id INTEGER REFERENCES fotos(id),
  plano_id INTEGER REFERENCES fotos(id), -- hecha con IA cuando todas las de las tiendas llevan modelo; solo para dibujar outfits
  sola INTEGER NOT NULL DEFAULT 0, comprobada INTEGER NOT NULL DEFAULT 0,
  porque TEXT NOT NULL DEFAULT '', vista TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ideas_para ON ideas(para);
