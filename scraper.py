# Recopila los PDFs de las actas.
# Lee urls.json, recorre los enlaces, descarga solo los PDFs que
# todavia no estan en local y los registra en data/registry.json
# con su URL original, el texto del enlace y su ubicacion local.
# Si un PDF ya se descargo no se vuelve a bajar, si dos PDFs
# distintos tienen el mismo nombre el segundo se guarda con un
# sufijo, y si un enlace falla se anota el error y se sigue.
import hashlib
import json
import time
from collections import deque
from pathlib import Path
from urllib.parse import unquote, urldefrag, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from config import (DATA_DIR, LAST_RUN_FILE, MAX_DEPTH, MAX_PAGES,
                    MAX_PDFS, PDF_DIR, REGISTRY_FILE, REQUEST_DELAY,
                    REQUEST_TIMEOUT, URLS_FILE, USER_AGENT)

HEADERS = {"User-Agent": USER_AGENT}


def load_urls():
    if not URLS_FILE.exists():
        return []
    try:
        data = json.loads(URLS_FILE.read_text(encoding="utf-8"))
        out = []
        for u in data:
            if isinstance(u, str) and u.strip():
                out.append(u.strip())
        return out
    except (json.JSONDecodeError, OSError):
        return []


def save_urls(urls):
    URLS_FILE.write_text(json.dumps(urls, indent=2, ensure_ascii=False),
                         encoding="utf-8")


def add_url(url):
    # Agrega una URL sin modificar el codigo. False si ya existia.
    urls = load_urls()
    url = url.strip()
    if url in urls:
        return False
    urls.append(url)
    save_urls(urls)
    return True


def remove_url(url):
    # Quita una URL de la lista. False si no estaba.
    urls = load_urls()
    url = url.strip()
    if url not in urls:
        return False
    urls.remove(url)
    save_urls(urls)
    return True


def load_registry():
    if not REGISTRY_FILE.exists():
        return {}
    try:
        return json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_registry(registry):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    REGISTRY_FILE.write_text(
        json.dumps(registry, indent=2, ensure_ascii=False), encoding="utf-8")


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _unique_filename(name, content_hash):
    # Evita sobrescribir un archivo distinto con el mismo nombre.
    name = unquote(name).strip() or "documento.pdf"
    if not name.lower().endswith(".pdf"):
        name += ".pdf"
    candidate = PDF_DIR / name
    if not candidate.exists():
        return name
    if _sha256(candidate) == content_hash:
        return name  # mismo contenido: es el mismo documento
    stem, suffix = candidate.stem, candidate.suffix
    i = 1
    while True:
        alt = f"{stem}_{i}{suffix}"
        path = PDF_DIR / alt
        if not path.exists() or _sha256(path) == content_hash:
            return alt
        i += 1


def _es_enlace_de_actas(url, link_text):
    # Solo se siguen paginas de actas, acuerdos o historial.
    # Se revisa la ruta de la URL, no toda la direccion: un enlace
    # de login como wp-login.php?redirect_to=.../actas/ no es una
    # pagina de actas, aunque la palabra aparezca en el parametro.
    # Las paginas por anio se reconocen por su texto, por ejemplo
    # "ACTAS 2022", aunque su URL sea solo un page_id.
    path = urlparse(url).path.lower()
    if "wp-login" in path or "wp-admin" in path:
        return False
    if "acta" in path or "acuerdo" in path or "historial" in path:
        return True
    texto = link_text.lower()
    return ("acta" in texto or "acuerdo" in texto
            or "historial" in texto)


def _es_pdf_de_acta(url, link_text):
    # Solo se bajan PDFs de actas o acuerdos. Cada pagina del sitio
    # trae en el menu y en la barra lateral los mismos PDFs
    # (organigrama, manual, convocatorias...), y sin este filtro se
    # bajaban todos aunque la pagina visitada fuera de actas.
    texto = (url + " " + link_text).lower()
    return "acta" in texto or "acuerdo" in texto


def _is_pdf_link(url, response=None):
    if urlparse(url).path.lower().endswith(".pdf"):
        return True
    if response is not None:
        ctype = response.headers.get("Content-Type", "").lower()
        if "application/pdf" in ctype:
            return True
    return False


