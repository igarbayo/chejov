"""A document: its files in reading order, with sections, paragraphs, sentences and references."""
import hashlib
import json
import re
import tomllib
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from pathlib import Path

from .dictionary import cargar
from .language import IDIOMAS, reconocer
from .recognize import NOTA, Reconocedor, cerrar_llave, lectura
from .symbols import clave as clave_simbolo
from .symbols import Pieza, como_clave, piezas

NIVEL = {"chapter": 0, "section": 1, "subsection": 2, "subsubsection": 3}
TITULO = re.compile(r"\\(chapter|section|subsection|subsubsection)\*?(?:\[[^\]]*\])?(?=\{)")
REF = re.compile(r"\\(?:eqref|autoref|[cC]ref|ref)\{([^{}]*)\}")
LABEL = re.compile(r"\\label\{([^{}]*)\}")
DESTACA = re.compile(r"\\(?:emph|textbf|textit)(?=\{)")
DEFINICION = re.compile(r"\\begin\{definition\}.*?\\end\{definition\}", re.S)
VERBO_DEF = re.compile(r"\b(?:denom[ií]n\w*|ch[aá]m[ae]\w*|dise|d[ií]se(?:lle)?|def[ií]n\w*|ent[eé]nde\w*|"
                       r"coñ[eé]ce\w*|se denomina\w*|se llama\w*|se define\w*|(?:is|are) (?:called|defined|known as))\b", re.I)


class ErrorEntrada(Exception):
    """Something that cannot be read safely: stop, do not guess."""


@dataclass
class Fichero:
    nombre: str
    tex: str
    texto: str = ""
    tapado: dict = field(default_factory=dict)
    tokens: list = field(default_factory=list)
    sintagmas: list = field(default_factory=list)
    titulos: list = field(default_factory=list)      # (ini, fin, nivel, texto)
    refs: list = field(default_factory=list)         # (pos, etiqueta)
    etiquetas: dict = field(default_factory=dict)    # etiqueta -> pos
    destacado: list = field(default_factory=list)    # (ini, fin) de \emph y similares
    definiciones: list = field(default_factory=list)
    parrafos: list = field(default_factory=list)     # posiciones de inicio
    oraciones: list = field(default_factory=list)
    zonas: list = field(default_factory=list)        # (ini, fin, tipo)
    formulas: list = field(default_factory=list)     # una lista de piezas por fórmula
    limpio: str = ""
    origen: list | None = None                       # línea del fuente de cada línea tejida
    fuera: list = field(default_factory=list)        # (ini, fin, motivo)
    calculos: list = field(default_factory=list)     # (ini, fin, línea del fuente, código) de cada cifra calculada

    def linea(self, pos: int) -> int:
        n = self.tex.count("\n", 0, pos) + 1
        return self.origen[n - 1] if self.origen else n

    def zona(self, pos: int) -> str:
        """Where it is: the innermost zone, or "title" or "text"."""
        z = [(b - a, t) for a, b, t in self.zonas if a <= pos < b]
        return min(z)[1] if z else "title" if self.en_titulo(pos) else "text"

    def tramo(self, inicios: list, pos: int) -> tuple[int, int]:
        i = bisect_right(inicios, pos) - 1
        return inicios[i], inicios[i + 1] if i + 1 < len(inicios) else len(self.tex)

    def entre(self, a: int, b: int) -> list:
        """The words that start in [a, b). They are sorted: found without scanning the whole text."""
        i, j = (bisect_left(self.tokens, x, key=lambda t: t.pos) for x in (a, b))
        return self.tokens[i:j]

    def en_titulo(self, pos: int) -> bool:
        return any(a <= pos < b for a, b, _, _ in self.titulos)

    def seccion(self, pos: int) -> tuple[int, int]:
        """Span of the section that contains pos, up to the next heading of the same or higher rank."""
        antes = [t for t in self.titulos if t[0] <= pos]
        if not antes:
            return 0, self.titulos[0][0] if self.titulos else len(self.tex)
        ini, _, nivel, _ = antes[-1]
        return ini, next((a for a, _, n, _ in self.titulos if a > ini and n <= nivel), len(self.tex))


def leer(nombre: str, tex: str, r: Reconocedor, fuera=()) -> Fichero:
    """fuera: spans (from, to, reason) declared as not read, given by literal, unique quotes."""
    try:
        return _leer(nombre, tex, r, fuera)
    except ValueError as e:  # llaves o fórmulas que no cierran
        raise ErrorEntrada(f"{nombre}: {e}") from e


