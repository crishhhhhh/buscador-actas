# Buscador de Actas

Este programa descarga las actas en PDF que están publicadas en la
página de la Facultad Interdisciplinaria de Ingeniería, les saca el
texto, lo guarda en un índice y después permite buscar dentro de
ellas desde una página web. La idea es encontrar información aunque
la búsqueda tenga un error chico de escritura, por ejemplo si se
escribe sin acento.

Fuente inicial: https://fi-ing.unison.mx/actas/

Integrante: Cristhian Osiel Haro Galaviz

## Cómo funciona

```
urls.json -> descarga de PDFs -> indexación -> búsqueda en Flask
             data/pdfs/           data/index.db
             data/registry.json
```

## Instalación y ejecución

Todo esto se hace en PowerShell, en Windows. En cmd los comandos
no son los mismos, por eso aquí uso PowerShell.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

Después se abre http://127.0.0.1:5000 en el navegador.

Por línea de comandos también se puede hacer todo, siempre en
PowerShell y con `.venv\Scripts\python.exe` al inicio:

```powershell
.venv\Scripts\python.exe scraper.py
.venv\Scripts\python.exe indexer.py
```

En Linux o Mac los comandos son los de siempre: `python -m venv
.venv`, `source .venv/bin/activate`, `pip install -r
requirements.txt` y `python app.py`.

## Agregar nuevas URLs

No hay que modificar el código. Hay tres formas:

1. En la página web, en "Agregar una nueva URL para escanear".
2. Con `.venv\Scripts\python.exe scraper.py add-url https://ejemplo.com/actas/`
3. Editando el archivo `urls.json`, que es una lista de direcciones
   y se guarda entre ejecuciones.

Después hay que presionar "Recopilar e indexar" para que se
descarguen e indexen los documentos nuevos.

