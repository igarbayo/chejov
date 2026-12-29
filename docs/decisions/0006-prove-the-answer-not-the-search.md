# 6. Prove the answer, not the search

**Status:** accepted, December 2026.

## Problem

The logic of the rules should be proved, not only tested. Proving the whole program, with its regular expressions, would take longer than writing it several times.

## Decision

- Only the core is proved in Lean: the checks of CH01, CH03 and CH04, and the search for uses.
- For "reaches a root", the search is not proved: its answer is checked with two simple tests, and what is proved is that those tests are enough.
- The Python program is compared with Lean on each text, with the command `core`.
- No axioms or libraries of its own, and CI checks it.

See [the core in Lean](../internals/6-lean.md).

## Other options

- **Proving the search algorithm.** A longer proof, to be redone every time the algorithm improves.
- **Writing everything in Lean.** The dictionaries, the PDF and the web page would gain nothing from it.

## What it costs

It is proved that the rules are right *about the data they receive*. If the reader is wrong, so is the result.
