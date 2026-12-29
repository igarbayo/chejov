# chejov

Comprueba, en un texto en gallego, castellano o inglés, que cada concepto y cada símbolo se presenta antes de usarse y se retoma después (la pistola de Chéjov), y que cada afirmación se apoya en algo que se puede señalar. Encuentra los conceptos él solo y enseña por qué lo son. Sin IA al ejecutarse, salvo que la pidas con `--opinion`: mismo texto y mismas decisiones, mismo resultado.

```
py -3 -m chejov.diccionario          # una vez: descarga los diccionarios, con commit y SHA-256 fijos
py -3 -m chejov.revisar tesis.docx   # LaTeX, Word, Markdown, HTML, PDF o texto. Deja el informe en tesis-chejov/
```

Word, Markdown y HTML necesitan pandoc; los PDF, pdftotext. Un PDF se lee peor: no distingue títulos, tablas ni fórmulas.

Paso a paso, para un LaTeX con sus propias reglas o con R dentro:

```
py -3 -m chejov.tecer doc.toml                       # solo con R: deja en tecido/ el texto con sus cifras, tablas y figuras
py -3 -m chejov.clasificar doc.toml                  # opcional: página local para corregir lo detectado; guarda en decisiones.json
py -3 -m chejov.comprobar doc.toml --informe informe.html --certificado cert.json
py -3 -m chejov.verificar doc.toml cert.json         # repasa el certificado sin usar el resto del programa
py -3 -m chejov.lista cap1.tex cap2.tex --salida local/doc   # lo mismo en tablas, con lo descartado
py -3 -m chejov.simbolos cap1.tex cap2.tex           # símbolos de las fórmulas (solo lista)
py -3 -m unittest discover -s tests -t .
```

El informe dice también de qué depende todo: qué afirmaciones se quedan sin nada si una cita, tabla o figura no vale.

Con `--opinion`, en `revisar` y en `comprobar`, un modelo de lenguaje que se ejecuta en tu ordenador da una segunda opinión: marca con `CH11` las frases en las que no está de acuerdo con las reglas sobre si afirman algo. No cambia nada más del resultado. Está apagado por defecto y es lo único que necesita algo más que Python:

```
pip install torch transformers
py -3 -m chejov.opinion              # una vez: descarga el modelo (1,1 GB), con commit y SHA-256 fijos
```

Con `--estricto`, `comprobar` no detecta nada solo y exige que todo esté clasificado a mano.

Los fallos salen como en un compilador, con su código (`CH01`…), la frase subrayada y qué hacer. `--todo` enseña también cada aviso.

`comprobar` sale con 0 si va bien, 1 si hay fallos que bloquean y 2 si algo no se puede leer.

`doc.toml`, con las rutas relativas a él y en orden de lectura:

```toml
ficheros = ["cap1/capitulo.tex", "cap2/capitulo.tex"]
idioma = "gl"                         # opcional: gl, es o en; si falta, se reconoce
raices = ["cap2/capitulo.tex"]        # opcional: a dónde tiene que llevar todo (fichero o \label de sección)
conclusiones = ["sec:conclusions"]    # opcional: aquí no se presenta nada nuevo

[tecido]                              # opcional: capítulos con knitr. Hacen falta Rscript y pdftotext
depende = ["../Scripts/calculos.R"]   # si cambian, pide volver a tejer

[[fuera]]                             # opcional: tramo que no se lee; sale en el informe
fichero = "cap1/capitulo.tex"
desde = "cita literal y única"
hasta = "otra cita literal y única"
motivo = "portada"

[[regla]]                             # opcional: lo presentado en un sitio se usa en otro
id = "1-2"
presentado_en = ["cap1/capitulo.tex"]
usado_en = ["cap2/capitulo.tex"]
nivel = "avisa"                       # o "bloquea"

[[fundada]]                           # una afirmación que no necesita apoyo; si ya lo tiene, para
cita = "trozo literal que solo está en esa afirmación"
motivo = "es de dominio público"

[[excepcion]]                         # si deja de hacer falta, bloquea
regla = "retomar"
concepto = "bagging"
motivo = "solo se menciona como antecedente"
```

Python 3.12, sin dependencias de Python (menos para `--opinion`). Los diccionarios son los de [FreeLing](https://github.com/TALP-UPC/FreeLing); no se distribuyen aquí (`datos/gl/`, `datos/es/` y `datos/en/` están en `.gitignore`). `datos/referencia/` dice en cuántos artículos de la Wikipedia sale cada palabra (recuento propio de una parte de cada volcado; texto original CC BY-SA 4.0).

## Núcleo en Lean

`nucleo/Chejov.lean` define las propiedades de orden, seguimiento y alcance, las comprueba y demuestra que la comprobación es exacta (sin `sorry`). También demuestra que la búsqueda de apariciones no se deja ninguna ni inventa ninguna. `py -3 -m chejov.nucleo doc.toml --lean ruta/a/lean` mira que las apariciones, los veredictos y las afirmaciones fundadas del programa coincidan. Quedan fuera de la demostración la lectura del texto, la traducción de los datos, y qué se toma por concepto o por afirmación. Probado con Lean 4.37.1.
