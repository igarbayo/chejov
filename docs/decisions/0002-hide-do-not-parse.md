# 2. Hide the LaTeX instead of parsing it

**Status:** accepted, December 2026.

## Problem

chejov has to read what the reader sees, and say in which line of the source it is.

## Decision

Whatever is not seen is replaced with blanks, one for one. The visible text and the source have the same length, so a position is valid in both. See [reading](../internals/1-reading.md).

## Other options

- **A full LaTeX parser.** LaTeX can only be parsed completely by running it. The parsers that exist cover a part, and each has its own idea of positions.
- **Reading the compiled PDF.** What is seen is exact, but headings, formulas and lines of the source are lost. It is supported, as the worst of the options.
- **Removing the commands and keeping a table of equivalences.** One more structure that can be wrong, in every step.

## What it costs

Commands that swallow text are in lists written by hand. Macros are not expanded.
