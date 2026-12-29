# 7. The model: a second opinion

It is **off by default**, and it never decides. With `--opinion` it reads each sentence and says whether it thinks the sentence claims something. If it disagrees with the rules and is sure enough, it adds a CH11 warning. Nothing else in the certificate changes, and `test_only_adds_warnings` checks it.

It runs on your computer and sends nothing.

## What it computes

```
sentence ─▶ plain text ─▶ language model ─▶ 768 numbers ─▶ regression 1 ─▶ z
                                                                           │
what the rules said (claim, step, definition…) ─────────────▶ regression 2 ┴▶ probability
```

**1. From sentence to numbers.** The model is `multilingual-e5-base`, a neural network trained by Microsoft so that sentences with a similar meaning get similar vectors, in about a hundred languages. chejov does not train it or change it. It uses the first 9 of its 12 layers, because the middle ones showed better what a sentence *does* than what it is *about*. The result is the average over its tokens: 768 numbers.

**2. From numbers to a score.** A logistic regression: multiply each number by its weight and add them up.

$$z = w\cdot x + b$$

$z$ is limited to between −4.6 and 4.6 (1 % and 99 %), so that one odd sentence cannot give it total certainty.

**3. Adding what the rules think.** A second, very small regression, combines $z$ with the kind given by the rules:

$$p = \frac{1}{1+e^{-(a\,z + c_{\text{kind}})}}$$

Each kind has its own $c$. This way the model learns how much to trust the rules when they say "step", or when they say "definition".

**4. Warning.** Only if it disagrees with the rules and is more than 60 % sure.

All the weights fit in `data/opinion.json`, some 8 KB. The model takes 1.1 GB, and is only downloaded if you ask for it.

## How the weights were trained

`train.py` needs labelled sentences: 600, two hundred per language, from several kinds of documents. They are not in the repository, because many come from texts that cannot be redistributed. Most of the labels were given by another language model, with some review.

Two traps had to be avoided.

**Sentences from the same document look alike.** If some are used for training and others for the exam, the model gets marks for recognising the document. That is why everything is split **by document** (`GroupKFold`): the five groups never share one.

**The second regression must not see predictions that were too easy.** The first one does very well on the sentences it was trained with. If the second learned from those scores, it would trust it too much. So it learns from the scores the first one gives to documents **it has not seen**:

From `chejov/train.py`:

```python
    for a, b in GroupKFold(5).split(X, groups=g):  # what it would say about sentences it has not seen
        v, c = vector(a)
        z[b] = [clamp(q) for q in X[b] @ v + c]
```

This is called *stacking*. With 768 numbers and 600 sentences it would also be easy to learn by heart, so the first regression has strong regularisation (`C=1e-3`).

## What it is worth

| Sentences | It marks | The rule was wrong in |
|---|---|---|
| 600 of its own, on documents it had not seen | 37 | 22 |
| 320 from medical abstracts (PubMed), in English | 11 | 10 |

When it speaks, it is worth looking. But it stays quiet about most errors: the rules fail on 111 of those 600. The 60 % was chosen looking at these same sentences, so on others it may do somewhat worse.

## Why it does not break the rest

- The version of the model is a fixed commit, and each file is checked against its SHA-256 when it is loaded.
- Each sentence goes in on its own. Changing one does not affect the opinion about another.
- On the same computer, the result is always the same. Between different ones the last decimal can change, and with it a sentence that is right at 60 %. That is why it is outside of what chejov guarantees.
