"""Goes over a certificate using NOTHING from the rest of the program (neither the reader nor the dictionary).

It checks that the files are the same, that each quoted occurrence is where it says, that no other occurrence of those
same forms is missing in the text, the tables, the drawings or the formulas, and that the verdicts of "order" and
"not-reused" agree with the positions. It does not check "leads-nowhere", custom rules or "undecided".
"""
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path

NOTHING, TEXT, MATH = 0, 1, 2
SILENT_COMMANDS = {"label": 1, "ref": 1, "eqref": 1, "autoref": 1, "pageref": 1, "cite": 1, "url": 1, "input": 1, "include": 1,
         "includegraphics": 1, "begin": 1, "end": 1, "rinline": 1, "setlength": 2, "vspace": 1, "hspace": 1,
         "addtolength": 2, "bibliography": 1, "usepackage": 1, "documentclass": 1, "definecolor": 3, "rowcolor": 1,
         "color": 1, "renewcommand": 2, "newcommand": 2, "setcounter": 2, "markboth": 2, "markright": 1,
         "addcontentsline": 3, "pagestyle": 1, "thispagestyle": 1, "fontsize": 1, "bibitem": 1, "multicolumn": 2,
         "textcolor": 1}
FORMULA = {"equation", "align", "gather", "multline", "eqnarray", "displaymath", "math"}
COLUMNS = {"tabular": 1, "longtable": 1, "minipage": 1, "tabularx": 2, "tabular*": 2}
FLOATS = {"table", "figure", "itemize", "enumerate", "center"}
TEXT_COMMANDS = {"text", "textrm", "textbf", "textit", "texttt", "textsf", "mbox", "operatorname"}
HATS = """hat widehat bar overline underline tilde widetilde vec dot ddot mathbb mathcal mathbf mathsf mathfrak
mathit boldsymbol bm mathrm""".split()
HEADINGS = {"chapter", "section", "subsection", "subsubsection"}


GAP = r"(?:[^\S\n]|\n(?![ \t]*\n))+"  # between two words of a term: a blank line splits it
NODE = re.compile(r"\\?node\b(?:\s*(?:\[[^\]]*\]|\([^)]*\)|at\b))*\s*(?=\{)")


def closing_brace(t: str, j: int) -> int:
    """Position after the brace that closes the one at t[j]."""
    n = 0
    while True:
        if t[j] == "\\":
            j += 1
        elif t[j] in "{}":
            n += 1 if t[j] == "{" else -1
            if not n:
                return j + 1
        j += 1


