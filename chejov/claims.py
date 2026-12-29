"""Finds the claims of the text and what each one rests on.

Claim: a sentence with a finite verb that says how something is. Questions, definitions, assumptions, what the text says
about itself and the steps the author takes are not claims; all of those are counted apart, nothing disappears.

Support: evidence one can point at (citation, table, figure, equation, computed number). "Por iso…" (therefore) or
"Isto…" (this) inherit the support of the previous sentence. A claim is supported if following those links leads to some
evidence: a least fixed point. This does not say whether the evidence proves the claim, only whether it is there and where.
"""
import re
from collections import defaultdict
from dataclasses import dataclass, field

from .document import Documento, ErrorEntrada
from .recognize import cerrar_llave

FUERTE, DEBIL = "strong", "weak"
S = r"[\s\x00\x01]"

NOTA_AUTOR = re.compile(r"\\(?:pendente|pendiente|todo|nota|fixme)\s*(?:\[[^\]]*\])?\{", re.I)
# Pruebas que se ven sin órdenes de LaTeX: «[12]», «(Breiman, 2001)», «Breiman et al. (2001)», «táboa 3».
CITA_VISTA = re.compile(r"(?<!interval )(?<!intervalo )\[[1-9]\d*(?:\s*[,;–-]\s*\d+)*\]|\([^()]*[A-ZÁÉÍÓÚÑ][^()]*\b(?:1[89]|20)\d\d[a-z]?\b[^()]*\)|[A-ZÁÉÍÓÚÑ]\w+(?: et al\.?,?| (?:y|e|and|&) [A-ZÁÉÍÓÚÑ]\w+)?\s\((?:1[89]|20)\d\d[a-z]?\)")
VISTA = re.compile(r"\b(?:t[áa]boa|tabla|table|figura|figure|fig\.)\s(\d+)", re.I)
ENTORNO = re.compile(r"\\begin\{(figure|table|equation|align|gather|multline|eqnarray|theorem|lemma|proposition|corollary|definition|proof)\*?\}"
                     r".*?\\end\{\1\*?\}", re.S)
NOMBRE = {"figure": "figure", "table": "table", "theorem": "theorem", "lemma": "lemma", "proposition": "proposition",
          "corollary": "corollary", "definition": "definition", "proof": "proof"}
# En un PDF el pie es texto corrido: «Figura 4.4: Clasificación dunha nube de puntos».
PIE = re.compile(r"^(?:figura|figure|fig\.|t[áa]boa|tabla|table|cadro|cuadro)\s\d[\d.]*\s?[:.]", re.I)
# «A táboa 2 mostra os erros» dice qué hay en la tabla; «mostra que o erro baixa» ya afirma algo.
SENALA = re.compile(r"^(?:(?:the|a|la|o|el) )?(?:t[áa]boa|tabla|table|figura|figure)\s[\d. ]*(?:mostra|amosa|recolle|presenta|resume|muestra|recoge|shows|presents|lists|gives|summari[sz]es|reports)"
                    r"\s(?!que\b|that\b|how\b)|\b(?:is|are) (?:given|shown|listed|presented|reported) in\b", re.I)
ES_DECIR = re.compile(r"(?:é|es)\s+(?:dicir|decir)\b", re.I)
PLAN = re.compile(r"^\w+[aei]ra(?:n)?se$|^se \w+[aei]rán?$")  # «analizaranse»: lo que se va a hacer
RELATIVO = re.compile(r"\b(?:que|cal|cales|cual|cuales|cux[oa]s?|cuy[oa]s?|which|whose)\b", re.I)
CORTA = re.compile(r"\\(?:item|begin|end|caption)\b")
CIFRA = re.compile(r"(?<![\w.,\\])\d+(?:(?:\{,\}|\\,|[.,])\d+)*(?![\w])")


@dataclass
class Oracion:
    i: int
    ini: int
    fin: int
    clase: str                                   # afirmación | definición | supuesto | del texto | paso | pregunta | nota | sin verbo
    tipos: list = field(default_factory=list)
    apoyos: list = field(default_factory=list)   # (fuerza, qué, ini, fin) con posiciones en el fichero
    de: list = field(default_factory=list)       # oraciones de las que hereda: (índice, por qué)
    sueltas: list = field(default_factory=list)  # cifras escritas a mano que no salen en ninguna tabla ni figura
    estado: str = ""                             # fundada | débil | sin fundar
    camino: list = field(default_factory=list)   # índices hasta la prueba


