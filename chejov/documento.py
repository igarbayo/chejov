"""Un documento: sus ficheros en orden de lectura, con secciones, párrafos, oraciones y avisos."""
import hashlib
import re
import tomllib
from bisect import bisect_right
from dataclasses import dataclass, field
from pathlib import Path

from .reconocer import NOTA, Reconocedor, cerrar_llave, tapar

NIVEL = {"chapter": 0, "section": 1, "subsection": 2, "subsubsection": 3}
TITULO = re.compile(r"\\(chapter|section|subsection|subsubsection)\*?(?:\[[^\]]*\])?(?=\{)")
REF = re.compile(r"\\(?:eqref|autoref|[cC]ref|ref)\{([^{}]*)\}")
LABEL = re.compile(r"\\label\{([^{}]*)\}")
DESTACA = re.compile(r"\\(?:emph|textbf|textit)(?=\{)")
DEFINICION = re.compile(r"\\begin\{definition\}.*?\\end\{definition\}", re.S)
VERBO_DEF = re.compile(r"\b(?:denom[ií]n\w*|ch[aá]m[ae]\w*|dise|d[ií]se(?:lle)?|def[ií]n\w*|ent[eé]nde\w*|"
                       r"coñ[eé]ce\w*|se denomina\w*|se llama\w*|se define\w*|is called|is defined)\b", re.I)


class ErrorEntrada(Exception):
    """Algo que no se puede leer con seguridad: se para, no se adivina."""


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

    def linea(self, pos: int) -> int:
        return self.tex.count("\n", 0, pos) + 1

    def tramo(self, inicios: list, pos: int) -> tuple[int, int]:
        i = bisect_right(inicios, pos) - 1
        return inicios[i], inicios[i + 1] if i + 1 < len(inicios) else len(self.tex)

    def en_titulo(self, pos: int) -> bool:
        return any(a <= pos < b for a, b, _, _ in self.titulos)

    def seccion(self, pos: int) -> tuple[int, int]:
        """Tramo de la sección que contiene pos, hasta el siguiente título de igual o mayor rango."""
        antes = [t for t in self.titulos if t[0] <= pos]
        if not antes:
            return 0, self.titulos[0][0] if self.titulos else len(self.tex)
        ini, _, nivel, _ = antes[-1]
        return ini, next((a for a, _, n, _ in self.titulos if a > ini and n <= nivel), len(self.tex))


def leer(nombre: str, tex: str, r: Reconocedor) -> Fichero:
    try:
        return _leer(nombre, tex, r)
    except ValueError as e:  # llaves o fórmulas que no cierran
        raise ErrorEntrada(f"{nombre}: {e}") from e


def _leer(nombre: str, tex: str, r: Reconocedor) -> Fichero:
    f = Fichero(nombre, tex)
    f.texto, f.tapado = tapar(tex)
    sin = re.sub(r"(?m)(?<!\\)%.*$", lambda m: NOTA * len(m[0]), tex)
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
    f.sintagmas = r.sintagmas(f.texto, f.tokens)
    return f


class Documento:
    def __init__(self, ficheros: list[Fichero], r: Reconocedor, conf: dict | None = None):
        self.fs, self.r, self.conf = ficheros, r, conf or {}
        # Lo que es nombre en un capítulo lo es en todos.
        nombres = {t.texto.lower() for f in ficheros for t in f.tokens if t.clase == "nominal"}
        for f in ficheros:
            if any(t.clase == "verbo" and t.texto.lower() in nombres for t in f.tokens):
                f.tokens = [type(t)(t.texto, t.pos, "nominal") if t.clase == "verbo" and t.texto.lower() in nombres
                            else t for t in f.tokens]
                f.sintagmas = r.sintagmas(f.texto, f.tokens)
        self.formas = {t.texto.lower() for f in ficheros for t in f.tokens}
        vistas: dict = {}
        for i, f in enumerate(ficheros):
            for e, p in f.etiquetas.items():
                if e in vistas:
                    raise ErrorEntrada(f"etiqueta repetida: {e}")
                vistas[e] = (i, p)
        self.etiquetas = vistas
        self._lemas: dict = {}

    @classmethod
    def abrir(cls, ruta: Path, r: Reconocedor) -> "Documento":
        conf = tomllib.loads(ruta.read_text(encoding="utf-8"))
        sobra = set(conf) - {"ficheros", "raices", "conclusiones", "regla", "excepcion"}
        if sobra or not conf.get("ficheros"):
            raise ErrorEntrada(f"{ruta.name}: claves desconocidas {sorted(sobra)}" if sobra else "faltan ficheros")
        fs = []
        for n in conf["ficheros"]:
            with open(ruta.parent / n, encoding="utf-8", newline="") as g:
                fs.append(leer("/".join(Path(n).parts[-2:]), g.read().replace("\r\n", "\n"), r))
        if len({f.nombre for f in fs}) != len(fs):
            raise ErrorEntrada("dos ficheros con el mismo nombre")
        return cls(fs, r, conf)

    def lema(self, w: str) -> str:
        b = w.lower()
        if b not in self._lemas:
            self._lemas[b] = self.r.lema(b, self.formas)
        return self._lemas[b]

    def clave(self, termino: str) -> tuple:
        """Lemas de las palabras con contenido de un término escrito por una persona."""
        return tuple(self.lema(t.texto) for t in self.r.tokens("o " + termino)[1:]
                     if t.clase not in ("enlace", "adverbio"))

    def donde(self, i: int, pos: int) -> str:
        return f"{self.fs[i].nombre}:{self.fs[i].linea(pos)}"

    def huella(self) -> dict:
        return {f.nombre: hashlib.sha256(f.tex.encode()).hexdigest() for f in self.fs}
