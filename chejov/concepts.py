"""Decisions made by the person, and occurrences of each concept."""
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from .document import DEFINING_VERB, Document, InputError
from .symbols import as_key, with_scripts

TYPES = ("ordinary", "concept", "known")


def empty_decisions() -> dict:
    return {"version": 1, "words": {}, "concepts": {}}


def validate(d: dict) -> dict:
    """Stops if the decisions do not have the expected shape."""
    if not isinstance(d, dict) or set(d) != {"version", "words", "concepts"} or d["version"] != 1:
        raise InputError("decisions: unknown format")
    for p, t in d["words"].items():
        if t not in TYPES:
            raise InputError(f"decisions: «{p}» has an unknown type: {t!r}")
    for c, x in d["concepts"].items():
        if not c.strip() or not isinstance(x, dict) or set(x) - {"synonyms", "introduced"}:
            raise InputError(f"decisions: malformed concept: {c!r}")
        s = x.get("synonyms", [])
        if not isinstance(s, list) or not all(isinstance(y, str) and y.strip() for y in s):
            raise InputError(f"decisions: malformed synonyms in «{c}»")
        a = x.get("introduced")
        if a is not None and (set(a) != {"file", "quote", "offset"} or not isinstance(a["offset"], int)):
            raise InputError(f"decisions: malformed introduced in «{c}»")
    return d


def load_decisions(file_path: Path) -> dict:
    """The decisions of the person, or empty ones if there is no file."""
    return validate(json.loads(file_path.read_text(encoding="utf-8"))) if file_path.exists() else empty_decisions()


def save_decisions(file_path: Path, d: dict) -> None:
    """Writes to a temporary file and swaps it, so that a crash never leaves half a file."""
    validate(d)
    tmp = file_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, file_path)


def anchor(doc: Document, i: int, pos: int, end: int) -> dict:
    """A literal, unique quote that locates an occurrence even if the text moves."""
    tex, m = doc.fs[i].tex, 30
    while True:
        a, b = max(0, pos - m), min(len(tex), end + m)
        if tex.count(tex[a:b]) == 1:
            return {"file": doc.fs[i].name, "quote": tex[a:b], "offset": pos - a}
        m *= 2


def occurrences(doc: Document, terms: dict[str, list[str]]) -> dict[str, list[tuple[int, int, int]]]:
    """concept -> [(file, start, end)], in reading order.

    A word inside a longer term counts too. Not in formulas: if $n_A$ is in the list, an n with subscript A is $n_A$
    and not $n$.
    """
    trie: dict = {}
    owner_of: dict = {}
    for c, forms in terms.items():
        for t in forms:
            k = doc.key(t)
            if not k:
                raise InputError(f"«{t}» has no content word")
            if owner_of.setdefault(k, c) != c:
                raise InputError(f"«{t}» is in two concepts: «{owner_of[k]}» and «{c}»")
            node = trie
            for x in k:
                node = node.setdefault(x, {})
            node[None] = c
    r: dict = {c: set() for c in terms}
    for i, f in enumerate(doc.fs):
        for s in f.phrases:
            n = [t for t in s if t.kind == "nominal"]
            ls = [doc.lemma(t.text) for t in n]
            for a in range(len(n)):
                node = trie
                for b in range(a, len(n)):
                    node = node.get(ls[b])
                    if node is None:
                        break
                    if None in node:
                        r[node[None]].add((i, n[a].pos, n[b].pos + len(n[b].text)))
        for ps in f.formulas:
            ks = [as_key(p) for p in ps]
            for a in range(len(ps)):
                node, best = trie, None
                for b in range(a, len(ps)):
                    node = node.get(ks[b])
                    if node is None:
                        break
                    if None in node:
                        best = node[None], (i, ps[a].start, ps[b].end)
                if best:
                    r[best[0]].add(best[1])
    return {c: sorted(v) for c, v in r.items()}