def numero(s: str, miles: str = ".") -> str:
    """The same number, however it is written: 42\\,484 = 42.484, 0{,}25 = 0.25. In English, 42,484."""
    s = s.replace("\\,", "").replace("{,}", ",")
    if re.fullmatch(r"[1-9]\d{0,2}(?:\%s\d{3})+" % miles, s):
        s = s.replace(miles, "")
    return s.replace(",", ".")


def entornos(tex: str) -> list[tuple[int, int, str]]:
    r = [(*m.span(), m[1]) for m in ENTORNO.finditer(tex)]
    return r + [(m.start() + 1, m.end(), m[1]) for a, b, _ in r for m in [ENTORNO.search(tex, a + 1, b)] if m]


def verbos(doc: Documento, f, a: int, b: int) -> list:
    """Words that can be a finite verb."""
    r, previa, antes = [], "", ""
    for t in f.entre(a, b):
        if f.zona(t.pos) == "text" and not ES_DECIR.match(f.texto, t.pos):
            w = t.texto.lower()
            es = [e for _, e in doc.r.d.get(w, ()) if e[0] == "V" and e[2] in "ISM"]
            # «MentHlth: días…», «de mala saúde»: ahí no puede haber un verbo.
            solo_nombre = re.search(r":\W*$", f.texto[max(a, t.pos - 4):t.pos]) or antes in doc.l.deter | doc.l.enlace and previa in doc.r.d \
                and all(e[0] == "A" for _, e in doc.r.d[previa])
            if t.clase == "verb" and (es or w not in doc.r.d) or w not in doc.r.d and doc.l.paso.fullmatch(w) or t.clase == "function" and es and w not in ("para", "como", "entre", "sobre", "baixo", "bajo") \
                    or t.clase == "nominal" and nosotros(doc, w) and previa not in doc.l.deter \
                    or t.clase == "nominal" and es and not solo_nombre and previa not in doc.l.deter | doc.l.enlace and not re.search(r"\d\W*$", f.texto[max(a, t.pos - 4):t.pos]):
                r.append((t.clase == "nominal", len(r), w))
            antes, previa = previa, w
    return [w for *_, w in sorted(r)]  # antes los que solo pueden ser verbo


def principal(doc: Documento, f, a: int, b: int, vs: list) -> bool:
    """It has a verb of its own. "Area in which the distance is smaller" only has one in the relative clause: a fragment, it says nothing."""
    m = RELATIVO.search(f.texto, a, b)
    return len(vs) > 1 or bool(vs) and (not m or bool(verbos(doc, f, a, m.start())) or not re.search(r"\w", f.texto[a:m.start()]))


def cabeza(doc: Documento, f, a: int, b: int) -> int:
    """Where the main clause starts: "given that there is error, we build an interval" says what the author does."""
    m = doc.l.previa.match(f.texto[a:b])
    return a + m.end() if m else a


def da_paso(doc: Documento, f, a: int, b: int) -> bool:
    """The step is the main clause. In "the role is essential, since it is used…" another verb is in charge."""
    c = cabeza(doc, f, a, b)
    m = doc.l.paso.search(f.texto[c:b])
    if not m:
        m = doc.l.paso.search(f.texto[a:b])
        return bool(m) and not m[0].lower().startswith("se ")
    return not (m[0].lower().startswith("se ") and any(doc.r.d.get(w) and not nombre(doc, w) for w in verbos(doc, f, c, c + m.start())))


def nosotros(doc: Documento, w: str) -> bool:
    """«calculamos» (we compute): the author does it. Verbs that can only be first person plural."""
    es = {e for _, e in doc.r.d.get(w, ()) if e[0] == "V" and len(e) > 5 and e[2] in "ISM"}
    return bool(es) and all(e[4:6] == "1P" for e in es)


def nombre(doc: Documento, w: str) -> bool:
    return any(e[0] in "NA" or e[:3] == "VMN" for _, e in doc.r.d.get(w, ()))


