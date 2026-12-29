"""Finds the claims of the text and what each one rests on.

Claim: a sentence with a finite verb that says how something is. Questions, definitions, assumptions, what the text says
about itself and the steps the author takes are not claims; all of those are counted apart, nothing disappears.

Support: evidence one can point at (citation, table, figure, equation, computed number). "Por iso…" (therefore) or
"Isto…" (this) inherit the support of the previous sentence. A claim is supported if following those links leads to some
evidence: a least fixed point. This does not say whether the evidence proves the claim, only whether it is there and where.
"""
import re
from collections import defaultdict
from dataclasses import dataclass, field

from .document import Document, InputError
from .recognize import close_brace

STRONG, WEAK = "strong", "weak"
S = r"[\s\x00\x01]"

AUTHOR_NOTE = re.compile(r"\\(?:pendente|pendiente|todo|nota|fixme)\s*(?:\[[^\]]*\])?\{", re.I)
# Evidence visible without LaTeX commands: "[12]", "(Breiman, 2001)", "Breiman et al. (2001)", "table 3".
VISIBLE_CITATION = re.compile(r"(?<!interval )(?<!intervalo )\[[1-9]\d*(?:\s*[,;–-]\s*\d+)*\]|\([^()]*[A-ZÁÉÍÓÚÑ][^()]*\b(?:1[89]|20)\d\d[a-z]?\b[^()]*\)|[A-ZÁÉÍÓÚÑ]\w+(?: et al\.?,?| (?:y|e|and|&) [A-ZÁÉÍÓÚÑ]\w+)?\s\((?:1[89]|20)\d\d[a-z]?\)")
VISIBLE_REF = re.compile(r"\b(?:t[áa]boa|tabla|table|figura|figure|fig\.)\s(\d+)", re.I)
ENVIRONMENT = re.compile(r"\\begin\{(figure|table|equation|align|gather|multline|eqnarray|theorem|lemma|proposition|corollary|definition|proof)\*?\}"
                     r".*?\\end\{\1\*?\}", re.S)
NAME = {"figure": "figure", "table": "table", "theorem": "theorem", "lemma": "lemma", "proposition": "proposition",
          "corollary": "corollary", "definition": "definition", "proof": "proof"}
# In a PDF the caption is running text: "Figure 4.4: Classification of a point cloud".
CAPTION = re.compile(r"^(?:figura|figure|fig\.|t[áa]boa|tabla|table|cadro|cuadro)\s\d[\d.]*\s?[:.]", re.I)
# "Table 2 shows the errors" says what is in the table; "shows that the error drops" already claims something.
POINTS_AT = re.compile(r"^(?:(?:the|a|la|o|el) )?(?:t[áa]boa|tabla|table|figura|figure)\s[\d. ]*(?:mostra|amosa|recolle|presenta|resume|muestra|recoge|shows|presents|lists|gives|summari[sz]es|reports)"
                    r"\s(?!que\b|that\b|how\b)|\b(?:is|are) (?:given|shown|listed|presented|reported) in\b", re.I)
THAT_IS = re.compile(r"(?:é|es)\s+(?:dicir|decir)\b", re.I)
PLAN = re.compile(r"^\w+[aei]ra(?:n)?se$|^se \w+[aei]rán?$")  # «analizaranse» (will be analysed): what is going to be done
RELATIVE = re.compile(r"\b(?:que|cal|cales|cual|cuales|cux[oa]s?|cuy[oa]s?|which|whose)\b", re.I)
SPLIT = re.compile(r"\\(?:item|begin|end|caption)\b")
NUMBER = re.compile(r"(?<![\w.,\\])\d+(?:(?:\{,\}|\\,|[.,])\d+)*(?![\w])")


@dataclass
class Sentence:
    """A sentence of the text, with its kind, its support and its path to the evidence."""

    i: int
    start: int
    end: int
    kind: str                                   # claim | definition | assumption | about the text | step | question | note | no verb
    types: list = field(default_factory=list)
    support: list = field(default_factory=list)   # (strength, what, start, end) with positions in the file
    inherits_from: list = field(default_factory=list)       # sentences it inherits from: (index, why)
    loose: list = field(default_factory=list)  # numbers typed by hand that appear in no table or figure
    state: str = ""                             # supported | weak | unsupported
    path: list = field(default_factory=list)   # indices up to the evidence


