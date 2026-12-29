# 1. Reading

**Receives:** one or more files. **Gives back:** a `Document`, with the text, the formulas and the structure of each file.

## Turning anything into simple LaTeX

`review.py` accepts several formats, but the rest of the program only knows LaTeX. This table is all there is to it:

| Format | How | What is lost |
|---|---|---|
| `.tex` | as it is, following `\input` and `\include` | nothing |
| Word, Markdown, HTML, ODT, EPUB, RST, Org | `pandoc`, with the filter `latex.lua` | code blocks, and the report says so |
| `.txt` | special characters are escaped | the list of references at the end |
| PDF | `pdftotext`, then cleaned | headings, tables and formulas are not told apart |

The filter `latex.lua` works on the tree pandoc builds, not on its text. It drops code, turns a link to a website into a `\cite` (a link is a source), and writes tables and figures in the simplest form the reader understands.

A PDF needs more care, because it only has lines. `from_pdf` does four things:

1. It drops headers and footers: the first or last line of a page, if the same line (ignoring numbers) appears on more than two edges.
2. It joins words split by a hyphen at the end of a line.
3. It joins paragraphs split by a page break: the first half does not end in a full stop and the second starts in lower case.
4. It fixes letters that a PDF stores in a special way: `ﬁ` is one character, and `𝑝` in a formula is not the letter p.

## Hiding instead of removing

The reader of a LaTeX file does not see `\label{sec:trees}`, so chejov must not read it. The usual way is to remove it or to build a syntax tree. chejov replaces it with blanks, **one for one**:

```
\section{Trees}\label{sec:trees}
         Trees                  
```

The hidden text has the same length and the same lines as the original. A word found at position 33 of the hidden text is at position 33 of the file, with no table of equivalences that could go wrong. The test `test_hiding_moves_nothing` checks it.

Three characters stand for what was there:

| Character | Constant | Meaning |
|---|---|---|
| space | | hidden, and it does not matter |
| `\x00` | `BREAK` | something was here that no phrase can cross: a formula, a cell of a table, a line break |
| `\x01` | `FILLER` | a comment. It does not break the phrase, and it does not look like a blank line |

The difference matters. In "the error `% check this`⏎of the forest", the comment must not split "error of the forest". In "Error & 0.21", the `&` has to.

`read_latex` hides in this order, and the order is part of the design:

1. Comments. If something here cannot be read (`verbatim`, `\verb`), it stops.
2. The preamble and the bibliography.
3. Commands without prose, with their arguments: `\label`, `\cite`, `\includegraphics`… The list is `NO_PROSE`. The note in `\cite[see chapter 2]{x}` is read, because the reader sees it.
4. Formulas, which are kept apart for `symbols.py`. Words inside `\text{…}` stay.
5. Drawings: only the text of the nodes is kept.
6. Tables: the cells are kept and the column specification is hidden.
7. Any other command loses its name and keeps its argument. This is why an unknown macro does not hide any text.

Every hidden thing is counted, and the report shows the counts. In the example: three `\label`, one `\cite`, one `\ref`…

Along the way it writes down the **zones**: spans that are a formula, a table, a drawing or the text of a figure. Later parts ask `f.zone(pos)`, which gives the innermost one.

## Formulas

`symbols.py` splits each formula into pieces. `$\hat G_n(x) = 1$` becomes `\hat{G}`, `_`, `n`, `(`, `x`, `)`, `=`, `1`. Each piece is one of two things:

- **An operator**, if it is in the list `OPERATORS` (`\sum`, `\leq`, `\log`…), a digit or a punctuation mark. Nobody has to introduce it.
- **A symbol**: any letter, with its accent, and **any command that is not in the list**. Someone has to introduce it.

The default is on the safe side: a forgotten operator shows up as a symbol nobody introduced, and you see it. The other way round, a forgotten symbol would disappear in silence.

A symbol is written between dollar signs when it is compared (`$B$`), so it never clashes with a word.

## Structure

With the text ready, `document.py` stores lists of positions: headings with their level, labels, references, what is highlighted, definitions, paragraphs and sentences. In the example:

```
paragraphs  [0, 15, 77, 245, 262]
sentences   [0, 15, 77, 168, 202, 245, 254, 262, 319, 404]
headings    (0, 15, level 1, "Trees"), (245, 262, level 1, "Results")
```

A paragraph starts after a blank line, and also at the start and the end of a heading. To know in which paragraph a position is, `f.span(f.paragraphs, pos)` does a binary search in the list. Almost every rule needs this question, so it has to be fast.

## When it stops

Reading raises `InputError`, with the line, if there is an unmatched `$`, an unclosed brace, a formula with a blank line, `verbatim`, a repeated label or an included file that is not in the list. A stray `$` turns text into formula and formula into text from there to the end, so any result after it would be false.

## Where it falls short

- It does not run LaTeX. A macro that writes text from its definition is not seen.
- In a PDF everything is prose. Titles and pieces of tables give extra warnings.
- `NO_PROSE` is a list written by hand. A command that takes a key and is not there (`\mylabel{x}`) leaves its key as if it were text.