def _leer(nombre: str, tex: str, r: Reconocedor, fuera) -> Fichero:
    f = Fichero(nombre, tex)
    for desde, hasta, motivo in fuera:
        if tex.count(desde) != 1 or tex.count(hasta) != 1 or tex.index(desde) >= tex.index(hasta):
            raise ValueError(f"cannot find, exactly once and in order, «{desde}» and «{hasta}»")
        f.fuera.append((tex.index(desde), tex.index(hasta), motivo))
    # El tramo excluido se cambia por blancos antes de leer; el preámbulo lo tapa el lector.
    visto = tex
    for a, b, _ in f.fuera:
        a += len("\\begin{document}") * tex.startswith("\\begin{document}", a)
        visto = visto[:a] + re.sub(r"[^\n]", " ", visto[a:b]) + visto[b:]
    l = lectura(visto)
    f.texto, f.tapado, f.zonas, f.limpio = l.texto, l.tapado, l.zonas, l.limpio
    f.formulas = [piezas(l.limpio, a, b) for a, b, t in l.zonas if t == "formula"]
    sin = re.sub(r"(?m)(?<!\\)%.*$", lambda m: NOTA * len(m[0]), visto)
    for m in TITULO.finditer(sin):
        fin = cerrar_llave(sin, m.end())
        f.titulos.append((m.start(), fin, NIVEL[m[1]], sin[m.end() + 1:fin - 1]))
    f.refs = [(m.start(), e.strip()) for m in REF.finditer(sin) for e in m[1].split(",")]
    f.etiquetas = {m[1].strip(): m.start() for m in LABEL.finditer(sin)}
    f.destacado = [(m.end(), cerrar_llave(sin, m.end())) for m in DESTACA.finditer(sin)]
    f.definiciones = [m.span() for m in DEFINICION.finditer(sin)]
    f.parrafos = sorted({0} | {m.end() for m in re.finditer(r"\n[ \t]*(?:\n[ \t]*)+", sin)}
                        | {x for a, b, _, _ in f.titulos for x in (a, b)})
    f.oraciones = sorted(set(f.parrafos) | {m.end() for m in re.finditer(r"[.?!][\s\x00\x01]+(?=[^\W\d_a-zñáéíóú])", f.texto)})
    f.tokens = r.tokens(f.texto)
    # Una letra suelta en una figura («n = 500») es el símbolo, no una palabra.
    sueltas = [k for k in f.tokens if len(k.texto) == 1 and k.clase == "nominal" and f.zona(k.pos) == "figure"]
    f.tokens = [k for k in f.tokens if k not in sueltas]
    f.formulas += [[Pieza(k.texto, k.pos, k.pos + 1, True)] for k in sueltas]
    f.sintagmas = r.sintagmas(f.texto, f.tokens)
    return f


