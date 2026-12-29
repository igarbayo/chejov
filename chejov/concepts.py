"""Decisions made by the person, and occurrences of each concept."""
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from .document import VERBO_DEF, Documento, ErrorEntrada
from .symbols import como_clave, con_indices

TIPOS = ("ordinary", "concept", "known")


def vacias() -> dict:
    return {"version": 1, "words": {}, "concepts": {}}


def validar(d: dict) -> dict:
    if not isinstance(d, dict) or set(d) != {"version", "words", "concepts"} or d["version"] != 1:
        raise ErrorEntrada("decisions: unknown format")
    for p, t in d["words"].items():
        if t not in TIPOS:
            raise ErrorEntrada(f"decisions: «{p}» has an unknown type: {t!r}")
    for c, x in d["concepts"].items():
        if not c.strip() or not isinstance(x, dict) or set(x) - {"synonyms", "introduced"}:
            raise ErrorEntrada(f"decisions: malformed concept: {c!r}")
        s = x.get("synonyms", [])
        if not isinstance(s, list) or not all(isinstance(y, str) and y.strip() for y in s):
            raise ErrorEntrada(f"decisions: malformed synonyms in «{c}»")
        a = x.get("introduced")
        if a is not None and (set(a) != {"file", "quote", "offset"} or not isinstance(a["offset"], int)):
            raise ErrorEntrada(f"decisions: malformed introduced in «{c}»")
    return d


def cargar_decisiones(ruta: Path) -> dict:
    return validar(json.loads(ruta.read_text(encoding="utf-8"))) if ruta.exists() else vacias()


def guardar_decisiones(ruta: Path, d: dict) -> None:
    validar(d)
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, ruta)


def ancla(doc: Documento, i: int, pos: int, fin: int) -> dict:
    """A literal, unique quote that locates an occurrence even if the text moves."""
    tex, m = doc.fs[i].tex, 30
    while True:
        a, b = max(0, pos - m), min(len(tex), fin + m)
        if tex.count(tex[a:b]) == 1:
            return {"file": doc.fs[i].nombre, "quote": tex[a:b], "offset": pos - a}
        m *= 2


def apariciones(doc: Documento, terminos: dict[str, list[str]]) -> dict[str, list[tuple[int, int, int]]]:
    """concept -> [(file, start, end)], in reading order.

    A word inside a longer term counts too. Not in formulas: if $n_A$ is in the list, an n with subscript A is $n_A$
    and not $n$.
    """
    arbol: dict = {}
    de_clave: dict = {}
    for c, formas in terminos.items():
        for t in formas:
            k = doc.clave(t)
            if not k:
                raise ErrorEntrada(f"«{t}» has no content word")
            if de_clave.setdefault(k, c) != c:
                raise ErrorEntrada(f"«{t}» is in two concepts: «{de_clave[k]}» and «{c}»")
            nodo = arbol
            for x in k:
                nodo = nodo.setdefault(x, {})
            nodo[None] = c
    r: dict = {c: set() for c in terminos}
    for i, f in enumerate(doc.fs):
        for s in f.sintagmas:
            n = [t for t in s if t.clase == "nominal"]
            ls = [doc.lema(t.texto) for t in n]
            for a in range(len(n)):
                nodo = arbol
                for b in range(a, len(n)):
                    nodo = nodo.get(ls[b])
                    if nodo is None:
                        break
                    if None in nodo:
                        r[nodo[None]].add((i, n[a].pos, n[b].pos + len(n[b].texto)))
        for ps in f.formulas:
            ks = [como_clave(p) for p in ps]
            for a in range(len(ps)):
                nodo, mejor = arbol, None
                for b in range(a, len(ps)):
                    nodo = nodo.get(ks[b])
                    if nodo is None:
                        break
                    if None in nodo:
                        mejor = nodo[None], (i, ps[a].ini, ps[b].fin)
                if mejor:
                    r[mejor[0]].add(mejor[1])
    return {c: sorted(v) for c, v in r.items()}


