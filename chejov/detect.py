"""Decides on its own what a concept is, with evidence that can be shown.

- Grade A: the text introduces it (names it, defines it or highlights it). Every rule applies.
- Grade B: it is specific to this text (a word that is rare in general language, or an expression that repeats), but
  nobody introduces it. This gives a warning.

No word is lost: whatever does not reach B is kept in the rest, with its score.
"""
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from . import reference
from .concepts import occurrences
from .document import Document
from .symbols import as_key

WELL_KNOWN = {f"$\\mathbb{{{x}}}$" for x in "NZQRC"}
KEY_RARITY, KEY_RARITY_COMPOUND, MAX_WORDS, MAX_WORDS_B = 0.3, 0.06, 8, 4
SMOOTHING = 1000  # in a short text, appearing once says nothing: count as if it had this many more words


@dataclass
class Clue:
    """Something that looks like a concept, with its grade and the reasons."""

    text: str
    grade: str                                   # A | B
    evidence: list = field(default_factory=list)  # why, in words
    intro: tuple | None = None                   # occurrence where it is introduced
    strength: float = 0.0
    weight: float = 0.0                            # C-value: to sort the warnings


class Rarity:
    """How many times more often a word appears here than in general language."""

    def __init__(self, doc: Document):
        self.n, self.df = reference.load(doc.l.code)
        self.tf = Counter(doc.lemma(t.text) for f in doc.fs for t in f.tokens if t.kind == "nominal")
        self.total = sum(self.tf.values()) + SMOOTHING
        self.forms = defaultdict(set)
        for w, xs in doc.r.d.items():
            for l, _ in xs:
                if l in self.tf:
                    self.forms[l].add(w)
        self.cache: dict = {}

    def __call__(self, l: str) -> float:
        if l not in self.cache:
            general_uses = max([self.df.get(l, 0), *(self.df.get(w, 0) for w in self.forms[l])])
            self.cache[l] = (self.tf[l] / self.total) / ((general_uses + 1) / self.n)
        return self.cache[l]


def compounds(doc: Document) -> dict[tuple, list[tuple[int, int, int]]]:
    """Every expression of one to MAX_WORDS content words, with its occurrences."""
    r = defaultdict(list)
    for i, f in enumerate(doc.fs):
        for s in f.phrases:
            n = [t for t in s if t.kind == "nominal"]
            ls = [doc.lemma(t.text) for t in n]
            for a in range(len(n)):
                for b in range(a, min(len(n), a + MAX_WORDS)):
                    r[tuple(ls[a:b + 1])].append((i, n[a].pos, n[b].pos + len(n[b].text)))
    return r


def introducing_act(doc: Document, x: tuple, is_rare: bool, end: bool) -> str:
    """The words that introduce something at this occurrence, or nothing. `end`: the term reaches the end of the phrase."""
    i, a, b = x
    f, l = doc.fs[i], doc.l
    if f.in_heading(a) or f.zone(a) not in ("text", "formula"):
        return ""
    u, v = f.span(f.sentences, a)
    before, following = f.text[u:a], f.text[b:v]
    # The highlighted part has to be exactly the term, not a piece of something longer.
    within = next((z for z in f.highlighted if z[0] <= a and b <= z[1]), None)
    if within and not is_rare and re.search(r"\\item\s*\{?\\text\w+$", f.tex[:within[0]].rstrip()) and f.tex[b:within[1] + 1].strip().rstrip("}").endswith(":"):
        return ""  # "\item \textbf{Advantage:}" is a label
    if within and not re.search(r"\w", re.sub(l.articles + "$", "", f.text[within[0]:a])) and not re.search(r"\w", re.sub(r"\w+" + l.adverb_suffix + r"\b", "", f.text[b:within[1]])):
        return "highlighted"
    if within is None and any(z[0] < b and a < z[1] for z in f.highlighted):
        return ""
    if end and (m := l.before.search(before)):
        return "«" + " ".join(m[0].replace("\x01", " ").split()) + " …»"
    if is_rare and l.only_articles.match(before) and (m := l.after.match(following)):
        return "«… " + " ".join(m[0].replace("\x01", " ").split()).lstrip(", ") + " …»"
    if l.only_articles.match(before) and re.match(r"\s*:", following) and "\\item" in f.tex[max(0, u - 12):a]:
        return "list entry"
    return ""


def name(doc: Document, s: list) -> bool:
    """The phrase ends in a noun, maybe followed by adjectives. Words missing from the dictionary count."""
    for t in reversed([t for t in s if t.kind == "nominal"]):
        w = t.text.lower()
        kinds = {e[0] if e[:3] != "VMP" else "A" for _, e in doc.r.d.get(w, ())}
        if "N" in kinds or not kinds and not w.endswith(doc.l.adverb_suffix):
            return True
        if "A" not in kinds:
            return False
    return False