def oraciones(doc: Documento, fundadas=()) -> list[Oracion]:
    r = []
    cifras: dict = {}   # cifra -> dónde sale en una tabla o figura
    clases_etiqueta, env = {}, {}
    for i, f in enumerate(doc.fs):
        env[i] = entornos(re.sub(r"(?m)(?<!\\)%.*$", lambda m: " " * len(m[0]), f.tex))
        for a, b, t in f.zonas:
            if t in ("table", "figure"):
                for m in CIFRA.finditer(f.tex, a, b):
                    cifras.setdefault(numero(m[0], doc.l.miles), (i, m.start(), t))
        for e, p in f.etiquetas.items():
            d = [(y - x, t) for x, y, t in env[i] if x <= p < y]
            clases_etiqueta[e] = NOMBRE.get(min(d)[1], "equation") if d else "section"
    for i, f in enumerate(doc.fs):
        bib = [m.start() for m in re.finditer(r"\\begin\{thebibliography\}", f.tex)]
        cortes = sorted(set(f.oraciones) | {m.start() for m in CORTA.finditer(f.limpio)} | {len(f.tex)})
        for a, b in zip(cortes, cortes[1:]):
            ts = [t for t in f.entre(a, b) if f.zona(t.pos) in ("text", "formula")]
            if len(ts) < 2 or f.en_titulo(ts[0].pos) or bib and a >= bib[0] or any(x <= a < y for x, y, _ in f.fuera):
                continue
            ini = next(k for k in range(a, b) if not f.tex[k].isspace())
            fin = a + len(f.tex[a:b].rstrip())
            if m := re.search(r"(?:\\item\s*)?\\\w+\{$|\\item\s+$", f.tex[max(0, ini - 24):ini]):
                ini -= len(m[0])  # «\texttt{Age} crece»: la orden va con su palabra
            r.append(leer(doc, i, ini, fin, env[i], clases_etiqueta, cifras))
    enlazar(doc, r)
    fijar(r)
    if fundadas:
        perdonar(doc, r, fundadas)
        fijar(r)
    flojas(doc, r)
    return r


def leer(doc, i, a, b, env, clases_etiqueta, cifras) -> Oracion:
    f, l = doc.fs[i], doc.l
    texto = " ".join(re.sub(r"[\x00\x01]", " ", f.texto[a:b]).lower().split())
    crudo = re.sub(r"(?m)(?<!\\)%.*$", lambda m: " " * len(m[0]), f.tex[a:b])
    dentro = {t for x, y, t in env if x <= a and b <= y}
    pie = "\\caption" in f.limpio[max(0, a - 1):a + 9]
    vs = verbos(doc, f, a, b)
    suyo = (verbos(doc, f, cabeza(doc, f, a, b), b) or vs or [""])[0]  # el verbo de la principal
    # «Para comprobalo, engádese unha» es un paso; «se x aumenta, a odds multiplícase» lleva sujeto y dice lo que pasa.
    abre = suyo == (vs or [""])[0] or f.texto[cabeza(doc, f, a, b):b].lower().lstrip(" \n\x00\x01").startswith(suyo)
    o = Oracion(i, a, b, "claim")
    o.tipos = [t for t, p in l.tipos if p.search(texto)]
    sin_refs = re.sub(r"\\(?:eq)?ref\{[^{}]*\}|\\cite(?:\[[^\]]*\])?\{[^{}]*\}", lambda m: " " * len(m[0]), crudo)
    if l.cuanto.search(sin_refs):
        o.tipos.insert(0, "number")
    o.tipos = o.tipos or ["fact"]
    if any(m.start() <= a < cerrar_llave(f.tex, m.end() - 1) for m in NOTA_AUTOR.finditer(f.tex, max(0, a - 2000), a + 40)):
        o.clase = "note"
    elif texto.endswith("?") or l.indirecta.search(texto):
        o.clase = "question"
    elif not vs or PIE.match(texto):
        o.clase = "no verb"
    elif "definition" in dentro or l.define.search(texto):
        o.clase = "definition"
    elif l.supon.search(texto):
        o.clase = "assumption"
    elif SENALA.search(texto):
        o.clase = "about the text"
    elif l.propio.search(texto) and not l.informa.search(texto):
        o.clase = "about the text"
    elif not l.informa.search(texto) and (PLAN.match(suyo) and abre or nosotros(doc, suyo) and not l.somos.match(suyo)):
        o.clase = "step"
    elif not pie and not l.informa.search(texto) and (l.paso.search(suyo) and abre or da_paso(doc, f, a, b)) and not l.resulta.match(suyo) and not {"comparison", "judgement"} & set(o.tipos):
        o.clase = "step"
    elif not principal(doc, f, a, b, vs):
        o.clase = "no verb"

    # Pruebas.
    for m in re.finditer(r"\\cite(?:\[[^\]]*\])?\{[^{}]*\}", crudo):
        o.apoyos.append((FUERTE, "citation", a + m.start(), a + m.end()))
    for m in re.finditer(r"\\(?:eqref|autoref|[cC]ref|ref)\{([^{}]*)\}", crudo):
        for e in m[1].split(","):
            c = clases_etiqueta.get(e.strip(), "section")
            o.apoyos.append((DEBIL if c in ("section", "definition") else FUERTE, c, a + m.start(), a + m.end()))
    visto = re.sub(r"[\x00\x01]", " ", f.texto[a:b])
    for m in CITA_VISTA.finditer(visto):
        o.apoyos.append((FUERTE, "citation", a + m.start(), a + m.end()))
    for m in VISTA.finditer(visto):
        o.apoyos.append((FUERTE, "table" if m[0][0] in "tT" else "figure", a + m.start(), a + m.end()))
    for x, y, _, _ in f.calculos:
        if a <= x < b:
            o.apoyos.append((FUERTE, "computed number", x, y))
    if pie:
        k = next((t for t in ("figure", "table") if t in dentro), None)
        if k:
            o.apoyos.append((FUERTE, f"its own {NOMBRE[k]}", a, min(b, a + 8)))
    if "proof" in dentro:
        o.apoyos.append((FUERTE, "proof", a, a + 1))
    puestas = [(x, y) for x, y, _, _ in f.calculos]
    for m in CIFRA.finditer(sin_refs):
        s, x = m[0], a + m.start()
        if f.zona(x) == "formula" and "{,}" not in s and "\\," not in s:
            continue  # {0,1} es un conjunto, no un decimal
        if any(u <= x < v for u, v in puestas) or f.zona(x) in ("table", "figure", "drawing") or not re.search(r"[.,]\}?\d|\\,", s):
            continue
        if numero(s, l.miles) in cifras:
            j, p, z = cifras[numero(s, l.miles)]
            o.apoyos.append((FUERTE, f"the number appears in a {z} ({doc.donde(j, p)})", x, a + m.end()))
        else:
            o.sueltas.append(s)
    if m := l.razon.search(texto):
        o.apoyos.append((DEBIL, f"gives a reason («{m[0].split(',')[0].strip()[:30]}»)", a, a + 1))
    if any(a <= x < b and y - x > 60 for x, y, t in f.zonas if t == "formula"):
        o.apoyos.append((DEBIL, "derived with a formula", a, a + 1))
    return o


