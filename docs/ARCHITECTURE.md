# How the code is organised

The exact rules are in the [specification](../SPEC.md). This page is the map: where each thing lives and how the text goes from one file to the next. [How it works inside](internals/README.md) explains each part in depth (language processing, concepts, claims, rules, Lean, the model), and the [decision records](decisions/README.md) say why it is done that way.

## The path of a text

`review.py` runs everything with one command. These are the steps, and the file that does each one:

1. `review.py` turns Word, Markdown, HTML, PDF or plain text into simple LaTeX (with `latex.lua` as a pandoc filter), and writes the `doc.toml`.
2. `recognize.py` hides what the reader does not see, without moving any position, and sorts the words into classes. `symbols.py` does the same with the formulas.
3. `document.py` keeps the result: words, phrases, formulas, headings, paragraphs and sentences of each file, always as positions in the original text.
4. `detect.py` decides what is a concept, and `concepts.py` finds all its occurrences.
5. `claims.py` classifies each sentence and looks for what supports it.
6. `check.py` applies the rules and builds the certificate, a JSON file with everything that was found.
7. `messages.py` and `report.py` show it, in the console and as a web page.
8. `verify.py` goes over the certificate against the text. It imports nothing from the other files, on purpose.

## All the files

| File | What it does | Command |
|---|---|---|
| `review.py` | everything, for any document | yes |
| `check.py` | the rules, for a project with its own `doc.toml` | yes |
| `verify.py` | the independent verifier | yes |
| `core.py` | sends the data to Lean and compares the verdicts | yes |
| `weave.py` | runs the R code inside the LaTeX (knitr) | yes |
| `classify.py`, `classify.html` | local page to correct what was found | yes |
| `listing.py`, `symbols.py` | list words, phrases and symbols without checking anything | yes |
| `opinion.py` | the optional second opinion; as a command, downloads the model | yes |
| `dictionary.py` | loads the FreeLing dictionaries; as a command, downloads them | yes |
| `reference.py` | how common each word is in Wikipedia; as a command, rebuilds the table | yes |
| `train.py` | computes the weights of the second opinion | yes |
| `recognize.py`, `document.py`, `concepts.py`, `detect.py`, `claims.py`, `language.py`, `messages.py`, `report.py` | the steps above | no |

Outside `chejov/`:

- `core/Chejov.lean`: the definitions, the checker and the proofs.
- `data/`: checksums of the dictionaries, the Wikipedia table (`reference/`) and the weights of the second opinion.
- `tests/`: one file per part. The texts are in Galician, Spanish and English because those are the languages it reads.

## Languages

`language.py` has everything that depends on the language: small words, verbs that introduce a term, verbs that mark a step, and so on. The names are in English, and the patterns are in the language they describe. To add a language you need a new `Language` there, its dictionary in `dictionary.py`, its table in `data/reference/` and labelled sentences to measure it.

## Short names

Some names appear everywhere, so they are short:

- `doc`: the `Document`. `doc.fs` are its files, `doc.r` the recognizer and `doc.l` the language.
- `f`: a `File`. `f.tex` is the original text, and `f.text` the same text with everything that is not prose hidden. Both have the same length, so a position means the same in both.
- `(i, a, b)`: an occurrence. File number, start and end.
- `ap`: the occurrences of each concept.
- `r`: what a function is building and will return.

## Why the results can be trusted

- **Same input, same output.** Everything is sorted before it is written, and nothing depends on the time or the network. The only exception is the second opinion, which is off by default.
- **It stops instead of guessing.** Whatever cannot be read safely raises `InputError`, with the line.
- **Three independent checks.** The tests, the verifier and the core proved in Lean.
