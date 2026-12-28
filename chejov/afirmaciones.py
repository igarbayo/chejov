"""Busca las afirmaciones del texto y en qué se apoya cada una.

Afirmación: oración con un verbo en forma personal que dice cómo es algo. No lo son las preguntas, las definiciones, los
supuestos, lo que el texto cuenta de sí mismo ni los pasos que da el autor; todo eso se cuenta aparte, nada desaparece.

Apoyo: una prueba que se puede señalar con el dedo (cita, tabla, figura, ecuación, cifra calculada). «Por iso…» o «Isto…»
heredan el apoyo de la oración anterior. Fundada es lo que llega a una prueba siguiendo esos enlaces: menor punto fijo.
No dice si la prueba demuestra lo que se afirma; dice si la hay y dónde.
"""
import re
from collections import defaultdict
from dataclasses import dataclass, field

from .documento import Documento, ErrorEntrada
from .reconocer import DETER, ENLACE, cerrar_llave

FUERTE, DEBIL = "fuerte", "débil"
S = r"[\s\x00\x01]"

# Por qué una oración no es una afirmación, en este orden. Se mira la oración en minúsculas y sin órdenes.
DEFINE = re.compile(r"\b(?:chám[ae]\w*|chamad[oa]s?|denomín\w+|denominad[oa]s?|defín\w+|recibe o nome|enténdese por|coñécese como|escríbese"
                    r"|denót\w+|denota\w*)\b|^\W*(?:onde|sendo)\b|^\W*sexan?\b")
SUPON = re.compile(r"\b(?:sup[oó]n\w*|supoñ\w+|asúm\w+|a hipótese é)\b")
INDIRECTA = re.compile(r"\bé se\b")  # «a primeira pregunta é se…»
NOTA_AUTOR = re.compile(r"\\(?:pendente|pendiente|todo|nota|fixme)\s*(?:\[[^\]]*\])?\{", re.I)
PROPIO = re.compile(r"\b(?:n?est[ea] (?:capítulo|sección|apartado|traballo|memoria|anexo)|(?:o|a|no|na) (?:capítulo|sección|anexo)(?: seguinte| anterior|\W+$|\W+\()"
                    r"|a continuación|máis adiante|imos ver)\b")
# «Obsérvase», «redúcese»: en -se, pero dicen lo que pasa y no lo que hace el autor.
RESULTA = re.compile(r"^(?:obsérv|ve|vén|apréci|redúc|estabilíz|mantén|mante|débe|debe|correspónd|comprób|demóstr|próba|sábe|anúl|cúmpre|perd|pérd|convért"
                     r"|parec|compórt|relación|basea|basé|producí?|prodúc|acad|superpoñ|sitú|concentr)")
CUANTO = re.compile(r"\d+(?:(?:\{,\}|[.,])\d+)|\d\W{0,6}%|\d\s*veces|\b(?:metade|terzo|cuarto|dobre|triplo|maioría)\b")
TIPOS = [
    ("causa", re.compile(r"\b(?:porque|xa que|debido a|por iso|polo tanto|por tanto|en consecuencia|provoca\w*|causa\w*|fai que|fan que|así que|grazas a|débese a|déb\w+ a)\b")),
    ("comparación", re.compile(r"\b(?:máis|menos|maior(?:es)?|menor(?:es)?|mellor(?:es)?|peor(?:es)?|supera\w*|igual(?:es)?|semellante\w*|parecid\w+|coincide\w*|distint\w+)\b")),
    ("generalización", re.compile(r"\b(?:sempre|nunca|tod[oa]s?|ningún|ningunha|calquera|nada|só|únic[oa]s?|adoita\w*|habitual\w*|case)\b")),
    ("valoración", re.compile(r"\b(?:bo|boa|bos|boas|ben|mal|important\w+|relevante\w*|axeitad\w+|adecuad\w+|convén|cómpre|hai que|recoméndase|limitación\w*|vantaxe\w*|inconveniente\w*|útil|útiles|suficiente\w*)\b")),
]
HEREDA = re.compile(r"^\W*(?:e |pero |mais )?(?:(?:por iso|polo tanto|por tanto|en consecuencia|así|logo|de aí|é dicir|isto|iso|este|esta|estes|estas|ese|esa|eses|esas"
                    r"|ambos|ambas|neste caso|nese caso|con isto|con est[ea]s?|dest[ea]s? \w+|de feito|en concreto|por exemplo)\b)")