def normal_number(s: str, thousands: str = ".") -> str:
    """The same number, however it is written: 42\\,484 = 42.484, 0{,}25 = 0.25. In English, 42,484."""
    s = s.replace("\\,", "").replace("{,}", ",")
    if re.fullmatch(r"[1-9]\d{0,2}(?:\%s\d{3})+" % thousands, s):
        s = s.replace(thousands, "")
    return s.replace(",", ".")


def environments(tex: str) -> list[tuple[int, int, str]]:
    """The LaTeX environments that matter, also when nested: (start, end, name)."""
    r = [(*m.span(), m[1]) for m in ENVIRONMENT.finditer(tex)]
    return r + [(m.start() + 1, m.end(), m[1]) for a, b, _ in r for m in [ENVIRONMENT.search(tex, a + 1, b)] if m]


def finite_verbs(doc: Document, f, a: int, b: int) -> list:
    """Words that can be a finite verb."""
    r, previous, before = [], "", ""
    for t in f.tokens_between(a, b):
        if f.zone(t.pos) == "text" and not THAT_IS.match(f.text, t.pos):
            w = t.text.lower()
            verb_tags = [e for _, e in doc.r.d.get(w, ()) if e[0] == "V" and e[2] in "ISM"]
            known, after_link = w in doc.r.d, previous in doc.l.determiners | doc.l.links
            tail = f.text[max(a, t.pos - 4):t.pos]
            # "MentHlth: days…", "of poor health": there cannot be a verb there.
            only_noun = re.search(r":\W*$", tail) or before in doc.l.determiners | doc.l.links and previous in doc.r.d \
                and all(e[0] == "A" for _, e in doc.r.d[previous])
            if (t.kind == "verb" and (verb_tags or not known)
                    or not known and doc.l.step.fullmatch(w)
                    or t.kind == "function" and verb_tags and w not in ("para", "como", "entre", "sobre", "baixo", "bajo")
                    or t.kind == "nominal" and is_we_form(doc, w) and previous not in doc.l.determiners
                    or t.kind == "nominal" and verb_tags and not only_noun and not after_link and not re.search(r"\d\W*$", tail)):
                r.append((t.kind == "nominal", len(r), w))
            before, previous = previous, w
    return [w for *_, w in sorted(r)]  # first the ones that can only be verbs


def has_main_verb(doc: Document, f, a: int, b: int, vs: list) -> bool:
    """It has a verb of its own. "Area in which the distance is smaller" only has one in the relative clause: a fragment, it says nothing."""
    m = RELATIVE.search(f.text, a, b)
    return len(vs) > 1 or bool(vs) and (not m or bool(finite_verbs(doc, f, a, m.start())) or not re.search(r"\w", f.text[a:m.start()]))


def main_clause_start(doc: Document, f, a: int, b: int) -> int:
    """Where the main clause starts: "given that there is error, we build an interval" says what the author does."""
    m = doc.l.leading_clause.match(f.text[a:b])
    return a + m.end() if m else a


def is_step(doc: Document, f, a: int, b: int) -> bool:
    """The step is the main clause. In "the role is essential, since it is used…" another verb is in charge."""
    c = main_clause_start(doc, f, a, b)
    m = doc.l.step.search(f.text[c:b])
    if not m:
        m = doc.l.step.search(f.text[a:b])
        return bool(m) and not m[0].lower().startswith("se ")
    return not (m[0].lower().startswith("se ") and any(doc.r.d.get(w) and not name(doc, w) for w in finite_verbs(doc, f, c, c + m.start())))


def is_we_form(doc: Document, w: str) -> bool:
    """«calculamos» (we compute): the author does it. Verbs that can only be first person plural."""
    verb_tags = {e for _, e in doc.r.d.get(w, ()) if e[0] == "V" and len(e) > 5 and e[2] in "ISM"}
    return bool(verb_tags) and all(e[4:6] == "1P" for e in verb_tags)


def name(doc: Document, w: str) -> bool:
    """Whether the dictionary lists the word as a noun, an adjective or an infinitive."""
    return any(e[0] in "NA" or e[:3] == "VMN" for _, e in doc.r.d.get(w, ()))