def symbol_act(doc: Document, i: int, ps: list, k: int) -> str:
    """A symbol is introduced if the sentence names it, if it is set equal to something or if its domain is given."""
    f, p, l = doc.fs[i], ps[k], doc.l
    ps = [q for q in ps if q.key not in ("$", "$$")]
    k = ps.index(p)
    if f.zone(p.start) != "formula" or f.in_heading(p.start):
        return ""
    u, _ = f.span(f.sentences, p.start)
    start = next(a for a, b, t in f.zones if t == "formula" and a <= p.start < b)
    before = re.sub(r"\([^()]*\)[\s,]*$", "", f.text[u:start].rstrip()).rstrip(" \n\x01,")
    if l.let_be.search(before):
        return "let … be"
    end = next(b for a, b, t in f.zones if t == "formula" and a <= p.start < b)
    if k == 0 and l.introduces.search(before) and (m := l.apposition.match(f.text[end:f.span(f.sentences, p.start)[1]])) \
            and all(q.key in ("_", "^", "(", ")", ",", "'") or q.is_symbol or q.key.isdigit() for q in ps):
        return "«" + " ".join(m[0].replace("\x01", " ").split()) + " …»"
    if len(ps) == 1:  # "$B$ samples are generated": how many there are
        next_token = next((t for t in f.tokens if t.pos >= end), None)
        if next_token and next_token.kind == "nominal" and next_token.text.lower().endswith(l.plural) and not f.text[end:next_token.pos].strip(" \n~\x01") and name(doc, [next_token]):
            return f"«… {next_token.text}»"
    if k == 0:
        # "the number $m$", "sample $A$": the name goes right before.
        s = next((s for s in f.phrases if s[0].pos >= u and s[-1].pos + len(s[-1].text) == len(f.text[:u]) + len(before)), None)
        if s and name(doc, s):
            return "«" + s[-1].text + " …»"
        next_token = next((q for q in ps[1:] if q.key not in ("_", "^", "(", ")", ",") and not q.is_symbol and not q.key.isdigit()), None)
        if next_token and next_token.key in ("=", "\\in", "\\colon", "\\subset", "\\subseteq"):
            return "set equal to something, or its domain is given"
    return ""


def acronyms(doc: Document) -> dict[tuple, tuple]:
    """acronym -> (full name, where). "receiver operating characteristic (ROC)": the acronym and the words before it are the same if the initials match."""
    r = {}
    for i, f in enumerate(doc.fs):
        for s in f.phrases:
            n = [t for t in s if t.kind == "nominal"]
            end = s[-1].pos + len(s[-1].text)
            m = re.compile(r"[\s\x01]*\([\s\x01]*([A-ZÁÉÍÓÚÑ]{2,8})[\s\x01]*[),]").match(f.text, end)
            if m and len(n) >= 2 and doc.key(m[1]) == (doc.lemma(m[1]),):  # «DE» would be confused with «de»
                start = "".join(t.text[0].upper() for t in n)
                if start.endswith(m[1]):
                    ks = n[len(start) - len(m[1]):]
                    r.setdefault((doc.lemma(m[1]),), (tuple(doc.lemma(t.text) for t in ks), (i, ks[0].pos, end)))
    return r


def c_value(times: dict[tuple, int]) -> dict[tuple, float]:
    """Uses of each expression, minus the average uses of the longer ones that contain it, times the logarithm of its size.

    This is the measure of Frantzi, Ananiadou and Mima (2000), with log2(n + 1) so that single words count too."""
    inside = defaultdict(list)
    for k, n in times.items():
        if n > 1:
            for s in {k[a:b] for a in range(len(k)) for b in range(a + 1, len(k) + 1)} - {k}:
                inside[s].append(n)
    return {k: math.log2(len(k) + 1) * (n - (sum(inside[k]) / len(inside[k]) if k in inside else 0)) for k, n in times.items()}


