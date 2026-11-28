# Normalizacion de texto y distancia de Levenshtein.
# Para comparar paso todo a minusculas y sin acentos, pero en los
# resultados siempre se muestra el texto original.
import re
import unicodedata


def normalize(text):
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.lower()
    text = re.sub(r"[^a-z0-9ñ ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokens(text):
    return normalize(text).split()


def patron(palabra):
    # Patron para buscar la palabra con o sin acento.
    cambios = {"a": "[aá]", "e": "[eé]", "i": "[ií]",
               "o": "[oó]", "u": "[uú]"}
    return "".join(cambios.get(c, re.escape(c)) for c in palabra)


def levenshtein(a, b):
    # Distancia de edicion (inserciones, borrados, sustituciones).
    # Version propia en Python puro, por si no esta instalada la libreria.
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    if len(a) > len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def similarity(a, b):
    a, b = normalize(a), normalize(b)
    if not a and not b:
        return 100.0
    if not a or not b:
        return 0.0
    dist = levenshtein(a, b)
    return max(0.0, (1 - dist / max(len(a), len(b))) * 100)