RAZON = re.compile(r"\b(?:porque|xa que|posto que|dado que|debido a|pois)\b|^\W*como\b[^.]*,")
ENTORNO = re.compile(r"\\begin\{(figure|table|equation|align|gather|multline|eqnarray|theorem|lemma|proposition|corollary|definition|proof)\*?\}"
                     r".*?\\end\{\1\*?\}", re.S)
NOMBRE = {"figure": "figura", "table": "tabla", "theorem": "teorema", "lemma": "lema", "proposition": "proposición",
          "corollary": "corolario", "definition": "definición", "proof": "demostración"}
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


def numero(s: str) -> str:
    """La misma cifra, escrita como sea: 42\\,484 = 42.484, 0{,}25 = 0.25."""
    s = s.replace("\\,", "").replace("{,}", ",")
    if re.fullmatch(r"[1-9]\d{0,2}(?:\.\d{3})+", s):
        s = s.replace(".", "")
    return s.replace(",", ".")


def entornos(tex: str) -> list[tuple[int, int, str]]:
    r = [(*m.span(), m[1]) for m in ENTORNO.finditer(tex)]
    return r + [(m.start() + 1, m.end(), m[1]) for a, b, _ in r for m in [ENTORNO.search(tex, a + 1, b)] if m]


def verbos(doc: Documento, f, a: int, b: int) -> list:
    """Palabras que pueden ser un verbo en forma personal."""
    r, previa = [], ""
    for t in f.tokens:
        if a <= t.pos < b and f.zona(t.pos) == "texto":
            w = t.texto.lower()
            es = [e for _, e in doc.r.d.get(w, ()) if e[0] == "V" and e[2] in "ISM"]
            if t.clase == "verbo" and (es or w not in doc.r.d) or t.clase == "cerrada" and es and w not in ("para", "como", "entre", "sobre", "baixo") \
                    or t.clase == "nominal" and es and previa not in DETER | ENLACE and not re.search(r"\d\W*$", f.texto[max(a, t.pos - 4):t.pos]):
                r.append((t.clase == "nominal", len(r), w))
            previa = w
    return [w for *_, w in sorted(r)]  # antes los que solo pueden ser verbo


