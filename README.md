# chejov

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/cover-dark.svg">
  <img alt="The word bagging is used in one sentence and only introduced in the next one." src="docs/cover-light.svg">
</picture>

[![tests](https://github.com/igarbayo/chejov/actions/workflows/probas.yml/badge.svg)](https://github.com/igarbayo/chejov/actions/workflows/probas.yml)
[![license: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)

<!-- These badges need the project to be public and registered first:
     REUSE https://api.reuse.software/ · OpenSSF Best Practices https://www.bestpractices.dev/ · Scorecard https://scorecard.dev/ -->

> If there is a gun on the wall in the first act, it has to go off in the next one.

chejov checks Chekhov's rule on academic writing. It finds the concepts and the claims by itself, and points out:

- what is used before it is introduced, and what is introduced and never comes back;
- the claims with nothing behind them: no citation, no table, no figure, no calculation.

It works like a compiler: the same text always gives the same result, and every warning has a line and a reason. It reads English, Spanish and Galician, in LaTeX, Word, Markdown, HTML, PDF or plain text. It uses no AI unless you ask for it.

## An example

```markdown
Bagging reduces the variance of the trees.

Averaging many trees trained on different samples is called *bagging* (Breiman, 1996).

Bagging needs more memory than a single tree (Hastie, 2009).
```

The first sentence uses "bagging" before explaining it, and claims something without saying where it comes from. With `--todo`, chejov catches both. This is part of its output:

```
error[CH01]: se usa antes de presentarse: bagging
 --> example.tex:3
  |
3 | Bagging reduces the variance of the trees.
  | ^^^^^^^ se usa aquí
 --> example.tex:5
  |
5 | …rees trained on different samples is called \emph{bagging} (Breiman, 1996).
  |                                                    ^^^^^^^ se presenta aquí: destacado

aviso[CH06]: afirmaciones sin nada detrás: Bagging reduces the variance of the trees.
```

The messages, the report and the command options are in Spanish for now, whatever the language of your text. The table of [codes](#codes) says what each one means.

## Quick start

You need Python 3.12, and nothing else for LaTeX or `.txt` files. Word, Markdown and HTML also need [pandoc](https://pandoc.org/installing.html). PDF needs `pdftotext`, which comes with Poppler, MiKTeX or Git for Windows.

```
git clone https://github.com/igarbayo/chejov
cd chejov
py -3 -m chejov.diccionario          # once: downloads the dictionaries, with fixed version and SHA-256
py -3 -m chejov.revisar thesis.docx
```

On Linux, use `python3` instead of `py -3`. The report is saved in `thesis-chejov/informe.html`: what fails, the path of each concept through the text, and the path from each claim to its evidence.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/steps-dark.svg">
  <img alt="Four steps: read, find, check and verify." src="docs/steps-light.svg">
</picture>

1. **Read.** It looks at everything the reader sees, including tables, formulas, captions and the text inside drawings.
2. **Find.** Something is a concept because the text introduces it ("is called X"), or because it shows up far more often than in everyday language. A claim is a sentence that says how something is.
3. **Check.** It applies the rules below. The core of that check is proved exact in Lean, and `chejov.nucleo` compares both results on your text.
4. **Verify.** A second program, which shares no code with the first, goes over the certificate against the text.

The [specification](SPEC.md) (in Spanish) has the exact definitions, and what is guaranteed and what is not.

### Codes

| Code | What it means | Blocks |
|---|---|---|
| CH01 | Used before it is introduced | yes, except for symbols |
| CH02 | Used and never introduced | no |
| CH03 | Introduced and never used again | no |
| CH04 | Does not lead to any of the parts you marked as final | no |
| CH05 | Appears for the first time in the conclusions | no |
| CH06 | Claim with nothing behind it | no |
| CH07 | Claim with weak support | no |
| CH08 | In your list of concepts, but not in the text | no |
| CH09 | Word not classified (only with `--estricto`) | yes |
| CH10 | Exception that is no longer needed | yes |
| CH11 | The second opinion disagrees (only with `--opinion`) | no |

The exit code is 0 if all is well, 1 if something blocks and 2 if something cannot be read.

### What it cannot tell

- Whether an explanation is good, or whether a citation really proves the claim. It only says if they are there, and where.
- What a concept or a claim is, every single time. That is a judgement, not a theorem. On 600 labelled sentences, it is right on 489 about whether they claim something.
- Headings, tables and formulas in a PDF. If you have the LaTeX or the Word file, use that one.

## More uses

**A second opinion.** A language model that runs on your computer marks the sentences where it disagrees with the rules. It changes nothing else in the result, and your text never leaves your computer.

```
pip install torch transformers
py -3 -m chejov.opinion              # once: downloads the model (1.1 GB)
py -3 -m chejov.revisar thesis.docx --opinion
```

**A LaTeX project with its own rules, or with R inside.** Describe it in a `doc.toml` and go step by step:

```
py -3 -m chejov.tecer doc.toml       # only with R: writes the text with its numbers, tables and figures to tecido/
py -3 -m chejov.clasificar doc.toml  # optional: local page to correct what was found
py -3 -m chejov.comprobar doc.toml --informe report.html --certificado cert.json
py -3 -m chejov.verificar doc.toml cert.json
py -3 -m chejov.nucleo doc.toml --lean path/to/lean   # optional: compares with Lean 4.37.1
```

With `--estricto`, `comprobar` finds nothing by itself and needs everything classified by hand.

**See what it finds, without checking anything:**

```
py -3 -m chejov.lista ch1.tex ch2.tex --salida local/doc   # words and phrases, with what was left out
py -3 -m chejov.simbolos ch1.tex ch2.tex                   # symbols in the formulas
```

## Configuration

`doc.toml` has paths relative to itself, and the files in reading order. Only `ficheros` is required.

```toml
ficheros = ["ch1/chapter.tex", "ch2/chapter.tex"]
idioma = "en"                         # en, es or gl; detected if missing
raices = ["ch2/chapter.tex"]          # where everything has to lead (a file or the \label of a section)
conclusiones = ["sec:conclusions"]    # nothing new is introduced here

[tecido]                              # chapters with knitr; needs Rscript and pdftotext
depende = ["../Scripts/analysis.R"]   # if these change, it asks you to run tecer again

[[fuera]]                             # a part that is not read; the report says so
fichero = "ch1/chapter.tex"
desde = "literal text that appears only once"
hasta = "another literal text that appears only once"
motivo = "cover page"

[[regla]]                             # what is introduced in one place is used in another
id = "1-2"
presentado_en = ["ch1/chapter.tex"]
usado_en = ["ch2/chapter.tex"]
nivel = "avisa"                       # warns; "bloquea" blocks

[[fundada]]                           # a claim that needs no support; stops if it already has some
cita = "literal text found only in that claim"
motivo = "common knowledge"

[[excepcion]]                         # blocks once it is no longer needed
regla = "retomar"
concepto = "bagging"
motivo = "only mentioned as background"
```

## Where it has been tested

| System | Python | How |
|---|---|---|
| Ubuntu 24.04 | 3.12 | on every pull request: tests and Lean proofs |
| Windows 11 | 3.12 | by hand, on 73 real documents |
| macOS | | not tested |

## Troubleshooting

| Message | What to do |
|---|---|
| `falta el diccionario` | The dictionary is missing: run `py -3 -m chejov.diccionario` |
| `hace falta pandoc`, `hace falta pdftotext` | Install that program and open a new terminal |
| `no sé en qué lengua está` | It cannot tell the language: add `--idioma en`, `es` or `gl` |
| `$ sin pareja en la línea…` | A formula is not closed on that line |
| `la segunda opinión necesita…` | Run the two commands in the message |
| `EL VERIFICADOR NO ESTÁ DE ACUERDO` | This is a bug in chejov: please open an issue |

Questions and bugs go to the [issues](https://github.com/igarbayo/chejov/issues), with the full message and, if you can, a bit of text that reproduces it. To run the tests: `py -3 -m unittest discover -s tests -t .`

## License

[AGPL-3.0](LICENSE) or later, © 2026 Ignacio Garbayo Fernández, with no warranty. You can use it, change it and share it. If you distribute a modified version, or offer one over the internet, you have to publish its code. Your texts and the reports you get are yours.

The tables in `datos/referencia/` come from Wikipedia and are under [CC BY-SA 4.0](LICENSES/CC-BY-SA-4.0.txt). The [FreeLing](https://github.com/TALP-UPC/FreeLing) dictionaries and the model are downloaded separately, each with its own license. See [docs/COMPONENTS_LICENSE.md](docs/COMPONENTS_LICENSE.md) for the details.
