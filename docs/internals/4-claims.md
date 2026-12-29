# 4. Claims

**Receives:** the document. **Gives back:** every sentence with its kind, its evidence and, if it is a claim, the path from it to something that supports it.

## Is it a claim?

A claim is a sentence with a finite verb that says how something is. `read`, in `claims.py`, asks the questions below in order, and **the first one that matches wins**:

| # | If the sentence… | Kind |
|---|---|---|
| 1 | is inside `\todo{}` or similar | note |
| 2 | ends in "?" or asks indirectly ("the question is whether") | question |
| 3 | has no finite verb, or is a caption in a PDF | no verb |
| 4 | is in a definition, or says "is called", "let … be", "an X is a…" | definition |
| 5 | says "suppose", "assume" | assumption |
| 6 | only says what a table contains ("Table 2 shows the errors") | about the text |
| 7 | talks about the text ("in this chapter…"), unless it reports something | about the text |
| 8 | is something the author does ("we fit", "was computed") | step |
| 9 | only has a verb in a relative clause ("the area in which it grows") | no verb |
| 10 | anything else | **claim** |

When in doubt, it is a claim. An extra warning costs you a glance; a claim that was lost is never seen.

There are two exceptions that took work, because they are the sentences that matter most:

- "This study **shows that** X" talks about the text, but it claims X. The field `informs` of the language catches it before rows 6 to 8.
- "Table 2 shows **that** the error drops" is a claim. "Table 2 shows the errors" is not.

### Which verb is in charge

Without a syntax tree, the main verb is approximated. `main_clause_start` skips a leading clause that ends in a comma, and the verb of what is left decides:

- "Given that there is error, **we build** an interval" is a step.
- "The role **is** essential, since it is used in…" is a claim, even with "is used" inside.

A real parser was tried and did not improve the result: see [what was left out](../decisions/README.md#tried-and-left-out).

## What counts as support

Support is something you can point at. It never judges whether it is good.

| Strength | What |
|---|---|
| **strong** | a citation; a reference to a table, figure, equation or theorem; a number computed by the R code of the document; a number that also appears in a table or figure; being the caption of the figure; being in a proof |
| weak | a reason in the same sentence ("because…"); a long formula; a reference to a section or a definition; a citation in the same paragraph |

To know what `\ref{tab:error}` points to, it looks at which environment has that label. To compare numbers, `normal_number` writes them all the same way: `42\,484`, `42.484` and, in English, `42,484` are one number.

In the example, "Table 1 shows that the error is 0.21" has two pieces of strong evidence: the reference, and the 0.21 that is in the table.

A number with decimals, typed by hand, that is in no table or figure is written down in `loose`, and the report shows it. It is usually an old result nobody updated.

## Leaning on the previous sentence

"Therefore the error drops" does not cite anything, but it says where it comes from. `link_sentences` writes down who each sentence inherits from:

- from the previous one in the same paragraph, if it starts with "Therefore", "This", "That is"…;
- from the sentence that opens the list, if it is an item;
- from the previous one, if it is the same sentence cut by a formula.

A claim is **supported** if, following those links, it reaches strong evidence. The set of supported sentences is the smallest one that contains those with evidence and, with each one, those that inherit from it. `propagate` computes it as a breadth-first search from the evidence:

From `chejov/claims.py`:

```python
    queue = [k for k, o in enumerate(r) if any(x[0] == STRONG for x in o.support)]
    for k in queue:
        r[k].state, r[k].path = "supported", [k]
    while queue:
        j = queue.pop(0)
        for k in children[j]:
            if not r[k].state:
                r[k].state, r[k].path = "supported", [k, *r[j].path]
                queue.append(k)
```

Going breadth-first gives the shortest path, which is the one shown. And as it starts from the evidence, two sentences that only lean on each other never become supported. That is what "least" fixed point means, and [Lean checks it](6-lean.md).

In the example, "Therefore the error drops when $B$ grows" inherits from "Let $B$ be the number of samples", which has no evidence. There is a citation in the paragraph, so it stays as weak.

## What falls if one piece of evidence falls

`sole_support` answers another question: if this citation were wrong, which claims would be left with nothing? For each sentence it gathers all the evidence it can reach. If there is only one piece, the claim depends on it completely. Compilers call this idea a *dominator*: every path goes through there.

## How good it is

On 600 labelled sentences in the three languages, the rules are right on 489 about whether they claim something. Most of the labels were given by a language model with some review, not by several people. The [specification](../../SPEC.md#claims) has the other measurements, and says which ones are no longer clean because the rules were adjusted with those same sentences.
