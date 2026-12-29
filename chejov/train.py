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

from .claims import oraciones
from .dictionary import cargar
from .document import Documento, leer
from .language import IDIOMAS
from .opinion import PESOS, acotar, contraria, lector, llano, probabilidad
from .recognize import Reconocedor

CLASES = ("claim", "definition", "assumption", "about the text", "step", "question", "no verb")


def clase(r: dict, f: dict) -> str:
    """What the rules say about the sentence on its own."""
    z = r[f["language"]]
    c = [o.clase for o in oraciones(Documento([leer("f", re.sub(r"[\\{}$%&#_^~]", " ", f["sentence"]), z)], z))]
    return "claim" if "claim" in c else (c or ["no verb"])[0]


def ajustar(X, cl, y, g) -> dict:
    def vector(k):
        s = StandardScaler().fit(X[k])
        m = LogisticRegression(C=1e-3, max_iter=1000).fit(s.transform(X[k]), y[k])
        v = m.coef_[0] / s.scale_
        return v, m.intercept_[0] - v @ s.mean_
    z = np.zeros(len(y))
    for a, b in GroupKFold(5).split(X, groups=g):  # lo que diría de frases que no ha visto
        v, c = vector(a)
        z[b] = [acotar(q) for q in X[b] @ v + c]
    m = LogisticRegression(C=.1, max_iter=1000).fit(np.c_[z, [[q == c for c in CLASES] for q in cl]], y)
    v, c = vector(np.arange(len(y)))
    return {"vector": [round(float(q), 6) for q in v], "bias": round(float(c), 6), "model": round(float(m.coef_[0][0]), 4),
            "kinds": {q: round(float(m.coef_[0][i + 1] + m.intercept_[0]), 4) for i, q in enumerate(CLASES)}}


def cuenta(titulo: str, p, cl, y) -> None:
    r = np.array([c == "claim" for c in cl])
    d = np.array([contraria(a, b) for a, b in zip(p, r)])
    print(f"{titulo}: the rules are right on {(r == y).sum()} of {len(y)}; {d.sum()} marked as doubtful, and the rule was wrong in {(r != y)[d].sum()}")


def main() -> None:
    z = {k: Reconocedor(cargar(k), IDIOMAS[k]) for k in IDIOMAS}
    mira = lector()

    def abrir(p):
        fs = json.loads(Path(p).read_text(encoding="utf-8"))
        return (np.array([mira(llano(f["sentence"])) for f in fs]), np.array([clase(z, f) for f in fs]),
                np.array([f["claims"] == 1 for f in fs]), np.array([str(f.get("doc")) for f in fs]))

    def aplica(w, X, cl):
        return np.array([probabilidad(w, x, c) for x, c in zip(X.tolist(), cl)])
    X, cl, y, g = abrir(sys.argv[1])
    p = np.zeros(len(y))
    for a, b in GroupKFold(5).split(X, groups=g):
        p[b] = aplica(ajustar(X[a], cl[a], y[a], g[a]), X[b], cl[b])
    cuenta("on unseen documents", p, cl, y)
    w = ajustar(X, cl, y, g)
    if len(sys.argv) > 2:
        X, cl, y, _ = abrir(sys.argv[2])
        cuenta(sys.argv[2], aplica(w, X, cl), cl, y)
    PESOS.write_text(json.dumps(w, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