Para quitar una URL de la lista, en la página web cada URL
registrada tiene su botón "Eliminar", incluida la URL inicial
(https://fi-ing.unison.mx/actas/). También se puede borrar
a mano editando `urls.json`. Quitar la URL solo evita que se
vuelva a escanear esa página: los PDFs que ya se bajaron de
ahí no se borran solos, y si borras la inicial se puede volver
a agregar con el formulario de arriba.

## Descargar, indexar, actualizar y buscar

- Descargar: botón "Recopilar e indexar" o `.venv\Scripts\python.exe scraper.py`.
- Indexar: se hace junto con la recopilación, o con
  `.venv\Scripts\python.exe indexer.py`.
- Actualizar: volver a recopilar, solo baja lo que no se tenía.
- Buscar: escribir en el campo de búsqueda de la página web.

Al presionar "Recopilar e indexar" la página no muestra porcentaje,
el avance se ve en la terminal de PowerShell (cada página visitada
y cada PDF descargado). Hay que esperar a que termine antes de
buscar, porque si no los resultados salen incompletos. El botón
se desactiva mientras recopila, para no iniciar la recopilación
varias veces si se le da varios clics.

## Dónde se guarda todo

- `urls.json`: las URLs que se van a escanear.
- `data/pdfs/`: los PDFs descargados.
- `data/registry.json`: por cada documento guarda su URL original,
  el texto del enlace con el que aparece publicado, su archivo
  local, su hash SHA-256, su tamaño y la fecha de descarga.
- `data/index.db`: base SQLite con dos tablas, `documents` (un
  registro por PDF) y `chunks` (fragmentos del texto, con el texto
  original y una versión normalizada para comparar).
- `data/last_scrape.json`: reporte de la última recopilación.

Para no descargar duplicados, antes de bajar un PDF se revisa el
registro: si la URL ya está, el archivo existe y el hash coincide,
no se vuelve a descargar. Si el archivo se borró del disco, se
vuelve a bajar. La indexación hace lo mismo con el hash.

Si dos PDFs distintos tienen el mismo nombre de archivo, el
segundo se guarda como `acta_1.pdf`, `acta_2.pdf`, etc., para no
sobrescribir el primero.

## Cómo se calcula la similitud

Uso la distancia de Levenshtein, con la librería
`python-Levenshtein`. Si no está instalada, el programa usa una
versión propia en Python puro, por si no está la librería.

Lo que hago es:

1. Paso la consulta y cada fragmento a minúsculas y sin acentos
   para comparar. En los resultados se muestra el texto original.
2. Por cada palabra de la consulta busco la palabra más parecida
   dentro del fragmento y saco su similitud Levenshtein (0 a 100).
   La puntuación del fragmento es el promedio de sus palabras.
3. Si la consulta completa aparece tal cual en el fragmento,
   como palabra completa y no dentro de otra, le sumo 15 puntos,
   con máximo 100. Si no, "hola" sumaría puntos por "holanda".
4. Descarto los fragmentos con menos de 80 puntos, porque son
   coincidencias muy débiles: con el umbral en 60 salían
   fragmentos que ni tenían la palabra, solo una parecida como
   "revisión" o "lesiones", y con "hola" salían más de 11,000
   resultados que no tenían nada que ver.
5. En palabras de 4 letras o menos solo vale la palabra exacta,
   porque una letra de diferencia ya es otra palabra: "hoa" se
   parece 85.7% a "hola" y no tiene nada que ver.
6. Ordeno los resultados de mayor a menor puntuación, y si hay
   empate, primero el que tenga más palabras coincidentes.

Por eso "sesion" encuentra "sesión" y "aprobacion" encuentra
"aprobación". Cada resultado muestra el nombre original del acta,
el fragmento con contexto, el enlace al PDF original y la
puntuación. Cuando el fragmento salió por una palabra parecida
y no por la exacta, abajo del fragmento dice por cuál fue, por
ejemplo "Coincidió por: cesion (83.3%)", para saber por qué
salió ese resultado. Si no hay coincidencias o la consulta está
vacía, la página lo dice. Las búsquedas solo usan el índice
guardado, no vuelven a hacer scraping.

El límite de resultados se cambia en la página, en el menú que
está junto al botón de buscar (20, 50, 100, 200, 500 o Todos).
Por defecto son 100. Si hay más resultados que el límite, la
página avisa cuántos son en total y que hay que subir el límite
para verlos. El límite también se puede cambiar en `config.py`, en
`MAX_RESULTS`, pero hay que reiniciar la aplicación para que
se aplique. La opción "Todos" muestra todos los que pasaron el
umbral, pero con palabras muy comunes como "sesion" son miles
de fragmentos y la página tarda en cargar, por eso conviene
buscar con 2 o 3 palabras.

## Límites del recorrido

La página de actas no tiene los PDFs directos, hay que pasar por
páginas intermedias y luego por las páginas de cada año, por eso
el recorrido llega hasta 3 niveles de profundidad, con un máximo
de 200 páginas y 500 PDFs por ejecución (se puede cambiar en
`config.py`). Solo se siguen enlaces del mismo sitio, y solo los
que tienen que ver con actas, acuerdos o historial (en la URL o
en el texto del enlace, por ejemplo "ACTAS 2022"). Sin ese filtro
el recorrido se iba por todo el sitio y bajaba PDFs que no son
actas, como organigramas, convocatorias e informes. Entre cada
solicitud hay una pausa de 1 segundo. Además, a las URLs se les
quita el fragmento (#new_tab y similares), para que el mismo PDF
no se registre dos veces con distinto fragmento. Mientras corre,
el programa va imprimiendo cada página visitada y cada PDF
descargado, para ver que está avanzando.

Ojo: el filtro de páginas solo no bastaba. Cada página del sitio
trae en el menú y en la barra lateral los mismos PDFs
(organigrama, manual, convocatorias, comunicados...), y se
bajaban todos aunque la página fuera de actas. Por eso también
se filtra cada PDF: solo se baja si en su URL o en el texto del
enlace dice acta o acuerdo, por ejemplo "Acta_436.pdf" o
"ACTA 75". Los enlaces de login (wp-login.php) tampoco se
siguen, aunque en su dirección aparezca la palabra actas.

Si un enlace falla o una descarga no se puede hacer, se anota en
el reporte y el programa sigue con los demás.

## Limitaciones

- Los PDFs escaneados, que son solo imagen y no tienen texto, no
  se pueden indexar con extracción de texto. Se reportan como
  "sin texto" y no salen en los resultados. El OCR quedó como
  mejora opcional, no lo implementé.
- Las consultas muy largas pueden puntuar bajo, conviene buscar
  con 2 o 3 palabras clave.
- El índice es una base SQLite local, no está pensado para muchos
  usuarios escribiendo al mismo tiempo.

## Extras

- Interfaz con Bootstrap 5, se adapta al celular, con la
  puntuación de similitud en cada resultado y las palabras
  buscadas resaltadas en el fragmento.
- Reporte de la última recopilación en `data/last_scrape.json`.

## Pruebas que hice

Probé todo el flujo con un sitio de prueba en mi computadora, con
la misma estructura que el real (página de actas, página
intermedia, página por año y PDFs), y con actas de ejemplo que
hice yo para la prueba. Ahí comprobé que la segunda recopilación
no descarga nada de nuevo, que dos archivos con el mismo nombre
no se sobrescriben, que un enlace roto no detiene el proceso y
que las búsquedas exactas y aproximadas devuelven lo que deben.
También probé que el filtro de actas funciona: en el sitio de
prueba puse una sección de formatos con su propio PDF, y el
programa no la visitó ni bajó ese PDF, solo visitó 3 páginas y
bajó las 2 actas.

En la primera corrida real en mi computadora el filtro todavía
no estaba, y el programa visitó 200 páginas, encontró 5839 PDFs
y bajó 500 (el tope), la mayoría ajenos a las actas. Con el
filtro de páginas bajó a 78 visitadas y 2415 encontrados, pero
seguían entrando el organigrama, el manual y las convocatorias,
porque están en la barra lateral de todas las páginas. Por eso
agregué también el filtro por PDF, y hay que borrar esos
archivos antes de volver a correrlo (ver abajo). Esos PDFs de
prueba no están en el repositorio.

Con el filtro por PDF ya corregido, la corrida real quedó así:
60 páginas visitadas, 801 PDFs encontrados, 455 descargados,
45 que ya existían y 0 errores, y todos son actas o acuerdos.
Después el indexador marcó 455 indexados y 0 errores, con 54
sin texto extraíble (la mayoría actas escaneadas de 2023 a 2026),
y la segunda vez que lo corrí salió 0 indexados y 455 ya
indexados, o sea que no duplica. En la página probé "sesión
ordinaria" y "sesion ordinaria" (20 resultados al 100% en esas
dos, con el límite de 20 que había entonces), "aprobacion" sin
acento, una búsqueda que no existe y una vacía, y cerré y volví
a abrir la aplicación y los resultados siguieron ahí. La palabra
"aprobacion" es muy común, sale en el orden del día de casi
todas las actas, por eso con el límite en "Todos" son miles de
fragmentos.

Si ya se descargaron PDFs que no son actas, hay que limpiar
antes de volver a correr el programa corregido: borrar todos
los archivos de `data/pdfs/`, y borrar `data/registry.json`,
`data/index.db` y `data/last_scrape.json`. Después se corre
`.venv\Scripts\python.exe scraper.py` y luego
`.venv\Scripts\python.exe indexer.py` desde cero.