class Documento:
    def __init__(self, ficheros: list[Fichero], r: Reconocedor, conf: dict | None = None):
        self.fs, self.r, self.l, self.conf = ficheros, r, r.i, conf or {}
        # Lo que es nombre en un capítulo lo es en todos.
        nombres = {t.texto.lower() for f in ficheros for t in f.tokens if t.clase == "nominal"}
        for f in ficheros:
            if any(t.clase == "verb" and t.texto.lower() in nombres for t in f.tokens):
                f.tokens = [type(t)(t.texto, t.pos, "nominal") if t.clase == "verb" and t.texto.lower() in nombres
                            else t for t in f.tokens]
                f.sintagmas = r.sintagmas(f.texto, f.tokens)
        self.formas = {t.texto.lower() for f in ficheros for t in f.tokens}
        vistas: dict = {}
        for i, f in enumerate(ficheros):
            for e, p in f.etiquetas.items():
                if e in vistas:
                    raise ErrorEntrada(f"repeated label: {e}")
                vistas[e] = (i, p)
        self.etiquetas = vistas
        self._lemas: dict = {}

    @classmethod
    def abrir(cls, ruta: Path, r: Reconocedor | None = None) -> "Documento":
        """Without a recognizer, the one for the language of the document: what doc.toml says or, if silent, the one detected."""
        conf = tomllib.loads(ruta.read_text(encoding="utf-8"))
        if r is None and conf.get("files"):
            cual = conf.get("language") or reconocer("\n".join((ruta.parent / n).read_text(encoding="utf-8") for n in conf["files"]))
            if cual not in IDIOMAS:
                raise ErrorEntrada(f"cannot tell the language: set language = \"gl\", \"es\" or \"en\" in {ruta.name}")
            r = Reconocedor(cargar(cual), IDIOMAS[cual])
        sobra = set(conf) - {"files", "roots", "conclusions", "rule", "exception", "woven", "skip", "supported", "language"}
        if sobra or not conf.get("files"):
            raise ErrorEntrada(f"{ruta.name}: unknown keys {sorted(sobra)}" if sobra else "files is missing")
        fs, orixe, d = [], None, ruta.parent
        if "woven" in conf:
            o = d / "woven" / "origin.json"
            orixe = json.loads(o.read_text(encoding="utf-8")) if o.exists() else {"sums": {}}
            ahora = {n: hashlib.sha256((d / n).read_bytes()).hexdigest() for n in conf["files"] + conf["woven"]["depends"]}
            if ahora != orixe["sums"]:
                raise ErrorEntrada(f"the text has changed since it was woven: py -3 -m chejov.weave {ruta}")
        fuera: dict = {}
        for x in conf.get("skip", []):
            if set(x) != {"file", "from", "to", "reason"} or not x["reason"].strip():
                raise ErrorEntrada(f"malformed [[skip]]: {x}")
            fuera.setdefault(x["file"], []).append((x["from"], x["to"], x["reason"]))
        for n in conf["files"]:
            corto = "/".join(Path(n).parts[-2:])
            tex = (d / "woven" / corto if orixe else d / n).read_bytes().decode("utf-8").replace("\r\n", "\n")
            if re.search(r"(?m)^\s*%+\s*begin\.rcode", tex):
                raise ErrorEntrada(f"{corto} has R code that was not run: [woven] is missing in {ruta.name}")
            fs.append(leer(corto, tex, r, fuera.pop(corto, ())))
            if orixe:
                fs[-1].origen = orixe["lines"][corto]
                if "computed" not in orixe:
                    raise ErrorEntrada(f"the woven text comes from an earlier version: py -3 -m chejov.weave {ruta}")
                fs[-1].calculos = orixe["computed"][corto]
        if fuera:
            raise ErrorEntrada(f"[[skip]] mentions files that are not there: {sorted(fuera)}")
        faltan = {m[1] for f in fs for m in re.finditer(r"\\(?:input|include)\{([^{}]*)\}", re.sub(r"(?m)(?<!\\)%.*$", "", f.tex))}
        faltan -= {re.sub(r"\.tex$", "", f.nombre) for f in fs}
        if faltan:
            raise ErrorEntrada(f"the document includes files that are not in the list: {sorted(faltan)}")
        if len({f.nombre for f in fs}) != len(fs):
            raise ErrorEntrada("two files with the same name")
        return cls(fs, r, conf)

    def lema(self, w: str) -> str:
        b = w.lower()
        if b not in self._lemas:
            self._lemas[b] = self.r.lema(b, self.formas)
        return self._lemas[b]

    def clave(self, termino: str) -> tuple:
        """Lemmas of the content words of a term written by a person."""
        if "$" in termino:
            if not re.fullmatch(r"\$[^$]+\$", termino.strip()):
                raise ErrorEntrada(f"«{termino}»: a symbol goes alone, between dollar signs")
            try:
                return clave_simbolo(termino.strip())
            except ValueError as e:
                raise ErrorEntrada(str(e)) from e
        return tuple(self.lema(t.texto) for t in self.r.tokens("o " + termino)[1:]
                     if t.clase not in ("link", "adverb"))

    def por_decidir(self):
        """Everything that has to be classified, in order: (key, file, start, end)."""
        for i, f in enumerate(self.fs):
            yield from sorted([(self.lema(t.texto), i, t.pos, t.pos + len(t.texto)) for t in f.tokens if t.clase == "nominal"]
                              + [(como_clave(p), i, p.ini, p.fin) for ps in f.formulas for p in ps if p.simbolo],
                              key=lambda x: x[2:])

    def donde(self, i: int, pos: int) -> str:
        return f"{self.fs[i].nombre}:{self.fs[i].linea(pos)}"

    def huella(self) -> dict:
        return {f.nombre: hashlib.sha256(f.tex.encode()).hexdigest() for f in self.fs}
