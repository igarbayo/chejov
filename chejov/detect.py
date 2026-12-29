"""Decides on its own what a concept is, with evidence that can be shown.

- Grade A: the text introduces it (names it, defines it or highlights it). Every rule applies.
- Grade B: it is specific to this text (a word that is rare in general language, or an expression that repeats), but
  nobody introduces it. This gives a warning.

No word is lost: whatever does not reach B is kept in the rest, with its score.
"""
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from . import reference
from .concepts import apariciones
from .document import Documento
from .symbols import como_clave

SABIDO = {f"$\\mathbb{{{x}}}$" for x in "NZQRC"}
CLAVE, CLAVE_COMPUESTA, LARGO, LARGO_B = 0.3, 0.06, 8, 4
POCO = 1000  # en un texto corto, salir una vez no dice nada: se cuenta como si tuviera estas palabras más


@dataclass
class Pista:
    texto: str
    grado: str                                   # A | B
    pruebas: list = field(default_factory=list)  # por qué, en palabras
    intro: tuple | None = None                   # aparición donde se presenta
    fuerza: float = 0.0
    peso: float = 0.0                            # C-value: para ordenar los avisos


class Rareza:
    """How many times more often a word appears here than in general language."""

    def __init__(self, doc: Documento):
        self.n, self.df = reference.cargar(doc.l.codigo)
        self.tf = Counter(doc.lema(t.texto) for f in doc.fs for t in f.tokens if t.clase == "nominal")
        self.total = sum(self.tf.values()) + POCO
        self.formas = defaultdict(set)
        for w, xs in doc.r.d.items():
            for l, _ in xs:
                if l in self.tf:
                    self.formas[l].add(w)
        self.cache: dict = {}

    def __call__(self, l: str) -> float:
        if l not in self.cache:
            general = max([self.df.get(l, 0), *(self.df.get(w, 0) for w in self.formas[l])])
            self.cache[l] = (self.tf[l] / self.total) / ((general + 1) / self.n)
        return self.cache[l]


def compuestos(doc: Documento) -> dict[tuple, list[tuple[int, int, int]]]:
    """Every expression of one to LARGO content words, with its occurrences."""
    r = defaultdict(list)
    for i, f in enumerate(doc.fs):
        for s in f.sintagmas:
            n = [t for t in s if t.clase == "nominal"]
            ls = [doc.lema(t.texto) for t in n]
            for a in range(len(n)):
                for b in range(a, min(len(n), a + LARGO)):
                    r[tuple(ls[a:b + 1])].append((i, n[a].pos, n[b].pos + len(n[b].texto)))
    return r


def acto(doc: Documento, x: tuple, rara: bool, fin: bool) -> str:
    """The words that introduce something at this occurrence, or nothing. `fin`: the term reaches the end of the phrase."""
    i, a, b = x
    f, l = doc.fs[i], doc.l
    if f.en_titulo(a) or f.zona(a) not in ("text", "formula"):
        return ""
    u, v = f.tramo(f.oraciones, a)
    antes, tras = f.texto[u:a], f.texto[b:v]
    # El destacado tiene que ser justo el término, no un trozo de algo más largo.
    en = next((z for z in f.destacado if z[0] <= a and b <= z[1]), None)
    if en and not rara and re.search(r"\\item\s*\{?\\text\w+$", f.tex[:en[0]].rstrip()) and f.tex[b:en[1] + 1].strip().rstrip("}").endswith(":"):
        return ""  # «\item \textbf{Vantaxe:}» es un rótulo
    if en and not re.search(r"\w", re.sub(l.art + "$", "", f.texto[en[0]:a])) and not re.search(r"\w", re.sub(r"\w+" + l.adverbio + r"\b", "", f.texto[b:en[1]])):
        return "highlighted"
    if en is None and any(z[0] < b and a < z[1] for z in f.destacado):
        return ""
    if fin and (m := l.antes.search(antes)):
        return "«" + " ".join(m[0].replace("\x01", " ").split()) + " …»"
    if rara and l.solo_art.match(antes) and (m := l.despues.match(tras)):
        return "«… " + " ".join(m[0].replace("\x01", " ").split()).lstrip(", ") + " …»"
    if l.solo_art.match(antes) and re.match(r"\s*:", tras) and "\\item" in f.tex[max(0, u - 12):a]:
        return "list entry"
    return ""


def nombre(doc: Documento, s: list) -> bool:
    """The phrase ends in a noun, maybe followed by adjectives. Words missing from the dictionary count."""
    for t in reversed([t for t in s if t.clase == "nominal"]):
        w = t.texto.lower()
        clases = {e[0] if e[:3] != "VMP" else "A" for _, e in doc.r.d.get(w, ())}
        if "N" in clases or not clases and not w.endswith(doc.l.adverbio):
            return True
        if "A" not in clases:
            return False
    return False


