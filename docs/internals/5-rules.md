# 5. Rules, certificate and report

**Receives:** the concepts with their uses, and the sentences with their support. **Gives back:** the certificate, a JSON file with everything that was found, and from it the console output and the HTML report.

`analyse`, in `check.py`, is the only function that decides whether something is wrong. It is a pure function: it reads no files and prints nothing.

## The rules about concepts

Call $\iota$ the position where a concept is introduced.

**CH01, used before it is introduced.** There is a use before $\iota$. This is what a compiler does with a variable you read before giving it a value. Two things save a use:

- its sentence points with `\ref` to the section where the concept is introduced ("bagging, which we explain in section 4");
- it is in a formula, and the concept is explained in the same paragraph ("we minimise $R$, where $R$ is…").

It blocks, except for a symbol that was detected on its own, where it only warns.

**CH03, introduced and never used again.** There is no use after $\iota$ in another paragraph. This is Chekhov's gun, strictly speaking.

**CH04, leads nowhere.** You say in `doc.toml` where everything should lead: the `roots`, normally the chapter with the results. A concept is alive if:

- it is used in a root, or
- it is used in the paragraph that introduces another concept that is alive.

It is how a garbage collector decides which memory is still needed. The second condition is an approximation: being in the same paragraph does not prove that one explains the other.

In the example, "bagging" and `$B$` are both used in the section of results, so both are alive.

**CH02, CH05, CH08, CH09** are direct: something of grade B, introduced in the conclusions, in your list but not in the text, and not classified with `--strict`.

**Your own rules.** With `[[rule]]` you can ask that what is introduced in one chapter is used in another. They are called `CH:id`.

Headings never count as a use: the title "Bagging" does not mean the text uses it. Tables, figures and formulas do count.

## The rules about claims

CH06 is a claim that reaches no evidence and has no hint. CH07 has a hint only. They never block, because deciding that a sentence is a claim is a judgement.

## Exceptions

An exception says what is forgiven and **why**: without a `reason` it is not accepted. If one is no longer needed, it gives CH10 and blocks. This prevents a list of old exceptions from hiding a new error.

## The certificate

Everything found, and nothing about how. An extract from the example:

```json
"concepts": {
  "bagging": {
    "forms": ["bagging"],
    "occurrences": [["example.tex", 33, 40, "Bagging"], ["example.tex", 143, 150, "bagging"], …],
    "introduced": 1,
    "confirmed": false,
    "evidence": ["highlighted"]
  }
}
```

Each occurrence has the file, the start, the end and the **literal text**. This is what lets another program check it without knowing anything about lemmas: it opens the file at 33 and has to find "Bagging".

| Key | What it has |
|---|---|
| `hashes` | SHA-256 of each file that was read |
| `concepts` | those that were checked, with every occurrence |
| `candidates` | grade B, with their score |
| `sentences` | every sentence, with its kind, state, support and path |
| `findings` | what is wrong: rule, level, concept and places |
| `paths` | how each live concept reaches a root |
| `sole_support` | what falls without each piece of evidence |
| `exceptions` | what was forgiven |
| `rest` | the words that did not make it to concept, with their score |

There are no dates and no paths of your computer in it, and everything is sorted. Two runs over the same text give the same file, byte by byte, so you can compare two versions with `diff`.

## Messages

`messages.py` writes each finding the way a modern compiler does, in five parts: the code, the place, the line with the relevant part underlined, the reason and what to do.

```
error[CH01]: used before it is introduced: bagging
 --> example.tex:2
  |
2 | Bagging reduces the variance of the trees.
  | ^^^^^^^ used here
```

The code never changes, because people quote it in exceptions and in conversations. The text can improve.

By default the console only shows what blocks and counts the rest. `--all` shows everything. The exit code is 0, 1 (something blocks) or 2 (something could not be read), so it can go in a hook or in CI.

## The report

`report.py` writes a single HTML page, with no scripts and nothing from outside. For each concept it draws its path through the text, as an SVG line: a dot where it is introduced and a mark for each use. For each claim it shows the path to the evidence. At the end it lists what was read and what was not.
