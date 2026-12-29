"""Reads the formulas: splits them into pieces and separates the symbols, which have to be decided, from the operators."""
import argparse
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .recognize import close_brace, read_latex

ACCENTS = """hat widehat bar overline underline tilde widetilde vec dot ddot mathbb mathcal mathbf mathsf mathfrak
mathit boldsymbol bm mathrm""".split()
LETTERS = """alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi varpi rho
varrho sigma varsigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega
ell""".split()
# What does not have to be introduced. A command that is not here is treated as a symbol to be decided.
OPERATORS = """frac dfrac tfrac sqrt sum prod int iint oint lim limsup liminf max min sup inf arg log ln exp sin cos tan
det dim ker gcd Pr deg in notin ni subset subseteq supset supseteq cup cap bigcup bigcap setminus emptyset varnothing
times cdot cdots ldots dots vdots ddots div pm mp ast star circ bullet oplus otimes leq le geq ge neq ne equiv approx
sim simeq cong propto ll gg prec succ mid nmid parallel perp to mapsto rightarrow leftarrow Rightarrow Leftarrow
Leftrightarrow leftrightarrow longrightarrow implies iff xrightarrow xleftarrow forall exists neg land lor wedge vee
infty partial nabla prime lvert rvert lVert rVert vert Vert langle rangle lfloor rfloor lceil rceil colon binom dbinom
tbinom underbrace overbrace substack stackrel overset underset top bot dagger angle triangle square""".split()
SILENT = """left right big Big bigg Bigg bigl bigr Bigl Bigr biggl biggr Biggl Biggr quad qquad displaystyle textstyle
scriptstyle ensuremath limits nolimits nonumber notag hline middle""".split()
TEXT = "text textrm textbf textit texttt textsf mbox operatorname".split()
PIECE = re.compile(r"\\[a-zA-Z]+\*?|\\.|[^\W\d_]|\d+(?:(?:[.,]|\{,\})\d+)*|\S", re.S)


@dataclass(frozen=True)
class Piece:
    """A piece of a formula and where it is."""

    key: str
    start: int
    end: int
    is_symbol: bool  # it has to be decided what it is


def pieces(t: str, start: int, end: int) -> list[Piece]:
    """All the pieces of t[start:end], in order and without braces or spaces."""
    r, i = [], start
    while m := PIECE.search(t, i, end):
        s, i = m[0], m.end()
        order = s[1:].rstrip("*") if re.match(r"\\[a-zA-Z]", s) else ""
        if s in "{}&\x00\x01" or order in SILENT or (s[0] == "\\" and not order and s[1] in " ,;:!\\\n()[]"):
            continue
        if order in ("begin", "end"):
            i = close_brace(t, i)
        elif order in TEXT or order in ACCENTS:
            a = re.compile(r"\s*").match(t, i).end()
            if a >= end:
                raise ValueError(f"\\{order} without an argument on line {t.count(chr(10), 0, m.start()) + 1}")
            if t[a] == "{":
                b = close_brace(t, a)
                da, db = a + 1, b - 1
            else:
                da, db = a, PIECE.match(t, a).end()
                b = db
            if order in TEXT or (order == "mathrm" and len(t[da:db].strip()) > 1):
                r.append(Piece("«" + " ".join(t[da:db].split()) + "»", m.start(), b, False))
                i = b
                continue
            inside = pieces(t, da, db)
            name = order.replace("wide", "").replace("bm", "boldsymbol")
            if len(inside) == 1 and (inside[0].is_symbol or inside[0].key.isdigit()):
                r.append(Piece("\\%s{%s}" % (name, inside[0].key), m.start(), b, True))
            else:  # \widehat{\mathrm{CV}}, \boldsymbol{\pi(x)}: the accent goes apart
                r += [Piece("\\" + name, m.start(), m.end(), False), *inside]
            i = b
        elif order:
            r.append(Piece("\\" + order, *m.span(), order not in OPERATORS))
        else:
            r.append(Piece(s.replace("{,}", ","), *m.span(), s.isalpha()))
    return r


def key(term: str) -> tuple[str, ...]:
    """Pieces of a symbol written by a person between dollar signs: $n_A$ -> ($n$, _, $A$)."""
    r = pieces(term, 1, len(term) - 1)
    if not r or not r[0].is_symbol:
        raise ValueError(f"«{term}» does not start with a symbol")
    return tuple(as_key(p) for p in r)


def as_key(p: Piece) -> str:
    """The piece as it is compared with the terms of the concepts."""
    return f"${p.key}$"  # between dollar signs, so that it never clashes with a word


def with_scripts(t: str, p: Piece, end: int) -> int:
    """End of the symbol with its subscripts and superscripts."""
    i = p.end
    while m := re.compile(r"\s*[_^]\s*").match(t, i, end):
        i = m.end()
        if t[i] == "{":
            i = close_brace(t, i)
        else:
            q = PIECE.match(t, i)
            i = q.end()
            if re.match(r"\\[a-zA-Z]", q[0]) and i < len(t) and t[i] == "{":
                i = close_brace(t, i)
    return i


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("tex", nargs="+", type=Path)
    uses, first = Counter(), {}
    for f in a.parse_args().tex:
        tex = f.read_text(encoding="utf-8")
        l = read_latex(tex)
        for u, v, type_name in l.zones:
            for p in pieces(l.cleaned, u, v) if type_name == "formula" else ():
                if p.is_symbol:
                    uses[p.key] += 1
                    first.setdefault(p.key, f"{f.parent.name}/{f.name}:{tex.count(chr(10), 0, p.start) + 1}")
    sys.stdout.write("symbol\tuses\tfirst\n")
    for k in sorted(uses, key=lambda k: (-uses[k], k)):
        sys.stdout.write(f"{k}\t{uses[k]}\t{first[k]}\n")


if __name__ == "__main__":
    main()
