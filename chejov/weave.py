"""Runs the R code of the chapters and leaves in woven/ the text the reader sees: numbers, tables, captions and figure text.

The sources are not touched. origin.json keeps their checksums and which line each woven line comes from.
"""
import argparse
import difflib
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from .recognize import close_brace
from .review import decode

COMPUTED = re.compile(r"\\rinline(?=\{)")
GRAPHIC = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^{}]*)\}")


def short_name(file_path: str) -> str:
    """Folder and file name: how each file is called in the results."""
    return "/".join(Path(file_path).parts[-2:])


def checksum(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def line_map(source: str, woven: str) -> list[int]:
    """For each woven line, its line in the source."""
    a, b = source.split("\n"), woven.split("\n")
    r = [1] * len(b)
    for _, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        for j in range(j1, j2):
            r[j] = max(1, min(i1 + j - j1, max(i1, i2 - 1)) + 1)
    return r


def computed(source: str, woven: str, mapping: list[int]) -> list[tuple[int, int, int, str]]:
    """Where each \\rinline{...} ended up: (start, end, source line, code). Uses them to fix the line map. Stops if any does not match."""
    a, b, r = source.split("\n"), woven.split("\n"), []
    line_starts = [0]
    for l in b:
        line_starts.append(line_starts[-1] + len(l) + 1)
    for n, l in enumerate(a, 1):
        pat, codes, i = "", [], 0
        if l.lstrip().startswith("%"):
            continue
        while m := COMPUTED.search(l, i):
            end = close_brace(l, m.end())
            pat, i = pat + re.escape(l[i:m.start()]) + "(.*?)", end
            codes.append(l[m.end() + 1:end - 1])
        if not codes:
            continue
        ms = [(j, m) for j, k in enumerate(b) if (m := re.fullmatch(pat + re.escape(l[i:]), k))]
        if len(ms) != 1:
            raise SystemExit(f"cannot find what was computed on line {n}")
        j, m = ms[0]
        mapping[j] = n
        r += [(line_starts[j] + m.start(k + 1), line_starts[j] + m.end(k + 1), n, c) for k, c in enumerate(codes)]
    return r


def add_figures(tex: str, base: Path) -> tuple[str, int]:
    """Adds after each figure the text drawn in it, one line per label."""
    n = 0

    def f(m):
        nonlocal n
        file_paths = [base / (m[1] + s) for s in ("", ".pdf")]
        pdf = next((r for r in file_paths if r.is_file()), None)
        if pdf is None or pdf.suffix.lower() != ".pdf":
            raise SystemExit(f"cannot read the text of the figure {m[1]}")
        t = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, check=True)
        labels = [re.sub(r"[\\{}$%&#_^~]", " ", x).strip()
                     for l in decode(t.stdout).splitlines() for x in re.split(r"\s{2,}", l)]
        n += 1
        return m[0] + "\\begin{figurelabel}" + "\\\\ ".join(x for x in labels if x) + "\\end{figurelabel}"
    return GRAPHIC.sub(f, tex), n


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("document", type=Path)
    x = a.parse_args()
    d = x.document.resolve().parent
    conf = tomllib.loads(x.document.read_text(encoding="utf-8"))
    if "woven" not in conf:
        print("the document does not ask to weave anything", file=sys.stderr)
        return 2
    sources = [(d / n).resolve() for n in conf["files"]]
    depends = [(d / n).resolve() for n in conf["woven"]["depends"]]
    checksums = {str(n): checksum(p) for n, p in zip(conf["files"] + conf["woven"]["depends"], sources + depends)}
    rscript = shutil.which("Rscript")
    if not rscript or not shutil.which("pdftotext"):
        print("ERROR: Rscript and pdftotext have to be in the PATH", file=sys.stderr)
        return 2
    mapping, numbers, figures = {}, {}, 0
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        jobs = []
        for p in sources:
            (t / short_name(str(p))).parent.mkdir(parents=True, exist_ok=True)
            if re.search(r"(?m)^\s*%+\s*begin\.rcode", p.read_text(encoding="utf-8")):
                r_code = "library(knitr); a <- commandArgs(TRUE); knit(a[1], output=a[2], quiet=TRUE, envir=new.env(parent=globalenv()))"
                # In order and one at a time, as when compiling the document.
                r = subprocess.run([rscript, "-e", r_code, p.as_posix(), short_name(str(p))], cwd=t, capture_output=True)
                if r.returncode:
                    print(f"ERROR running the R code of {short_name(str(p))}:\n" + r.stderr.decode("utf-8", "replace")[-3000:], file=sys.stderr)
                    return 2
            else:
                shutil.copyfile(p, t / short_name(str(p)))
            jobs.append(p)
        output = d / "woven"
        output.mkdir(exist_ok=True)
        for p in jobs:
            n = short_name(str(p))
            tex = (t / n).read_text(encoding="utf-8").replace("\r\n", "\n")
            if "\\begin{document}" not in tex:
                tex, k = add_figures(tex, t)
                figures += k
            (output / n).parent.mkdir(parents=True, exist_ok=True)
            (output / n).write_text(tex, encoding="utf-8", newline="\n")
            source = p.read_text(encoding="utf-8").replace("\r\n", "\n")
            mapping[n] = line_map(source, tex)
            numbers[n] = computed(source, tex, mapping[n])
    if any(checksum(p) != checksums[n] for n, p in zip(conf["files"] + conf["woven"]["depends"], sources + depends)):
        print("ERROR: a source changed while weaving", file=sys.stderr)
        return 2
    (output / "origin.json").write_text(json.dumps({"sums": checksums, "lines": mapping, "computed": numbers}) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(mapping)} files woven, {figures} figures read, {sum(map(len, numbers.values()))} computed numbers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
