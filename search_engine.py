# Busqueda por similitud con Levenshtein.
# Normalizo la consulta y cada fragmento, por cada palabra de la
# consulta busco la palabra mas parecida en el fragmento y saco el
# promedio. Si la consulta completa aparece tal cual, sumo 15 puntos.
# Descarto lo que tenga menos de 60 y ordeno de mayor a menor.
try:
    from Levenshtein import ratio as _lev_ratio
    def _sim(a, b):
        return _lev_ratio(a, b) * 100
except ImportError:
    # Si no esta la libreria, uso la version propia de text_utils
    from text_utils import similarity as _sim

from config import MAX_RESULTS, SIMILARITY_THRESHOLD
from text_utils import normalize, tokens


def _best_snippet(text, query_tokens, window=320):
    low = text.lower()
    best = -1
    for tok in query_tokens:
        pos = low.find(tok)
        if pos != -1 and (best == -1 or pos < best):
            best = pos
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
        for qt in q_tokens:
            best = max((_sim(qt, w) for w in words), default=0.0)
            scores.append(best)
            if best >= 80:
                matched += 1
        score = sum(scores) / len(scores)
        if q_norm in text_norm:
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
            "document_id": doc_id,
        })
    results.sort(key=lambda r: (-r["score"], -r["matched_words"]))
    if limit == 0:
        # 0 es "Todos": se muestran todos los que pasaron el umbral.
        return results, len(results)
    return results[:limit], len(results)
