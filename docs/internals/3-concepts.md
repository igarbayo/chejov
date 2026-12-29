# 3. Concepts

**Receives:** the document. **Gives back:** a list of concepts. Each has its grade, the reasons, the place where it is introduced and all its uses.

There is no definition of "concept" that a program can apply without error. chejov uses one it can defend: **a concept is what the text itself treats as one**. So it does not look for important words, but for what the author did with them.

## Candidates

`compounds` takes every phrase and lists every run of one to eight nominals. "Error of bagging" gives "error", "bagging" and "error of bagging". The key of each candidate is the tuple of its lemmas, so "random forests" and "random forest" are the same one.

## Grade A: the text introduces it

For each occurrence of each candidate, `introducing_act` looks for a sign that the author is introducing it there:

| Sign | Example | Condition |
|---|---|---|
| highlighted | `\emph{bagging}` | the highlighted part is exactly the term, not a piece of something longer |
| named | "is called **bagging**" | the term reaches the end of its phrase |
| defined | "**A classifier** is a function…" | the term opens the sentence, and it is rare enough |
| list entry | "`\item` **Bias**: …" | a colon follows it |
| acronym | "receiver operating characteristic (**ROC**)" | the initials match |

The result keeps the literal words that made it decide, and you see them in the report: `introduced here: highlighted`.

Symbols have their own signs, in `symbol_act`: "let $B$ be", "where $n$ is the size", "the number $m$", "$B$ samples", and a formula that starts by setting it equal to something or giving its domain (`x = …`, `x \in …`).

## Grade B: it looks like one, but nobody introduces it

This is what gives the CH02 warning. It needs a way to tell "covariate" from "result", and it uses two.

**Rarity.** How many times more often the word appears here than in general language:

$$\text{rarity}(w)=\frac{\text{uses of } w \text{ here} / (\text{content words here}+1000)}{(\text{articles of Wikipedia with } w + 1)/\text{articles}}$$

The added 1000 is there for short texts: in a page of 200 words, appearing once says nothing. In the example, "bagging" appears 4 times among 26 content words, and 83 of the 3521 Wikipedia articles in the English table have it (or a form of the same lemma):

$$\frac{4/1026}{84/3521}=0.16$$

A single word needs more than 0.3 and an expression more than 0.06, so with this alone it would not be a concept. It is one because the text introduces it. In a real document, where it appears fifty times, it would pass.

The table with the Wikipedia counts is in `data/reference/`, one per language. It only has how many articles each word is in, and `reference.py` rebuilds it from a dump.

**Repetition.** An expression of two to four words is a concept if it repeats, if it is not always inside the same longer one, and if it does not have empty words like "different" or "first". If one of its words is already a concept, it needs to appear more than three times: "variance of the trees" is not a new term, it is a sentence.

## Which warning goes first

In a long text there are hundreds of CH02. They are sorted by **C-value**, a measure from the literature on terminology (Frantzi, Ananiadou and Mima, 2000):

$$C(a)=\log_2(|a|+1)\cdot\Big(f(a)-\text{average of } f(b) \text{ over the longer expressions } b \text{ that contain } a\Big)$$

$f$ is the number of uses and $|a|$ the number of words. The subtraction is the idea: if "cross" appears 20 times and all of them are "cross validation", "cross" is worth nothing on its own. The original formula uses $\log_2|a|$, which gives 0 to single words; the $+1$ avoids that. In the example, "bagging" is worth $\log_2 2\cdot(4-0)=4$.

The order does not add or remove any warning.

## Finding every use

`occurrences` receives the concepts, with all the ways to write each, and finds them all. It builds a **trie**: a tree where each branch is a lemma, and the end of a branch says which concept it is.

```
random ─▶ forest ─▶ [random forest]
               └──▶ error ─▶ [random forest error]
```

Then it starts at each nominal of each phrase and goes down the tree as far as it can. It writes down every concept it goes through, so in "random forest error" both count.

In formulas only the longest one counts. If `$n_A$` is in the list, the `n` in $n_A$ is not a use of `$n$`: it is another symbol that happens to be written with the same letter.

This function is the only part of the search that has to be exact, and that is why it is the one [proved in Lean](6-lean.md).

## Where the person comes in

Nothing has to be classified by hand. But if you do, in `decisions.json`, `complete` gives you priority: what you say always wins, and detection only fills in the rest.

If you point to the place where something is introduced, it is not saved as a line number, which would break with the next edit. It is saved as a short piece of the text around it that appears only once (`anchor`). If that text changes, the program stops and asks you again.

## How good it is

On a bachelor's thesis in Galician, hiding the highlighting so that it could not use it, it finds 39 of the 59 terms the author highlights. **It does not find them all, and it does not say it does.** The lists in the report, with the score of everything that was left out, are there for that reason.