def detect(doc: Document) -> tuple[list[Clue], list[tuple[str, float]]]:
    """(clues, the rest with its score), in reading order."""
    rarity, every, l = Rarity(doc), compounds(doc), doc.l
    times = {k: len(set(v)) for k, v in every.items()}
    # An expression that is always inside the same longer one does not exist on its own.
    inside = set()
    for k, n in times.items():
        for s in (k[1:], k[:-1]):
            if s and times.get(s) == n and len(s) > 1:
                inside.add(s)

    def form(xs):
        c = Counter()
        for i, a, b in xs:
            t = " ".join(re.sub(r"[\x00\x01]", " ", doc.fs[i].text[a:b]).split())
            c[" ".join(w if w[1:] != w[1:].lower() else w.lower() for w in t.split())] += 1
        return min(c, key=lambda z: (-c[z], z))

    proper_names = {t.text.lower(): True for f in doc.fs for t in f.tokens}
    for f in doc.fs:
        for t in f.tokens:  # proper name: always capitalised and with no other capitals inside
            proper_names[t.text.lower()] &= t.text[0].isupper() and t.text[1:].islower()
    phrase_ends = {(i, s[-1].pos + len(s[-1].text)) for i, f in enumerate(doc.fs) for s in f.phrases}
    touched = {k: {t for i, a, b in xs for t in doc.fs[i].text[a:b].lower().split()} for k, xs in every.items() if len(k) < 5}

    def single(k, key):
        return key > KEY_RARITY and k[0] not in l.abbreviations and not (
            all(proper_names.get(w, False) for w in touched[k]) and k[0] not in doc.r.d)

    def expression(k, key):
        """It repeats, it is not always part of another one and it is not just any sum of words."""
        compound = any((l,) in introduced_keys for l in k)  # "scale of the covariates" is not a new term
        return len(k) <= MAX_WORDS_B and k not in inside and key > KEY_RARITY_COMPOUND and times[k] > 1 + 2 * compound \
            and not l.generic & (touched[k] | set(k)) and not l.conjunctions & touched[k]

    with_acronym = {l: (x, k[0].upper()) for k, (l, x) in reversed(acronyms(doc).items())}
    introduced_keys = {k for k, xs in every.items() if any(introducing_act(doc, x, False, False) for x in set(xs))}
    r, rest = {}, []
    for k, xs in every.items():
        key = max(rarity(l) for l in k)
        ps = [(x, p) for x in sorted(set(xs)) if (p := introducing_act(doc, x, key > KEY_RARITY, (x[0], x[2]) in phrase_ends))]
        if k in with_acronym and not doc.fs[with_acronym[k][0][0]].in_heading(with_acronym[k][0][1]):
            ps = sorted([*ps, (with_acronym[k][0], f"given the acronym {with_acronym[k][1]}")])
        if ps:
            r[k] = Clue(form(xs), "A", sorted({p for _, p in ps}), ps[0][0], key)
        elif single(k, key) if len(k) == 1 else expression(k, key):
            reason_text = f"{key:.0f} times more frequent than in general language" if key >= 2 else "specific to this text"
            r[k] = Clue(form(xs), "B", [reason_text] + ([f"expression repeated {times[k]} times"] if len(k) > 1 else []), None, key)
        elif len(k) == 1:
            rest.append((form(xs), key))
    # If "confusion matrix" is already there, its parts are not introduced separately unless they have an act of their own.
    longer = {s for k in r if len(k) > 1 for a in range(len(k)) for b in range(a + 1, len(k) + 1) if (s := k[a:b]) != k}
    r = {k: p for k, p in r.items() if p.grade == "A" or k not in longer or times[k] > max(
        times[g] for g in r if len(g) > len(k) and any(g[i:i + len(k)] == k for i in range(len(g))))}

    weights = c_value(times)
    for k, p in r.items():
        p.weight = weights[k]
    seen: dict = {}
    for i, f in enumerate(doc.fs):
        for ps in f.formulas:
            for k, p in enumerate(ps):
                if p.is_symbol and as_key(p) not in WELL_KNOWN:
                    c = as_key(p)
                    v = seen.setdefault(c, Clue(c, "B", ["symbol"], None, 1.0))
                    v.weight += 1
                    if v.grade == "B" and (q := symbol_act(doc, i, ps, k)):
                        seen[c] = Clue(c, "A", [q], (i, p.start, p.end), 1.0, v.weight)
    return [*r.values(), *seen.values()], sorted(rest, key=lambda z: (-z[1], z[0]))


def complete(doc: Document, d: dict) -> tuple[dict, dict[str, Clue], list]:
    """Fills in what the person has not decided. What they said always wins."""
    clues, rest = detect(doc)
    theirs = {doc.key(t): c for c, x in d["concepts"].items() for t in [c, *x.get("synonyms", [])]}
    with_, used_clues = dict(d["concepts"]), {}
    alias, human_keys = {s: l for s, (l, _) in acronyms(doc).items()}, set(theirs)
    by_key = {doc.key(p.text): p for p in clues}
    for p in clues:
        k = doc.key(p.text)
        if not k or k in theirs or all(d["words"].get(l) in ("ordinary", "known") for l in k):
            continue
        if k in alias and by_key.get(alias[k]) is not None and alias[k] not in human_keys:
            continue  # the acronym is a synonym of its full name
        undecided_ones = [by_key[s].text if s in by_key else s[0].upper() for s, l in alias.items() if l == k and s not in human_keys]
        with_[p.text], used_clues[p.text] = {"synonyms": undecided_ones}, p
        theirs[k] = p.text
    return {**d, "concepts": with_}, used_clues, rest
