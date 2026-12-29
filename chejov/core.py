"""Runs the document through the core proved in Lean and checks that the verdicts match."""
import argparse
import subprocess
import sys
import tempfile
from bisect import bisect_right
from pathlib import Path

from .claims import sentences, to_lean
from .detect import complete
from .check import analyse, announced, within, zones
from .concepts import occurrences, load_decisions, terms
from .document import Document, InputError
from .symbols import as_key

SOURCE = Path(__file__).resolve().parent.parent / "core" / "Chejov.lean"


def export(doc: Document, r: dict) -> tuple[list[str], str]:
    """(concepts, input for Lean): one line per concept, with its introduction and its uses as numbers."""
    index_of = {f.name: i for i, f in enumerate(doc.fs)}
    ap = {c: [(index_of[n], a, b) for n, a, b, _ in x["occurrences"]] for c, x in r["concepts"].items()}
    rank = {x: k for k, x in enumerate(sorted({x for v in ap.values() for x in v}))}
    base = [0]
    for f in doc.fs:
        base.append(base[-1] + len(f.paragraphs))
    paragraph_of = lambda x: base[x[0]] + bisect_right(doc.fs[x[0]].paragraphs, x[1]) - 1
    rs = zones(doc, doc.conf.get("roots", []))
    rows = []
    for c, v in ap.items():
        x = v[r["concepts"][c]["introduced"]]
        uses = [f"{rank[y]} {paragraph_of(y)} {int(within(y, rs))} {int(announced(doc, y, x))}"
                for y in v if not doc.fs[y[0]].in_heading(y[1])]
        rows.append(";".join([f"{rank[x]} {paragraph_of(x)}", *uses]))
    return list(ap), "\n".join(rows) + "\n"


def run_lean(lean: str, data: str, *options: str) -> list[str]:
    """Runs the Lean program on some data and returns its output lines."""
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "data.txt"
        p.write_text(data, encoding="utf-8", newline="\n")
        s = subprocess.run([lean, "--run", str(SOURCE), str(p), *options], capture_output=True, text=True, encoding="utf-8")
    if s.returncode:
        raise InputError(f"the Lean core failed: {s.stdout[-500:]}{s.stderr[-500:]}")
    return [l for l in s.stdout.splitlines() if not l.startswith("'")]  # without the list of axioms


def verdicts(lean: str, data: str) -> list[tuple[int, int, int]]:
    """(order, reused, reaches a root) for each line, according to Lean."""
    return [tuple(map(int, l.split()[1:])) for l in run_lean(lean, data) if l[:1].isdigit()]


def search(lean: str, doc: Document, ts: dict[str, list[str]]) -> dict[str, set]:
    """The occurrences of each concept according to the proved search."""
    ids: dict = {}
    number_of = lambda xs: " ".join(str(ids.setdefault(x, len(ids))) for x in xs)
    forms = [(c, doc.key(t)) for c, v in ts.items() for t in v]
    text, formulas = {}, {}  # each distinct sequence is searched once
    for i, f in enumerate(doc.fs):
        for s in f.phrases:
            n = [t for t in s if t.kind == "nominal"]
            text.setdefault(tuple(doc.lemma(t.text) for t in n), []).append([(i, t.pos, t.pos + len(t.text)) for t in n])
        for ps in f.formulas:
            formulas.setdefault(tuple(as_key(p) for p in ps), []).append([(i, p.start, p.end) for p in ps])
    data = [f"f {number_of(k)}" for _, k in forms] + [f"t {number_of(s)}" for s in text] + [f"m {number_of(s)}" for s in formulas]
    output_lines = run_lean(lean, "\n".join(data) + "\n", "--search")
    r: dict = {c: set() for c in ts}
    for l, sites in zip(output_lines, [*text.values(), *formulas.values()], strict=True):
        for x in l.split()[1:]:
            k, j = map(int, x.split(":"))
            c, form = forms[j]
            for ps in sites:
                r[c].add((ps[k][0], ps[k][1], ps[k + len(form) - 1][2]))
    return r


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("document", type=Path)
    a.add_argument("--decisions", type=Path)
    a.add_argument("--lean", default="lean", help="path to lean")
    x = a.parse_args()
    try:
        doc = Document.open_document(x.document)
        doc.conf.pop("exception", None)  # compare the verdicts before forgiving anything
        d = load_decisions(x.decisions or x.document.with_name("decisions.json"))
        d, clues, _ = complete(doc, d)
        r = analyse(doc, d, clues)
        cs, data = export(doc, r)
        sents = sentences(doc, doc.conf.get("supported", []))
        lean = verdicts(x.lean, data)
        ts = terms(d)
        mine, theirs = occurrences(doc, ts), search(x.lean, doc, ts)
        lean_os = verdicts(x.lean, to_lean(sents)) if sents else []
    except (InputError, OSError, ValueError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    findings = {(f["rule"], f["concept"]) for f in r["findings"]}
    rules = ("order", "not-reused", "leads-nowhere") if doc.conf.get("roots") else ("order", "not-reused")
    wrong = [(c, g) for c, v in zip(cs, lean, strict=True) for g, fine in zip(rules, v) if ((g, c) in findings) == bool(fine)]
    wrong += [(f"{doc.where(o.i, o.start)}", "supported") for o, v in zip(sents, lean_os, strict=True) if (o.state == "supported") != bool(v[2])]
    wrong += [(c, "occurrences") for c in ts if set(mine[c]) != theirs[c]]
    for c, g in wrong:
        print(f"MISMATCH {g}: {c}")
    print(f"{len(cs)} concepts, {len(cs) * len(rules)} verdicts; {len(sents)} sentences; {sum(map(len, mine.values()))} occurrences of {len(ts)} terms: {'THEY DO NOT MATCH' if wrong else 'they match the Lean core'}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
