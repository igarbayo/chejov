"""Lista de símbolos de las fórmulas: letra con sus adornos (\\hat, \\mathbf...), sin los subíndices.

De momento solo lista; los criterios no los usan.
"""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from .reconocer import ORDEN, cerrar_llave

FORMULA = re.compile(r"\\begin\{(equation|align|gather)(\*?)\}(.*?)\\end\{\1\2\}|(?<!\\)\\\[(.*?)(?<!\\)\\\]|(?<!\\)\$\$(.*?)\$\$"
                     r"|(?<!\\)\$((?:\\.|[^$\\])*)\$", re.S)
ADORNO = "hat widehat bar overline tilde widetilde vec dot mathbb mathcal mathbf boldsymbol mathrm operatorname".split()
GRIEGA = """alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi rho sigma
tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Phi Psi Omega ell""".split()
PIEZA = re.compile(r"\\(?:%s)(?![a-zA-Z])\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|(\\[a-zA-Z]+|[a-zA-Z]))|\\([a-zA-Z]+)|([a-zA-Z])"
                   % "|".join(ADORNO))
MUDO = re.compile(r"\\(?:label|text|mbox|tag|begin|end|ref|eqref)\{[^{}]*\}")


def simbolos(tex: str) -> tuple[list[tuple[str, int]], Counter]:
    sin = re.sub(r"(?m)(?<!\\)%.*$", lambda m: " " * len(m[0]), tex)
    i = 0
    while m := ORDEN.search(sin, i):  # código R, citas y etiquetas: fuera, que llevan $ dentro
        i = cerrar_llave(sin, m.end())
        sin = sin[:m.start()] + re.sub(r"[^\n]", " ", sin[m.start():i]) + sin[i:]
    r, otras = [], Counter()
    for m in FORMULA.finditer(sin):
        g = next(i for i in (3, 4, 5, 6) if m[i] is not None)
        t = MUDO.sub(lambda x: " " * len(x[0]), m[g])
        for p in PIEZA.finditer(t):
            if p[3] and p[3] not in GRIEGA:
                otras["\\" + p[3]] += 1
            else:
                r.append((re.sub(r"\s+", "", p[0]).replace("widehat", "hat"), m.start(g) + p.start()))
    return r, otras


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("tex", nargs="+", type=Path)
    usos, primera, otras = Counter(), {}, Counter()
    for f in a.parse_args().tex:
        tex = f.read_text(encoding="utf-8")
        s, o = simbolos(tex)
        otras += o
        for k, p in s:
            usos[k] += 1
            primera.setdefault(k, f"{f.parent.name}/{f.name}:{tex.count(chr(10), 0, p) + 1}")
    sys.stdout.write("simbolo\tusos\tprimera\n")
    for k in sorted(usos, key=lambda k: (-usos[k], k)):
        sys.stdout.write(f"{k}\t{usos[k]}\t{primera[k]}\n")
    print("órdenes no tratadas:", dict(sorted(otras.items())), file=sys.stderr)


if __name__ == "__main__":
    main()
