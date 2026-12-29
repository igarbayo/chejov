# 8. Stop instead of guessing

**Status:** accepted, December 2026.

## Problem

Real files have unclosed braces, loose `$` signs and unknown formats. A program can do its best and go on, or stop.

## Decision

If something cannot be read safely, chejov stops with exit code 2 and says the line. It also stops if a quote in `doc.toml` no longer matches, if the language is not clear, or if the text changed since it was woven. What it can skip safely (code, a bibliography) it skips, and the report says so.

The codes CH01, CH02… never change or get reused, so that an exception written today means the same next year.

## Other options

- **Going on with a warning.** After a loose `$`, text and formulas swap places. It would give a complete report, with a normal look, and false.

## What it costs

The first run on a messy file may need two or three fixes before giving anything.
