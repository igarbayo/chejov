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

from .detect import complete
from .check import analyse, summary
from .concepts import load_decisions
from .document import Document, InputError
from .language import LANGUAGES
from .report import report
from .opinion import give_opinion
from .verify import review_certificate

PANDOC = {".docx": "docx", ".odt": "odt", ".md": "markdown", ".markdown": "markdown", ".html": "html", ".htm": "html",
          ".rst": "rst", ".epub": "epub", ".org": "org"}
BIBLIOGRAPHY = re.compile(r"(?mi)^[ \t]*(?:\d+\.?[ \t]*)?(?:references|bibliography|bibliografía|referencias(?: bibliográficas)?)[ \t]*$")
INCLUDE = re.compile(r"\\(?:input|include)\s*\{([^{}]*)\}")


def escape_latex(t: str) -> str:
    """Plain text made safe to be read as LaTeX."""
    return re.sub(r"([&%$#_{}])", r"\\\1", t.replace("\\", " ").replace("~", " ").replace("^", " "))


def without_bibliography(t: str) -> tuple[str, list[str]]:
    """Cuts the list of references at the end: it is data about other texts, not sentences of this one."""
    m = [m for m in BIBLIOGRAPHY.finditer(t) if m.start() > len(t) / 2]
    if not m:
        return t, []
    return t[:m[-1].start()], [f"Not read from «{m[-1][0].strip()}» to the end."]


def decode(b: bytes) -> str:
    """What pdftotext gives. Some versions split the letters of formulas («𝑝») in two, and that is not valid UTF-8."""
    t = b.decode("utf-8", "surrogatepass").encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    return re.sub("[ﬀ-ﬆ\U0001d400-\U0001d7ff]", lambda m: unicodedata.normalize("NFKC", m[0]), t)  # "ﬁ" is a single letter in the PDF; "𝑝", a p


def from_txt(p: Path) -> tuple[str, list[str]]:
    """(text, warnings), in UTF-8 or in old Windows encoding."""
    b = p.read_bytes()
    try:
        return b.decode("utf-8-sig"), []
    except UnicodeDecodeError:
        return b.decode("cp1252", "replace"), ["Not in UTF-8: read as old Windows text. Check that accented letters look right."]


def from_pdf(p: Path) -> str:
    """The text by paragraphs. A PDF does not say what is a heading, a table or a formula: everything is read as prose."""
    if not shutil.which("pdftotext"):
        raise InputError("pdftotext is needed to read a PDF")
    t = subprocess.run(["pdftotext", "-enc", "UTF-8", str(p), "-"], capture_output=True, check=True).stdout
    t = decode(t)
    pages = [[l.strip() for l in x.splitlines()] for x in t.split("\f")]
    # Headers and footers: the same first or last line, ignoring numbers, on several pages.
    edges = Counter(re.sub(r"\d+", "", l) for x in pages if (y := [l for l in x if l]) for l in {y[0], y[-1]})
    ls = []
    for x in pages:
        y = [k for k, l in enumerate(x) if l]
        drop = {k for k in (y[:1] + y[-1:]) if edges[re.sub(r"\d+", "", x[k])] > 2 or x[k].isdigit()}
        ls += [l for k, l in enumerate(x) if k not in drop]
    t = "\n".join(ls)
    t = re.sub(r"(\w)-\n(?=[a-záéíóúñü])", r"\1", t)  # word split at the end of the line
    t = re.sub(r"(?<=[^\s.:?!])\n\n+(?=[a-záéíóúñü])", "\n", t)  # paragraph split by the page break
    return escape_latex(t)


