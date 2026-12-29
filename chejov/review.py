"""Reviews any text with a single command: LaTeX, Word, Markdown, HTML, PDF or plain text.

    py -3 -m chejov.review thesis.docx

It leaves a folder next to it with the text it read, doc.toml, the certificate and the report. LaTeX with R inside needs
its own doc.toml (see the README).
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

from .detect import completar
from .check import analizar, resumen
from .concepts import cargar_decisiones
from .document import Documento, ErrorEntrada
from .language import IDIOMAS
from .report import informe
from .opinion import opinar
from .verify import repasar

PANDOC = {".docx": "docx", ".odt": "odt", ".md": "markdown", ".markdown": "markdown", ".html": "html", ".htm": "html",
          ".rst": "rst", ".epub": "epub", ".org": "org"}
BIBLIOGRAFIA = re.compile(r"(?mi)^[ \t]*(?:\d+\.?[ \t]*)?(?:references|bibliography|bibliografía|referencias(?: bibliográficas)?)[ \t]*$")
INCLUYE = re.compile(r"\\(?:input|include)\s*\{([^{}]*)\}")


def escapar(t: str) -> str:
    return re.sub(r"([&%$#_{}])", r"\\\1", t.replace("\\", " ").replace("~", " ").replace("^", " "))


def sin_bibliografia(t: str) -> tuple[str, list[str]]:
    """Cuts the list of references at the end: it is data about other texts, not sentences of this one."""
    m = [m for m in BIBLIOGRAFIA.finditer(t) if m.start() > len(t) / 2]
    if not m:
        return t, []
    return t[:m[-1].start()], [f"Not read from «{m[-1][0].strip()}» to the end."]


def descifrar(b: bytes) -> str:
    """What pdftotext gives. Some versions split the letters of formulas («𝑝») in two, and that is not valid UTF-8."""
    t = b.decode("utf-8", "surrogatepass").encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    return re.sub("[ﬀ-ﬆ\U0001d400-\U0001d7ff]", lambda m: unicodedata.normalize("NFKC", m[0]), t)  # «ﬁ» es una sola letra en el PDF; «𝑝», una p


def de_txt(p: Path) -> tuple[str, list[str]]:
    b = p.read_bytes()
    try:
        return b.decode("utf-8-sig"), []
    except UnicodeDecodeError:
        return b.decode("cp1252", "replace"), ["Not in UTF-8: read as old Windows text. Check that accented letters look right."]


def de_pdf(p: Path) -> str:
    """The text by paragraphs. A PDF does not say what is a heading, a table or a formula: everything is read as prose."""
    if not shutil.which("pdftotext"):
        raise ErrorEntrada("pdftotext is needed to read a PDF")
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
    """(simple LaTeX, what could not be read)."""
    if p.suffix.lower() == ".pdf":
        t, av = sin_bibliografia(de_pdf(p))
        return t, av + ["A PDF does not tell headings, tables or formulas apart: everything was read as running text."]
    if p.suffix.lower() in (".txt", ""):
        t, aviso = de_txt(p)
        t, av = sin_bibliografia(t.replace("\r\n", "\n"))
        return escapar(t), aviso + av
    if p.suffix.lower() not in PANDOC:
        raise ErrorEntrada(f"cannot read files of type {p.suffix}")
    if not shutil.which("pandoc"):
        raise ErrorEntrada("pandoc is needed to read this file")
    r = subprocess.run(["pandoc", "-f", PANDOC[p.suffix.lower()], "-t", "latex", "--wrap=preserve", "--top-level-division=section",
                        "--lua-filter", str(Path(__file__).with_name("latex.lua")), str(p)], capture_output=True)
    if r.returncode:
        raise ErrorEntrada("pandoc cannot read it: " + r.stderr.decode("utf-8", "replace")[-500:])
    quita = Counter(l[8:].strip() for l in r.stderr.decode("utf-8", "replace").splitlines() if l.startswith("REMOVED "))
    t = re.sub(r"\\item\[\$\\(?:boxtimes|square)\$\]", r"\\item", r.stdout.decode("utf-8").replace("\r\n", "\n"))  # casillas de una lista de tareas
    return t, [f"{k} ({n}): not read" for k, n in quita.items()]


def incluidos(p: Path, vistos: list[Path]) -> list[Path]:
    """A .tex and everything it brings in with \\input or \\include, in order."""
    p = p.resolve()
    if p in vistos:
        return vistos
    vistos.append(p)
    raiz = vistos[0].parent
    for m in INCLUYE.finditer(re.sub(r"(?m)(?<!\\)%.*$", "", p.read_text(encoding="utf-8"))):
        q = raiz / (m[1] if m[1].endswith(".tex") else m[1] + ".tex")
        if not q.is_file():
            raise ErrorEntrada(f"{p.name} includes {m[1]}, which is not there")
        incluidos(q, vistos)
    return vistos


def preparar(ficheros: list[Path], salida: Path, idioma: str | None) -> tuple[Path, list[str]]:
    """Writes the text it read and its doc.toml to the output folder."""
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
                raise ErrorEntrada(f"two files are called {n}")
            (salida / n).parent.mkdir(exist_ok=True)
            (salida / n).write_text(t, encoding="utf-8", newline="\n")
            nombres.append(n)
            avisos += [f"{q.name}: {a}" for a in av]
    toml = salida / "doc.toml"
    # json.dumps escribe cadenas válidas también en TOML.
    toml.write_text(f"files = {json.dumps(nombres, ensure_ascii=False)}\n" + (f'language = "{idioma}"\n' if idioma else ""),
                    encoding="utf-8", newline="\n")
    return toml, avisos


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("files", nargs="+", type=Path, help="in reading order")
    a.add_argument("--language", choices=sorted(IDIOMAS), help="detected if missing")
    a.add_argument("--output", type=Path, help="<file>-chejov next to it by default")
    a.add_argument("--all", action="store_true", help="also show every warning")
    a.add_argument("--opinion", action="store_true", help="a local model marks the sentences where it disagrees with the rules")
    x = a.parse_args()
    salida = x.output or x.files[0].with_name(x.files[0].stem + "-chejov")
    try:
        toml, avisos = preparar(x.files, salida, x.language)
        doc = Documento.abrir(toml)
        d, pistas, resto = completar(doc, cargar_decisiones(salida / "decisions.json"))
        r = analizar(doc, d, pistas)
        r["rest"] = [[t, round(v, 3)] for t, v in resto]
        if x.opinion:
            opinar(r)
        mal, _ = repasar(r, {f.nombre: f.tex for f in doc.fs})
        (salida / "certificate.json").write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        (salida / "report.html").write_text(informe(doc, d, r, " ".join(avisos)), encoding="utf-8", newline="\n")
    except (ErrorEntrada, OSError, ValueError, subprocess.CalledProcessError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    for m in avisos:
        print("note:", m)
    n = resumen(doc, r, x.all)
    print(f"language: {doc.l.codigo}; report: {salida / 'report.html'}")
    for m in mal:
        print("THE VERIFIER DISAGREES:", m, file=sys.stderr)
    return 2 if mal else 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
