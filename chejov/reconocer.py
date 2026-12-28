"""Reconocedor: reparte TODAS las palabras de un texto LaTeX en clases y saca los sintagmas.

No decide qué es un concepto. Garantiza que cada palabra leída cae en una sola clase y que ninguna
desaparece en silencio: lo que no se ofrece como candidato sale en su propia lista.
"""
import re
from collections import Counter
from dataclasses import dataclass, field

PALABRA = re.compile(r"[^\W\d_]\w*(?:(?:-|\\_)\w+)*|\d+-\d+")
# Palabras que enlazan dentro de un sintagma (artículos, preposiciones y sus contracciones).
ENLACE = set("""de do da dos das dun dunha duns dunhas con co coa cos coas cun cunha cuns cunhas en no
na nos nas nun nunha nuns nunhas a o as os ao á aos ás por polo pola polos polas para e ou""".split())
# Muy frecuentes que el diccionario da también como nombre («que», «non», «son»...).
FUNCION = set("non son só xa pero é ser está están moi máis menos".split())
ENCLITICO = "se nse lo la los las no na nos nas o a os as lle lles".split()
CORTE = "\x00"  # frontera que ningún sintagma cruza
NOTA = "\x01"  # relleno de los comentarios: ni corta el sintagma ni deja una línea en blanco
DETER = set("""o a os as un unha uns unhas do da dos das no na nos nas ao á aos ás co coa cos coas polo
pola dun dunha nun nunha cun cunha este esta ese esa cada de""".split())

# Todo lo que no se lee está en estas listas y se cuenta en `tapado`; lo demás se lee.
MATE = "equation align gather multline eqnarray displaymath math".split()
SIN_PROSA = """label ref eqref autoref pageref cite url input include includegraphics rinline setlength vspace hspace
addtolength bibliography usepackage documentclass definecolor rowcolor color renewcommand newcommand setcounter
markboth markright addcontentsline pagestyle thispagestyle fontsize bibitem""".split()
ILEGIBLE = "verbatim lstlisting minted".split()  # aquí no valen las reglas de LaTeX: se para
PALABRA_MATE = re.compile(r"\\(text|textrm|textbf|textit|texttt|textsf|mbox|operatorname\*?|mathrm)\s*(?=\{)")


def cerrar_llave(t: str, i: int) -> int:
    """Posición tras la llave que cierra la de t[i]; error si no cierra."""
    n = 0
    for j in range(i, len(t)):
        if t[j] in "{}" and (j == 0 or t[j - 1] != "\\"):
            n += 1 if t[j] == "{" else -1
            if n == 0:
                return j + 1
    raise ValueError(f"llave sin cerrar en la línea {t.count(chr(10), 0, i) + 1}")


OCUPA = {"rinline"}  # ocupa el lugar de una cifra: corta el sintagma
ORDEN = re.compile(r"\\(%s)\*?(?:\[[^\]]*\])*(?=\{)" % "|".join(SIN_PROSA))
SEGUNDO = {"setlength", "addtolength", "newcommand", "renewcommand", "setcounter", "markboth"}  # llevan dos argumentos
TERCERO = {"definecolor", "addcontentsline"}


def ordenes(t: str, blanco) -> str:
    """Tapa las órdenes sin prosa con su argumento, aunque lleve llaves dentro. De \\cite se lee la nota."""
    r, i = [], 0
    while m := ORDEN.search(t, i):
        fin = cerrar_llave(t, m.end())
        for _ in range(1 * (m[1] in SEGUNDO) + 2 * (m[1] in TERCERO)):
            if s := re.compile(r"\s*(?:\[[^\]]*\]\s*)*(?=\{)").match(t, fin):
                fin = cerrar_llave(t, s.end())
        pone, trozo = blanco(m[1] in OCUPA, "\\" + m[1]), t[m.start():fin]
        if m[1] == "cite" and "[" in m[0]:
            a, b = trozo.index("["), m.end() - m.start()
            corta = re.compile(r"(?s).+")
            trozo = corta.sub(blanco(True, "\\cite"), trozo[:a + 1]) + trozo[a + 1:b - 1] + \
                CORTE + " " * (len(trozo) - b)
        else:
            trozo = re.sub(r"(?s).+", pone, trozo)
        r += [t[i:m.start()], trozo]
        i = fin
    return "".join(r) + t[i:]


@dataclass
class Lectura:
    texto: str                                   # misma longitud que el original
    tapado: Counter
    limpio: str = ""                             # sin comentarios ni órdenes sin prosa; con las fórmulas
    zonas: list = field(default_factory=list)    # (ini, fin, «fórmula» | «tabla» | «dibujo» | «figura»)