def zones(t: str) -> tuple[bytearray, bytearray]:
    """Character by character automaton: what each position is (nothing, text or formula) and which ones are headings."""
    z, heading = bytearray(len(t)), bytearray(len(t))

    def groups(i: int, n: int) -> int:
        while True:
            m = re.compile(r"\s*").match(t, i).end()
            if t[m:m + 1] == "[":
                i = t.index("]", m) + 1
            elif t[m:m + 1] == "{" and n:
                i, n = closing_brace(t, m), n - 1
            else:
                return i

    def scan(i: int, end: int, mode: int) -> int:
        closer, drawing = None, False
        while i < end:
            m = re.compile(r"\\([a-zA-Z]+)\*?|\\.|\$\$|\$|%[^\n]*|.", re.S).match(t, i)
            s, j, order = m[0], m.end(), m[1]
            if s[0] == "%":
                pass
            elif order in ("begin", "end"):
                j = closing_brace(t, t.index("{", i))
                e = t[t.index("{", i) + 1:j - 1]
                if order == "begin":
                    if e == "document":
                        z[:j] = bytes(j)
                        heading[:j] = bytes(j)
                    elif e == "thebibliography":
                        j = t.index("\\end{thebibliography}", j)
                    elif e.rstrip("*") in FORMULA:
                        mode, closer = MATH, e
                    elif e == "tikzpicture":
                        drawing = True
                    elif e in COLUMNS:
                        j = groups(j, COLUMNS[e])
                    elif e.rstrip("*") in FLOATS and t[j:j + 1] == "[":
                        j = t.index("]", j) + 1
                elif e == closer:
                    mode, closer = TEXT, None
                elif e == "tikzpicture":
                    drawing = False
            elif s in ("$", "$$", "\\[", "\\(", "\\]", "\\)"):
                if mode == TEXT:
                    mode, closer = MATH, {"\\[": "\\]", "\\(": "\\)"}.get(s, s)
                elif s == closer:
                    mode, closer = TEXT, None
            elif drawing and mode == TEXT and order in (None, "node") and (n := NODE.match(t, i)) and not t[i - 1].isalnum():
                j = closing_brace(t, n.end())
                scan(n.end() + 1, j - 1, TEXT)
            elif drawing and mode == TEXT:
                pass
            elif order in SILENT_COMMANDS:
                note = re.compile(r"\\cite\[([^\]]*)\]").match(t, i)
                j = groups(j, SILENT_COMMANDS[order])
                if note and mode == TEXT:
                    z[note.start(1):note.end(1)] = bytes([TEXT]) * len(note[1])
            elif order and mode == MATH and (order in TEXT_COMMANDS or order == "mathrm"):
                a = re.compile(r"\s*").match(t, j).end()
                if t[a] == "{":
                    b = closing_brace(t, a)
                    if order in TEXT_COMMANDS or b - a > 3:
                        z[a + 1:b - 1] = bytes([TEXT]) * (b - a - 2)
                        j = b
                    else:
                        z[i:b] = bytes([MATH]) * (b - i)
                        j = b
            elif order and mode == MATH:
                z[i:j] = bytes([MATH]) * (j - i)
            elif order:
                if order in HEADINGS:
                    f = groups(j, 1)
                    heading[i:f] = b"\1" * (f - i)
                if t[j:j + 1] == "[" and order != "item":  # "\item[Bias]" is read
                    j = t.index("]", j) + 1
            else:
                z[i:j] = bytes([mode]) * (j - i)
            i = j
        return i

    scan(0, len(t), TEXT)
    return z, heading


def fragments(t: str, where) -> list[tuple[str, int]]:
    """Pieces of a formula, without braces or spaces: (piece, position)."""
    r = []
    for m in re.finditer(r"\\[a-zA-Z]+|\\.|\d+|[^\s{}]", t, re.S):
        if where(m.start()):
            s = m[0].replace("\\wide", "\\").replace("\\bm", "\\boldsymbol")
            if s[1:] in HATS and t[m.end():m.end() + 1] == "{":  # a hat over several pieces is not the hat of one
                inside = re.findall(r"\\[a-zA-Z]+|\d+|[^\s{}]", t[m.end():closing_brace(t, m.end())])
                s += "…" * (len([x for x in inside if x[1:] not in HATS]) > 1)
            if s not in ("\\,", "\\;", "\\!", "\\ ", "\\bigl", "\\bigr", "\\left", "\\right"):
                r.append((s, m.start()))
    return r


