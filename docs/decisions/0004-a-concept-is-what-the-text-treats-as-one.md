# 4. A concept is what the text treats as one

**Status:** accepted, December 2026.

## Problem

There is no definition of "concept" that a program can check. And it cannot depend on the author using italics.

## Decision

Two grades, each with its evidence:

- **A**, the text introduces it: names it, defines it, highlights it or gives it a letter.
- **B**, nobody introduces it, but it appears far more than in general language, or it repeats as an expression.

Highlighting is one clue among several. General language is Wikipedia: in how many articles each word appears. Warnings are sorted by C-value, which put more of the author's own terms among the first 100 in the three texts where it was compared.

## Other options

- **Asking the author for a list.** It is exact, and it was the first version. Almost nobody would do it.
- **Only what is highlighted.** It depends on formatting, and misses what the author forgot to introduce, which is what has to be found.

## What it costs

It does not find everything: 39 of 59 terms on a real text with the highlighting hidden. The report says so, and shows what was left out.
