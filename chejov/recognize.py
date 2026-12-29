"""Recognizer: sorts ALL the words of a LaTeX text into classes and extracts the phrases.

It does not decide what a concept is. It guarantees that every word read falls into exactly one class and that none
disappears silently: whatever is not offered as a candidate goes to its own list.
"""
import re
from collections import Counter
from dataclasses import dataclass, field

from .language import GL, Language

WORD = re.compile(r"[^\W\d_]\w*(?:(?:-|\\_)\w+)*|\d+-\d+")
BREAK = "\x00"  # boundary that no phrase crosses
FILLER = "\x01"  # filler for comments: it neither breaks the phrase nor leaves a blank line
# Everything that is not read is in these lists and counted in `hidden`; the rest is read.
MATH = "equation align gather multline eqnarray displaymath math".split()
NO_PROSE = """label ref eqref autoref pageref cite url input include includegraphics rinline setlength vspace hspace
addtolength bibliography usepackage documentclass definecolor rowcolor color renewcommand newcommand setcounter
markboth markright addcontentsline pagestyle thispagestyle fontsize bibitem""".split()
UNREADABLE = "verbatim lstlisting minted".split()  # LaTeX rules do not apply here: stop
MATH_WORD = re.compile(r"\\(text|textrm|textbf|textit|texttt|textsf|mbox|operatorname\*?|mathrm)\s*(?=\{)")


def close_brace(t: str, i: int) -> int:
    """Position after the brace that closes the one at t[i]; error if it is never closed."""
    n = 0
    for j in range(i, len(t)):
        if t[j] in "{}" and (j == 0 or t[j - 1] != "\\"):
            n += 1 if t[j] == "{" else -1
            if n == 0:
                return j + 1
    raise ValueError(f"unclosed brace on line {t.count(chr(10), 0, i) + 1}")


TAKES_SPACE = {"rinline"}  # it takes the place of a number: breaks the phrase
COMMAND = re.compile(r"\\(%s)\*?(?:\[[^\]]*\])*(?=\{)" % "|".join(NO_PROSE))
TWO_ARGS = {"setlength", "addtolength", "newcommand", "renewcommand", "setcounter", "markboth"}  # they take two arguments
THREE_ARGS = {"definecolor", "addcontentsline"}


def hide_commands(t: str, blank) -> str:
    """Hides the commands without prose along with their argument, even with braces inside. The note of \\cite is read."""
    r, i = [], 0
    while m := COMMAND.search(t, i):
        end = close_brace(t, m.end())
        for _ in range(1 * (m[1] in TWO_ARGS) + 2 * (m[1] in THREE_ARGS)):
            if s := re.compile(r"\s*(?:\[[^\]]*\]\s*)*(?=\{)").match(t, end):
                end = close_brace(t, s.end())
        fill, fragment = blank(m[1] in TAKES_SPACE, "\\" + m[1]), t[m.start():end]
        if m[1] == "cite" and "[" in m[0]:
            a, b = fragment.index("["), m.end() - m.start()
            whole = re.compile(r"(?s).+")
            fragment = whole.sub(blank(True, "\\cite"), fragment[:a + 1]) + fragment[a + 1:b - 1] + \
                BREAK + " " * (len(fragment) - b)
        else:
            fragment = re.sub(r"(?s).+", fill, fragment)
        r += [t[i:m.start()], fragment]
        i = end
    return "".join(r) + t[i:]


@dataclass
class Reading:
    """What `read_latex` returns."""

    text: str                                   # same length as the original
    hidden: Counter
    cleaned: str = ""                             # without comments or commands without prose; with the formulas
    zones: list = field(default_factory=list)    # (start, end, "formula" | "table" | "drawing" | "figure")


