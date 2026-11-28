# Configuracion del programa.
# Las URLs a escanear estan en urls.json, aqui solo van los limites.
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PDF_DIR = DATA_DIR / "pdfs"
URLS_FILE = BASE_DIR / "urls.json"
REGISTRY_FILE = DATA_DIR / "registry.json"
DB_FILE = DATA_DIR / "index.db"
LAST_RUN_FILE = DATA_DIR / "last_scrape.json"

# Limites del recorrido
MAX_DEPTH = 3          # 0 = pagina inicial, 3 = hasta 3 saltos desde ella
MAX_PAGES = 200        # paginas HTML visitadas como maximo por ejecucion
MAX_PDFS = 500         # PDFs descargados como maximo por ejecucion
REQUEST_DELAY = 1.0    # segundos de pausa entre solicitudes
REQUEST_TIMEOUT = 20   # segundos por solicitud
USER_AGENT = "BuscadorActas/1.0 (proyecto escolar; +https://fi-ing.unison.mx/actas/)"

# Indexacion: fragmentos de unos 800 caracteres con solape
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100

# Busqueda: puntuacion de 0 a 100, por debajo del umbral se descarta
SIMILARITY_THRESHOLD = 60.0
MAX_RESULTS = 100
