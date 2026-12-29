"""A document: its files in reading order, with sections, paragraphs, sentences and references."""
import hashlib
import json
import re
import tomllib
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from pathlib import Path

from .dictionary import load
from .language import LANGUAGES, detect_language
from .recognize import FILLER, Recognizer, close_brace, read_latex
from .symbols import key as symbol_key
from .symbols import Piece, as_key, pieces

LEVEL = {"chapter": 0, "section": 1, "subsection": 2, "subsubsection": 3}
HEADING = re.compile(r"\\(chapter|section|subsection|subsubsection)\*?(?:\[[^\]]*\])?(?=\{)")
REF = re.compile(r"\\(?:eqref|autoref|[cC]ref|ref)\{([^{}]*)\}")
LABEL = re.compile(r"\\label\{([^{}]*)\}")
HIGHLIGHT = re.compile(r"\\(?:emph|textbf|textit)(?=\{)")
DEFINITION = re.compile(r"\\begin\{definition\}.*?\\end\{definition\}", re.S)
DEFINING_VERB = re.compile(r"\b(?:denom[ií]n\w*|ch[aá]m[ae]\w*|dise|d[ií]se(?:lle)?|def[ií]n\w*|ent[eé]nde\w*|"
                       r"coñ[eé]ce\w*|se denomina\w*|se llama\w*|se define\w*|(?:is|are) (?:called|defined|known as))\b", re.I)


class InputError(Exception):
    """Something that cannot be read safely: stop, do not guess."""


@dataclass
class File:
    """One file already read: its words, phrases, formulas and structure. Every position refers to `tex`."""

    name: str
    tex: str
    text: str = ""
    hidden: dict = field(default_factory=dict)
    tokens: list = field(default_factory=list)
    phrases: list = field(default_factory=list)
    headings: list = field(default_factory=list)      # (start, end, level, text)
    refs: list = field(default_factory=list)         # (pos, label)
    labels: dict = field(default_factory=dict)    # label -> pos
    highlighted: list = field(default_factory=list)    # (start, end) of \emph and the like
    definitions: list = field(default_factory=list)
    paragraphs: list = field(default_factory=list)     # start positions
    sentences: list = field(default_factory=list)
    zones: list = field(default_factory=list)        # (start, end, type)
    formulas: list = field(default_factory=list)     # a list of pieces per formula
    cleaned: str = ""
    origin: list | None = None                       # source line of each woven line
    skipped: list = field(default_factory=list)        # (start, end, reason)
    computed: list = field(default_factory=list)     # (start, end, source line, code) of each computed number

    def line(self, pos: int) -> int:
        """Line number, in the source if the file was woven."""
        n = self.tex.count("\n", 0, pos) + 1
        return self.origin[n - 1] if self.origin else n

    def zone(self, pos: int) -> str:
        """Where it is: the innermost zone, or "title" or "text"."""
        z = [(b - a, t) for a, b, t in self.zones if a <= pos < b]
        return min(z)[1] if z else "title" if self.in_heading(pos) else "text"

    def span(self, starts: list, pos: int) -> tuple[int, int]:
        """The span between two consecutive starts that contains pos."""
        i = bisect_right(starts, pos) - 1
        return starts[i], starts[i + 1] if i + 1 < len(starts) else len(self.tex)

    def tokens_between(self, a: int, b: int) -> list:
        """The words that start in [a, b). They are sorted: found without scanning the whole text."""
        i, j = (bisect_left(self.tokens, x, key=lambda t: t.pos) for x in (a, b))
        return self.tokens[i:j]

    def in_heading(self, pos: int) -> bool:
        return any(a <= pos < b for a, b, _, _ in self.headings)

    def section_span(self, pos: int) -> tuple[int, int]:
        """Span of the section that contains pos, up to the next heading of the same or higher rank."""
        before = [t for t in self.headings if t[0] <= pos]
        if not before:
            return 0, self.headings[0][0] if self.headings else len(self.tex)
        start, _, level, _ = before[-1]
        return start, next((a for a, _, n, _ in self.headings if a > start and n <= level), len(self.tex))


def read(name: str, tex: str, r: Recognizer, skipped=()) -> File:
    """skipped: spans (from, to, reason) declared as not read, given by literal, unique quotes."""
    try:
        return _read(name, tex, r, skipped)
    except ValueError as e:  # braces or formulas that are not closed
        raise InputError(f"{name}: {e}") from e


