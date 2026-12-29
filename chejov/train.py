"""Computes the weights of the second opinion from labelled sentences. Only needed if the rules or the labels change.

py -3 -m chejov.train sentences.json [others.json]    writes data/opinion.json; "others" measures it on unseen sentences

Each sentence: {"sentence", "language": gl|es|en, "claims": 1|0, "doc": where it comes from}. Needs scikit-learn, on top
of what opinion needs. The measure splits the documents into five groups and predicts each one with the other four.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

from .claims import sentences
from .dictionary import load
from .document import Document, read
from .language import LANGUAGES
from .opinion import WEIGHTS, clamp, disagrees, embedder, plain, probability
from .recognize import Recognizer

KINDS = ("claim", "definition", "assumption", "about the text", "step", "question", "no verb")


def kind(r: dict, f: dict) -> str:
    """What the rules say about the sentence on its own."""
    z = r[f["language"]]
    c = [o.kind for o in sentences(Document([read("f", re.sub(r"[\\{}$%&#_^~]", " ", f["sentence"]), z)], z))]
    return "claim" if "claim" in c else (c or ["no verb"])[0]


def fit(X, cl, y, g) -> dict:
    """Weights for sentence vectors X, rule kinds cl and labels y. The second step uses out-of-group predictions."""
    def vector(k):
        s = StandardScaler().fit(X[k])
        m = LogisticRegression(C=1e-3, max_iter=1000).fit(s.transform(X[k]), y[k])
        v = m.coef_[0] / s.scale_
        return v, m.intercept_[0] - v @ s.mean_
    z = np.zeros(len(y))
    for a, b in GroupKFold(5).split(X, groups=g):  # what it would say about sentences it has not seen
        v, c = vector(a)
        z[b] = [clamp(q) for q in X[b] @ v + c]
    m = LogisticRegression(C=.1, max_iter=1000).fit(np.c_[z, [[q == c for c in KINDS] for q in cl]], y)
    v, c = vector(np.arange(len(y)))
    return {"vector": [round(float(q), 6) for q in v], "bias": round(float(c), 6), "model": round(float(m.coef_[0][0]), 4),
            "kinds": {q: round(float(m.coef_[0][i + 1] + m.intercept_[0]), 4) for i, q in enumerate(KINDS)}}


def report_accuracy(heading: str, p, cl, y) -> None:
    """Prints how often the rules are right, and how often the second opinion helps."""
    r = np.array([c == "claim" for c in cl])
    d = np.array([disagrees(a, b) for a, b in zip(p, r)])
    print(f"{heading}: the rules are right on {(r == y).sum()} of {len(y)}; {d.sum()} marked as doubtful, and the rule was wrong in {(r != y)[d].sum()}")


def main() -> None:
    z = {k: Recognizer(load(k), LANGUAGES[k]) for k in LANGUAGES}
    embed = embedder()

    def open_document(p):
        fs = json.loads(Path(p).read_text(encoding="utf-8"))
        return (np.array([embed(plain(f["sentence"])) for f in fs]), np.array([kind(z, f) for f in fs]),
                np.array([f["claims"] == 1 for f in fs]), np.array([str(f.get("doc")) for f in fs]))

    def apply_weights(w, X, cl):
        return np.array([probability(w, x, c) for x, c in zip(X.tolist(), cl)])
    X, cl, y, g = open_document(sys.argv[1])
    p = np.zeros(len(y))
    for a, b in GroupKFold(5).split(X, groups=g):
        p[b] = apply_weights(fit(X[a], cl[a], y[a], g[a]), X[b], cl[b])
    report_accuracy("on unseen documents", p, cl, y)
    w = fit(X, cl, y, g)
    if len(sys.argv) > 2:
        X, cl, y, _ = open_document(sys.argv[2])
        report_accuracy(sys.argv[2], apply_weights(w, X, cl), cl, y)
    WEIGHTS.write_text(json.dumps(w, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
