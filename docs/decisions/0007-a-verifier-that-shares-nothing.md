# 7. A verifier that shares nothing

**Status:** accepted, December 2026.

## Problem

Lean covers the logic but not the reading, where most of the errors are.

## Decision

`verify.py` goes over the certificate against the text with a reader of its own, and imports nothing from the rest. For this to be possible, the certificate carries the literal text of everything it mentions. `review` always runs it.

## Other options

- **Reusing the reader.** Half the code, but it would agree with its own errors.
- **More tests.** They cover the texts in the tests. The verifier covers yours.

## What it costs

Reading LaTeX is written twice, and a new command may have to be added in two places. It has already paid off: disagreements between the two readers on real documents led to fixes in both.