def _read(name: str, tex: str, r: Recognizer, skipped) -> File:
    """Reads the text once and stores every list of positions the rules need."""
    f = File(name, tex)
    for start_quote, end_quote, reason in skipped:
        if tex.count(start_quote) != 1 or tex.count(end_quote) != 1 or tex.index(start_quote) >= tex.index(end_quote):
            raise ValueError(f"cannot find, exactly once and in order, «{start_quote}» and «{end_quote}»")
        f.skipped.append((tex.index(start_quote), tex.index(end_quote), reason))
    # The skipped span is replaced by blanks before reading; the reader hides the preamble.
    visible = tex
    for a, b, _ in f.skipped:
        a += len("\\begin{document}") * tex.startswith("\\begin{document}", a)
        visible = visible[:a] + re.sub(r"[^\n]", " ", visible[a:b]) + visible[b:]
    l = read_latex(visible)
    f.text, f.hidden, f.zones, f.cleaned = l.text, l.hidden, l.zones, l.cleaned
    f.formulas = [pieces(l.cleaned, a, b) for a, b, t in l.zones if t == "formula"]
    undecided_ones = re.sub(r"(?m)(?<!\\)%.*$", lambda m: FILLER * len(m[0]), visible)
    for m in HEADING.finditer(undecided_ones):
        end = close_brace(undecided_ones, m.end())
        f.headings.append((m.start(), end, LEVEL[m[1]], undecided_ones[m.end() + 1:end - 1]))
    f.refs = [(m.start(), e.strip()) for m in REF.finditer(undecided_ones) for e in m[1].split(",")]
    f.labels = {m[1].strip(): m.start() for m in LABEL.finditer(undecided_ones)}
    f.highlighted = [(m.end(), close_brace(undecided_ones, m.end())) for m in HIGHLIGHT.finditer(undecided_ones)]
    f.definitions = [m.span() for m in DEFINITION.finditer(undecided_ones)]
    f.paragraphs = sorted({0} | {m.end() for m in re.finditer(r"\n[ \t]*(?:\n[ \t]*)+", undecided_ones)}
                        | {x for a, b, _, _ in f.headings for x in (a, b)})
    f.sentences = sorted(set(f.paragraphs) | {m.end() for m in re.finditer(r"[.?!][\s\x00\x01]+(?=[^\W\d_a-zñáéíóú])", f.text)})
    f.tokens = r.tokens(f.text)
    # A single letter in a figure ("n = 500") is the symbol, not a word.
    loose = [k for k in f.tokens if len(k.text) == 1 and k.kind == "nominal" and f.zone(k.pos) == "figure"]
    f.tokens = [k for k in f.tokens if k not in loose]
    f.formulas += [[Piece(k.text, k.pos, k.pos + 1, True)] for k in loose]
    f.phrases = r.phrases(f.text, f.tokens)
    return f


