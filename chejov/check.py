"""Checks the rules. Exit code: 0 all is well, 1 something blocks, 2 something could not be read."""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from .claims import sentence_record, sentences, sole_support
from .detect import complete
from .concepts import occurrences, load_decisions, introduced, terms
from .document import Document, InputError
from .report import report
from .messages import DOUBTFUL, RULES, code, message
from .opinion import give_opinion

BLOCK, WARN = "block", "warn"


def zones(doc: Document, names: list[str]) -> list[tuple[int, int, int]]:
    """Each name is a section label (\\label) or a file."""
    r = []
    for n in names:
        if n in doc.labels:
            i, p = doc.labels[n]
            r.append((i, *doc.fs[i].section_span(p)))
        else:
            fs = [i for i, f in enumerate(doc.fs) if f.name == n]
            if not fs:
                raise InputError(f"«{n}» is neither a label nor a file")
            r.append((fs[0], 0, len(doc.fs[fs[0]].tex)))
    return r


def within(x: tuple, zs: list) -> bool:
    """Whether an occurrence is inside any of the zones."""
    return any(x[0] == i and a <= x[1] < b for i, a, b in zs)


def announced(doc: Document, x: tuple, intro: tuple) -> bool:
    """The sentence points with \\ref to the section where it is introduced, or it is a formula explained in its own paragraph."""
    f = doc.fs[x[0]]
    if f.zone(x[1]) == "formula" and within(intro, [(x[0], *f.span(f.paragraphs, x[1]))]):
        return True
    a, b = f.span(f.sentences, x[1])
    for p, e in f.refs:
        if a <= p < b and e in doc.labels:
            i, q = doc.labels[e]
            if within(intro, [(i, *doc.fs[i].section_span(q))]):
                return True
    return False


def analyse(doc: Document, d: dict, clues: dict | None = None) -> dict:
    """Facts and findings, all in a fixed order. Without automatic clues, everything has to be classified by hand."""
    findings = []

    def add_finding(rule, level, concept, places, text):
        findings.append({"rule": rule, "level": level, "concept": concept, "places": places, "text": text})

    decided_words, seen_at = d["words"], {}
    for k, i, a, _ in doc.to_decide():
        seen_at.setdefault(k, (i, a))
    for l, x in sorted(seen_at.items(), key=lambda z: z[1]):
        if l not in decided_words and clues is None:
            add_finding("undecided", BLOCK, l, [doc.where(*x)], "not classified")
    ts = terms(d)
    in_terms = {l for fs in ts.values() for t in fs for l in doc.key(t)}
    for l in sorted(l for l, t in decided_words.items() if t == "concept" and l in seen_at and l not in in_terms):
        add_finding("undecided", BLOCK, l, [doc.where(*seen_at[l])], "marked as a concept, but no concept uses it")

    ap, intro, conf = occurrences(doc, ts), {}, {}
    clues = clues or {}
    candidates = {c: p for c, p in clues.items() if p.grade == "B"}
    for c, p in candidates.items():
        uses = [x for x in ap[c] if not doc.fs[x[0]].in_heading(x[1])]
        if uses:
            add_finding("not-introduced", WARN, c, [doc.where(*x[:2]) for x in uses],
                  f"used {len(uses)} {'time' if len(uses) == 1 else 'times'} and never introduced")
    for c in ts:
        if c in candidates:
            continue
        if not ap[c]:
            add_finding("not-found", WARN, c, [], "in the list, but not in the text")
            continue
        intro[c], conf[c] = introduced(doc, c, d["concepts"][c], ap[c])
        if c in clues and not conf[c] and clues[c].intro in ap[c]:
            intro[c] = clues[c].intro
    intro_paragraph = {c: (x[0], *doc.fs[x[0]].span(doc.fs[x[0]].paragraphs, x[1])) for c, x in intro.items()}
    text = {c: [x for x in ap[c] if not doc.fs[x[0]].in_heading(x[1])] for c in intro}  # headings do not count

    for c, x in intro.items():
        before = [y for y in text[c] if y < x and not announced(doc, y, x)]
        if before:
            add_finding("order", WARN if c in clues and c[0] == "$" else BLOCK, c, [doc.where(*y[:2]) for y in before] + [doc.where(*x[:2])],
                  f"used {len(before)} {'time' if len(before) == 1 else 'times'} before it is introduced (in the last place)")
            findings[-1]["uses"] = [ap[c].index(y) for y in before]
        if not any(y > x and not within(y, [intro_paragraph[c]]) for y in text[c]):
            add_finding("not-reused", WARN, c, [doc.where(*x[:2])], "introduced and not used again in another paragraph")

    # Alive: used in a root, or in the paragraph that introduces something alive.
    paths: dict = {}
    if doc.conf.get("roots"):
        rs = zones(doc, doc.conf["roots"])
        queue = [c for c in intro if any(within(y, rs) for y in text[c])]
        paths = {c: [c] for c in queue}
        while queue:
            c = queue.pop(0)
            for b in intro:
                if b not in paths and any(within(y, [intro_paragraph[c]]) for y in text[b]):
                    paths[b] = [b, *paths[c]]
                    queue.append(b)
        for c in intro:
            if c not in paths:
                add_finding("leads-nowhere", WARN, c, [doc.where(*intro[c][:2])], "does not lead to any root")
    if doc.conf.get("conclusions"):
        zs = zones(doc, doc.conf["conclusions"])
        for c, x in intro.items():
            if within(x, zs):
                add_finding("new-at-end", WARN, c, [doc.where(*x[:2])], "introduced in the conclusions")
    for g in doc.conf.get("rule", []):
        if set(g) != {"id", "introduced_in", "used_in", "level"} or g["level"] not in (BLOCK, WARN):
            raise InputError(f"malformed rule: {g}")
        za, zb = zones(doc, g["introduced_in"]), zones(doc, g["used_in"])
        for c, x in intro.items():
            if within(x, za) and not any(within(y, zb) for y in text[c]):
                add_finding(g["id"], g["level"], c, [doc.where(*x[:2])], "not used where the rule asks for it")

    for k, o in enumerate(sents := sentences(doc, doc.conf.get("supported", []))):
        if o.kind == "claim" and o.state != "supported":
            f = doc.fs[o.i]
            add_finding("unsupported" if o.state == "unsupported" else "weak-support", WARN, " ".join(f.tex[o.start:o.end].split())[:90],
                  [doc.where(o.i, o.start)], "; ".join(q for _, q, *_ in o.support) or "no evidence in sight")
            findings[-1]["sentence"] = k

    # Exceptions: with a reason, and if they are not needed, they fail.
    remaining = []
    exceptions_used = {}
    for e in doc.conf.get("exception", []):
        if set(e) != {"rule", "concept", "reason"} or not e["reason"].strip() or e["rule"] in ("undecided", "unsupported", "weak-support", DOUBTFUL):
            raise InputError(f"malformed exception: {e}")
        exceptions_used[e["rule"], e["concept"]] = False
    for f in findings:
        k = f["rule"], f["concept"]
        if k in exceptions_used:
            exceptions_used[k] = True
        else:
            remaining.append(f)
    for (r, c), used in exceptions_used.items():
        if not used:
            remaining.append({"rule": "stale-exception", "level": BLOCK, "concept": c, "places": [],
                           "text": f"the exception to «{r}» is no longer needed"})
    return {"hashes": doc.hashes(), "findings": remaining, "paths": paths, "exceptions": sorted(map(list, exceptions_used)),
            "concepts": {c: {"forms": ts[c], "occurrences": [[doc.fs[i].name, a, b, doc.fs[i].tex[a:b]] for i, a, b in ap[c]],
                              "introduced": ap[c].index(intro[c]), "confirmed": conf[c],
                              "evidence": clues[c].evidence if c in clues else ["a person says so"]} for c in intro},
            "candidates": {c: {"occurrences": [[doc.fs[i].name, a, b, doc.fs[i].tex[a:b]] for i, a, b in ap[c]],
                               "strength": round(p.strength, 3), "weight": round(p.weight, 3), "evidence": p.evidence} for c, p in candidates.items()},
            "sentences": [sentence_record(doc, o) for o in sents], "sole_support": sole_support(doc, sents)}


