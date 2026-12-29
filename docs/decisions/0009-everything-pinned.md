# 9. Everything that is downloaded is pinned

**Status:** accepted, December 2026.

## Problem

"The same text always gives the same result" is not true if a dictionary changes on the internet.

## Decision

- Dictionaries and model: a fixed commit and SHA-256, checked each time they are loaded.
- The Wikipedia counts are in the repository, because the dumps they come from change.
- Lean in CI: fixed version and checksum.
- To review LaTeX or plain text, no Python packages are needed.
- Nothing depends on the date, the network or the order of a set, and the results carry no date.

## Other options

- **An existing language library (spaCy, Stanza).** Better analysis of the sentence, in exchange for models that change between versions, and Galician less covered than the others.

## What it costs

A better dictionary does not arrive on its own: someone has to change the checksum and measure again.
