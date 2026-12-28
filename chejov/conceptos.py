"""Decisiones de la persona y apariciones de cada concepto."""
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from .documento import VERBO_DEF, Documento, ErrorEntrada
from .simbolos import como_clave, con_indices

TIPOS = ("corriente", "concepto", "conocido")


def vacias() -> dict:
    return {"version": 1, "palabras": {}, "conceptos": {}}


def validar(d: dict) -> dict:
    if not isinstance(d, dict) or set(d) != {"version", "palabras", "conceptos"} or d["version"] != 1:
        raise ErrorEntrada("decisiones: formato desconocido")
    for p, t in d["palabras"].items():
        if t not in TIPOS:
            raise ErrorEntrada(f"decisiones: «{p}» tiene un tipo desconocido: {t!r}")
    for c, x in d["conceptos"].items():
        if not c.strip() or not isinstance(x, dict) or set(x) - {"sinonimos", "presentado"}:
            raise ErrorEntrada(f"decisiones: concepto mal formado: {c!r}")
        s = x.get("sinonimos", [])
        if not isinstance(s, list) or not all(isinstance(y, str) and y.strip() for y in s):
            raise ErrorEntrada(f"decisiones: sinónimos mal formados en «{c}»")
        a = x.get("presentado")
        if a is not None and (set(a) != {"fichero", "cita", "desde"} or not isinstance(a["desde"], int)):
            raise ErrorEntrada(f"decisiones: «presentado» mal formado en «{c}»")
    return d


def cargar_decisiones(ruta: Path) -> dict:
    return validar(json.loads(ruta.read_text(encoding="utf-8"))) if ruta.exists() else vacias()


def guardar_decisiones(ruta: Path, d: dict) -> None:
    validar(d)
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, ruta)


def ancla(doc: Documento, i: int, pos: int, fin: int) -> dict:
    """Cita literal y única que localiza una aparición aunque el texto se mueva."""
    tex, m = doc.fs[i].tex, 30
    while True:
        a, b = max(0, pos - m), min(len(tex), fin + m)
        if tex.count(tex[a:b]) == 1:
            return {"fichero": doc.fs[i].nombre, "cita": tex[a:b], "desde": pos - a}
        m *= 2


def apariciones(doc: Documento, terminos: dict[str, list[str]]) -> dict[str, list[tuple[int, int, int]]]:
    """concepto -> [(fichero, inicio, fin)], en orden de lectura.

    Una palabra dentro de un término más largo también cuenta. En las fórmulas no: si $n_A$ está en la lista,
    una n con subíndice A es $n_A$ y no $n$.
    """
    arbol: dict = {}
    de_clave: dict = {}
    for c, formas in terminos.items():
        for t in formas:
            k = doc.clave(t)
            if not k:
                raise ErrorEntrada(f"«{t}» no tiene ninguna palabra con contenido")
            if de_clave.setdefault(k, c) != c:
                raise ErrorEntrada(f"«{t}» está en dos conceptos: «{de_clave[k]}» y «{c}»")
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
    """Dónde parece presentarse: destacado, verbo de definición o definición; si no, lo primero."""
    def puntos(x):
        i, a, b = x
        f = doc.fs[i]
        if f.en_titulo(a):
            return -1
        o = f.tramo(f.oraciones, a)
        if f.zona(a) in ("tabla", "figura", "dibujo"):
            return 0
        if f.zona(a) == "fórmula":
            return 1  # un símbolo se explica casi siempre donde sale por primera vez
        return 1 + (4 * any(u <= a and b <= v for u, v in f.destacado) + 2 * bool(VERBO_DEF.search(f.texto, *o))
                + any(u <= a < v for u, v in f.definiciones))
    return max(ap, key=lambda x: (puntos(x), tuple(-y for y in x)))


def terminos(d: dict) -> dict[str, list[str]]:
    return {c: [c, *x.get("sinonimos", [])] for c, x in sorted(d["conceptos"].items())}


def presentado(doc: Documento, c: str, x: dict, ap: list) -> tuple[tuple[int, int, int], bool]:
    """(aparición donde se presenta, si la ha confirmado una persona)."""
    a = x.get("presentado")
    if a is None:
        return propuesta(doc, ap), False
    for i, f in enumerate(doc.fs):
        if f.nombre == a["fichero"]:
            if f.tex.count(a["cita"]) != 1:
                raise ErrorEntrada(f"«{c}»: ha cambiado el texto donde se presentaba ({f.nombre}); vuelve a señalarlo")
            pos = f.tex.index(a["cita"]) + a["desde"]
            for y in ap:
                if y[:2] == (i, pos):
                    return y, True
    raise ErrorEntrada(f"«{c}»: ya no aparece donde se presentaba ({a['fichero']})")


def fichas(doc: Documento) -> list[dict]:
    """Lo que hay que clasificar: una ficha por palabra, con sus frases y los términos posibles."""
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
                ejemplos[l].append({"donde": doc.donde(i, s[j].pos), "texto": " ".join(f.tex[o[0]:o[1]].split()),
                                    "palabra": s[j].texto})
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
                ejemplos[k].append({"donde": doc.donde(i, p.ini), "texto": " ".join(f.tex[o[0]:o[1]].split()),
                                    "palabra": f.tex[p.ini:p.fin]})
                fin = con_indices(f.limpio, p, max(ps[-1].fin, p.fin) + 1)
                if fin > p.fin:
                    t = "$" + " ".join(f.tex[p.ini:fin].split()) + "$"
                    textos[doc.clave(t)][t] += 1
                    sub[k][doc.clave(t)] += 1
    mejor = lambda c: min(c, key=lambda z: (-c[z], z))
    return [{"palabra": l, "forma": mejor(forma[l]), "usos": usos[l], "ejemplos": ejemplos[l][:12],
             "terminos": [{"texto": mejor(textos[k]), "usos": v} for k, v in
                          sorted(sub[l].items(), key=lambda z: (-z[1], len(z[0]), z[0]))[:9]]}
            for l in sorted(usos, key=lambda l: (l[0] == "$", -usos[l], l))]
