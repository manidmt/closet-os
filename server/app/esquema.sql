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