def enlazar(doc: Documento, r: list[Oracion]) -> None:
    """Which sentence each one inherits from."""
    par = lambda o: (o.i, doc.fs[o.i].tramo(doc.fs[o.i].parrafos, o.ini)[0])
    for k, o in enumerate(r):
        if not k or r[k - 1].i != o.i:
            continue
        t, f = doc.fs[o.i].texto[o.ini:o.fin].lower(), doc.fs[o.i]
        seguido = par(r[k - 1]) == par(o)
        if doc.fs[o.i].tex.startswith("\\item", o.ini):
            j = k - 1  # la frase que abre la lista
            while j and r[j].i == o.i and f.tex.startswith("\\item", r[j].ini):
                j -= 1
            if r[j].i == o.i and f.tex[r[j].ini:r[j].fin].rstrip().endswith(":") and o.ini - r[j].fin < 6000:
                o.de.append((j, "is in the list it opens"))
        elif seguido and (m := doc.l.hereda.match(t.lstrip(" \x00\x01"))):
            o.de.append((k - 1, "«" + " ".join(re.sub(r"[^\w\s]", " ", m[0]).split()) + "»"))
        elif not f.tex[o.ini:].startswith("\\") and f.tex[o.ini].islower() or re.match(r"\\end\{\w+\*?\}\s*[a-zñáéíóú]", f.tex[o.ini:]):
            o.de.append((k - 1, "continues the sentence"))


def fijar(r: list[Oracion]) -> None:
    """Least fixed point: whatever reaches strong evidence, by the shortest path."""
    for o in r:
        o.estado, o.camino = "", []
    hijos = defaultdict(list)
    for k, o in enumerate(r):
        for j, _ in o.de:
            hijos[j].append(k)
    cola = [k for k, o in enumerate(r) if any(x[0] == FUERTE for x in o.apoyos)]
    for k in cola:
        r[k].estado, r[k].camino = "supported", [k]
    while cola:
        j = cola.pop(0)
        for k in hijos[j]:
            if not r[k].estado:
                r[k].estado, r[k].camino = "supported", [k, *r[j].camino]
                cola.append(k)