def convert(p: Path) -> tuple[str, list[str]]:
    """(simple LaTeX, what could not be read)."""
    if p.suffix.lower() == ".pdf":
        t, more = without_bibliography(from_pdf(p))
        return t, more + ["A PDF does not tell headings, tables or formulas apart: everything was read as running text."]
    if p.suffix.lower() in (".txt", ""):
        t, warning = from_txt(p)
        t, more = without_bibliography(t.replace("\r\n", "\n"))
        return escape_latex(t), warning + more
    if p.suffix.lower() not in PANDOC:
        raise InputError(f"cannot read files of type {p.suffix}")
    if not shutil.which("pandoc"):
        raise InputError("pandoc is needed to read this file")
    r = subprocess.run(["pandoc", "-f", PANDOC[p.suffix.lower()], "-t", "latex", "--wrap=preserve", "--top-level-division=section",
                        "--lua-filter", str(Path(__file__).with_name("latex.lua")), str(p)], capture_output=True)
    if r.returncode:
        raise InputError("pandoc cannot read it: " + r.stderr.decode("utf-8", "replace")[-500:])
    drop = Counter(l[8:].strip() for l in r.stderr.decode("utf-8", "replace").splitlines() if l.startswith("REMOVED "))
    t = re.sub(r"\\item\[\$\\(?:boxtimes|square)\$\]", r"\\item", r.stdout.decode("utf-8").replace("\r\n", "\n"))  # checkboxes of a task list
    return t, [f"{k} ({n}): not read" for k, n in drop.items()]


def included(p: Path, seen: list[Path]) -> list[Path]:
    """A .tex and everything it brings in with \\input or \\include, in order."""
    p = p.resolve()
    if p in seen:
        return seen
    seen.append(p)
    root = seen[0].parent
    for m in INCLUDE.finditer(re.sub(r"(?m)(?<!\\)%.*$", "", p.read_text(encoding="utf-8"))):
        q = root / (m[1] if m[1].endswith(".tex") else m[1] + ".tex")
        if not q.is_file():
            raise InputError(f"{p.name} includes {m[1]}, which is not there")
        included(q, seen)
    return seen


def prepare(files: list[Path], output: Path, language: str | None) -> tuple[Path, list[str]]:
    """Writes the text it read and its doc.toml to the output folder."""
    output.mkdir(parents=True, exist_ok=True)
    names, warnings = [], []
    for p in files:
        for q in included(p, []) if p.suffix.lower() == ".tex" else [p]:
            if q.suffix.lower() == ".tex":
                t, more = q.read_text(encoding="utf-8").replace("\r\n", "\n"), []
            else:
                t, more = convert(q)
            n = f"{q.parent.name}/{q.stem}.tex" if q.suffix.lower() == ".tex" else f"{q.stem}.tex"
            if n in names:
                raise InputError(f"two files are called {n}")
            (output / n).parent.mkdir(exist_ok=True)
            (output / n).write_text(t, encoding="utf-8", newline="\n")
            names.append(n)
            warnings += [f"{q.name}: {a}" for a in more]
    toml = output / "doc.toml"
    # json.dumps writes strings that are also valid TOML.
    toml.write_text(f"files = {json.dumps(names, ensure_ascii=False)}\n" + (f'language = "{language}"\n' if language else ""),
                    encoding="utf-8", newline="\n")
    return toml, warnings


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("files", nargs="+", type=Path, help="in reading order")
    a.add_argument("--language", choices=sorted(LANGUAGES), help="detected if missing")
    a.add_argument("--output", type=Path, help="<file>-chejov next to it by default")
    a.add_argument("--all", action="store_true", help="also show every warning")
    a.add_argument("--opinion", action="store_true", help="a local model marks the sentences where it disagrees with the rules")
    x = a.parse_args()
    output = x.output or x.files[0].with_name(x.files[0].stem + "-chejov")
    try:
        toml, warnings = prepare(x.files, output, x.language)
        doc = Document.open_document(toml)
        d, clues, rest = complete(doc, load_decisions(output / "decisions.json"))
        r = analyse(doc, d, clues)
        r["rest"] = [[t, round(v, 3)] for t, v in rest]
        if x.opinion:
            give_opinion(r)
        wrong, _ = review_certificate(r, {f.name: f.tex for f in doc.fs})
        (output / "certificate.json").write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        (output / "report.html").write_text(report(doc, d, r, " ".join(warnings)), encoding="utf-8", newline="\n")
    except (InputError, OSError, ValueError, subprocess.CalledProcessError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    for m in warnings:
        print("note:", m)
    n = summary(doc, r, x.all)
    print(f"language: {doc.l.code}; report: {output / 'report.html'}")
    for m in wrong:
        print("THE VERIFIER DISAGREES:", m, file=sys.stderr)
    return 2 if wrong else 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