def oraciones(doc: Documento, fundadas=()) -> list[Oracion]:
    r = []
    cifras: dict = {}   # cifra -> dónde sale en una tabla o figura
    clases_etiqueta, env = {}, {}
    for i, f in enumerate(doc.fs):
        env[i] = entornos(re.sub(r"(?m)(?<!\\)%.*$", lambda m: " " * len(m[0]), f.tex))
        for a, b, t in f.zonas:
            if t in ("tabla", "figura"):
                for m in CIFRA.finditer(f.tex, a, b):
                    cifras.setdefault(numero(m[0]), (i, m.start(), t))
        for e, p in f.etiquetas.items():
            d = [(y - x, t) for x, y, t in env[i] if x <= p < y]
            clases_etiqueta[e] = NOMBRE.get(min(d)[1], "ecuación") if d else "sección"
    for i, f in enumerate(doc.fs):
        bib = [m.start() for m in re.finditer(r"\\begin\{thebibliography\}", f.tex)]
        cortes = sorted(set(f.oraciones) | {m.start() for m in CORTA.finditer(f.limpio)} | {len(f.tex)})
        for a, b in zip(cortes, cortes[1:]):
            ts = [t for t in f.tokens if a <= t.pos < b and f.zona(t.pos) in ("texto", "fórmula")]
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
    f = doc.fs[i]
    texto = " ".join(re.sub(r"[\x00\x01]", " ", f.texto[a:b]).lower().split())
    crudo = re.sub(r"(?m)(?<!\\)%.*$", lambda m: " " * len(m[0]), f.tex[a:b])
    dentro = {t for x, y, t in env if x <= a and b <= y}
    pie = "\\caption" in f.limpio[max(0, a - 1):a + 9]
    vs = verbos(doc, f, a, b)
    o = Oracion(i, a, b, "afirmación")
    o.tipos = [t for t, p in TIPOS if p.search(texto)]
    sin_refs = re.sub(r"\\(?:eq)?ref\{[^{}]*\}|\\cite(?:\[[^\]]*\])?\{[^{}]*\}", lambda m: " " * len(m[0]), crudo)
    if CUANTO.search(sin_refs):
        o.tipos.insert(0, "cifra")
    o.tipos = o.tipos or ["hecho"]
    if any(m.start() <= a < cerrar_llave(f.tex, m.end() - 1) for m in NOTA_AUTOR.finditer(f.tex, max(0, a - 2000), a + 40)):
        o.clase = "nota"
    elif texto.endswith("?") or INDIRECTA.search(texto):
        o.clase = "pregunta"
    elif not vs:
        o.clase = "sin verbo"
    elif "definition" in dentro or DEFINE.search(texto):
        o.clase = "definición"
    elif SUPON.search(texto):
        o.clase = "supuesto"
    elif PROPIO.search(texto):
        o.clase = "del texto"
    elif not pie and re.search(r"[áéíóú]\w*(?:se|nse)$|(?:anse|ense|fanse|inse)$", vs[0]) and not RESULTA.match(vs[0]) and not {"comparación", "valoración"} & set(o.tipos):
        o.clase = "paso"

    # Pruebas.
    for m in re.finditer(r"\\cite(?:\[[^\]]*\])?\{[^{}]*\}", crudo):
        o.apoyos.append((FUERTE, "cita", a + m.start(), a + m.end()))
    for m in re.finditer(r"\\(?:eqref|autoref|[cC]ref|ref)\{([^{}]*)\}", crudo):
        for e in m[1].split(","):
            c = clases_etiqueta.get(e.strip(), "sección")
            o.apoyos.append((DEBIL if c in ("sección", "definición") else FUERTE, c, a + m.start(), a + m.end()))
    for x, y, _, _ in f.calculos:
        if a <= x < b:
            o.apoyos.append((FUERTE, "cifra calculada", x, y))
    if pie:
        k = next((t for t in ("figure", "table") if t in dentro), None)
        if k:
            o.apoyos.append((FUERTE, f"su propia {NOMBRE[k]}", a, min(b, a + 8)))
    if "proof" in dentro:
        o.apoyos.append((FUERTE, "demostración", a, a + 1))
    puestas = [(x, y) for x, y, _, _ in f.calculos]
    for m in CIFRA.finditer(sin_refs):
        s, x = m[0], a + m.start()
        if f.zona(x) == "fórmula" and "{,}" not in s and "\\," not in s:
            continue  # {0,1} es un conjunto, no un decimal
        if any(u <= x < v for u, v in puestas) or f.zona(x) in ("tabla", "figura", "dibujo") or not re.search(r"[.,]\}?\d|\\,", s):
            continue
        if numero(s) in cifras:
            j, p, z = cifras[numero(s)]
            o.apoyos.append((FUERTE, f"la cifra sale en una {z} ({doc.donde(j, p)})", x, a + m.end()))
        else:
            o.sueltas.append(s)
    if m := RAZON.search(texto):
        o.apoyos.append((DEBIL, f"da una razón («{m[0].split(',')[0].strip()[:30]}»)", a, a + 1))
    if any(a <= x < b and y - x > 60 for x, y, t in f.zonas if t == "fórmula"):
        o.apoyos.append((DEBIL, "se deduce con una fórmula", a, a + 1))
    return o


