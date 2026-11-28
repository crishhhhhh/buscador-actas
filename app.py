# Buscador web de actas con Flask.
# Las busquedas solo usan el indice SQLite, nunca se hace scraping
# al buscar. La recopilacion y la indexacion se lanzan desde los
# botones de la pagina, o por linea de comandos con scraper.py
# e indexer.py.
import re

from flask import Flask, redirect, render_template, request, url_for

import indexer
import scraper
from config import DB_FILE, MAX_RESULTS
from search_engine import search
from text_utils import normalize, patron

app = Flask(__name__)


def _marcar(match):
    return "<mark>" + match.group(0) + "</mark>"


def _highlight(snippet, query, extra=None):
    # Marca las palabras de la consulta dentro del fragmento.
    # Se busca con o sin acento, porque en el PDF la palabra
    # puede venir acentuada y si no, no se resalta.
    # Tambien se marcan las palabras parecidas que dieron la
    # puntuacion, como "Session" en ingles, que no es la palabra
    # exacta pero es la que hizo que el fragmento saliera.
    out = snippet
    todas = []
    for tok in normalize(query).split():
        if tok not in todas:
            todas.append(tok)
    for tok in (extra or []):
        if tok not in todas:
            todas.append(tok)
    todas.sort(key=len, reverse=True)
    for tok in todas:
        if len(tok) < 3:
            continue
        out = re.sub(rf"(?i)\b{patron(tok)}[a-záéíóúñ]*",
                     _marcar, out, count=3)
    return out


@app.route("/")
def index():
    stats = indexer.stats()
    urls = scraper.load_urls()
    registry = scraper.load_registry()
    return render_template("index.html", stats=stats, urls=urls,
                           total_pdfs=len(registry),
                           query=request.args.get("q", ""),
                           results=None, message=None,
                           total=0, limit=MAX_RESULTS)


def _limite():
    # El limite viene del menu de la pagina, si no, es el de config.
    # 0 es "Todos".
    try:
        limit = int(request.args.get("limit", MAX_RESULTS))
    except ValueError:
        return MAX_RESULTS
    if limit not in (20, 50, 100, 200, 500, 0):
        return MAX_RESULTS
    return limit


@app.route("/buscar")
def buscar():
    query = request.args.get("q", "").strip()
    limit = _limite()
    stats = indexer.stats()
    urls = scraper.load_urls()
    registry = scraper.load_registry()
    if not query:
        return render_template("index.html", stats=stats, urls=urls,
                               total_pdfs=len(registry), query=query,
                               results=[], message="Escribe una consulta para buscar.",
                               total=0, limit=limit)
    if not DB_FILE.exists() or stats["fragmentos"] == 0:
        return render_template("index.html", stats=stats, urls=urls,
                               total_pdfs=len(registry), query=query,
                               results=[],
                               message="Aún no hay documentos indexados. "
                                       "Primero presiona «Recopilar e indexar».",
                               total=0, limit=limit)
    results, total = search(query, limit=limit)
    for r in results:
        r["snippet_html"] = _highlight(r["snippet"], query, r.get("palabras"))
        # Para saber por que salio cada fragmento: si la palabra
        # que coincidio no es la que se busco, se muestra cual fue
        # y con que puntuacion.
        detalle = []
        palabras = r.get("palabras", [])
        puntos = r.get("puntos", [])
        toks = normalize(query).split()
        for i in range(len(toks)):
            if palabras[i] and palabras[i] != toks[i]:
                detalle.append(palabras[i] + " (" + str(puntos[i]) + "%)")
        r["detalle"] = detalle
    message = None if results else (
        "Sin coincidencias. Prueba con menos palabras, sin acentos "
        "o con otra forma de escribir el término.")
    return render_template("index.html", stats=stats, urls=urls,
                           total_pdfs=len(registry), query=query,
                           results=results, message=message,
                           total=total, limit=limit)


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
    scraper.scrape()
    indexer.index_all()
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True, port=5000)