def read_latex(tex: str) -> Reading:
    """Leaves all the text visible and hides the rest WITHOUT moving anything: same length and same lines."""
    hidden: Counter = Counter()
    zones = []

    def blank(breaks: bool, kind: str):
        def f(m):
            hidden[kind] += 1
            s = re.sub(r"[^\n]", " ", m.group(0))
            return BREAK + s[1:] if breaks and s and s[0] != "\n" else s
        return f

    def formula(m):
        """symbols.py reads the symbols; the words of \\text, \\mathrm and \\operatorname stay here."""
        s = m.group(0)
        if re.search(r"\n[ \t]*\n", s):
            raise ValueError(f"formula with a blank line (unmatched $?) on line "
                             f"{t.count(chr(10), 0, m.start()) + 1}")
        zones.append((*m.span(), "formula"))
        r = [BREAK if c != "\n" else c for c in s]
        for p in MATH_WORD.finditer(s):
            end = close_brace(s, p.end())
            inside = s[p.end() + 1:end - 1]
            if "$" in inside or "\\" in inside.replace("\\_", ""):
                if re.search(r"[^\W\d_]{2}", re.sub(r"\\[a-zA-Z]+", "", inside)):
                    raise ValueError(f"command inside the text of a formula, on line "
                                     f"{t.count(chr(10), 0, m.start()) + 1}")
            elif len(inside.strip()) > 1 or p[1] != "mathrm":  # \mathrm{B} is a symbol, not a word
                r[p.end() + 1:end - 1] = inside
        return "".join(r)

    t = re.sub(r"(?m)(?<!\\)%.*$", lambda m: FILLER * len(blank(False, "comments")(m)), tex)
    if m := re.search(r"\\begin\{(%s)\*?\}|\\verb\b" % "|".join(UNREADABLE), t):
        raise ValueError(f"cannot read {m[0]}, on line {t.count(chr(10), 0, m.start()) + 1}")
    if m := re.search(r"\\begin\{document\}", t):
        t = re.sub(r"(?s).+", blank(True, "preamble"), t[:m.end()]) + t[m.end():]
    t = re.sub(r"\\begin\{thebibliography\}.*?\\end\{thebibliography\}", blank(True, "bibliography"), t, flags=re.S)
    t = hide_commands(t, blank)
    # The short title of \caption[..] and \section[..] only appears in the indexes: it repeats the long one.
    for m in list(re.finditer(r"\\(?:caption|chapter|section|subsection|subsubsection)(?=\[)", t)):
        n, j = 0, m.end()
        while True:
            n += {"[": 1, "]": -1}.get(t[j], 0)
            j += 1
            if not n:
                break
            if j == len(t) or t[j - 1:j + 1] == "\n\n":
                raise ValueError(f"unclosed bracket on line {t.count(chr(10), 0, m.start()) + 1}")
        t = t[:m.end()] + re.sub(r"(?s).+", blank(False, "short title"), t[m.end():j]) + t[j:]
    cleaned = t
    for e in MATH:
        t = re.sub(r"\\begin\{%s\*?\}.*?\\end\{%s\*?\}" % (e, e), formula, t, flags=re.S)
    t = re.sub(r"(?<!\\)\\\[.*?(?<!\\)\\\]", formula, t, flags=re.S)
    t = re.sub(r"(?<!\\)\\\(.*?(?<!\\)\\\)", formula, t, flags=re.S)
    t = re.sub(r"(?<!\\)\$\$.*?\$\$", formula, t, flags=re.S)
    t = re.sub(r"(?<!\\)\$(?:\\.|[^$\\])*\$", formula, t, flags=re.S)
    if m := re.search(r"(?<!\\)\$", t):  # a stray $ would throw off everything after it
        raise ValueError(f"unmatched $ on line {t.count(chr(10), 0, m.start()) + 1}")

    def drawing(m):
        """Of a drawing, the text of its nodes is read; the rest is coordinates and styles."""
        zones.append((*m.span(), "drawing"))
        s, i = m.group(0), 0
        r = list(re.sub(r"(?s).+", blank(True, "drawing commands"), s))
        while n := re.compile(r"\bnode\b").search(s, i):
            i = n.end()
            while q := re.compile(r"\s*(?:\[|\(|at\b)").match(s, i):
                c = q[0].strip()
                i = q.end() if c == "at" else s.index("]" if c == "[" else ")", q.end()) + 1
            q = re.compile(r"\s*(?=\{)").match(s, i)
            if q:  # without a brace it is a style ("every node/.style"), not a node
                end = close_brace(s, q.end())
                r[q.end():end] = BREAK + s[q.end() + 1:end - 1] + BREAK
                i = end
        return "".join(r)

    t = re.sub(r"\\begin\{tikzpicture\}.*?\\end\{tikzpicture\}", drawing, t, flags=re.S)
    for e, type_name in (("tabular", "table"), ("tabularx", "table"), ("longtable", "table"), ("figurelabel", "figure")):
        for m in re.finditer(r"\\begin\{%s\*?\}.*?\\end\{%s\*?\}" % (e, e), t, flags=re.S):
            zones.append((*m.span(), type_name))
    # Columns of tables and \multicolumn: arguments without text, with braces inside.
    for pat, n in ((r"\\begin\{(?:tabular|longtable)\}(?:\[[^\]]*\])?(?=\{)", 1),
                   (r"\\begin\{(?:tabularx|tabular\*)\}(?=\{)", 2), (r"\\multicolumn(?=\{)", 2),
                   (r"\\begin\{minipage\}(?:\[[^\]]*\])?(?=\{)", 1), (r"\\textcolor(?=\{)", 1)):
        while m := re.search(pat, t):
            end = m.end()
            for _ in range(n):
                end = close_brace(t, end)
            t = t[:m.start()] + re.sub(r"(?s).+", blank(True, "table columns"), t[m.start():end]) + t[end:]
    t = re.sub(r"(?<!\\)&", BREAK, t)
    t = re.sub(r"\\\\(?:\[[^\]\n]*\])?", blank(True, "line break"), t)
    # The title of a theorem, \begin{theorem}[Universal approximation], is read; the options of floats and lists are not.
    t = re.sub(r"\\begin\{(?!(?:table|figure|itemize|enumerate|center|minipage|tabular|tabularx|longtable|tikzpicture)\*?\})"
               r"[^{}]*\}(?=\[)", blank(True, "\\begin and \\end"), t)
    t = re.sub(r"\\(begin|end)\{[^{}]*\}(?:\[[^\]]*\])?", blank(True, "\\begin and \\end"), t)
    t = re.sub(r"\\item(?=\[)", blank(False, "\\item"), t)  # "\item[Bias]": what is inside is read
    t = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", lambda m: blank(False, m.group(0).split("[")[0])(m), t)
    return Reading(re.sub(r"[{}~]|\\(?!_)", " ", t), hidden, cleaned, sorted(zones))


def hide(tex: str) -> tuple[str, Counter]:
    """The visible text and how many times each thing was hidden."""
    l = read_latex(tex)
    return l.text, l.hidden


@dataclass(frozen=True)
class Token:
    """A word, where it is and its class."""

    text: str
    pos: int
    kind: str  # nominal | link | adverb | function | verb


class Recognizer:
    """Dictionary (`d`) and language (`i`) used to classify words."""

    def __init__(self, entries: dict, language: Language = GL):
        self.d, self.i = entries, language

    def kind(self, w: str, previous: str) -> str:
        """Class of a word on its own, given the previous one."""
        b = w.lower()
        if b in self.i.links:
            return "link"
        a = self.d.get(b)
        if b in self.i.function_words or (a and any(t[0] in "CDPS" for _, t in a)):
            return "function"  # conjunction, determiner, pronoun or preposition
        if a:
            if any(t[0] in "NA" or (t[0] == "V" and t[2:3] == "P") for _, t in a):
                return "nominal"
            if all(t[0] != "V" for _, t in a):
                return "adverb" if b.endswith(self.i.adverb_suffix) else "function"
            # Only a verb form: it is nominal if it has a determiner before it or capitals inside.
            return "nominal" if previous in self.i.determiners or re.search(r"\w[A-ZÁÉÍÓÚÑ]", w) else "verb"
        for m in (re.fullmatch(r"(.{3,}?)" + c, b) for c in self.i.enclitics):
            if not m:
                continue
            root = m.group(1).translate(str.maketrans("áéíóú", "aeiou"))
            if any(t[0] == "V" for c in (m.group(1), root, root + self.i.infinitive) for _, t in self.d.get(c, ())):
                return "verb"
        return "nominal"  # unknown: always a candidate

    def tokens(self, text: str) -> list[Token]:
        """Every word of the text with its class, in order."""
        r, previous, end = [], "", 0
        for m in WORD.finditer(text):
            gap = text[end:m.start()].replace(FILLER, " ").strip()
            if gap:  # a noun follows a number ("10 folds")
                previous = "un" if gap[-1].isdigit() else ""
            r.append(Token(m.group(0), m.start(), self.kind(m.group(0), previous)))
            previous, end = m.group(0).lower(), m.end()
        # What is a noun in one place of the text is a noun everywhere («o nesgo», «nesgo e varianza»).
        names = {k.text.lower() for k in r if k.kind == "nominal"}
        return [Token(k.text, k.pos, "nominal") if k.kind == "verb" and k.text.lower() in names else k
                for k in r]

    def lemma(self, w: str, forms: set) -> str:
        """Lemma from the dictionary; for unknown words, the singular if it also appears."""
        b = w.lower()
        a = self.d.get(b, ())
        for type_name in "NAV":
            l = sorted(x for x, t in a if t[0] == type_name)
            if l:
                return l[0]
        for s in ("es", "s"):
            if b.endswith(s) and b[:-len(s)] in forms:
                return b[:-len(s)]
        return b

    def phrases(self, text: str, toks: list[Token]) -> list[list[Token]]:
        """Maximal phrases: from nominal to nominal, with links and -ly adverbs in between."""
        r, current = [], []

        def flush():
            while current and current[-1].kind != "nominal":
                current.pop()
            if current:
                r.append(list(current))
            current.clear()

        end = 0
        for t in toks:
            gap = text[end:t.pos]
            if re.search(r"[^\s\x01]|\n[ \t]*\n", gap):
                flush()
            if t.kind == "nominal" or (current and t.kind in ("link", "adverb")):
                current.append(t)
            else:
                flush()
            end = t.pos + len(t.text)
        flush()
        return r
