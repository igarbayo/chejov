# 1. Rules decide; a model can only raise its hand

**Status:** accepted, December 2026.

## Problem

Finding concepts and claims is a language task, and language models are good at those. But a review has to be the same today and tomorrow, and you have to be able to argue with it.

## Decision

The rules decide everything: a dictionary, patterns and counts. A local model can look at the result with `--opinion` and mark sentences where it disagrees (CH11). It cannot change the kind of a sentence or remove a warning.

## Other options

- **A model that decides.** It would probably be right more often about claims. It would not be able to say which words made it decide, and a new version could change the review of a text nobody touched.
- **No model at all.** Simpler, but 22 of the 37 sentences it marks are real errors of the rules.

## What it costs

The rules are wrong in 111 of the 600 labelled sentences, and improving them is slow: each pattern is written, measured and reviewed by hand.