def summary(doc: Document, r: dict, show_all: bool) -> int:
    """What the console shows. Returns how many findings block."""
    undecided_ones = [f for f in r["findings"] if f["rule"] == "undecided"]
    for f in [f for f in r["findings"] if f not in undecided_ones and (show_all or f["level"] == BLOCK)] + undecided_ones[:10]:
        print(message(doc, r, f))
    if len(undecided_ones) > 10:
        print(f"... and {len(undecided_ones) - 10} more not classified")
    for g, k in Counter(f["rule"] for f in r["findings"] if f["level"] == WARN).items():
        print(f"warning[{code(g)}]: {k} · {RULES.get(g, ('', 'rule ' + g))[1].lower()}")
    claims = Counter(o["state"] for o in r["sentences"] if o["kind"] == "claim")
    if claims:
        print(f"{sum(claims.values())} claims: {claims['supported']} with evidence behind them, {claims['weak']} with weak support "
              f"and {claims['unsupported']} with nothing")
    n = sum(f["level"] == BLOCK for f in r["findings"])
    p = sum(not c["confirmed"] for c in r["concepts"].values())
    print(f"{len(r['concepts'])} concepts ({p} with the place of introduction not confirmed); "
          f"{n} blocking errors, {len(r['findings']) - n} warnings")
    return n


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("document", type=Path)
    a.add_argument("--decisions", type=Path, help="decisions.json next to the document by default")
    a.add_argument("--certificate", type=Path)
    a.add_argument("--strict", action="store_true", help="no automatic detection: everything has to be classified")
    a.add_argument("--report", type=Path, help="HTML report with everything that is wrong")
    a.add_argument("--all", action="store_true", help="also show every warning, not only what blocks")
    a.add_argument("--opinion", action="store_true", help="a local model marks the sentences where it disagrees with the rules")
    a.add_argument("--note", default="", help="notice at the top of the report")
    x = a.parse_args()
    try:
        doc = Document.open_document(x.document)
        d = load_decisions(x.decisions or x.document.with_name("decisions.json"))
        clues = None
        if not x.strict:
            d, clues, rest = complete(doc, d)
        r = analyse(doc, d, clues)
        if x.opinion:
            give_opinion(r)
        r["rest"] = [] if x.strict else [[t, round(v, 3)] for t, v in rest]
        if x.report:
            x.report.write_text(report(doc, d, r, x.note), encoding="utf-8", newline="\n")
    except (InputError, OSError, ValueError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    if x.certificate:
        x.certificate.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    n = summary(doc, r, x.all)
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
