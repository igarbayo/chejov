"""Reconocedor: reparte TODAS las palabras de un texto LaTeX en clases y saca los sintagmas.

No decide qué es un concepto. Garantiza que cada palabra leída cae en una sola clase y que ninguna
desaparece en silencio: lo que no se ofrece como candidato sale en su propia lista.
"""
import re
from collections import Counter
from dataclasses import dataclass

PALABRA = re.compile(r"[^\W\d_]\w*(?:-\w+)*|\d+-\d+")
# Palabras que enlazan dentro de un sintagma (artículos, preposiciones y sus contracciones).
ENLACE = set("""de do da dos das dun dunha duns dunhas con co coa cos coas cun cunha cuns cunhas en no
na nos nas nun nunha nuns nunhas a o as os ao á aos ás por polo pola polos polas para e ou""".split())
# Muy frecuentes que el diccionario da también como nombre («que», «non», «son»...).
FUNCION = set("non son só xa pero é ser está están moi máis menos".split())
CORTE = "\x00"  # frontera que ningún sintagma cruza
NOTA = "\x01"  # relleno de los comentarios: ni corta el sintagma ni deja una línea en blanco
DETER = set("""o a os as un unha uns unhas do da dos das no na nos nas ao á aos ás co coa cos coas polo
pola dun dunha nun nunha cun cunha este esta ese esa cada de""".split())

# Entornos y órdenes cuyo contenido no es prosa. Todo lo tapado se cuenta en `tapado`.
ENTORNOS = "equation align gather tikzpicture tabular tabularx thebibliography verbatim lstlisting".split()
SIN_PROSA = """label ref eqref pageref cite url input include includegraphics begin end rinline texttt
setlength vspace hspace addtolength bibliography usepackage documentclass""".split()


def cerrar_llave(t: str, i: int) -> int:
    """Posición tras la llave que cierra la de t[i]; error si no cierra."""
    n = 0
    for j in range(i, len(t)):
        if t[j] in "{}" and (j == 0 or t[j - 1] != "\\"):
            n += 1 if t[j] == "{" else -1
            if n == 0:
                return j + 1
    raise ValueError(f"llave sin cerrar en la línea {t.count(chr(10), 0, i) + 1}")


OCUPA = {"rinline", "texttt"}  # ocupan el lugar de una cifra o de un nombre: cortan el sintagma
ORDEN = re.compile(r"\\(%s)\*?(?:\[[^\]]*\])*(?=\{)" % "|".join(x for x in SIN_PROSA if x not in ("begin", "end")))


def ordenes(t: str, blanco) -> str:
    """Tapa las órdenes sin prosa con su argumento, aunque lleve llaves dentro."""
    r, i = [], 0
    while m := ORDEN.search(t, i):
        fin = cerrar_llave(t, m.end())
        r += [t[i:m.start()], re.sub(r"(?s).+", blanco(m.group(1) in OCUPA, "\\" + m.group(1)), t[m.start():fin])]
        i = fin
    return "".join(r) + t[i:]


def tapar(tex: str) -> tuple[str, Counter]:
    """Cambia lo que no es prosa por blancos SIN mover nada: misma longitud y mismas líneas."""
    tapado: Counter = Counter()

    def blanco(corte: bool, clase: str):
        def f(m):
            tapado[clase] += 1
            s = re.sub(r"[^\n]", " ", m.group(0))
            return CORTE + s[1:] if corte and s and s[0] != "\n" else s
        return f

    def formula(m):
        if re.search(r"\n[ \t]*\n", m.group(0)):
            raise ValueError(f"fórmula con una línea en blanco (¿$ sin pareja?) en la línea "
                             f"{t.count(chr(10), 0, m.start()) + 1}")
        return blanco(True, "fórmula")(m)

    t = re.sub(r"(?m)(?<!\\)%.*$", lambda m: NOTA * len(blanco(False, "comentario")(m)), tex)
    t = ordenes(t, blanco)
    for e in ENTORNOS:
        t = re.sub(r"\\begin\{%s\*?\}.*?\\end\{%s\*?\}" % (e, e), blanco(True, "entorno " + e), t, flags=re.S)
    t = re.sub(r"(?<!\\)\\\[.*?(?<!\\)\\\]", blanco(True, "fórmula"), t, flags=re.S)
    t = re.sub(r"(?<!\\)\$\$.*?\$\$", blanco(True, "fórmula"), t, flags=re.S)
    t = re.sub(r"(?<!\\)\$(?:\\.|[^$\\])*\$", formula, t, flags=re.S)
    if m := re.search(r"(?<!\\)\$", t):  # un $ suelto descuadraría todo lo que sigue
        raise ValueError(f"$ sin pareja en la línea {t.count(chr(10), 0, m.start()) + 1}")
    t = re.sub(r"\\(begin|end)\{[^{}]*\}(?:\[[^\]]*\])?", blanco(True, "\\begin y \\end"), t)
    t = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", lambda m: blanco(False, m.group(0).split("[")[0])(m), t)
    return re.sub(r"[{}~\\]", " ", t), tapado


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
        m = re.fullmatch(r"(.+?)(se|lo|la|los|las)", b)
        if m:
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