def propuesta(doc: Documento, ap: list[tuple[int, int, int]]) -> tuple[int, int, int]:
    """Where it seems to be introduced: highlighted, defining verb or definition; otherwise, the first one."""
    def puntos(x):
        i, a, b = x
        f = doc.fs[i]
        if f.en_titulo(a):
            return -1
        o = f.tramo(f.oraciones, a)
        if f.zona(a) in ("table", "figure", "drawing"):
            return 0
        if f.zona(a) == "formula":
            return 1  # un símbolo se explica casi siempre donde sale por primera vez
        return 1 + (4 * any(u <= a and b <= v for u, v in f.destacado) + 2 * bool(VERBO_DEF.search(f.texto, *o))
                + any(u <= a < v for u, v in f.definiciones))
    return max(ap, key=lambda x: (puntos(x), tuple(-y for y in x)))


def terminos(d: dict) -> dict[str, list[str]]:
    return {c: [c, *x.get("synonyms", [])] for c, x in sorted(d["concepts"].items())}


def presentado(doc: Documento, c: str, x: dict, ap: list) -> tuple[tuple[int, int, int], bool]:
    """(occurrence where it is introduced, whether a person confirmed it)."""
    a = x.get("introduced")
    if a is None:
        return propuesta(doc, ap), False
    for i, f in enumerate(doc.fs):
        if f.nombre == a["file"]:
            if f.tex.count(a["quote"]) != 1:
                raise ErrorEntrada(f"«{c}»: the text where it was introduced has changed ({f.nombre}); point it out again")
            pos = f.tex.index(a["quote"]) + a["offset"]
            for y in ap:
                if y[:2] == (i, pos):
                    return y, True
    raise ErrorEntrada(f"«{c}»: it no longer appears where it was introduced ({a['file']})")


def fichas(doc: Documento) -> list[dict]:
    """What has to be classified: one card per word, with its sentences and the possible terms."""
    usos, ejemplos, sub, forma = Counter(), defaultdict(list), defaultdict(Counter), defaultdict(Counter)
    textos: dict = defaultdict(Counter)
    for i, f in enumerate(doc.fs):
        for s in f.sintagmas:
            n = [j for j, t in enumerate(s) if t.clase == "nominal"]
            for j in n:
                l = doc.lema(s[j].texto)
                usos[l] += 1
                forma[l][s[j].texto if s[j].texto[1:] != s[j].texto[1:].lower() else s[j].texto.lower()] += 1
                o = f.tramo(f.oraciones, s[j].pos)
                ejemplos[l].append({"where": doc.donde(i, s[j].pos), "text": " ".join(f.tex[o[0]:o[1]].split()),
                                    "word": s[j].texto})
            for x in range(len(n)):
                for y in range(x + 1, min(len(n), x + 5)):
                    ts = s[n[x]:n[y] + 1]
                    k = tuple(doc.lema(t.texto) for t in ts if t.clase == "nominal")
                    textos[k][" ".join(t.texto if t.texto[1:] != t.texto[1:].lower() else t.texto.lower() for t in ts)] += 1
                    for l in set(k):
                        sub[l][k] += 1
        for ps in f.formulas:
            for p in ps:
                if not p.simbolo:
                    continue
                k = como_clave(p)
                usos[k] += 1
                forma[k][k] += 1
                o = f.tramo(f.oraciones, p.ini)
                ejemplos[k].append({"where": doc.donde(i, p.ini), "text": " ".join(f.tex[o[0]:o[1]].split()),
                                    "word": f.tex[p.ini:p.fin]})
                fin = con_indices(f.limpio, p, max(ps[-1].fin, p.fin) + 1)
                if fin > p.fin:
                    t = "$" + " ".join(f.tex[p.ini:fin].split()) + "$"
                    textos[doc.clave(t)][t] += 1
                    sub[k][doc.clave(t)] += 1
    mejor = lambda c: min(c, key=lambda z: (-c[z], z))
    return [{"word": l, "form": mejor(forma[l]), "uses": usos[l], "examples": ejemplos[l][:12],
             "terms": [{"text": mejor(textos[k]), "uses": v} for k, v in
                          sorted(sub[l].items(), key=lambda z: (-z[1], len(z[0]), z[0]))[:9]]}
            for l in sorted(usos, key=lambda l: (l[0] == "$", -usos[l], l))]
