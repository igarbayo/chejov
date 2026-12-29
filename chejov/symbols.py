"""Reads the formulas: splits them into pieces and separates the symbols, which have to be decided, from the operators."""
import argparse
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .recognize import cerrar_llave, lectura

ADORNO = """hat widehat bar overline underline tilde widetilde vec dot ddot mathbb mathcal mathbf mathsf mathfrak
mathit boldsymbol bm mathrm""".split()
LETRA = """alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi varpi rho
varrho sigma varsigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega
ell""".split()
# Lo que no hay que presentar. Una orden que no esté aquí se trata como un símbolo por decidir.
OPERADOR = """frac dfrac tfrac sqrt sum prod int iint oint lim limsup liminf max min sup inf arg log ln exp sin cos tan
det dim ker gcd Pr deg in notin ni subset subseteq supset supseteq cup cap bigcup bigcap setminus emptyset varnothing
times cdot cdots ldots dots vdots ddots div pm mp ast star circ bullet oplus otimes leq le geq ge neq ne equiv approx
sim simeq cong propto ll gg prec succ mid nmid parallel perp to mapsto rightarrow leftarrow Rightarrow Leftarrow
Leftrightarrow leftrightarrow longrightarrow implies iff xrightarrow xleftarrow forall exists neg land lor wedge vee
infty partial nabla prime lvert rvert lVert rVert vert Vert langle rangle lfloor rfloor lceil rceil colon binom dbinom
tbinom underbrace overbrace substack stackrel overset underset top bot dagger angle triangle square""".split()
MUDA = """left right big Big bigg Bigg bigl bigr Bigl Bigr biggl biggr Biggl Biggr quad qquad displaystyle textstyle
scriptstyle ensuremath limits nolimits nonumber notag hline middle""".split()
TEXTO = "text textrm textbf textit texttt textsf mbox operatorname".split()
PIEZA = re.compile(r"\\[a-zA-Z]+\*?|\\.|[^\W\d_]|\d+(?:(?:[.,]|\{,\})\d+)*|\S", re.S)


@dataclass(frozen=True)
class Pieza:
    clave: str
    ini: int
    fin: int
    simbolo: bool  # hay que decidir qué es


def piezas(t: str, ini: int, fin: int) -> list[Pieza]:
    """All the pieces of t[ini:fin], in order and without braces or spaces."""
    r, i = [], ini
    while m := PIEZA.search(t, i, fin):
        s, i = m[0], m.end()
        orden = s[1:].rstrip("*") if re.match(r"\\[a-zA-Z]", s) else ""
        if s in "{}&\x00\x01" or orden in MUDA or (s[0] == "\\" and not orden and s[1] in " ,;:!\\\n()[]"):
            continue
        if orden in ("begin", "end"):
            i = cerrar_llave(t, i)
        elif orden in TEXTO or orden in ADORNO:
            a = re.compile(r"\s*").match(t, i).end()
            if a >= fin:
                raise ValueError(f"\\{orden} without an argument on line {t.count(chr(10), 0, m.start()) + 1}")
            if t[a] == "{":
                b = cerrar_llave(t, a)
                da, db = a + 1, b - 1
            else:
                da, db = a, PIEZA.match(t, a).end()
                b = db
            if orden in TEXTO or (orden == "mathrm" and len(t[da:db].strip()) > 1):
                r.append(Pieza("«" + " ".join(t[da:db].split()) + "»", m.start(), b, False))
                i = b
                continue
            dentro = piezas(t, da, db)
            nombre = orden.replace("wide", "").replace("bm", "boldsymbol")
            if len(dentro) == 1 and (dentro[0].simbolo or dentro[0].clave.isdigit()):
                r.append(Pieza("\\%s{%s}" % (nombre, dentro[0].clave), m.start(), b, True))
            else:  # \widehat{\mathrm{CV}}, \boldsymbol{\pi(x)}: el adorno va aparte
                r += [Pieza("\\" + nombre, m.start(), m.end(), False), *dentro]
            i = b
        elif orden:
            r.append(Pieza("\\" + orden, *m.span(), orden not in OPERADOR))
        else:
            r.append(Pieza(s.replace("{,}", ","), *m.span(), s.isalpha()))
    return r


def clave(termino: str) -> tuple[str, ...]:
    """Pieces of a symbol written by a person between dollar signs: $n_A$ -> ($n$, _, $A$)."""
    r = piezas(termino, 1, len(termino) - 1)
    if not r or not r[0].simbolo:
        raise ValueError(f"«{termino}» does not start with a symbol")
    return tuple(como_clave(p) for p in r)


def como_clave(p: Pieza) -> str:
    return f"${p.clave}$"  # entre dólares, para no chocar nunca con una palabra


def con_indices(t: str, p: Pieza, fin: int) -> int:
    """End of the symbol with its subscripts and superscripts."""
    i = p.fin
    while m := re.compile(r"\s*[_^]\s*").match(t, i, fin):
        i = m.end()
        if t[i] == "{":
            i = cerrar_llave(t, i)
        else:
            q = PIEZA.match(t, i)
            i = q.end()
            if re.match(r"\\[a-zA-Z]", q[0]) and i < len(t) and t[i] == "{":
                i = cerrar_llave(t, i)
    return i


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("tex", nargs="+", type=Path)
    usos, primera = Counter(), {}
    for f in a.parse_args().tex:
        tex = f.read_text(encoding="utf-8")
        l = lectura(tex)
        for u, v, tipo in l.zonas:
            for p in piezas(l.limpio, u, v) if tipo == "formula" else ():
                if p.simbolo:
                    usos[p.clave] += 1
                    primera.setdefault(p.clave, f"{f.parent.name}/{f.name}:{tex.count(chr(10), 0, p.ini) + 1}")
    sys.stdout.write("symbol\tuses\tfirst\n")
    for k in sorted(usos, key=lambda k: (-usos[k], k)):
        sys.stdout.write(f"{k}\t{usos[k]}\t{primera[k]}\n")


if __name__ == "__main__":
    main()
