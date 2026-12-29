# Contributing

Bugs and questions go to the [issues](https://github.com/igarbayo/chejov/issues). The most useful thing you can send is a short text that gives a wrong result, and what you expected.

## Changing the code

1. Follow the [quick start](README.md#quick-start), and read [how the code is organised](docs/ARCHITECTURE.md). The part you want to change has [its own page](docs/internals/README.md).
2. Make your change in a branch, with a test that fails without it.
3. Run the tests: `py -3 -m unittest discover -s tests -t .` To include the ones that compare with Lean, set `LEAN` to the path of Lean 4.37.1.
4. Open a pull request. The tests and the proofs run on their own.

## Rules that do not change

- The codes (CH01, CH02…) are never reused or renumbered.
- The same text always gives the same result.
- `verify.py` does not import anything from the rest.
- No proof in Lean uses `sorry` or axioms of its own.
- If a change affects what counts as a concept or a claim, say how you measured it and on which sentences. If it changes the rules, update [SPEC.md](SPEC.md) too.
- Do not add texts that are not yours to the tests: write a short example instead.

By contributing you agree to share your change under the [AGPL-3.0-or-later](LICENSE).
