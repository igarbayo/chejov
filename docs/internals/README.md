# How chejov works inside

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../parts-dark.svg">
    <img alt="The parts of chejov and how they connect: reading, words and formulas, concepts and claims, rules, certificate, and then the report, Lean and the verifier." src="../parts-light.svg" width="850">
  </picture>
</p>

Solid boxes always run, except Lean, which has its own command. Outlined boxes are what chejov takes from others, and dotted ones are optional. The red line is the important one: the verifier reads the text (already converted, if it was a Word file or a PDF) with a reader of its own, and only takes the certificate to check it.

One page per part, in the order the text goes through them. Each page says what the part receives, what it gives back, how the code does it, why, and where it falls short.

| Page | What it explains | Files |
|---|---|---|
| [1. Reading](1-reading.md) | From a Word file or a PDF to text whose positions never move; formulas | `review.py`, `recognize.py`, `symbols.py`, `document.py` |
| [2. Words](2-words.md) | The language processing: dictionaries, word classes, lemmas, phrases, sentences | `recognize.py`, `dictionary.py`, `language.py` |
| [3. Concepts](3-concepts.md) | How it decides that something is a concept, and finds every use | `detect.py`, `reference.py`, `concepts.py` |
| [4. Claims](4-claims.md) | How it decides that a sentence claims something, and what supports it | `claims.py` |
| [5. Rules](5-rules.md) | CH01 to CH11, the certificate, the messages and the report | `check.py`, `messages.py`, `report.py` |
| [6. Lean](6-lean.md) | What is proved, how, and what is not | `core/Chejov.lean`, `core.py` |
| [7. The model](7-model.md) | The optional second opinion: what it computes and how it was trained | `opinion.py`, `train.py` |
| [8. Checking the checker](8-checking.md) | The independent verifier, the tests, CI and the measurements | `verify.py`, `tests/` |
| [9. Tools around it](9-tools.md) | R inside the text, the page to classify, and the listings | `weave.py`, `classify.py`, `listing.py` |

The reasons behind the big choices are in the [decision records](../decisions/README.md). The exact definitions are in the [specification](../../SPEC.md).

## The example used in these pages

Every number and every list in these pages that mentions "the example" comes from running chejov on this file:

```latex
\section{Trees}\label{sec:trees}
Bagging reduces the variance of the trees.

Averaging many trees trained on different samples is called \emph{bagging} \cite{breiman}. Let $B$ be the number of samples. Therefore the error drops when $B$ grows.

\section{Results}\label{sec:results}
We use bagging with $B = 500$ trees. Table~\ref{tab:error} shows that the error is 0.21.
\begin{table}\begin{tabular}{lr} Error & 0.21 \end{tabular}\caption{Error of bagging.}\label{tab:error}\end{table}
```

with this `doc.toml`:

```toml
files = ["example.tex"]
roots = ["sec:results"]
```

It gives one error and two warnings:

- CH01: "bagging" is used in the second line and introduced in the fourth.
- CH06: "Bagging reduces the variance of the trees" has nothing behind it.
- CH07: "Therefore the error drops when $B$ grows" only has a citation nearby.

## What goes from one part to the next

```
file ──review──▶ simple LaTeX ──read_latex──▶ same text, with the rest hidden
     ──tokens──▶ words with a class ──phrases──▶ phrases
     ──detect──▶ concepts, each with its evidence ──occurrences──▶ all their uses
     ──sentences──▶ claims and other sentences, each with its support
     ──analyse──▶ certificate (JSON) ──▶ console, HTML report, verifier and Lean
```

Two rules hold all the way through:

- **A position means the same everywhere.** It is always an offset in the original text of one file. That is why any result can be quoted, underlined and checked by another program.
- **Reading ends before anything is decided.** `Document` and `File` are complete before looking for concepts or claims, and the later steps only read them.