def sentences(doc: Document, supported=()) -> list[Sentence]:
    """Every sentence of the document, already classified and linked. `supported` is what doc.toml declares."""
    r = []
    numbers: dict = {}   # number -> where it appears in a table or figure
    label_kinds, envs = {}, {}
    for i, f in enumerate(doc.fs):
        envs[i] = environments(re.sub(r"(?m)(?<!\\)%.*$", lambda m: " " * len(m[0]), f.tex))
        for a, b, t in f.zones:
            if t in ("table", "figure"):
                for m in NUMBER.finditer(f.tex, a, b):
                    numbers.setdefault(normal_number(m[0], doc.l.thousands), (i, m.start(), t))
        for e, p in f.labels.items():
            d = [(y - x, t) for x, y, t in envs[i] if x <= p < y]
            label_kinds[e] = NAME.get(min(d)[1], "equation") if d else "section"
    for i, f in enumerate(doc.fs):
        bib = [m.start() for m in re.finditer(r"\\begin\{thebibliography\}", f.tex)]
        cuts = sorted(set(f.sentences) | {m.start() for m in SPLIT.finditer(f.cleaned)} | {len(f.tex)})
        for a, b in zip(cuts, cuts[1:]):
            ts = [t for t in f.tokens_between(a, b) if f.zone(t.pos) in ("text", "formula")]
            if len(ts) < 2 or f.in_heading(ts[0].pos) or bib and a >= bib[0] or any(x <= a < y for x, y, _ in f.skipped):
                continue
            start = next(k for k in range(a, b) if not f.tex[k].isspace())
            end = a + len(f.tex[a:b].rstrip())
            if m := re.search(r"(?:\\item\s*)?\\\w+\{$|\\item\s+$", f.tex[max(0, start - 24):start]):
                start -= len(m[0])  # "\texttt{Age} grows": the command goes with its word
            r.append(read(doc, i, start, end, envs[i], label_kinds, numbers))
    link_sentences(doc, r)
    propagate(r)
    if supported:
        accept_exceptions(doc, r, supported)
        propagate(r)
    weak_ones(doc, r)
    return r


