# Specification

What chejov does exactly, what it guarantees and what it does not. No AI unless asked for (`--opinion`), and nothing depends on the formatting: every concept is detected on its own and can be followed through the text.

## 1. Reading

1. All the visible text is read: prose, headings, captions, tables, nodes of drawings, text inside figures and formulas. What the reader does not see is hidden with blanks, without moving any position: comments, labels, coordinates and column specifications. The bibliography and the spans in `[[skip]]` are not read either, and the report says so.
2. Each word falls into exactly one class: nominal, link, adverb, function or verb. An unknown word is always nominal. A verb form is nominal if somewhere it has a determiner or a number before it.
3. Formulas are split into pieces. Each letter, with its accent (`\hat`, `\mathbf`…), is a symbol to be decided; so is any command that is not in the list of operators. The words of `\text`, `\operatorname` and `\mathrm` count as words.
4. Phrases are maximal: from nominal to nominal, with links and adverbs in between.

**Why it decides by words and not by phrases.** Every concept of several words contains some nominal word. If all the nominal words are classified, a concept can only escape if all of its words were marked as ordinary. This does not depend on frequency or formatting.

**Guaranteed** (with tests): no position moves; every word read has a class; every nominal word is in a phrase; whatever is not offered goes to `discarded.tsv`.

An unmatched `$`, an unclosed brace, a formula with a blank line or a `verbatim` stop the reading. So does an included file that is not in the list.

**Not guaranteed:** that the dictionary is right (a noun listed only as a verb, with no determiner anywhere in the text, goes to `discarded.tsv`), or that macros missing from the list in `recognize.py` are read well.

**Languages and formats.** Whatever depends on the language is in `language.py` (Galician, Spanish and English), and the rest does not know about it. `review` turns Word, Markdown, HTML, PDF or plain text into simple LaTeX; what cannot be read (code, the bibliography of a PDF) is listed in the report.

## 2. Deciding

**On its own (default).** A concept is whatever the text treats as one, and each comes with its evidence:

- Grade A, introduced: the text names it ("is called X"), defines it ("X is a…", "X, that is,"), highlights it, gives it an acronym, or gives a name to a symbol ("sample size $n$", "with $J$ the sum…", "let $x$ be", $x=\ldots$, $x\in\ldots$). Every rule applies.
- Grade B, specific to the text but introduced by nobody: it appears far more than in general language (frequency here over the share of Wikipedia articles that contain it), or it is an expression that repeats. It gives the `not-introduced` warning.
- The rest is listed in the report with its score.

Measured on a bachelor's thesis in Galician, with the highlighting hidden so that it could not cheat: it finds 39 of the 59 terms the author highlights. With the highlighting it finds all 59, but that measures nothing, because highlighting is one of the clues. Finding every concept is not guaranteed.

**By hand (optional).** What the person says always wins. With `--strict` it is the only source. It is done on the page opened by `classify`, and saved in `decisions.json`:

- Each word is `ordinary`, `concept` or `known` (the reader already knows it). With `--strict`, an undecided word blocks.
- Each concept has its synonyms and the place where it is introduced. The program proposes one (highlighted, defining verb, definition environment or, failing that, the first occurrence) and the person confirms it. Unconfirmed places are counted in the summary.
- The place is saved as a unique literal quote. If the text around it changes, the program stops and asks to point it out again.

The page only listens on `127.0.0.1`, rejects other origins, and does not save if the text or the decisions changed elsewhere.

## 3. Checking

Each rule has a fixed code (`chejov/messages.py`).

| Rule | Code | Level | What it looks at |
|---|---|---|---|
| `order` | CH01 | block | used before it is introduced, unless the sentence points with `\ref` to the section where it is introduced, or it is a formula explained in its own paragraph. For a symbol detected on its own, warn |
| `not-introduced` | CH02 | warn | it looks like a concept and nobody introduces it |
| `not-reused` | CH03 | warn | it does not appear again in another paragraph |
| `leads-nowhere` | CH04 | warn | not used in a root, nor in the paragraph that introduces something that does lead to one |
| `new-at-end` | CH05 | warn | introduced in the conclusions |
| `unsupported` | CH06 | warn | claim without evidence or hints |
| `weak-support` | CH07 | warn | claim with a hint, but no evidence |
| `not-found` | CH08 | warn | concept in the list that is not in the text |
| `undecided` | CH09 | block | word not classified (only with `--strict`) |
| `stale-exception` | CH10 | block | exception that is no longer needed |
| `doubtful` | CH11 | warn | only with `--opinion`: the model disagrees with the kind of the sentence |
| custom | CH:id | either | what is introduced in one place is used in another |

Headings do not count as a use; tables, figures and formulas do. If `$n_A$` is in the list, an $n$ with subscript $A$ is `$n_A$` and not a use of `$n$`.

**Limits.** The same symbol with two meanings is not detected. Two concepts sharing a paragraph does not prove that one depends on the other: `leads-nowhere` is an approximation. A synonym nobody writes down is not detected. Whether the introduction explains the concept well is for a person to judge.

