# Decision records

Why chejov is the way it is. Each record says what the problem was, what was chosen, what else there was, and what it costs. They were written on 30 December 2026, looking back at the pull requests of the first version.

| # | Decision |
|---|---|
| [1](0001-rules-decide.md) | Rules decide; a model can only raise its hand |
| [2](0002-hide-do-not-parse.md) | Hide the LaTeX instead of parsing it |
| [3](0003-every-word-has-a-class.md) | Every word has a class, and an unknown one can be a concept |
| [4](0004-a-concept-is-what-the-text-treats-as-one.md) | A concept is what the text treats as one |
| [5](0005-a-claim-when-in-doubt.md) | In doubt, it is a claim, and its evidence has to be visible |
| [6](0006-prove-the-answer-not-the-search.md) | Prove the answer, not the search |
| [7](0007-a-verifier-that-shares-nothing.md) | A verifier that shares nothing |
| [8](0008-stop-instead-of-guessing.md) | Stop instead of guessing |
| [9](0009-everything-pinned.md) | Everything that is downloaded is pinned |

To add one, copy the shape of any of them and use the next number. A decision is not edited when it changes: a new one is written, and the old one says which one replaces it.

## Tried and left out

| What | Why not |
|---|---|
| Three models and a syntactic parser voting on each claim (about 3 GB) | Its warnings were right about as often as those of a single model |
| Warning when the kind of evidence does not fit the claim ("never", with only a figure behind it) | Of 10 warnings on a real text, only one made sense |
| Learning the order of the warnings from ACTER, a labelled corpus | In Galician it did not sort better than C-value, and its licence does not allow commercial use |
| Classifying every word by hand before the first result | It was the first version, and it asked for too much work before showing anything. It is still there as `--strict` |
