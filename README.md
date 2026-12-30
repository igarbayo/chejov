# chejov

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/cover-dark.svg">
  <img alt="The word bagging is used in one sentence and only introduced in the next one." src="docs/cover-light.svg">
</picture>

[![tests](https://github.com/igarbayo/chejov/actions/workflows/tests.yml/badge.svg)](https://github.com/igarbayo/chejov/actions/workflows/tests.yml)
[![license: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)

<!-- These badges need the project to be public and registered first:
     REUSE https://api.reuse.software/ · OpenSSF Best Practices https://www.bestpractices.dev/ · Scorecard https://scorecard.dev/ -->

> If there is a gun on the wall in the first act, it has to go off in the next one.

chejov checks Chekhov's rule on academic writing. It finds the concepts and the claims by itself, and points out:

- what is used before it is introduced, and what is introduced and never comes back;
- the claims with nothing behind them: no citation, no table, no figure, no calculation.

It works like a compiler: the same text always gives the same result, and every warning has a line and a reason. It reads English, Spanish and Galician, in LaTeX, Word, Markdown, HTML, PDF or plain text. It uses no AI unless you ask for it.

https://github.com/user-attachments/assets/25a2fdf4-84b5-4c66-9a48-81179b19e048

## An example

Save this as `example.md`:

```markdown
Bagging reduces the variance of the trees.

Averaging many trees trained on different samples is called *bagging* (Breiman, 1996).

Bagging needs more memory than a single tree (Hastie, 2009).
```

The first sentence uses "bagging" before explaining it, and claims something without saying where it comes from. chejov catches both. After the [quick start](#quick-start), try it with:

```
py -3 -m chejov.review example.md --all
```

This is part of its output:

```
error[CH01]: used before it is introduced: bagging
 --> example.tex:1
  |
1 | Bagging reduces the variance of the trees.
  | ^^^^^^^ used here
 --> example.tex:3
  |
3 | …rees trained on different samples is called \emph{bagging} (Breiman, 1996).
  |                                                    ^^^^^^^ introduced here: highlighted

warning[CH06]: claims with nothing behind them: Bagging reduces the variance of the trees.
```

The table of [codes](#codes) says what each one means.

## Quick start

You need Python 3.12, and nothing else for LaTeX or `.txt` files. Word, Markdown and HTML also need [pandoc](https://pandoc.org/installing.html). PDF needs `pdftotext`, which comes with Poppler, MiKTeX or Git for Windows.

```
git clone https://github.com/igarbayo/chejov
cd chejov
py -3 -m chejov.dictionary          # once: downloads the dictionaries, with fixed version and SHA-256
py -3 -m chejov.review thesis.docx
```

On Linux, use `python3` instead of `py -3`. The report is saved in `thesis-chejov/report.html`: what fails, the path of each concept through the text, and the path from each claim to its evidence. This is part of the one for the example:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/report-dark.png">
  <img alt="The report says that bagging is used before it is introduced, quotes both sentences with their lines, lists a claim with nothing behind it and draws the path of the concept through the text." src="docs/report-light.png">
</picture>

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/steps-dark.svg">
  <img alt="Four steps: read, find, check and verify." src="docs/steps-light.svg">
</picture>

1. **Read.** It looks at everything the reader sees, including tables, formulas, captions and the text inside drawings.
2. **Find.** Something is a concept because the text introduces it ("is called X"), or because it shows up far more often than in everyday language. A claim is a sentence that says how something is.
3. **Check.** It applies the rules below. The core of that check is proved exact in Lean, and `chejov.core` compares both results on your text.
4. **Verify.** A second program, which shares no code with the first, goes over the certificate against the text.

The [specification](SPEC.md) has the exact definitions, and what is guaranteed and what is not. [How it works inside](docs/internals/README.md) explains each part and its code, and the [decision records](docs/decisions/README.md) say why it was done that way.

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
| CH09 | Word not classified (only with `--strict`) | yes |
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
py -3 -m chejov.review thesis.docx --opinion
```

**A LaTeX project with its own rules, or with R inside.** Describe it in a `doc.toml` and go step by step:

```
py -3 -m chejov.weave doc.toml       # only with R: writes the text with its numbers, tables and figures to woven/
py -3 -m chejov.classify doc.toml    # optional: local page to correct what was found
py -3 -m chejov.check doc.toml --report report.html --certificate cert.json
py -3 -m chejov.verify doc.toml cert.json
py -3 -m chejov.core doc.toml --lean path/to/lean     # optional: compares with Lean 4.37.1
```

With `--strict`, `check` finds nothing by itself and needs everything classified by hand.

**See what it finds, without checking anything:**

```
py -3 -m chejov.listing ch1.tex ch2.tex --output local/doc   # words and phrases, with what was left out
py -3 -m chejov.symbols ch1.tex ch2.tex                      # symbols in the formulas
```

## Configuration

`doc.toml` has paths relative to itself, and the files in reading order. Only `files` is required.

```toml
files = ["ch1/chapter.tex", "ch2/chapter.tex"]
language = "en"                       # en, es or gl; detected if missing
roots = ["ch2/chapter.tex"]           # where everything has to lead (a file or the \label of a section)
conclusions = ["sec:conclusions"]     # nothing new is introduced here

[woven]                               # chapters with knitr; needs Rscript and pdftotext
depends = ["../Scripts/analysis.R"]   # if these change, it asks you to run weave again

[[skip]]                              # a part that is not read; the report says so
file = "ch1/chapter.tex"
from = "literal text that appears only once"
to = "another literal text that appears only once"
reason = "cover page"

[[rule]]                              # what is introduced in one place is used in another
id = "1-2"
introduced_in = ["ch1/chapter.tex"]
used_in = ["ch2/chapter.tex"]
level = "warn"                        # or "block"

[[supported]]                         # a claim that needs no support; stops if it already has some
quote = "literal text found only in that claim"
reason = "common knowledge"

[[exception]]                         # blocks once it is no longer needed
rule = "not-reused"
concept = "bagging"
reason = "only mentioned as background"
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
| `the dictionary is missing` | Run `py -3 -m chejov.dictionary` |
| `pandoc is needed`, `pdftotext is needed` | Install that program and open a new terminal |
| `cannot tell the language` | Add `--language en`, `es` or `gl` |
| `unmatched $ on line…` | A formula is not closed on that line |
| `the second opinion needs…` | Run the two commands in the message |
| `THE VERIFIER DISAGREES` | This is a bug in chejov: please open an issue |

Questions and bugs go to the [issues](https://github.com/igarbayo/chejov/issues), with the full message and, if you can, a bit of text that reproduces it. To change something, start with [how the code is organised](docs/ARCHITECTURE.md) and [CONTRIBUTING](CONTRIBUTING.md).

## License

[AGPL-3.0](LICENSE) or later, © 2026 Ignacio Garbayo Fernández, with no warranty. You can use it, change it and share it. If you distribute a modified version, or offer one over the internet, you have to publish its code. Your texts and the reports you get are yours.

The tables in `data/reference/` come from Wikipedia and are under [CC BY-SA 4.0](LICENSES/CC-BY-SA-4.0.txt). The [FreeLing](https://github.com/TALP-UPC/FreeLing) dictionaries and the model are downloaded separately, each with its own license. See [docs/COMPONENTS_LICENSE.md](docs/COMPONENTS_LICENSE.md) for the details.