def proposal(doc: Document, ap: list[tuple[int, int, int]]) -> tuple[int, int, int]:
    """Where it seems to be introduced: highlighted, defining verb or definition; otherwise, the first one."""
    def score(x):
        i, a, b = x
        f = doc.fs[i]
        if f.in_heading(a):
            return -1
        o = f.span(f.sentences, a)
        if f.zone(a) in ("table", "figure", "drawing"):
            return 0
        if f.zone(a) == "formula":
            return 1  # a symbol is almost always explained where it first appears
        return 1 + (4 * any(u <= a and b <= v for u, v in f.highlighted) + 2 * bool(DEFINING_VERB.search(f.text, *o))
                + any(u <= a < v for u, v in f.definitions))
    return max(ap, key=lambda x: (score(x), tuple(-y for y in x)))


def terms(d: dict) -> dict[str, list[str]]:
    """concept -> all the ways to write it."""
    return {c: [c, *x.get("synonyms", [])] for c, x in sorted(d["concepts"].items())}


def introduced(doc: Document, c: str, x: dict, ap: list) -> tuple[tuple[int, int, int], bool]:
    """(occurrence where it is introduced, whether a person confirmed it)."""
    a = x.get("introduced")
    if a is None:
        return proposal(doc, ap), False
    for i, f in enumerate(doc.fs):
        if f.name == a["file"]:
            if f.tex.count(a["quote"]) != 1:
                raise InputError(f"«{c}»: the text where it was introduced has changed ({f.name}); point it out again")
            pos = f.tex.index(a["quote"]) + a["offset"]
            for y in ap:
                if y[:2] == (i, pos):
                    return y, True
    raise InputError(f"«{c}»: it no longer appears where it was introduced ({a['file']})")


def cards(doc: Document) -> list[dict]:
    """What has to be classified: one card per word, with its sentences and the possible terms."""
    uses, examples, sub, form = Counter(), defaultdict(list), defaultdict(Counter), defaultdict(Counter)
    texts: dict = defaultdict(Counter)
    for i, f in enumerate(doc.fs):
        for s in f.phrases:
            n = [j for j, t in enumerate(s) if t.kind == "nominal"]
            for j in n:
                l = doc.lemma(s[j].text)
                uses[l] += 1
                form[l][s[j].text if s[j].text[1:] != s[j].text[1:].lower() else s[j].text.lower()] += 1
                o = f.span(f.sentences, s[j].pos)
                examples[l].append({"where": doc.where(i, s[j].pos), "text": " ".join(f.tex[o[0]:o[1]].split()),
                                    "word": s[j].text})
            for x in range(len(n)):
                for y in range(x + 1, min(len(n), x + 5)):
                    ts = s[n[x]:n[y] + 1]
                    k = tuple(doc.lemma(t.text) for t in ts if t.kind == "nominal")
                    texts[k][" ".join(t.text if t.text[1:] != t.text[1:].lower() else t.text.lower() for t in ts)] += 1
                    for l in set(k):
                        sub[l][k] += 1
        for ps in f.formulas:
            for p in ps:
                if not p.is_symbol:
                    continue
                k = as_key(p)
                uses[k] += 1
                form[k][k] += 1
                o = f.span(f.sentences, p.start)
                examples[k].append({"where": doc.where(i, p.start), "text": " ".join(f.tex[o[0]:o[1]].split()),
                                    "word": f.tex[p.start:p.end]})
                end = with_scripts(f.cleaned, p, max(ps[-1].end, p.end) + 1)
                if end > p.end:
                    t = "$" + " ".join(f.tex[p.start:end].split()) + "$"
                    texts[doc.key(t)][t] += 1
                    sub[k][doc.key(t)] += 1
    best = lambda c: min(c, key=lambda z: (-c[z], z))
    return [{"word": l, "form": best(form[l]), "uses": uses[l], "examples": examples[l][:12],
             "terms": [{"text": best(texts[k]), "uses": v} for k, v in
                          sorted(sub[l].items(), key=lambda z: (-z[1], len(z[0]), z[0]))[:9]]}
            for l in sorted(uses, key=lambda l: (l[0] == "$", -uses[l], l))]