def acto_simbolo(doc: Documento, i: int, ps: list, k: int) -> str:
    """A symbol is introduced if the sentence names it, if it is set equal to something or if its domain is given."""
    f, p, l = doc.fs[i], ps[k], doc.l
    ps = [q for q in ps if q.clave not in ("$", "$$")]
    k = ps.index(p)
    if f.zona(p.ini) != "formula" or f.en_titulo(p.ini):
        return ""
    u, _ = f.tramo(f.oraciones, p.ini)
    ini = next(a for a, b, t in f.zonas if t == "formula" and a <= p.ini < b)
    antes = re.sub(r"\([^()]*\)[\s,]*$", "", f.texto[u:ini].rstrip()).rstrip(" \n\x01,")
    if l.sexa.search(antes):
        return "let … be"
    fin = next(b for a, b, t in f.zonas if t == "formula" and a <= p.ini < b)
    if k == 0 and l.presenta.search(antes) and (m := l.aposicion.match(f.texto[fin:f.tramo(f.oraciones, p.ini)[1]])) \
            and all(q.clave in ("_", "^", "(", ")", ",", "'") or q.simbolo or q.clave.isdigit() for q in ps):
        return "«" + " ".join(m[0].replace("\x01", " ").split()) + " …»"
    if len(ps) == 1:  # «xéranse $B$ mostras»: cuántas hay
        sig = next((t for t in f.tokens if t.pos >= fin), None)
        if sig and sig.clase == "nominal" and sig.texto.lower().endswith(l.plural) and not f.texto[fin:sig.pos].strip(" \n~\x01") and nombre(doc, [sig]):
            return f"«… {sig.texto}»"
    if k == 0:
        # «o número $m$», «mostra $A$»: el nombre va pegado delante.
        s = next((s for s in f.sintagmas if s[0].pos >= u and s[-1].pos + len(s[-1].texto) == len(f.texto[:u]) + len(antes)), None)
        if s and nombre(doc, s):
            return "«" + s[-1].texto + " …»"
        sig = next((q for q in ps[1:] if q.clave not in ("_", "^", "(", ")", ",") and not q.simbolo and not q.clave.isdigit()), None)
        if sig and sig.clave in ("=", "\\in", "\\colon", "\\subset", "\\subseteq"):
            return "set equal to something, or its domain is given"
    return ""


def siglas(doc: Documento) -> dict[tuple, tuple]:
    """acronym -> (full name, where). "receiver operating characteristic (ROC)": the acronym and the words before it are the same if the initials match."""
    r = {}
    for i, f in enumerate(doc.fs):
        for s in f.sintagmas:
            n = [t for t in s if t.clase == "nominal"]
            fin = s[-1].pos + len(s[-1].texto)
            m = re.compile(r"[\s\x01]*\([\s\x01]*([A-ZÁÉÍÓÚÑ]{2,8})[\s\x01]*[),]").match(f.texto, fin)
            if m and len(n) >= 2 and doc.clave(m[1]) == (doc.lema(m[1]),):  # «DE» se confundiría con «de»
                ini = "".join(t.texto[0].upper() for t in n)
                if ini.endswith(m[1]):
                    ks = n[len(ini) - len(m[1]):]
                    r.setdefault((doc.lema(m[1]),), (tuple(doc.lema(t.texto) for t in ks), (i, ks[0].pos, fin)))
    return r


def c_value(veces: dict[tuple, int]) -> dict[tuple, float]:
    """Uses of each expression, minus the average uses of the longer ones that contain it, times the logarithm of its size.

    This is the measure of Frantzi, Ananiadou and Mima (2000), with log2(n + 1) so that single words count too."""
    dentro = defaultdict(list)
    for k, n in veces.items():
        if n > 1:
            for s in {k[a:b] for a in range(len(k)) for b in range(a + 1, len(k) + 1)} - {k}:
                dentro[s].append(n)
    return {k: math.log2(len(k) + 1) * (n - (sum(dentro[k]) / len(dentro[k]) if k in dentro else 0)) for k, n in veces.items()}