def read(doc, i, a, b, envs, label_kinds, numbers) -> Sentence:
    """Classifies one sentence and collects its evidence and its hints. The first rule that matches wins."""
    f, l = doc.fs[i], doc.l
    text = " ".join(re.sub(r"[\x00\x01]", " ", f.text[a:b]).lower().split())
    raw = re.sub(r"(?m)(?<!\\)%.*$", lambda m: " " * len(m[0]), f.tex[a:b])
    inside = {t for x, y, t in envs if x <= a and b <= y}
    caption = "\\caption" in f.cleaned[max(0, a - 1):a + 9]
    vs = finite_verbs(doc, f, a, b)
    main_verb = (finite_verbs(doc, f, main_clause_start(doc, f, a, b), b) or vs or [""])[0]  # the verb of the main clause
    # "To check it, one is added" is a step; "if x grows, the odds multiply" has a subject and says what happens.
    opens = main_verb == (vs or [""])[0] or f.text[main_clause_start(doc, f, a, b):b].lower().lstrip(" \n\x00\x01").startswith(main_verb)
    o = Sentence(i, a, b, "claim")
    o.types = [t for t, p in l.types if p.search(text)]
    without_refs = re.sub(r"\\(?:eq)?ref\{[^{}]*\}|\\cite(?:\[[^\]]*\])?\{[^{}]*\}", lambda m: " " * len(m[0]), raw)
    if l.quantity.search(without_refs):
        o.types.insert(0, "number")
    o.types = o.types or ["fact"]
    if any(m.start() <= a < close_brace(f.tex, m.end() - 1) for m in AUTHOR_NOTE.finditer(f.tex, max(0, a - 2000), a + 40)):
        o.kind = "note"
    elif text.endswith("?") or l.indirect.search(text):
        o.kind = "question"
    elif not vs or CAPTION.match(text):
        o.kind = "no verb"
    elif "definition" in inside or l.defines.search(text):
        o.kind = "definition"
    elif l.supposes.search(text):
        o.kind = "assumption"
    elif POINTS_AT.search(text):
        o.kind = "about the text"
    elif l.self_reference.search(text) and not l.informs.search(text):
        o.kind = "about the text"
    elif not l.informs.search(text) and (PLAN.match(main_verb) and opens or is_we_form(doc, main_verb) and not l.we_state.match(main_verb)):
        o.kind = "step"
    elif (not caption and not l.informs.search(text) and not l.happens.match(main_verb)
          and not {"comparison", "judgement"} & set(o.types)
          and (l.step.search(main_verb) and opens or is_step(doc, f, a, b))):
        o.kind = "step"
    elif not has_main_verb(doc, f, a, b, vs):
        o.kind = "no verb"

    # Evidence.
    for m in re.finditer(r"\\cite(?:\[[^\]]*\])?\{[^{}]*\}", raw):
        o.support.append((STRONG, "citation", a + m.start(), a + m.end()))
    for m in re.finditer(r"\\(?:eqref|autoref|[cC]ref|ref)\{([^{}]*)\}", raw):
        for e in m[1].split(","):
            c = label_kinds.get(e.strip(), "section")
            o.support.append((WEAK if c in ("section", "definition") else STRONG, c, a + m.start(), a + m.end()))
    visible = re.sub(r"[\x00\x01]", " ", f.text[a:b])
    for m in VISIBLE_CITATION.finditer(visible):
        o.support.append((STRONG, "citation", a + m.start(), a + m.end()))
    for m in VISIBLE_REF.finditer(visible):
        o.support.append((STRONG, "table" if m[0][0] in "tT" else "figure", a + m.start(), a + m.end()))
    for x, y, _, _ in f.computed:
        if a <= x < b:
            o.support.append((STRONG, "computed number", x, y))
    if caption:
        k = next((t for t in ("figure", "table") if t in inside), None)
        if k:
            o.support.append((STRONG, f"its own {NAME[k]}", a, min(b, a + 8)))
    if "proof" in inside:
        o.support.append((STRONG, "proof", a, a + 1))
    computed_spans = [(x, y) for x, y, _, _ in f.computed]
    for m in NUMBER.finditer(without_refs):
        s, x = m[0], a + m.start()
        if f.zone(x) == "formula" and "{,}" not in s and "\\," not in s:
            continue  # {0,1} is a set, not a decimal
        if any(u <= x < v for u, v in computed_spans) or f.zone(x) in ("table", "figure", "drawing") or not re.search(r"[.,]\}?\d|\\,", s):
            continue
        if normal_number(s, l.thousands) in numbers:
            j, p, z = numbers[normal_number(s, l.thousands)]
            o.support.append((STRONG, f"the number appears in a {z} ({doc.where(j, p)})", x, a + m.end()))
        else:
            o.loose.append(s)
    if m := l.reasons.search(text):
        o.support.append((WEAK, f"gives a reason («{m[0].split(',')[0].strip()[:30]}»)", a, a + 1))
    if any(a <= x < b and y - x > 60 for x, y, t in f.zones if t == "formula"):
        o.support.append((WEAK, "derived with a formula", a, a + 1))
    return o


def link_sentences(doc: Document, r: list[Sentence]) -> None:
    """Which sentence each one inherits from."""
    paragraph_of = lambda o: (o.i, doc.fs[o.i].span(doc.fs[o.i].paragraphs, o.start)[0])
    for k, o in enumerate(r):
        if not k or r[k - 1].i != o.i:
            continue
        t, f = doc.fs[o.i].text[o.start:o.end].lower(), doc.fs[o.i]
        same_paragraph = paragraph_of(r[k - 1]) == paragraph_of(o)
        if doc.fs[o.i].tex.startswith("\\item", o.start):
            j = k - 1  # the sentence that opens the list
            while j and r[j].i == o.i and f.tex.startswith("\\item", r[j].start):
                j -= 1
            if r[j].i == o.i and f.tex[r[j].start:r[j].end].rstrip().endswith(":") and o.start - r[j].end < 6000:
                o.inherits_from.append((j, "is in the list it opens"))
        elif same_paragraph and (m := doc.l.inherits.match(t.lstrip(" \x00\x01"))):
            o.inherits_from.append((k - 1, "«" + " ".join(re.sub(r"[^\w\s]", " ", m[0]).split()) + "»"))
        elif not f.tex[o.start:].startswith("\\") and f.tex[o.start].islower() or re.match(r"\\end\{\w+\*?\}\s*[a-zñáéíóú]", f.tex[o.start:]):
            o.inherits_from.append((k - 1, "continues the sentence"))