def pruebas(doc: Documento, o: Oracion) -> set[str]:
    """The strong evidence of a sentence, under the name shared by all that use the same one: the citation key or the label."""
    r = set()
    for a, q, x, y in o.apoyos:
        s = doc.fs[o.i].tex[x:y]
        if a != FUERTE:
            continue
        if m := re.match(r"\\\w+(?:\[[^\]]*\])?\{([^{}]*)\}", s):
            r |= {k.strip() for k in m[1].split(",")} if q == "citation" or "ref" in m[0] else {f"{o.i}:{x}"}
        else:
            r.add(" ".join(s.split()) if q in ("citation", "table", "figure") else f"{o.i}:{x}")
    return r


def sosten(doc: Documento, r: list[Oracion]) -> dict[str, list[int]]:
    """evidence -> claims left with nothing if that evidence falls. It dominates them: every path goes through it."""
    llegan = [pruebas(doc, o) for o in r]
    cambia = True
    while cambia:  # cada oración junta las pruebas de aquellas de las que hereda
        cambia = False
        for k, o in enumerate(r):
            n = llegan[k].union(*(llegan[j] for j, _ in o.de))
            cambia |= n != llegan[k]
            llegan[k] = n
    d = defaultdict(list)
    for k, o in enumerate(r):
        if o.clase == "claim" and len(llegan[k]) == 1:
            d[next(iter(llegan[k]))].append(k)
    return dict(sorted(d.items(), key=lambda x: (-len(x[1]), x[0])))


def flojas(doc: Documento, r: list[Oracion]) -> None:
    """No evidence, but some hint: a reason, a formula, another section or a citation in the same paragraph."""
    par = lambda o: (o.i, doc.fs[o.i].tramo(doc.fs[o.i].parrafos, o.ini)[0])
    citado = defaultdict(list)
    for k, o in enumerate(r):
        if any(x[1] == "citation" for x in o.apoyos):
            citado[par(o)].append(k)
    for o in r:
        if o.estado:
            continue
        if cs := citado[par(o)]:
            q = next(x for x in r[cs[0]].apoyos if x[1] == "citation")
            o.apoyos.append((DEBIL, "there is a citation in the same paragraph", q[2], q[3]))
        o.estado = "weak" if o.apoyos else "unsupported"


def perdonar(doc: Documento, r: list[Oracion], fundadas: list) -> None:
    """[[supported]] in doc.toml: a person says why no support is needed. If it is not needed any more, stop."""
    for x in fundadas:
        if set(x) != {"quote", "reason"} or not x["reason"].strip():
            raise ErrorEntrada(f"malformed [[supported]]: {x}")
        c = [o for o in r if o.clase == "claim" and " ".join(x["quote"].split()) in " ".join(doc.fs[o.i].tex[o.ini:o.fin].split())]
        if len(c) != 1:
            raise ErrorEntrada(f"[[supported]]: «{x['quote']}» is in {len(c)} claims; it has to be in exactly one")
        if c[0].estado == "supported":
            raise ErrorEntrada(f"[[supported]]: «{x['quote']}» already has support; remove it")
        c[0].apoyos.append((FUERTE, f"a person says so: {x['reason']}", c[0].ini, c[0].fin))


def ficha(doc: Documento, o: Oracion) -> dict:
    f = doc.fs[o.i]
    return {"file": f.nombre, "start": o.ini, "end": o.fin, "quote": f.tex[o.ini:o.fin], "kind": o.clase, "types": o.tipos,
            "state": o.estado, "support": [[a, q, f.tex[x:y], x, y] for a, q, x, y in o.apoyos], "inherits": o.de,
            "loose": o.sueltas, "path": o.camino}


def para_lean(r: list[Oracion]) -> str:
    """The same question as "leads-nowhere": each sentence is a concept, its paragraph is itself and the evidence is the root."""
    return "".join(";".join([f"{k} {k}"] + [f"{k} {k} {int(any(x[0] == FUERTE for x in o.apoyos))} 0"]
                            + [f"{j} {j} 0 0" for j, _ in o.de]) + "\n" for k, o in enumerate(r))
