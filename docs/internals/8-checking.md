# 8. Checking the checker

A program that finds errors can have its own. chejov is checked in four ways that fail for different reasons.

| Check | It catches | It does not catch |
|---|---|---|
| Tests | known cases that stop working | what nobody thought of |
| Independent verifier | errors in reading and searching, in **your** text | a wrong idea of what a concept is |
| [Lean](6-lean.md) | errors in the logic of the rules | errors in the data it receives |
| Measuring with labels | how often the criterion is wrong | why |

## The verifier

`verify.py` receives the text and the certificate, and nothing else. It imports nothing from chejov, **on purpose**: if it used the same reader, it would make the same mistakes and agree with them.

It has its own reader, written in another way. The main one replaces with regular expressions, several times over. This one goes through the text once, character by character, with an automaton that knows whether it is in text, in a formula or in nothing.

It checks:

1. The files are the ones in the certificate, by SHA-256.
2. Each occurrence is where it says, literally, and in a part that is read.
3. **None is missing.** It searches the text for each form that appears in the certificate, and each match has to be there.
4. The verdicts of CH01 and CH03 fit the positions.
5. The path of each claim goes, step by step, to some strong evidence.
6. For `sole_support`, it removes each piece of evidence, walks again, and exactly those claims have to fall.

Point 3 has a limit: it only knows the forms that are in the certificate. If "random forests" was never found in any place, it cannot miss it.

`review` runs it always. If they disagree, it says so and the exit code is 2: it is a bug in chejov, not in your text.

## The tests

There is one file per part, and they only need Python (the ones for Lean are skipped if it is not installed). Four are worth knowing:

- **`test_exhaustive`** does not choose cases: it builds *every* text of three paragraphs with up to two sentences each, more than a thousand, and compares the result with a naive version.
- **`test_detects_tampered_certificates`** changes a good certificate in every way it can think of (removes a use, moves it one character, changes the order…) and the verifier has to notice each one.
- **`test_random`** makes random documents, and compares Lean with a naive Python version that does not share the algorithm.
- **`test_docs`** checks that the code quoted in these pages is still in the code, and that the links lead somewhere.

The texts in the tests are in Galician, Spanish and English, because those are the languages chejov reads.

## CI

On every pull request, GitHub Actions starts a clean Ubuntu, downloads the dictionaries and Lean (both with a fixed checksum), compiles the proofs, rejects any axiom that is not one of Lean's, and runs all the tests. The model is not downloaded there: its tests use a fake one.

## Measuring

Whether a sentence is a claim cannot be proved, so it is measured against labels. Three rules that chejov follows, and that you should follow if you change a pattern:

1. **Label first.** The labels are written before seeing what the program says.
2. **The exam is used once.** After looking at the errors and fixing them, that number is no longer clean, and it is written down as such.
3. **Say what gets worse.** Every change that finds more also adds something extra. Both numbers go in the pull request.