def propagate(r: list[Sentence]) -> None:
    """Least fixed point: whatever reaches strong evidence, by the shortest path."""
    for o in r:
        o.state, o.path = "", []
    children = defaultdict(list)
    for k, o in enumerate(r):
        for j, _ in o.inherits_from:
            children[j].append(k)
    queue = [k for k, o in enumerate(r) if any(x[0] == STRONG for x in o.support)]
    for k in queue:
        r[k].state, r[k].path = "supported", [k]
    while queue:
        j = queue.pop(0)
        for k in children[j]:
            if not r[k].state:
                r[k].state, r[k].path = "supported", [k, *r[j].path]
                queue.append(k)


def evidence(doc: Document, o: Sentence) -> set[str]:
    """The strong evidence of a sentence, under the name shared by all that use the same one: the citation key or the label."""
    r = set()
    for a, q, x, y in o.support:
        s = doc.fs[o.i].tex[x:y]
        if a != STRONG:
            continue
        if m := re.match(r"\\\w+(?:\[[^\]]*\])?\{([^{}]*)\}", s):
            r |= {k.strip() for k in m[1].split(",")} if q == "citation" or "ref" in m[0] else {f"{o.i}:{x}"}
        else:
            r.add(" ".join(s.split()) if q in ("citation", "table", "figure") else f"{o.i}:{x}")
    return r


def sole_support(doc: Document, r: list[Sentence]) -> dict[str, list[int]]:
    """evidence -> claims left with nothing if that evidence falls. It dominates them: every path goes through it."""
    reaching = [evidence(doc, o) for o in r]
    changed = True
    while changed:  # each sentence gathers the evidence of those it inherits from
        changed = False
        for k, o in enumerate(r):
            n = reaching[k].union(*(reaching[j] for j, _ in o.inherits_from))
            changed |= n != reaching[k]
            reaching[k] = n
    d = defaultdict(list)
    for k, o in enumerate(r):
        if o.kind == "claim" and len(reaching[k]) == 1:
            d[next(iter(reaching[k]))].append(k)
    return dict(sorted(d.items(), key=lambda x: (-len(x[1]), x[0])))


def weak_ones(doc: Document, r: list[Sentence]) -> None:
    """No evidence, but some hint: a reason, a formula, another section or a citation in the same paragraph."""
    paragraph_of = lambda o: (o.i, doc.fs[o.i].span(doc.fs[o.i].paragraphs, o.start)[0])
    cited = defaultdict(list)
    for k, o in enumerate(r):
        if any(x[1] == "citation" for x in o.support):
            cited[paragraph_of(o)].append(k)
    for o in r:
        if o.state:
            continue
        if cs := cited[paragraph_of(o)]:
            q = next(x for x in r[cs[0]].support if x[1] == "citation")
            o.support.append((WEAK, "there is a citation in the same paragraph", q[2], q[3]))
        o.state = "weak" if o.support else "unsupported"


def accept_exceptions(doc: Document, r: list[Sentence], supported: list) -> None:
    """[[supported]] in doc.toml: a person says why no support is needed. If it is not needed any more, stop."""
    for x in supported:
        if set(x) != {"quote", "reason"} or not x["reason"].strip():
            raise InputError(f"malformed [[supported]]: {x}")
        c = [o for o in r if o.kind == "claim" and " ".join(x["quote"].split()) in " ".join(doc.fs[o.i].tex[o.start:o.end].split())]
        if len(c) != 1:
            raise InputError(f"[[supported]]: «{x['quote']}» is in {len(c)} claims; it has to be in exactly one")
        if c[0].state == "supported":
            raise InputError(f"[[supported]]: «{x['quote']}» already has support; remove it")
        c[0].support.append((STRONG, f"a person says so: {x['reason']}", c[0].start, c[0].end))


def sentence_record(doc: Document, o: Sentence) -> dict:
    """The sentence as it goes into the certificate."""
    f = doc.fs[o.i]
    return {"file": f.name, "start": o.start, "end": o.end, "quote": f.tex[o.start:o.end], "kind": o.kind, "types": o.types,
            "state": o.state, "support": [[a, q, f.tex[x:y], x, y] for a, q, x, y in o.support], "inherits": o.inherits_from,
            "loose": o.loose, "path": o.path}


def to_lean(r: list[Sentence]) -> str:
    """The same question as "leads-nowhere": each sentence is a concept, its paragraph is itself and the evidence is the root."""
    return "".join(";".join([f"{k} {k}"] + [f"{k} {k} {int(any(x[0] == STRONG for x in o.support))} 0"]
                            + [f"{j} {j} 0 0" for j, _ in o.inherits_from]) + "\n" for k, o in enumerate(r))