def scrape(urls=None):
    urls = urls or load_urls()
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    registry = load_registry()

    report = {"visitadas": 0, "pdfs_encontrados": 0, "descargados": 0,
              "ya_existian": 0, "errores": [], "descargas": []}
    session = requests.Session()
    session.headers.update(HEADERS)

    for start_url in urls:
        start_url = urldefrag(start_url.strip())[0]
        host = urlparse(start_url).netloc
        # Recorrido en anchura: (url, profundidad). Solo se sigue
        # dentro del mismo host y solo por paginas de actas.
        queue = deque([(start_url, 0)])
        visited = set()
        while queue and report["visitadas"] < MAX_PAGES:
            url, depth = queue.popleft()
            if url in visited or depth > MAX_DEPTH:
                continue
            visited.add(url)
            time.sleep(REQUEST_DELAY)
            try:
                resp = session.get(url, timeout=REQUEST_TIMEOUT)
                resp.raise_for_status()
            except requests.RequestException as exc:
                report["errores"].append({"url": url, "error": str(exc)})
                continue
            if _is_pdf_link(url, resp):
                _download_pdf(session, url, urlparse(url).path,
                              registry, report)
                continue
            if "text/html" not in resp.headers.get("Content-Type", ""):
                continue
            report["visitadas"] += 1
            print(f"Visitada ({report['visitadas']}): {url}", flush=True)
            soup = BeautifulSoup(resp.text, "html.parser")
            for a in soup.find_all("a", href=True):
                # Quitar el fragmento (#new_tab, etc.): el mismo PDF
                # con distinto fragmento no es un documento distinto.
                href = urldefrag(urljoin(url, a["href"].strip()))[0]
                if not href.startswith("http"):
                    continue
                if urlparse(href).netloc != host:
                    continue  # fuera del sitio de origen: no se sigue
                link_text = " ".join(a.get_text(" ", strip=True).split())
                if _is_pdf_link(href):
                    if not _es_pdf_de_acta(href, link_text):
                        continue
                    report["pdfs_encontrados"] += 1
                    if report["descargados"] + report["ya_existian"] >= MAX_PDFS:
                        continue
                    _download_pdf(session, href, link_text or href,
                                  registry, report)
                elif depth < MAX_DEPTH and _es_enlace_de_actas(href, link_text):
                    queue.append((href, depth + 1))
            if report["descargados"] >= MAX_PDFS:
                break

    save_registry(registry)
    LAST_RUN_FILE.write_text(json.dumps(report, indent=2, ensure_ascii=False),
                             encoding="utf-8")
    return report


def _download_pdf(session, url, link_text, registry, report):
    # Descarga un PDF solo si no esta ya en local (por URL + hash).
    existing = registry.get(url)
    if existing:
        local = PDF_DIR / Path(existing["local_path"]).name
        if local.exists() and _sha256(local) == existing.get("sha256"):
            report["ya_existian"] += 1
            print(f"Ya existía: {existing['filename']}", flush=True)
            return
        # El registro existe pero el archivo se borro: se vuelve a bajar.
    time.sleep(REQUEST_DELAY)
    try:
        resp = session.get(url, timeout=REQUEST_TIMEOUT, stream=True)
        resp.raise_for_status()
        content = resp.content
        if not content.startswith(b"%PDF"):
            raise ValueError("la respuesta no es un PDF válido")
    except (requests.RequestException, ValueError) as exc:
        report["errores"].append({"url": url, "error": str(exc)})
        return
    filename = _unique_filename(Path(urlparse(url).path).name or "acta.pdf",
                                hashlib.sha256(content).hexdigest())
    path = PDF_DIR / filename
    path.write_bytes(content)
    entry = {
        "url": url,
        "link_text": link_text or filename, # nombre original del acta
        "local_path": str(path.relative_to(PDF_DIR.parent)),
        "filename": filename,
        "sha256": hashlib.sha256(content).hexdigest(),
        "size_bytes": len(content),
        "downloaded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    registry[url] = entry
    report["descargados"] += 1
    report["descargas"].append(entry)
    print(f"Descargado ({report['descargados']}): {filename}", flush=True)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "add-url":
        print("Agregada" if add_url(sys.argv[2]) else "Ya existía esa URL.")
    else:
        print(json.dumps(scrape(), indent=2, ensure_ascii=False))
