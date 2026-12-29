"""Calcula los pesos de la segunda opinión con frases etiquetadas. Solo hace falta si cambian las reglas o las etiquetas.

py -3 -m chejov.entrenar frases.json [otras.json]    escribe datos/opinion.json; con «otras» mide en frases que no ha visto

Cada frase: {"frase", "lingua": gl|es|en, "afirma": 1|0, "doc": de dónde sale}. Necesita scikit-learn, además de lo de opinion.
La medida reparte los documentos en cinco grupos y predice cada uno con los otros cuatro.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

from .afirmaciones import oraciones
from .diccionario import cargar
from .documento import Documento, leer
from .idioma import IDIOMAS
from .opinion import PESOS, acotar, contraria, lector, llano, probabilidad
from .reconocer import Reconocedor

CLASES = ("afirmación", "definición", "supuesto", "del texto", "paso", "pregunta", "sin verbo")


def clase(r: dict, f: dict) -> str:
    """Lo que dicen las reglas de la frase suelta."""
    z = r[f["lingua"]]
    c = [o.clase for o in oraciones(Documento([leer("f", re.sub(r"[\\{}$%&#_^~]", " ", f["frase"]), z)], z))]
    return "afirmación" if "afirmación" in c else (c or ["sin verbo"])[0]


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
    return {"vector": [round(float(q), 6) for q in v], "fijo": round(float(c), 6), "modelo": round(float(m.coef_[0][0]), 4),
            "clases": {q: round(float(m.coef_[0][i + 1] + m.intercept_[0]), 4) for i, q in enumerate(CLASES)}}


def cuenta(titulo: str, p, cl, y) -> None:
    r = np.array([c == "afirmación" for c in cl])
    d = np.array([contraria(a, b) for a, b in zip(p, r)])
    print(f"{titulo}: las reglas aciertan {(r == y).sum()} de {len(y)}; marca {d.sum()} dudosas y en {(r != y)[d].sum()} la regla estaba mal")


def main() -> None:
    z = {k: Reconocedor(cargar(k), IDIOMAS[k]) for k in IDIOMAS}
    mira = lector()

    def abrir(p):
        fs = json.loads(Path(p).read_text(encoding="utf-8"))
        return (np.array([mira(llano(f["frase"])) for f in fs]), np.array([clase(z, f) for f in fs]),
                np.array([f["afirma"] == 1 for f in fs]), np.array([str(f.get("doc")) for f in fs]))

    def aplica(w, X, cl):
        return np.array([probabilidad(w, x, c) for x, c in zip(X.tolist(), cl)])
    X, cl, y, g = abrir(sys.argv[1])
    p = np.zeros(len(y))
    for a, b in GroupKFold(5).split(X, groups=g):
        p[b] = aplica(ajustar(X[a], cl[a], y[a], g[a]), X[b], cl[b])
    cuenta("en documentos que no ha visto", p, cl, y)
    w = ajustar(X, cl, y, g)
    if len(sys.argv) > 2:
        X, cl, y, _ = abrir(sys.argv[2])
        cuenta(sys.argv[2], aplica(w, X, cl), cl, y)
    PESOS.write_text(json.dumps(w, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