def detectar(doc: Documento) -> tuple[list[Pista], list[tuple[str, float]]]:
    """(clues, the rest with its score), in reading order."""
    raro, todos, l = Rareza(doc), compuestos(doc), doc.l
    veces = {k: len(set(v)) for k, v in todos.items()}
    # Una expresión que siempre va dentro de la misma más larga no existe por su cuenta.
    dentro = set()
    for k, n in veces.items():
        for s in (k[1:], k[:-1]):
            if s and veces.get(s) == n and len(s) > 1:
                dentro.add(s)

    def forma(xs):
        c = Counter()
        for i, a, b in xs:
            t = " ".join(re.sub(r"[\x00\x01]", " ", doc.fs[i].texto[a:b]).split())
            c[" ".join(w if w[1:] != w[1:].lower() else w.lower() for w in t.split())] += 1
        return min(c, key=lambda z: (-c[z], z))

    propios = {t.texto.lower(): True for f in doc.fs for t in f.tokens}
    for f in doc.fs:
        for t in f.tokens:  # nombre propio: siempre con mayúscula y sin más mayúsculas dentro
            propios[t.texto.lower()] &= t.texto[0].isupper() and t.texto[1:].islower()
    finales = {(i, s[-1].pos + len(s[-1].texto)) for i, f in enumerate(doc.fs) for s in f.sintagmas}
    tocadas = {k: {t for i, a, b in xs for t in doc.fs[i].texto[a:b].lower().split()} for k, xs in todos.items() if len(k) < 5}

    def suelta(k, clave):
        return clave > CLAVE and k[0] not in l.abreviatura and not (
            all(propios.get(w, False) for w in tocadas[k]) and k[0] not in doc.r.d)

    def expresion(k, clave):
        """It repeats, it is not always part of another one and it is not just any sum of words."""
        compuesta = any((l,) in presentadas for l in k)  # «escala das covariables» no es un término nuevo
        return len(k) <= LARGO_B and k not in dentro and clave > CLAVE_COMPUESTA and veces[k] > 1 + 2 * compuesta \
            and not l.generica & (tocadas[k] | set(k)) and not l.conjuncion & tocadas[k]

    con_sigla = {l: (x, k[0].upper()) for k, (l, x) in reversed(siglas(doc).items())}
    presentadas = {k for k, xs in todos.items() if any(acto(doc, x, False, False) for x in set(xs))}
    r, resto = {}, []
    for k, xs in todos.items():
        clave = max(raro(l) for l in k)
        ps = [(x, p) for x in sorted(set(xs)) if (p := acto(doc, x, clave > CLAVE, (x[0], x[2]) in finales))]
        if k in con_sigla and not doc.fs[con_sigla[k][0][0]].en_titulo(con_sigla[k][0][1]):
            ps = sorted([*ps, (con_sigla[k][0], f"given the acronym {con_sigla[k][1]}")])
        if ps:
            r[k] = Pista(forma(xs), "A", sorted({p for _, p in ps}), ps[0][0], clave)
        elif suelta(k, clave) if len(k) == 1 else expresion(k, clave):
            por = f"{clave:.0f} times more frequent than in general language" if clave >= 2 else "specific to this text"
            r[k] = Pista(forma(xs), "B", [por] + ([f"expression repeated {veces[k]} times"] if len(k) > 1 else []), None, clave)
        elif len(k) == 1:
            resto.append((forma(xs), clave))
    # Si «matriz de confusión» ya está, sus trozos no se presentan aparte salvo que tengan su propio acto.
    largos = {s for k in r if len(k) > 1 for a in range(len(k)) for b in range(a + 1, len(k) + 1) if (s := k[a:b]) != k}
    r = {k: p for k, p in r.items() if p.grado == "A" or k not in largos or veces[k] > max(
        veces[g] for g in r if len(g) > len(k) and any(g[i:i + len(k)] == k for i in range(len(g))))}

    pesos = c_value(veces)
    for k, p in r.items():
        p.peso = pesos[k]
    vistos: dict = {}
    for i, f in enumerate(doc.fs):
        for ps in f.formulas:
            for k, p in enumerate(ps):
                if p.simbolo and como_clave(p) not in SABIDO:
                    c = como_clave(p)
                    v = vistos.setdefault(c, Pista(c, "B", ["symbol"], None, 1.0))
                    v.peso += 1
                    if v.grado == "B" and (q := acto_simbolo(doc, i, ps, k)):
                        vistos[c] = Pista(c, "A", [q], (i, p.ini, p.fin), 1.0, v.peso)
    return [*r.values(), *vistos.values()], sorted(resto, key=lambda z: (-z[1], z[0]))


def completar(doc: Documento, d: dict) -> tuple[dict, dict[str, Pista], list]:
    """Fills in what the person has not decided. What they said always wins."""
    pistas, resto = detectar(doc)
    suyas = {doc.clave(t): c for c, x in d["concepts"].items() for t in [c, *x.get("synonyms", [])]}
    con, usadas = dict(d["concepts"]), {}
    alias, humanas = {s: l for s, (l, _) in siglas(doc).items()}, set(suyas)
    por_clave = {doc.clave(p.texto): p for p in pistas}
    for p in pistas:
        k = doc.clave(p.texto)
        if not k or k in suyas or all(d["words"].get(l) in ("ordinary", "known") for l in k):
            continue
        if k in alias and por_clave.get(alias[k]) is not None and alias[k] not in humanas:
            continue  # la sigla va como sinónimo de su nombre completo
        sin = [por_clave[s].texto if s in por_clave else s[0].upper() for s, l in alias.items() if l == k and s not in humanas]
        con[p.texto], usadas[p.texto] = {"synonyms": sin}, p
        suyas[k] = p.texto
    return {**d, "concepts": con}, usadas, resto
