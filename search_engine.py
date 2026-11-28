# Busqueda por similitud con Levenshtein.
# Normalizo la consulta y cada fragmento, por cada palabra de la
# consulta busco la palabra mas parecida en el fragmento y saco el
# promedio. Si la consulta completa aparece tal cual, como palabra
# completa y no dentro de otra, sumo 15 puntos.
# Descarto lo que tenga menos de 80 y ordeno de mayor a menor.
try:
    from Levenshtein import ratio as _lev_ratio
    def _sim(a, b):
        return _lev_ratio(a, b) * 100
except ImportError:
    # Si no esta la libreria, uso la version propia de text_utils
    from text_utils import similarity as _sim

import re

from config import MAX_RESULTS, SIMILARITY_THRESHOLD
from text_utils import normalize, patron, tokens


def _best_snippet(text, query_tokens, window=320):
    # Busca la palabra con o sin acento, para que el fragmento
    # salga con contexto alrededor de la coincidencia.
    best = -1
    for tok in query_tokens:
        m = re.search(patron(tok), text, re.IGNORECASE)
        if m and (best == -1 or m.start() < best):
            best = m.start()
    if best == -1:
        # Coincidencia aproximada: devolver el inicio del fragmento
        return text[:window] + ("..." if len(text) > window else "")
    start = max(0, best - 120)
    end = min(len(text), best + window)
    snippet = text[start:end]
    if start > 0:
        snippet = "..." + snippet
    if end < len(text):
        snippet += "..."
    return snippet


def _orden(r):
    # Primero por puntuacion, luego por palabras coincidentes.
    return (-r["score"], -r["matched_words"])


def search(query, limit=MAX_RESULTS):
    # Busca sobre el indice SQLite, nunca hace scraping.
    # Devuelve los resultados y el total, para avisar si hay mas
    # de los que se muestran.
    from indexer import all_chunks  # import aqui para evitar el ciclo
    q_norm = normalize(query)
    q_tokens = tokens(query)
    if not q_tokens:
        return [], 0
    results = []
    for doc_id, title, url, page, text, text_norm in all_chunks():
        words = text_norm.split()
        if not words:
            continue
        scores, matched = [], 0
        palabras = []
        puntos = []
        for qt in q_tokens:
            best_word = ""
            best = 0.0
            for w in words:
                s = _sim(qt, w)
                if s > best:
                    best = s
                    best_word = w
            # En palabras cortas una letra es mucho: "hoa" se parece
            # 85.7% a "hola" y no tiene nada que ver, por eso con
            # 4 letras o menos solo vale la palabra exacta.
            if len(qt) <= 4:
                if qt in words:
                    best = 100.0
                    best_word = qt
                else:
                    best = 0.0
            scores.append(best)
            palabras.append(best_word)
            puntos.append(round(best, 1))
            if best >= SIMILARITY_THRESHOLD:
                matched += 1
        score = sum(scores) / len(scores)
        # Solo sumo el extra si la consulta esta como palabra
        # completa. Si no, "hola" sumaria puntos por "holanda".
        if (" " + q_norm + " ") in (" " + text_norm + " "):
            score = min(100.0, score + 15)
        if score < SIMILARITY_THRESHOLD:
            continue
        results.append({
            "title": title,
            "url": url,
            "page": page,
            "snippet": _best_snippet(text, q_tokens),
            "score": round(score, 1),
            "matched_words": matched,
            "palabras": palabras,
            "puntos": puntos,
            "document_id": doc_id,
        })
    results.sort(key=_orden)
    if limit == 0:
        # 0 es "Todos": se muestran todos los que pasaron el umbral.
        return results, len(results)
    return results[:limit], len(results)