### Claims

A claim is a sentence with a finite verb that says how something is. Questions, definitions, assumptions, author's notes, what the text says about itself and steps ("we use…") are set apart and counted in the report. When in doubt, it is a claim.

- **Evidence:** a citation, a reference to a table, figure, equation or theorem, a number computed by the R code of the document, a number that appears in a table or figure, or being the caption of the figure itself.
- **Hint:** a reason in the same sentence ("because…"), a formula, a reference to another section or a citation in the same paragraph.
- **Link:** "Therefore", "This", "That is"… at the beginning inherit from the previous sentence of the paragraph; a list item, from the sentence that opens the list.

A claim is supported if it reaches some evidence by following the links. This is the same least fixed point as in `leads-nowhere`, so the same Lean theorem checks it. Numbers typed by hand that appear in no table or figure are pointed out.

Measured on 70 sentences of that thesis, labelled before writing the rules: at the first try it found 36 of the 37 claims and marked 17 too many. After fixing what that sample showed, 37 and 7, but that is no longer a clean measure. On 600 labelled sentences in the three languages, the rules are right on 489 about whether they claim something. None of this says whether the evidence proves the claim.

### Second opinion (optional, off by default)

With `--opinion`, a local model (multilingual-e5-base, MIT, fixed commit and SHA-256) looks at each sentence and says how likely it is to claim something. The rules always decide: if the model disagrees with them and is more than 60% sure, the `doubtful` warning (CH11) appears, and nothing else changes. Without those warnings the certificate is identical, and a test checks it.

Each sentence is looked at on its own, on the CPU: the same computer always gives the same result. Between different computers the last decimal may change, so this is outside of what is guaranteed. `train.py` computes the weights (`data/opinion.json`) from 600 labelled sentences, which are not in the repository.

Measured on unseen documents, it marks 37 of the 600 sentences, and in 22 the rule was wrong. On 320 sentences from medical abstracts in English (PubMed), it marks 11, and in 10 the rule was wrong. It leaves many errors unmarked: the rules fail on 111 of the 600 and 86 of the 320. The 60% was chosen by looking at these same sentences, and almost all the labels of the 600 were given by another model, with some review.

Combining three models and a syntactic parser (about 3 GB) was also tried: its warnings are right about as often.

## 4. Verifying

`verify` shares no code with the rest. It goes over the hashes, the positions, the path from each claim to its evidence, missing occurrences of the quoted forms, and the verdicts of `order` and `not-reused`. It does not go over `leads-nowhere`, custom rules or `undecided`.

## 5. Report

`check --report` writes an HTML page: what fails and why, with each sentence quoted and its line; the state and the path of every concept (where it is introduced, where it goes through and how it reaches the root); each claim with its path to the evidence; what was read, what was not, and why.

## 6. Formal definition

**Data.** The document is an ordered sequence of positions, $D$. Reading assigns one class to each position and extracts a sequence of pieces (words reduced to their lemma, and symbols). The automatic detection or the person provide:

- $\delta$: pieces → {ordinary, concept, known};
- $C$, the concepts, each with its forms (sequences of pieces);
- $\iota(c)$, the position where $c$ is introduced.

From these, $O(c)$ is computed: the positions where some form of $c$ appears. $\mathrm{par}(o)$ is the paragraph of $o$, and $R$ are the roots.

**Properties.**

1. Totality: $\delta$ is defined on every nominal piece and every symbol of $D$.
2. Order: for every $c$ and every $o\in O(c)$ outside the headings, $o\ge\iota(c)$, or the sentence of $o$ points to the section of $\iota(c)$, or $o$ is in a formula and $\mathrm{par}(o)=\mathrm{par}(\iota(c))$.
3. Follow-up: there is some $o\in O(c)$, $o>\iota(c)$, with $\mathrm{par}(o)\ne\mathrm{par}(\iota(c))$.
4. Reach: $c\in L$, where $L$ is the least set that contains the concepts with some occurrence in $R$ and, with each $c$, every $b$ with $O(b)\cap\mathrm{par}(\iota(c))\ne\emptyset$.

1 and 2 block; 3 and 4 warn.

**Result.** This is a static analysis: 2 is the definite assignment of compilers, and 4 the reachability of a garbage collector. Given $D$, $\delta$, $C$ and $\iota$, the result is unique and is always computed in finite time. It is correct with respect to that data: if $\delta$ or $\iota$ are wrong, so is the result.

**What it is not.** That the whole program meets these definitions is tested with examples, mutations and an independent verifier (properties 2 and 3), not proved. What is proved in Lean, in `core/`, is the check of properties 2, 3 and 4, and that $O(c)$ is exact: given the pieces and the forms, every occurrence is there and none is extra (in formulas, the longest form). That something is a concept or a claim cannot be proved: it is a criterion, and it is measured. Nor does it say anything about the meaning of the sentences.
