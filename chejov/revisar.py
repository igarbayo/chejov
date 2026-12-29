"""Revisa un texto cualquiera con una sola orden: LaTeX, Word, Markdown, HTML, PDF o texto.

    py -3 -m chejov.revisar tesis.docx

Deja una carpeta al lado con el texto leído, doc.toml, el certificado y el informe. Con R dentro del LaTeX hace falta
un doc.toml propio (véase README).
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import unicodedata
from collections import Counter
from pathlib import Path

from .automatico import completar
from .comprobar import analizar, resumen
from .conceptos import cargar_decisiones
from .documento import Documento, ErrorEntrada
from .idioma import IDIOMAS
from .informe import informe
from .opinion import opinar
from .verificar import repasar

PANDOC = {".docx": "docx", ".odt": "odt", ".md": "markdown", ".markdown": "markdown", ".html": "html", ".htm": "html",
          ".rst": "rst", ".epub": "epub", ".org": "org"}
BIBLIOGRAFIA = re.compile(r"(?mi)^[ \t]*(?:\d+\.?[ \t]*)?(?:references|bibliography|bibliografía|referencias(?: bibliográficas)?)[ \t]*$")
INCLUYE = re.compile(r"\\(?:input|include)\s*\{([^{}]*)\}")


def escapar(t: str) -> str:
    return re.sub(r"([&%$#_{}])", r"\\\1", t.replace("\\", " ").replace("~", " ").replace("^", " "))


def sin_bibliografia(t: str) -> tuple[str, list[str]]:
    """Corta la lista de referencias del final: son datos de otros textos, no frases de este."""
    m = [m for m in BIBLIOGRAFIA.finditer(t) if m.start() > len(t) / 2]
    if not m:
        return t, []
    return t[:m[-1].start()], [f"No se lee desde «{m[-1][0].strip()}» hasta el final."]


def descifrar(b: bytes) -> str:
    """Lo que da pdftotext. Algunas versiones parten en dos las letras de las fórmulas («𝑝»), y eso no es UTF-8 válido."""
    t = b.decode("utf-8", "surrogatepass").encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    return re.sub("[ﬀ-ﬆ\U0001d400-\U0001d7ff]", lambda m: unicodedata.normalize("NFKC", m[0]), t)  # «ﬁ» es una sola letra en el PDF; «𝑝», una p


def de_txt(p: Path) -> tuple[str, list[str]]:
    b = p.read_bytes()
    try:
        return b.decode("utf-8-sig"), []
    except UnicodeDecodeError:
        return b.decode("cp1252", "replace"), ["No está en UTF-8: se ha leído como texto antiguo de Windows. Mira que las tildes salgan bien."]


def de_pdf(p: Path) -> str:
    """El texto por párrafos. Un PDF no dice qué es título, tabla o fórmula: se lee todo como prosa."""
    if not shutil.which("pdftotext"):
        raise ErrorEntrada("hace falta pdftotext para leer un PDF")
    t = subprocess.run(["pdftotext", "-enc", "UTF-8", str(p), "-"], capture_output=True, check=True).stdout
    t = descifrar(t)
    paginas = [[l.strip() for l in x.splitlines()] for x in t.split("\f")]
    # Cabeceras y pies: la misma primera o última línea, sin contar los números, en varias páginas.
    borde = Counter(re.sub(r"\d+", "", l) for x in paginas if (y := [l for l in x if l]) for l in {y[0], y[-1]})
    ls = []
    for x in paginas:
        y = [k for k, l in enumerate(x) if l]
        quita = {k for k in (y[:1] + y[-1:]) if borde[re.sub(r"\d+", "", x[k])] > 2 or x[k].isdigit()}
        ls += [l for k, l in enumerate(x) if k not in quita]
    t = "\n".join(ls)
    t = re.sub(r"(\w)-\n(?=[a-záéíóúñü])", r"\1", t)  # palabra partida al final de la línea
    t = re.sub(r"(?<=[^\s.:?!])\n\n+(?=[a-záéíóúñü])", "\n", t)  # párrafo partido por el salto de página
    return escapar(t)


def convertir(p: Path) -> tuple[str, list[str]]:
    """(LaTeX sencillo, lo que no se ha podido leer)."""
    if p.suffix.lower() == ".pdf":
        t, av = sin_bibliografia(de_pdf(p))
        return t, av + ["Un PDF no distingue títulos, tablas ni fórmulas: se ha leído todo como texto seguido."]
    if p.suffix.lower() in (".txt", ""):
        t, aviso = de_txt(p)
        t, av = sin_bibliografia(t.replace("\r\n", "\n"))
        return escapar(t), aviso + av
    if p.suffix.lower() not in PANDOC:
        raise ErrorEntrada(f"no sé leer ficheros {p.suffix}")
    if not shutil.which("pandoc"):
        raise ErrorEntrada("hace falta pandoc para leer este fichero")
    r = subprocess.run(["pandoc", "-f", PANDOC[p.suffix.lower()], "-t", "latex", "--wrap=preserve", "--top-level-division=section",
                        "--lua-filter", str(Path(__file__).with_name("latex.lua")), str(p)], capture_output=True)
    if r.returncode:
        raise ErrorEntrada("pandoc no puede leerlo: " + r.stderr.decode("utf-8", "replace")[-500:])
    quita = Counter(l[8:].strip() for l in r.stderr.decode("utf-8", "replace").splitlines() if l.startswith("QUITADO "))
    t = re.sub(r"\\item\[\$\\(?:boxtimes|square)\$\]", r"\\item", r.stdout.decode("utf-8").replace("\r\n", "\n"))  # casillas de una lista de tareas
    return t, [f"{k} ({n}): no se lee" for k, n in quita.items()]


def incluidos(p: Path, vistos: list[Path]) -> list[Path]:
    """Un .tex y todo lo que mete con \\input o \\include, en orden."""
    p = p.resolve()
    if p in vistos:
        return vistos
    vistos.append(p)
    raiz = vistos[0].parent
    for m in INCLUYE.finditer(re.sub(r"(?m)(?<!\\)%.*$", "", p.read_text(encoding="utf-8"))):
        q = raiz / (m[1] if m[1].endswith(".tex") else m[1] + ".tex")
        if not q.is_file():
            raise ErrorEntrada(f"{p.name} incluye {m[1]}, que no está")
        incluidos(q, vistos)
    return vistos


def preparar(ficheros: list[Path], salida: Path, idioma: str | None) -> tuple[Path, list[str]]:
    """Escribe en salida el texto leído y su doc.toml."""
    salida.mkdir(parents=True, exist_ok=True)
    nombres, avisos = [], []
    for p in ficheros:
        for q in incluidos(p, []) if p.suffix.lower() == ".tex" else [p]:
            if q.suffix.lower() == ".tex":
                t, av = q.read_text(encoding="utf-8").replace("\r\n", "\n"), []
            else:
                t, av = convertir(q)
            n = f"{q.parent.name}/{q.stem}.tex" if q.suffix.lower() == ".tex" else f"{q.stem}.tex"
            if n in nombres:
                raise ErrorEntrada(f"dos ficheros se llaman {n}")
            (salida / n).parent.mkdir(exist_ok=True)
            (salida / n).write_text(t, encoding="utf-8", newline="\n")
            nombres.append(n)
            avisos += [f"{q.name}: {a}" for a in av]
    toml = salida / "doc.toml"
    # json.dumps escribe cadenas válidas también en TOML.
    toml.write_text(f"ficheros = {json.dumps(nombres, ensure_ascii=False)}\n" + (f'idioma = "{idioma}"\n' if idioma else ""),
                    encoding="utf-8", newline="\n")
    return toml, avisos


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("ficheros", nargs="+", type=Path, help="en orden de lectura")
    a.add_argument("--idioma", choices=sorted(IDIOMAS), help="si no, se reconoce solo")
    a.add_argument("--salida", type=Path, help="por defecto, <fichero>-chejov al lado")
    a.add_argument("--todo", action="store_true", help="enseña también todos los avisos")
    a.add_argument("--opinion", action="store_true", help="un modelo local marca las frases en las que no está de acuerdo con las reglas")
    x = a.parse_args()
    salida = x.salida or x.ficheros[0].with_name(x.ficheros[0].stem + "-chejov")
    try:
        toml, avisos = preparar(x.ficheros, salida, x.idioma)
        doc = Documento.abrir(toml)
        d, pistas, resto = completar(doc, cargar_decisiones(salida / "decisiones.json"))
        r = analizar(doc, d, pistas)
        r["resto"] = [[t, round(v, 3)] for t, v in resto]
        if x.opinion:
            opinar(r)
        mal, _ = repasar(r, {f.nombre: f.tex for f in doc.fs})
        (salida / "certificado.json").write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        (salida / "informe.html").write_text(informe(doc, d, r, " ".join(avisos)), encoding="utf-8", newline="\n")
    except (ErrorEntrada, OSError, ValueError, subprocess.CalledProcessError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    for m in avisos:
        print("ojo:", m)
    n = resumen(doc, r, x.todo)
    print(f"lengua: {doc.l.codigo}; informe: {salida / 'informe.html'}")
    for m in mal:
        print("EL VERIFICADOR NO ESTÁ DE ACUERDO:", m, file=sys.stderr)
    return 2 if mal else 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