def lectura(tex: str) -> Lectura:
    """Deja a la vista todo el texto y tapa lo que no lo es SIN mover nada: misma longitud y mismas líneas."""
    tapado: Counter = Counter()
    zonas = []

    def blanco(corte: bool, clase: str):
        def f(m):
            tapado[clase] += 1
            s = re.sub(r"[^\n]", " ", m.group(0))
            return CORTE + s[1:] if corte and s and s[0] != "\n" else s
        return f

    def formula(m):
        """Los símbolos los lee simbolos.py; aquí quedan las palabras de \\text, \\mathrm y \\operatorname."""
        s = m.group(0)
        if re.search(r"\n[ \t]*\n", s):
            raise ValueError(f"fórmula con una línea en blanco (¿$ sin pareja?) en la línea "
                             f"{t.count(chr(10), 0, m.start()) + 1}")
        zonas.append((*m.span(), "fórmula"))
        r = [CORTE if c != "\n" else c for c in s]
        for p in PALABRA_MATE.finditer(s):
            fin = cerrar_llave(s, p.end())
            dentro = s[p.end() + 1:fin - 1]
            if "$" in dentro or "\\" in dentro.replace("\\_", ""):
                if re.search(r"[^\W\d_]{2}", re.sub(r"\\[a-zA-Z]+", "", dentro)):
                    raise ValueError(f"orden dentro del texto de una fórmula, en la línea "
                                     f"{t.count(chr(10), 0, m.start()) + 1}")
            elif len(dentro.strip()) > 1 or p[1] != "mathrm":  # \mathrm{B} es un símbolo, no una palabra
                r[p.end() + 1:fin - 1] = dentro
        return "".join(r)

    t = re.sub(r"(?m)(?<!\\)%.*$", lambda m: NOTA * len(blanco(False, "comentario")(m)), tex)
    if m := re.search(r"\\begin\{(%s)\*?\}|\\verb\b" % "|".join(ILEGIBLE), t):
        raise ValueError(f"no sé leer {m[0]}, en la línea {t.count(chr(10), 0, m.start()) + 1}")
    if m := re.search(r"\\begin\{document\}", t):
        t = re.sub(r"(?s).+", blanco(True, "preámbulo"), t[:m.end()]) + t[m.end():]
    t = re.sub(r"\\begin\{thebibliography\}.*?\\end\{thebibliography\}", blanco(True, "bibliografía"), t, flags=re.S)
    t = ordenes(t, blanco)
    # El título corto de \caption[..] y \section[..] solo sale en los índices: repite el largo.
    for m in list(re.finditer(r"\\(?:caption|chapter|section|subsection|subsubsection)(?=\[)", t)):
        n, j = 0, m.end()
        while True:
            n += {"[": 1, "]": -1}.get(t[j], 0)
            j += 1
            if not n:
                break
            if j == len(t) or t[j - 1:j + 1] == "\n\n":
                raise ValueError(f"corchete sin cerrar en la línea {t.count(chr(10), 0, m.start()) + 1}")
        t = t[:m.end()] + re.sub(r"(?s).+", blanco(False, "título corto"), t[m.end():j]) + t[j:]
    limpio = t
    for e in MATE:
        t = re.sub(r"\\begin\{%s\*?\}.*?\\end\{%s\*?\}" % (e, e), formula, t, flags=re.S)
    t = re.sub(r"(?<!\\)\\\[.*?(?<!\\)\\\]", formula, t, flags=re.S)
    t = re.sub(r"(?<!\\)\\\(.*?(?<!\\)\\\)", formula, t, flags=re.S)
    t = re.sub(r"(?<!\\)\$\$.*?\$\$", formula, t, flags=re.S)
    t = re.sub(r"(?<!\\)\$(?:\\.|[^$\\])*\$", formula, t, flags=re.S)
    if m := re.search(r"(?<!\\)\$", t):  # un $ suelto descuadraría todo lo que sigue
        raise ValueError(f"$ sin pareja en la línea {t.count(chr(10), 0, m.start()) + 1}")

    def dibujo(m):
        """De un dibujo se lee el texto de sus nodos; lo demás son coordenadas y estilos."""
        zonas.append((*m.span(), "dibujo"))
        s, i = m.group(0), 0
        r = list(re.sub(r"(?s).+", blanco(True, "órdenes de dibujo"), s))
        while n := re.compile(r"\bnode\b").search(s, i):
            i = n.end()
            while q := re.compile(r"\s*(?:\[|\(|at\b)").match(s, i):
                c = q[0].strip()
                i = q.end() if c == "at" else s.index("]" if c == "[" else ")", q.end()) + 1
            q = re.compile(r"\s*(?=\{)").match(s, i)
            if q:  # sin llave es un estilo («every node/.style»), no un nodo
                fin = cerrar_llave(s, q.end())
                r[q.end():fin] = CORTE + s[q.end() + 1:fin - 1] + CORTE
                i = fin
        return "".join(r)

    t = re.sub(r"\\begin\{tikzpicture\}.*?\\end\{tikzpicture\}", dibujo, t, flags=re.S)
    for e, tipo in (("tabular", "tabla"), ("tabularx", "tabla"), ("longtable", "tabla"), ("textofigura", "figura")):
        for m in re.finditer(r"\\begin\{%s\*?\}.*?\\end\{%s\*?\}" % (e, e), t, flags=re.S):
            zonas.append((*m.span(), tipo))
    # Columnas de las tablas y de \multicolumn: argumentos sin texto, con llaves dentro.
    for pat, n in ((r"\\begin\{(?:tabular|longtable)\}(?:\[[^\]]*\])?(?=\{)", 1),
                   (r"\\begin\{(?:tabularx|tabular\*)\}(?=\{)", 2), (r"\\multicolumn(?=\{)", 2),
                   (r"\\begin\{minipage\}(?:\[[^\]]*\])?(?=\{)", 1), (r"\\textcolor(?=\{)", 1)):
        while m := re.search(pat, t):
            fin = m.end()
            for _ in range(n):
                fin = cerrar_llave(t, fin)
            t = t[:m.start()] + re.sub(r"(?s).+", blanco(True, "columnas de tabla"), t[m.start():fin]) + t[fin:]
    t = re.sub(r"(?<!\\)&", CORTE, t)
    t = re.sub(r"\\\\(?:\[[^\]\n]*\])?", blanco(True, "salto de línea"), t)
    # El título de un teorema, \begin{theorem}[Aproximación universal], se lee; las opciones de los flotantes y listas, no.
    t = re.sub(r"\\begin\{(?!(?:table|figure|itemize|enumerate|center|minipage|tabular|tabularx|longtable|tikzpicture)\*?\})"
               r"[^{}]*\}(?=\[)", blanco(True, "\\begin y \\end"), t)
    t = re.sub(r"\\(begin|end)\{[^{}]*\}(?:\[[^\]]*\])?", blanco(True, "\\begin y \\end"), t)
    t = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", lambda m: blanco(False, m.group(0).split("[")[0])(m), t)
    return Lectura(re.sub(r"[{}~]|\\(?!_)", " ", t), tapado, limpio, sorted(zonas))


def tapar(tex: str) -> tuple[str, Counter]:
    l = lectura(tex)
    return l.texto, l.tapado


@dataclass(frozen=True)
class Token:
    texto: str
    pos: int
    clase: str  # nominal | enlace | adverbio | cerrada | verbo


class Reconocedor:
    def __init__(self, dic: dict):
        self.d = dic

    def clase(self, w: str, previa: str) -> str:
        b = w.lower()
        if b in ENLACE:
            return "enlace"
        a = self.d.get(b)
        if b in FUNCION or (a and any(t[0] in "CDPS" for _, t in a)):
            return "cerrada"  # conjunción, determinante, pronombre o preposición
        if a:
            if any(t[0] in "NA" or (t[0] == "V" and t[2:3] == "P") for _, t in a):
                return "nominal"
            if all(t[0] != "V" for _, t in a):
                return "adverbio" if b.endswith("mente") else "cerrada"
            # Forma solo verbal: es nominal si lleva determinante delante o mayúsculas interiores.
            return "nominal" if previa in DETER or re.search(r"\w[A-ZÁÉÍÓÚÑ]", w) else "verbo"
        for m in (re.fullmatch(r"(.{3,}?)" + c, b) for c in ENCLITICO):
            if not m:
                continue
            raiz = m.group(1).translate(str.maketrans("áéíóú", "aeiou"))
            if any(t[0] == "V" for c in (m.group(1), raiz, raiz + "r") for _, t in self.d.get(c, ())):
                return "verbo"
        return "nominal"  # desconocida: siempre candidata

    def tokens(self, texto: str) -> list[Token]:
        r, previa, fin = [], "", 0
        for m in PALABRA.finditer(texto):
            hueco = texto[fin:m.start()].replace(NOTA, " ").strip()
            if hueco:  # tras una cifra va un nombre («10 pregues»)
                previa = "un" if hueco[-1].isdigit() else ""
            r.append(Token(m.group(0), m.start(), self.clase(m.group(0), previa)))
            previa, fin = m.group(0).lower(), m.end()
        # Lo que es nombre en un sitio del texto lo es en todos («o nesgo», «nesgo e varianza»).
        nombres = {k.texto.lower() for k in r if k.clase == "nominal"}
        return [Token(k.texto, k.pos, "nominal") if k.clase == "verbo" and k.texto.lower() in nombres else k
                for k in r]

    def lema(self, w: str, formas: set) -> str:
        b = w.lower()
        a = self.d.get(b, ())
        for tipo in "NAV":
            l = sorted(x for x, t in a if t[0] == tipo)
            if l:
                return l[0]
        for s in ("es", "s"):
            if b.endswith(s) and b[:-len(s)] in formas:
                return b[:-len(s)]
        return b

    def sintagmas(self, texto: str, toks: list[Token]) -> list[list[Token]]:
        """Sintagmas máximos: de nominal a nominal, con enlaces y adverbios en -mente en medio."""
        r, act = [], []

        def cerrar():
            while act and act[-1].clase != "nominal":
                act.pop()
            if act:
                r.append(list(act))
            act.clear()

        fin = 0
        for t in toks:
            hueco = texto[fin:t.pos]
            if re.search(r"[^\s\x01]|\n[ \t]*\n", hueco):
                cerrar()
            if t.clase == "nominal" or (act and t.clase in ("enlace", "adverbio")):
                act.append(t)
            else:
                cerrar()
            fin = t.pos + len(t.texto)
        cerrar()
        return r
