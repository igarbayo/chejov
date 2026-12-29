# 3. Every word has a class, and an unknown one can be a concept

**Status:** accepted, December 2026.

## Problem

If a concept is lost while reading, nobody notices. An extra warning is seen; a missing one is not.

## Decision

Each word read falls into exactly one of five classes, and an unknown word is always nominal, that is, a candidate to be a concept. What is left out is counted and can be listed.

## Other options

- **Looking only for multi-word patterns** (noun + adjective…), as term extractors do. It is shorter, but whatever does not fit the pattern disappears without a trace.
- **A frequency threshold from the start.** A concept that appears only once is precisely the one that interests Chekhov.

## What it costs

There are more candidates, and later parts have to separate them.
