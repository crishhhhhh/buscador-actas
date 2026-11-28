# Buscador web de actas con Flask.
# Las busquedas solo usan el indice SQLite, nunca se hace scraping
# al buscar. La recopilacion y la indexacion se lanzan desde los
# botones de la pagina, o por linea de comandos con scraper.py
# e indexer.py.
import re

from flask import Flask, redirect, render_template, request, url_for

import indexer
import scraper
from config import DB_FILE
from search_engine import search
from text_utils import normalize

app = Flask(__name__)


def _highlight(snippet, query):
    # Marca las palabras de la consulta dentro del fragmento.
    out = snippet
    for tok in sorted(set(normalize(query).split()), key=len, reverse=True):
        if len(tok) < 3:
            continue
        # Resalta la palabra tal como aparece (con o sin acento).
        out = re.sub(rf"(?i)\b{re.escape(tok)}[a-záéíóúñ]*",
                     lambda m: f"<mark>{m.group(0)}</mark>", out, count=3)
    return out


@app.route("/")
def index():
    stats = indexer.stats()
    urls = scraper.load_urls()
    registry = scraper.load_registry()
    return render_template("index.html", stats=stats, urls=urls,
                           total_pdfs=len(registry),
                           query=request.args.get("q", ""),
                           results=None, message=None)


@app.route("/buscar")
def buscar():
    query = request.args.get("q", "").strip()
    stats = indexer.stats()
    urls = scraper.load_urls()
    registry = scraper.load_registry()
    if not query:
        return render_template("index.html", stats=stats, urls=urls,
                               total_pdfs=len(registry), query=query,
                               results=[], message="Escribe una consulta para buscar.")
    if not DB_FILE.exists() or stats["fragmentos"] == 0:
        return render_template("index.html", stats=stats, urls=urls,
                               total_pdfs=len(registry), query=query,
                               results=[],
                               message="Aún no hay documentos indexados. "
                                       "Primero presiona «Recopilar e indexar».")
    results = search(query)
    for r in results:
        r["snippet_html"] = _highlight(r["snippet"], query)
    message = None if results else (
        "Sin coincidencias. Prueba con menos palabras, sin acentos "
        "o con otra forma de escribir el término.")
    return render_template("index.html", stats=stats, urls=urls,
                           total_pdfs=len(registry), query=query,
                           results=results, message=message)


@app.route("/agregar-url", methods=["POST"])
def agregar_url():
    url = request.form.get("url", "").strip()
    if url:
        scraper.add_url(url)
    return redirect(url_for("index"))


@app.route("/eliminar-url", methods=["POST"])
def eliminar_url():
    url = request.form.get("url", "").strip()
    if url:
        scraper.remove_url(url)
    return redirect(url_for("index"))


@app.route("/recopilar", methods=["POST"])
def recopilar():
    report = scraper.scrape()
    index_report = indexer.index_all()
    app.config["LAST_REPORT"] = {"scrape": report, "index": index_report}
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True, port=5000)
