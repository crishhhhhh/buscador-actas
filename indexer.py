# Saca el texto de los PDFs y lo guarda en un indice SQLite.
# El indice esta en data/index.db, con dos tablas: documents (un
# registro por PDF) y chunks (fragmentos de unas 800 letras con
# solape, con el texto original y su version normalizada).
# Si un documento ya se indexo con el mismo hash no se vuelve a
# procesar. Los PDFs sin texto se reportan en "sin_texto".
import sqlite3

from pypdf import PdfReader

from config import CHUNK_OVERLAP, CHUNK_SIZE, DB_FILE, PDF_DIR
from scraper import load_registry
from text_utils import normalize

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    url TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    local_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    pages INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'ok'
);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id),
    page INTEGER NOT NULL,
    text TEXT NOT NULL,
    text_norm TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(document_id);
"""


def _chunks_of_page(text):
    # Divide una pagina en fragmentos con solape, por parrafo.
    text = " ".join(text.split())
    if not text:
        return []
    # Cortar preferentemente en punto y seguido, si no, a lo largo.
    out, start = [], 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        if end < len(text):
            cut = text.rfind(". ", start, end)
            if cut > start + 200:
                end = cut + 1
        out.append(text[start:end].strip())
        if end < len(text):
            start = max(end - CHUNK_OVERLAP, start + 1)
        else:
            start = end
    limpios = []
    for c in out:
        if c:
            limpios.append(c)
    return limpios


def index_all():
    registry = load_registry()
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    conn.executescript(SCHEMA)
    report = {"indexados": 0, "ya_indexados": 0, "sin_texto": [],
              "errores": []}
    for url, entry in registry.items():
        path = PDF_DIR.parent / entry["local_path"]
        if not path.exists():
            report["errores"].append({"url": url, "error": "archivo no existe en disco"})
            continue
        row = conn.execute("SELECT id, sha256 FROM documents WHERE url = ?",
                           (url,)).fetchone()
        if row and row[1] == entry.get("sha256"):
            report["ya_indexados"] += 1
            continue
        try:
            reader = PdfReader(str(path))
            pages_text = [(i + 1, (p.extract_text() or ""))
                          for i, p in enumerate(reader.pages)]
        except Exception as exc: # PDF corrupto o ilegible
            report["errores"].append({"url": url, "error": str(exc)})
            continue
        total = sum(len(t) for _, t in pages_text)
        if row:
            conn.execute("DELETE FROM chunks WHERE document_id = ?",
                         (row[0],))
            doc_id = row[0]
        else:
            cur = conn.execute(
                "INSERT INTO documents (url, title, local_path, sha256, pages, status)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (url, entry.get("link_text") or entry["filename"],
                 entry["local_path"], entry.get("sha256", ""),
                 len(pages_text), "ok"))
            doc_id = cur.lastrowid
        status = "ok" if total >= 20 else "sin_texto"
        if status == "sin_texto":
            report["sin_texto"].append(
                {"url": url, "title": entry.get("link_text")})
        n = 0
        for page, text in pages_text:
            for chunk in _chunks_of_page(text):
                conn.execute(
                    "INSERT INTO chunks (document_id, page, text, text_norm)"
                    " VALUES (?, ?, ?, ?)",
                    (doc_id, page, chunk, normalize(chunk)))
                n += 1
        conn.execute("UPDATE documents SET pages=?, status=?, sha256=? WHERE id=?",
                     (len(pages_text), status, entry.get("sha256", ""), doc_id))
        conn.commit()
        report["indexados"] += 1
    conn.close()
    return report


def stats():
    if not DB_FILE.exists():
        return {"documentos": 0, "fragmentos": 0, "sin_texto": 0}
    conn = sqlite3.connect(DB_FILE)
    docs = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    chunks = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    no_text = conn.execute(
        "SELECT COUNT(*) FROM documents WHERE status='sin_texto'").fetchone()[0]
    conn.close()
    return {"documentos": docs, "fragmentos": chunks, "sin_texto": no_text}


def all_chunks():
    conn = sqlite3.connect(DB_FILE)
    rows = conn.execute(
        "SELECT d.id, d.title, d.url, c.page, c.text, c.text_norm"
        " FROM chunks c JOIN documents d ON d.id = c.document_id").fetchall()
    conn.close()
    return rows


if __name__ == "__main__":
    import json
    print(json.dumps(index_all(), indent=2, ensure_ascii=False))
