# chejov

[![probas](https://github.com/igarbayo/chejov/actions/workflows/probas.yml/badge.svg)](https://github.com/igarbayo/chejov/actions/workflows/probas.yml)
[![licencia: AGPL-3.0-or-later](https://img.shields.io/badge/licencia-AGPL--3.0--or--later-blue)](LICENSE)

<!-- Insignias que piden registrar antes el proyecto, que tiene que ser público:
     REUSE https://api.reuse.software/ · OpenSSF Best Practices https://www.bestpractices.dev/ · Scorecard https://scorecard.dev/ -->

> Si en el primer acto cuelgas una pistola en la pared, en el siguiente tiene que dispararse.

chejov revisa eso mismo en un texto académico. Encuentra él solo los conceptos y las afirmaciones, y señala:

- lo que se usa antes de presentarse, y lo que se presenta y no vuelve a salir;
- las afirmaciones que no se apoyan en nada: ni una cita, ni una tabla, ni una figura, ni una cuenta.

Funciona como un compilador: con el mismo texto da siempre el mismo resultado, y cada aviso dice la línea y el motivo. Lee gallego, castellano e inglés, en LaTeX, Word, Markdown, HTML, PDF o texto. No usa IA, salvo que se la pidas.

## Un ejemplo

```markdown
El bagging reduce la varianza de los árboles.

Se llama *bagging* a promediar muchos árboles entrenados con muestras distintas (Breiman, 1996).

El bagging necesita más memoria que un solo árbol (Hastie, 2009).
```

La primera frase usa «bagging» antes de explicarlo, y además afirma algo sin decir de dónde sale. Con `--todo`, chejov contesta esto, entre otras cosas:

```
error[CH01]: se usa antes de presentarse: bagging
 --> ejemplo.tex:3
  |
3 | El bagging reduce la varianza de los árboles.
  |    ^^^^^^^ se usa aquí
 --> ejemplo.tex:5
  |
5 | Se llama \emph{bagging} a promediar muchos árboles entrenados con muestras distintas (Breiman, 1996)…
  |                ^^^^^^^ se presenta aquí: destacado
   = ayuda: Preséntalo antes, o remite con \ref a la sección donde se presenta.

aviso[CH06]: afirmaciones sin nada detrás: El bagging reduce la varianza de los árboles.
```

## Empezar

Hace falta Python 3.12, y nada más si el texto está en LaTeX o en `.txt`. Para Word, Markdown y HTML, también [pandoc](https://pandoc.org/installing.html); para PDF, `pdftotext`, que viene con Poppler, MiKTeX o Git para Windows.

```
git clone https://github.com/igarbayo/chejov
cd chejov
py -3 -m chejov.diccionario          # una vez: descarga los diccionarios, con versión y SHA-256 fijos
py -3 -m chejov.revisar tesis.docx
```

En Linux, `python3` en lugar de `py -3`. El informe queda en `tesis-chejov/informe.html`: qué falla, el recorrido de cada concepto por el texto y el camino de cada afirmación hasta su prueba.

## Cómo funciona

```mermaid
flowchart LR
    texto([Tu texto]) --> leer[Leer]
    leer --> detectar[Detectar conceptos<br/>y afirmaciones]
    detectar --> comprobar[Comprobar<br/>las reglas]
    comprobar --> informe([Informe])
    comprobar --> certificado([Certificado])
    certificado --> verificar[Verificador<br/>independiente]
    lean[Núcleo demostrado<br/>en Lean] -. contrasta .-> comprobar
```

1. **Leer.** Mira todo lo que ve el lector, también las tablas, las fórmulas, los pies y el texto de los dibujos.
2. **Detectar.** Un concepto lo es porque el texto lo presenta («se llama X») o porque sale mucho más que en la lengua general. Una afirmación es una frase que dice cómo es algo.
3. **Comprobar.** Aplica las reglas de la tabla de abajo. Que esa comprobación es exacta está demostrado en Lean, y `chejov.nucleo` contrasta los dos resultados.
4. **Verificar.** Otro programa, que no comparte código con el primero, repasa el certificado contra el texto.

La [especificación](SPEC.md) tiene las definiciones exactas, qué se garantiza y qué no.

| Código | Qué señala | Bloquea |
|---|---|---|
| CH01 | Se usa antes de presentarse | sí, salvo en los símbolos |
| CH02 | Se usa y no se presenta | no |
| CH03 | Se presenta y no se retoma | no |
| CH04 | No lleva a ninguna de las partes que marcas como finales | no |
| CH05 | Aparece por primera vez en las conclusiones | no |
| CH06 | Afirmación sin nada detrás | no |
| CH07 | Afirmación con un apoyo flojo | no |
| CH08 | Está en tu lista de conceptos, pero no en el texto | no |
| CH09 | Palabra sin clasificar (solo con `--estricto`) | sí |
| CH10 | Excepción que ya no hace falta | sí |
| CH11 | La segunda opinión no está de acuerdo (solo con `--opinion`) | no |

El programa sale con 0 si va bien, con 1 si algo bloquea y con 2 si no puede leer algo.

### Lo que no sabe

- Si la explicación de un concepto es buena, o si la cita demuestra de verdad lo que se afirma. Solo dice si están y dónde.
- Acertar siempre qué es un concepto o una afirmación: es un criterio, no un teorema. En 600 frases etiquetadas aparte, acierta en 489 si afirman algo o no.
- Distinguir títulos, tablas y fórmulas en un PDF. Si tienes el LaTeX o el Word, usa ese.

## Más usos

**Una segunda opinión.** Un modelo de lenguaje que se ejecuta en tu ordenador marca las frases en las que no está de acuerdo con las reglas. No cambia nada más del resultado ni manda el texto a ningún sitio.

```
pip install torch transformers
py -3 -m chejov.opinion              # una vez: descarga el modelo (1,1 GB)
py -3 -m chejov.revisar tesis.docx --opinion
```

**Un LaTeX con sus propias reglas, o con R dentro.** Se describe en un `doc.toml` y se va paso a paso:

```
py -3 -m chejov.tecer doc.toml       # solo con R: deja en tecido/ el texto con sus cifras, tablas y figuras
py -3 -m chejov.clasificar doc.toml  # opcional: página local para corregir lo detectado
py -3 -m chejov.comprobar doc.toml --informe informe.html --certificado cert.json
py -3 -m chejov.verificar doc.toml cert.json
py -3 -m chejov.nucleo doc.toml --lean ruta/a/lean   # opcional: contrasta con Lean 4.37.1
```

Con `--estricto`, `comprobar` no detecta nada solo y exige que todo esté clasificado a mano.

**Ver qué detecta, sin comprobar nada:**

```
py -3 -m chejov.lista cap1.tex cap2.tex --salida local/doc   # palabras y expresiones, con lo descartado
py -3 -m chejov.simbolos cap1.tex cap2.tex                   # símbolos de las fórmulas
```

## Configuración

`doc.toml`, con las rutas relativas a él y los ficheros en orden de lectura. Solo `ficheros` es obligatorio.

```toml
ficheros = ["cap1/capitulo.tex", "cap2/capitulo.tex"]
idioma = "gl"                         # gl, es o en; si falta, se reconoce
raices = ["cap2/capitulo.tex"]        # a dónde tiene que llevar todo (fichero o \label de sección)
conclusiones = ["sec:conclusions"]    # aquí no se presenta nada nuevo

[tecido]                              # capítulos con knitr; hacen falta Rscript y pdftotext
depende = ["../Scripts/calculos.R"]   # si cambian, pide volver a tejer

[[fuera]]                             # tramo que no se lee; sale en el informe
fichero = "cap1/capitulo.tex"
desde = "cita literal y única"
hasta = "otra cita literal y única"
motivo = "portada"

[[regla]]                             # lo presentado en un sitio se usa en otro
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

## Dónde se ha probado

| Sistema | Python | Cómo |
|---|---|---|
| Ubuntu 24.04 | 3.12 | en cada pull request: pruebas y demostraciones de Lean |
| Windows 11 | 3.12 | a mano, con 73 documentos reales |
| macOS | | sin probar |

## Si algo falla

| Mensaje | Qué hacer |
|---|---|
| `falta el diccionario` | `py -3 -m chejov.diccionario` |
| `hace falta pandoc` o `hace falta pdftotext` | Instálalo y abre otra terminal |
| `no sé en qué lengua está` | Añade `--idioma gl`, `es` o `en` |
| `$ sin pareja en la línea…` | Falta cerrar una fórmula en esa línea |
| `la segunda opinión necesita…` | Ejecuta los dos comandos que dice el mensaje |
| `EL VERIFICADOR NO ESTÁ DE ACUERDO` | Es un fallo de chejov: abre un issue |

Las dudas y los fallos, en los [issues](https://github.com/igarbayo/chejov/issues), con el mensaje completo y, si puede ser, un trozo de texto que lo repita. Para pasar las pruebas: `py -3 -m unittest discover -s tests -t .`

## Licencia

[AGPL-3.0-or-later](LICENSE), © 2026 Ignacio Garbayo Fernández, sin garantías. Puedes usarlo, cambiarlo y compartirlo; si distribuyes una versión modificada o la ofreces por internet, tienes que publicar su código. Tus textos y los informes que saques son tuyos.

Las tablas de `datos/referencia/` salen de la Wikipedia y van con [CC BY-SA 4.0](LICENSES/CC-BY-SA-4.0.txt). Los diccionarios de [FreeLing](https://github.com/TALP-UPC/FreeLing) y el modelo se descargan aparte, cada uno con su licencia. El detalle está en [docs/COMPONENTS_LICENSE.md](docs/COMPONENTS_LICENSE.md).