class Document:
    """The whole text: `fs` are its files, `r` the recognizer, `l` the language and `conf` what doc.toml says."""

    def __init__(self, files: list[File], r: Recognizer, conf: dict | None = None):
        self.fs, self.r, self.l, self.conf = files, r, r.i, conf or {}
        # What is a noun in one chapter is a noun in all of them.
        names = {t.text.lower() for f in files for t in f.tokens if t.kind == "nominal"}
        for f in files:
            if any(t.kind == "verb" and t.text.lower() in names for t in f.tokens):
                f.tokens = [type(t)(t.text, t.pos, "nominal") if t.kind == "verb" and t.text.lower() in names
                            else t for t in f.tokens]
                f.phrases = r.phrases(f.text, f.tokens)
        self.forms = {t.text.lower() for f in files for t in f.tokens}
        seen_at: dict = {}
        for i, f in enumerate(files):
            for e, p in f.labels.items():
                if e in seen_at:
                    raise InputError(f"repeated label: {e}")
                seen_at[e] = (i, p)
        self.labels = seen_at
        self._lemmas: dict = {}

    @classmethod
    def open_document(cls, file_path: Path, r: Recognizer | None = None) -> "Document":
        """Without a recognizer, the one for the language of the document: what doc.toml says or, if silent, the one detected."""
        conf = tomllib.loads(file_path.read_text(encoding="utf-8"))
        if r is None and conf.get("files"):
            which = conf.get("language") or detect_language("\n".join((file_path.parent / n).read_text(encoding="utf-8") for n in conf["files"]))
            if which not in LANGUAGES:
                raise InputError(f"cannot tell the language: set language = \"gl\", \"es\" or \"en\" in {file_path.name}")
            r = Recognizer(load(which), LANGUAGES[which])
        extra = set(conf) - {"files", "roots", "conclusions", "rule", "exception", "woven", "skip", "supported", "language"}
        if extra or not conf.get("files"):
            raise InputError(f"{file_path.name}: unknown keys {sorted(extra)}" if extra else "files is missing")
        fs, woven_info, d = [], None, file_path.parent
        if "woven" in conf:
            o = d / "woven" / "origin.json"
            woven_info = json.loads(o.read_text(encoding="utf-8")) if o.exists() else {"sums": {}}
            now_sums = {n: hashlib.sha256((d / n).read_bytes()).hexdigest() for n in conf["files"] + conf["woven"]["depends"]}
            if now_sums != woven_info["sums"]:
                raise InputError(f"the text has changed since it was woven: py -3 -m chejov.weave {file_path}")
        skipped: dict = {}
        for x in conf.get("skip", []):
            if set(x) != {"file", "from", "to", "reason"} or not x["reason"].strip():
                raise InputError(f"malformed [[skip]]: {x}")
            skipped.setdefault(x["file"], []).append((x["from"], x["to"], x["reason"]))
        for n in conf["files"]:
            short_name = "/".join(Path(n).parts[-2:])
            tex = (d / "woven" / short_name if woven_info else d / n).read_bytes().decode("utf-8").replace("\r\n", "\n")
            if re.search(r"(?m)^\s*%+\s*begin\.rcode", tex):
                raise InputError(f"{short_name} has R code that was not run: [woven] is missing in {file_path.name}")
            fs.append(read(short_name, tex, r, skipped.pop(short_name, ())))
            if woven_info:
                fs[-1].origin = woven_info["lines"][short_name]
                if "computed" not in woven_info:
                    raise InputError(f"the woven text comes from an earlier version: py -3 -m chejov.weave {file_path}")
                fs[-1].computed = woven_info["computed"][short_name]
        if skipped:
            raise InputError(f"[[skip]] mentions files that are not there: {sorted(skipped)}")
        missing = {m[1] for f in fs for m in re.finditer(r"\\(?:input|include)\{([^{}]*)\}", re.sub(r"(?m)(?<!\\)%.*$", "", f.tex))}
        missing -= {re.sub(r"\.tex$", "", f.name) for f in fs}
        if missing:
            raise InputError(f"the document includes files that are not in the list: {sorted(missing)}")
        if len({f.name for f in fs}) != len(fs):
            raise InputError("two files with the same name")
        return cls(fs, r, conf)

    def lemma(self, w: str) -> str:
        """Lemma of a word, taking into account the forms of the whole document."""
        b = w.lower()
        if b not in self._lemmas:
            self._lemmas[b] = self.r.lemma(b, self.forms)
        return self._lemmas[b]

    def key(self, term: str) -> tuple:
        """Lemmas of the content words of a term written by a person."""
        if "$" in term:
            if not re.fullmatch(r"\$[^$]+\$", term.strip()):
                raise InputError(f"«{term}»: a symbol goes alone, between dollar signs")
            try:
                return symbol_key(term.strip())
            except ValueError as e:
                raise InputError(str(e)) from e
        return tuple(self.lemma(t.text) for t in self.r.tokens("o " + term)[1:]
                     if t.kind not in ("link", "adverb"))

    def to_decide(self):
        """Everything that has to be classified, in order: (key, file, start, end)."""
        for i, f in enumerate(self.fs):
            yield from sorted([(self.lemma(t.text), i, t.pos, t.pos + len(t.text)) for t in f.tokens if t.kind == "nominal"]
                              + [(as_key(p), i, p.start, p.end) for ps in f.formulas for p in ps if p.is_symbol],
                              key=lambda x: x[2:])

    def where(self, i: int, pos: int) -> str:
        """file:line, for the messages."""
        return f"{self.fs[i].name}:{self.fs[i].line(pos)}"

    def hashes(self) -> dict:
        return {f.name: hashlib.sha256(f.tex.encode()).hexdigest() for f in self.fs}