def review_certificate(cert: dict, texts: dict[str, str], skipped: dict | None = None) -> tuple[list[str], int]:
    """skipped: file -> spans (from, to) that the document declares as not read."""
    wrong, others = [], 0
    order = list(texts)
    if {n: hashlib.sha256(t.encode()).hexdigest() for n, t in texts.items()} != cert["hashes"]:
        return ["the files are not the ones in the certificate"], 0
    zs = {}
    for n, t in texts.items():
        for start_quote, end_quote in (skipped or {}).get(n, ()):
            a, b = t.index(start_quote) + (len(start_quote) if start_quote == "\\begin{document}" else 0), t.index(end_quote)
            t = t[:a] + re.sub(r"[^\n]", " ", t[a:b]) + t[b:]
        zs[n] = zones(t)
        for start_quote, end_quote in (skipped or {}).get(n, ()):
            a, b = texts[n].index(start_quote), texts[n].index(end_quote)
            zs[n][0][a:b] = bytes(b - a)
    formulas_of = {n: fragments(t, lambda i, z=zs[n][0]: z[i] == MATH) for n, t in texts.items()}
    place: dict = {}
    for n, ps in formulas_of.items():
        for k, (s, _) in enumerate(ps):
            place.setdefault(s, []).append((n, k))
    excepted = {(r, c) for r, c in cert["exceptions"]}
    findings = {(f["rule"], f["concept"]) for f in cert["findings"]}
    # In a formula the longest symbol in the list wins: its beginning is taken.
    taken = {(y[0], y[1]) for g in ("concepts", "candidates")
               for x in cert.get(g, {}).values() for y in x["occurrences"]}

    def paragraphs(x, y) -> bool:
        """There is a paragraph break between two positions."""
        if x[0] != y[0]:
            return True
        t = re.sub(r"(?m)(?<!\\)%.*$", "%", texts[x[0]][x[1]:y[1]])
        return bool(re.search(r"\n[ \t]*\n|\\(?:chapter|(?:sub){0,2}section)\*?[\[{]", t))

    for c, x in cert["concepts"].items():
        ap = [tuple(y) for y in x["occurrences"]]
        bad_ones = [y for y in ap if y[0] not in texts or texts[y[0]][y[1]:y[2]] != y[3] or not y[3]]
        if bad_ones or not 0 <= x["introduced"] < len(ap):
            wrong += [f"{c}: {f}:{a} does not say «{s}»" for f, a, _, s in bad_ones] or [f"{c}: introduction outside the list"]
            continue
        if [(order.index(y[0]), y[1], y[2]) for y in ap] != sorted({(order.index(y[0]), y[1], y[2]) for y in ap}):
            wrong.append(f"{c}: occurrences out of order or repeated")
        have = {y[:2] for y in ap}
        for y in ap:
            if zs[y[0]][0][y[1]] == NOTHING:
                wrong.append(f"{c}: the occurrence at {y[0]}:{y[1]} is not in the text")
        in_math = [y for y in ap if zs[y[0]][0][y[1]] == MATH]
        for s in {" ".join(y[3].split()).lower() for y in ap if y not in in_math}:
            pat = re.compile(r"(?<![\w\\-])" + GAP.join(map(re.escape, s.split())) + r"(?![\w-]|\\_)", re.I)
            for f, t in texts.items():
                for m in pat.finditer(t):
                    if " ".join(m[0].split()).lower() != s:  # for re.I, ϕ and φ are the same
                        continue
                    # A single letter is only the symbol in a figure ("n = 500"); in "kg/m" it is something else.
                    if len(s) == 1 and t.rfind("\\begin{figurelabel}", 0, m.start()) <= t.rfind("\\end{figurelabel}", 0, m.start()):
                        continue
                    if (f, m.start()) not in have:
                        if zs[f][0][m.start()] == TEXT:
                            wrong.append(f"{c}: missing occurrence at {f}:{t.count(chr(10), 0, m.start()) + 1}")
                        else:
                            others += 1
        for p in {tuple(s for s, _ in fragments(y[3], lambda i: True)) for y in in_math}:
            for f, k in place.get(p[0], ()):
                ps = formulas_of[f]
                a = ps[k][1]
                if tuple(s for s, _ in ps[k:k + len(p)]) == p and (f, a) not in taken \
                        and not (k and ps[k - 1][0][1:].rstrip("…") in HATS):
                    wrong.append(f"{c}: missing occurrence at {f}:{texts[f].count(chr(10), 0, a) + 1}")
        q = ap[x["introduced"]]
        prose = [y for y in ap if not zs[y[0]][1][y[1]]]
        before = [y for y in prose if ap.index(y) < x["introduced"]]
        before = [y for y in before if y not in in_math or paragraphs(y, q)]  # "minimise $R$, where $R$ is…" is fine
        unannounced = [y for y in before if not re.search(
            r"\\(?:eqref|autoref|[cC]ref|ref)\{", re.split(r"\n[ \t]*\n", texts[y[0]][y[1]:])[0]
            + re.split(r"\n[ \t]*\n", texts[y[0]][:y[1]])[-1])]
        if ("order", c) in findings and not before:
            wrong.append(f"{c}: «order» finding without any earlier use")
        if ("order", c) not in findings | excepted and unannounced:
            wrong.append(f"{c}: used before it is introduced, and the certificate does not say so")
        after = [y for y in prose if ap.index(y) > x["introduced"] and paragraphs(q, y)]
        if ("not-reused", c) in findings and after:
            wrong.append(f"{c}: «not-reused» finding, but it is used again")
        if ("not-reused", c) not in findings | excepted and not after:
            wrong.append(f"{c}: not used again, and the certificate does not say so")
    # Claims: the quote is literal, the path goes step by step to some evidence, and nothing unsupported has \\cite.
    sents = cert.get("sentences", [])
    for k, x in enumerate(sents):
        t, where = texts[x["file"]], f"{x['file']}:{x['start']}"
        if t[x["start"]:x["end"]] != x["quote"]:
            wrong.append(f"the sentence at {where} is not the one in the certificate")
        for _, _, s, a, b in x["support"]:
            if t[a:b] != s:
                wrong.append(f"the evidence of {where} is not where it says")
        undecided_ones = re.sub(r"(?m)(?<!\\)%.*$", "", x["quote"])
        if x["state"] == "supported":
            c = x["path"]
            if not c or c[0] != k or not any(f == "strong" and s for f, _, s, *_ in sents[c[-1]]["support"]) \
                    or any(j not in [d[0] for d in sents[i]["inherits"]] for i, j in zip(c, c[1:])):
                wrong.append(f"the path of {where} does not lead to any evidence")
        elif "\\cite" in undecided_ones:
            wrong.append(f"{where} has a citation, and the certificate says it is not supported")
        elif any(sents[j]["state"] == "supported" for j, _ in x["inherits"]):
            wrong.append(f"{where} inherits from something supported, and the certificate does not say so")
    # What each one depends on: remove the evidence, walk again, and exactly those have to fall.
    def holds_without(x, p):
        i = order[x["file"]]
        for f, q, s, a, _ in x["support"]:
            m = re.match(r"\\\w+(?:\[[^\]]*\])?\{([^{}]*)\}", s)
            with_ = m and (q == "citation" or "ref" in m[0])
            if f == "strong" and p not in ([k.strip() for k in m[1].split(",")] if with_ else [" ".join(s.split()) if not m and q in ("citation", "table", "figure") else f"{i}:{a}"]):
                return True
            if f == "strong" and with_ and len({k.strip() for k in m[1].split(",")}) > 1:
                return True
        return False
    order = {n: i for i, n in enumerate(texts)}
    children: dict = {}
    for k, x in enumerate(sents):
        for j, _ in x["inherits"]:
            children.setdefault(j, []).append(k)
    for p, ks in cert.get("sole_support", {}).items():
        queue = [k for k, x in enumerate(sents) if holds_without(x, p)]
        alive = set(queue)
        while queue:
            for k in children.get(queue.pop(), []):
                if k not in alive:
                    alive.add(k)
                    queue.append(k)
        if ks != [k for k, x in enumerate(sents) if x["kind"] == "claim" and x["state"] == "supported" and k not in alive]:
            wrong.append(f"what falls without «{p}» is not what the certificate says")
    return wrong, others


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: verify document.toml certificate.json", file=sys.stderr)
        return 2
    d = Path(sys.argv[1])
    conf = tomllib.loads(d.read_text(encoding="utf-8"))
    texts, skipped = {}, {}
    for n in conf["files"]:
        short_name = "/".join(Path(n).parts[-2:])
        p = d.parent / "woven" / short_name if "woven" in conf else d.parent / n
        texts[short_name] = p.read_bytes().decode("utf-8").replace("\r\n", "\n")
    for x in conf.get("skip", []):
        skipped.setdefault(x["file"], []).append((x["from"], x["to"]))
    wrong, others = review_certificate(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")), texts, skipped)
    for m in wrong:
        print("WRONG ", m)
    print(f"{'DOES NOT MATCH' if wrong else 'MATCHES'}; {others} matches outside the text (code, labels or symbols)")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