def enlazar(doc: Documento, r: list[Oracion]) -> None:
    """De qué oración hereda cada una."""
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
                o.de.append((j, "está en la lista que abre"))
        elif seguido and (m := HEREDA.match(t.lstrip(" \x00\x01"))):
            o.de.append((k - 1, "«" + " ".join(re.sub(r"[^\w\s]", " ", m[0]).split()) + "»"))
        elif not f.tex[o.ini:].startswith("\\") and f.tex[o.ini].islower() or re.match(r"\\end\{\w+\*?\}\s*[a-zñáéíóú]", f.tex[o.ini:]):
            o.de.append((k - 1, "sigue la frase"))


def fijar(r: list[Oracion]) -> None:
    """Menor punto fijo: lo que llega a una prueba fuerte, con el camino más corto."""
    for o in r:
        o.estado, o.camino = "", []
    hijos = defaultdict(list)
    for k, o in enumerate(r):
        for j, _ in o.de:
            hijos[j].append(k)
    cola = [k for k, o in enumerate(r) if any(x[0] == FUERTE for x in o.apoyos)]
    for k in cola:
        r[k].estado, r[k].camino = "fundada", [k]
    while cola:
        j = cola.pop(0)
        for k in hijos[j]:
            if not r[k].estado:
                r[k].estado, r[k].camino = "fundada", [k, *r[j].camino]
                cola.append(k)


def flojas(doc: Documento, r: list[Oracion]) -> None:
    """Sin prueba, pero con alguna pista: una razón, una fórmula, otra sección o una cita en el mismo párrafo."""
    par = lambda o: (o.i, doc.fs[o.i].tramo(doc.fs[o.i].parrafos, o.ini)[0])
    citado = defaultdict(list)
    for k, o in enumerate(r):
        if any(x[1] == "cita" for x in o.apoyos):
            citado[par(o)].append(k)
    for o in r:
        if o.estado:
            continue
        if cs := citado[par(o)]:
            q = next(x for x in r[cs[0]].apoyos if x[1] == "cita")
            o.apoyos.append((DEBIL, "hay una cita en el mismo párrafo", q[2], q[3]))
        o.estado = "débil" if o.apoyos else "sin fundar"


def perdonar(doc: Documento, r: list[Oracion], fundadas: list) -> None:
    """[[fundada]] en doc.toml: una persona dice por qué no hace falta apoyo. Si sobra, se para."""
    for x in fundadas:
        if set(x) != {"cita", "motivo"} or not x["motivo"].strip():
            raise ErrorEntrada(f"«fundada» mal formada: {x}")
        c = [o for o in r if o.clase == "afirmación" and " ".join(x["cita"].split()) in " ".join(doc.fs[o.i].tex[o.ini:o.fin].split())]
        if len(c) != 1:
            raise ErrorEntrada(f"«fundada»: «{x['cita']}» está en {len(c)} afirmaciones; tiene que estar en una")
        if c[0].estado == "fundada":
            raise ErrorEntrada(f"«fundada»: «{x['cita']}» ya tiene apoyo; quítala")
        c[0].apoyos.append((FUERTE, f"lo dice la persona: {x['motivo']}", c[0].ini, c[0].fin))


def ficha(doc: Documento, o: Oracion) -> dict:
    f = doc.fs[o.i]
    return {"fichero": f.nombre, "ini": o.ini, "fin": o.fin, "cita": f.tex[o.ini:o.fin], "clase": o.clase, "tipos": o.tipos,
            "estado": o.estado, "apoyos": [[a, q, f.tex[x:y], x, y] for a, q, x, y in o.apoyos], "de": o.de,
            "sueltas": o.sueltas, "camino": o.camino}


def para_lean(r: list[Oracion]) -> str:
    """La misma pregunta que «llegar»: cada oración es un concepto, su párrafo es ella misma y la prueba es la raíz."""
    return "".join(";".join([f"{k} {k}"] + [f"{k} {k} {int(any(x[0] == FUERTE for x in o.apoyos))} 0"]
                            + [f"{j} {j} 0 0" for j, _ in o.de]) + "\n" for k, o in enumerate(r))
