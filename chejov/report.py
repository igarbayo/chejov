"""The report as an HTML page: what is wrong, where, why, and what was read."""
import re
from collections import Counter
from html import escape as e

from .messages import DOUBTFUL, RULES, code

CSS = """:root{color-scheme:light dark;--f:light-dark(#fff,#17181a);--t:light-dark(#1b1d20,#e8e9eb);--s:light-dark(#5c636b,#a0a7af);
--l:light-dark(#d9dce0,#363a3f);--m:light-dark(#ffe58a,#6a5510);--e:light-dark(#b3261e,#ff9d94)}
body{margin:0 auto;max-width:860px;padding:32px 20px 80px;background:var(--f);color:var(--t);font:16px/1.55 system-ui,sans-serif;overflow-wrap:anywhere}
h1{font-size:28px;margin:0 0 8px}h2{font-size:21px;margin:44px 0 4px}h3{font-size:17px;margin:24px 0 4px}p{margin:4px 0 10px}
.g,small{color:var(--s)}.mal{color:var(--e);font-weight:600}blockquote{margin:6px 0;padding:0 0 0 12px;border-left:2px solid var(--l)}
blockquote small{display:block}mark{background:var(--m);color:inherit;border-radius:2px}a{color:inherit}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:5px 10px 5px 0;border-bottom:1px solid var(--l);vertical-align:top}
svg{color:var(--s)}svg .u{stroke:currentColor;stroke-width:1.5}svg .r{stroke:var(--l)}svg circle{fill:var(--e)}summary.c{color:inherit}td p{color:var(--s);margin:2px 0}
th{white-space:nowrap}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}summary{cursor:pointer;color:var(--s)}"""
MAX = 6  # visible quotes; the rest are folded


def clean(s: str) -> str:
    """The quote without the LaTeX commands that get in the way."""
    s = re.sub(r"(?m)(?<!\\)%.*$", "", s)
    s = re.sub(r"\\(?:label|includegraphics)(?:\[[^\]]*\])?\{[^{}]*\}|\\(?:begin|end)\{[^{}]*\}(?:\[[^\]]*\])?|\\(?:item|centering|hline)\b", "", s)
    s = re.sub(r"\\(?:emph|textbf|textit|texttt)\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\(?:emph|textbf|textit|texttt)\{$", "", re.sub(r"^\}", "", s))
    s = re.sub(r"\\caption(?:\[[^\]]*\])?\{", "", s).replace("\\,\\%", " %").replace("\\%", "%")
    s = re.sub(r"\\(?:eq)?ref\{[^{}]*\}", "(ref.)", s)
    return re.sub(r"\s+", " ", s.replace("~", " ").replace("{,}", ","))


def quote(doc, x) -> str:
    """An occurrence inside its sentence, with its place."""
    i, a, b = x
    f = doc.fs[i]
    u, v = f.span(f.sentences, a)
    before, following = clean(f.tex[u:a]), clean(f.tex[b:max(b, v)])
    before = "… " + before[-220:] if len(before) > 220 else before
    following = following[:220] + " …" if len(following) > 220 else following
    z = f.zone(a)
    return (f"<blockquote>{e(before)}<mark>{e(f.tex[a:b])}</mark>{e(following)}"
            f"<small>{e(doc.where(i, a))}{'' if z == 'text' else ', ' + z}</small></blockquote>")


def quotes(doc, xs) -> str:
    """Several quotes; past the first ones, folded."""
    c = [quote(doc, x) for x in xs]
    rest = f"<details><summary>Show {len(c) - MAX} more</summary>{''.join(c[MAX:])}</details>" if len(c) > MAX else ""
    return "".join(c[:MAX]) + rest


def path_chart(doc, xs, k) -> str:
    """The path at a glance: marks at their position in the document."""
    length = [0]
    for f in doc.fs:
        length.append(length[-1] + len(f.tex))
    within = lambda x: round((length[x[0]] + x[1]) / (length[-1] or 1) * 236 + 2, 1)
    uses = "".join(f"M{p} 5v8" for p in sorted({within(x) for j, x in enumerate(xs) if j != k}))
    separators = "".join(f"M{within((i, 0))} 0v18" for i in range(1, len(doc.fs)))
    return (f"<svg viewBox='0 0 240 18' width=240 height=18 role=img aria-label='path'><path d='{separators}' class=r />"
            f"<path d='{uses}' class=u /><circle cx={within(xs[k])} cy=9 r=4 /></svg>")


def concept_path(doc, r, ap, c) -> str:
    """What introduces it, where it goes through and where it ends."""
    x = r["concepts"][c]
    q = ap[c][x["introduced"]]
    f = doc.fs[q[0]]
    a, b = f.span(f.paragraphs, q[1])
    with_ = [d for d in ap if d != c and any(y[0] == q[0] and a <= y[1] < b for y in ap[d])]
    reason_text = Counter(doc.fs[y[0]].name for y in ap[c])
    path = r["paths"].get(c)
    says = [f"Introduced at {e(doc.where(*q[:2]))}{'' if x['confirmed'] else ' (proposed by the program: ' + e('; '.join(x['evidence'])) + ')'}.",
            "Appears in: " + ", ".join(f"{e(n)} ({k})" for n, k in reason_text.items()) + f". Last time: {e(doc.where(*ap[c][-1][:2]))}."]
    if with_:
        says.append("Introduced in the same paragraph as: " + e(", ".join(with_[:12])) + (" …" if len(with_) > 12 else "") + ".")
    if path:
        says.append("Leads to the root: " + (e(" → ".join(path)) if len(path) > 1 else "used in it") + ".")
    return "".join(f"<p>{d}</p>" for d in says)


def claim_quote(doc, index_of, x) -> str:
    """A claim with its place, its types and its support."""
    says = []
    if x["loose"]:
        says.append("number typed by hand that is not in any table or figure: " + ", ".join(clean(s) for s in x["loose"]))
    says += [q for _, q, *_ in x["support"]]
    return (f"<blockquote>{e(clean(x['quote']))}<small>{e(doc.where(index_of[x['file']], x['start']))} · {e(', '.join(x['types']))}"
            f"{' · ' + e('; '.join(says)) if says else ''}</small></blockquote>")


def report(doc, d: dict, r: dict, note: str = "") -> str:
    """The whole page. Each block of the function is a section, in the order they are read."""
    index_of = {f.name: i for i, f in enumerate(doc.fs)}
    ap = {c: [(index_of[n], a, b) for n, a, b, _ in x["occurrences"]] for c, x in r["concepts"].items()}
    findings = r["findings"]
    undecided_ones = [f for f in findings if f["rule"] == "undecided"]
    blocking = [f for f in findings if f["level"] == "block"]
    claims = Counter(x["state"] for x in r["sentences"] if x["kind"] == "claim")
    with_findings = {f["concept"] for f in findings}
    fine = [c for c in ap if c not in with_findings]
    unconfirmed = sum(not x["confirmed"] for x in r["concepts"].values())
    o = ["<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'>"
         f"<title>Review report</title><style>{CSS}</style><h1>Review report</h1>"]
    if note:
        o.append(f"<p class=mal>{e(note)}</p>")
    if undecided_ones:
        o.append(f"<p class=mal>Incomplete: {len(undecided_ones)} words or symbols are not classified. Whatever is not classified has not been checked.</p>")
    o.append(f"<p>{len(ap)} concepts checked: {len(fine)} fine and {len(ap) - len(fine)} with something to look at. "
             f"{len(blocking) - len(undecided_ones)} errors and {len(findings) - len(blocking)} warnings.</p>")
    if claims:
        o.append(f"<p>{sum(claims.values())} claims: {claims['supported']} lead to some evidence, {claims['weak']} have weak support "
                 f"and {claims['unsupported']} have nothing behind them.</p>")
    if unconfirmed:
        o.append(f"<p>For {unconfirmed} concepts, the place where they are introduced is proposed by the program and nobody has confirmed it.</p>")
    order = [*RULES, *sorted({f["rule"] for f in findings} - set(RULES))]
    groups = [(g, [f for f in findings if f["rule"] == g]) for g in order]
    groups = sorted([g for g in groups if g[1]], key=lambda g: (g[1][0]["level"] != "block", order.index(g[0])))
    o.append("<ul>" + "".join(f"<li><a href='#{e(g)}'>{code(g)}: {e(RULES.get(g, ('', 'Rule ' + g))[1])}</a>: {len(fs)}"
                              f"{' (blocks)' if fs[0]['level'] == 'block' else ''}</li>" for g, fs in groups) + "</ul>")
    custom_rules = {g["id"]: g for g in doc.conf.get("rule", [])}
    for g, fs in groups:
        heading, what = RULES.get(g, ("", f"Rule {g}", ""))[1:]
        if g in custom_rules:
            what = f"What is introduced in {', '.join(custom_rules[g]['introduced_in'])} has to be used in {', '.join(custom_rules[g]['used_in'])}."
        o.append(f"<h2 id='{e(g)}'>{e(heading)} ({len(fs)}) <small>{code(g)}</small></h2><p class=g>{e(what)}</p>")
        if g == "undecided":
            o.append("<p>" + ", ".join(f"{e(f['concept'])} <small>({e(f['places'][0])})</small>" for f in fs) + "</p>")
            continue
        if g == "not-introduced":
            x = r["candidates"]
            fs = sorted(fs, key=lambda f: (-x[f["concept"]]["weight"], f["concept"]))
            rows = [f"<tr><td>{e(f['concept'])}<td class=n>{len(f['places'])}<td>{e(f['places'][0])}<td>{e('; '.join(x[f['concept']]['evidence']))}" for f in fs]
            head = "<table><tr><th>Expression<th class=n>Uses<th>First time<th>Why it looks like a concept"
            o.append(head + "".join(rows[:40]) + "</table>")
            if rows[40:]:
                o.append(f"<details><summary>Show {len(rows) - 40} more</summary>{head}{''.join(rows[40:])}</table></details>")
            continue
        if g in ("unsupported", "weak-support"):
            sents = [r["sentences"][f["sentence"]] for f in fs]
            weight = lambda x: (-bool(x["loose"]), -len([t for t in x["types"] if t != "fact"]))
            row = lambda x: claim_quote(doc, index_of, x)
            o.append("<p class=g>First, the ones that give a number with no source and the ones that claim the most.</p>")
            xs = [row(x) for x in sorted(sents, key=weight)]
            shown = 25 if g == "unsupported" else 8
            o.append("".join(xs[:shown]) + (f"<details><summary>Show {len(xs) - shown} more</summary>{''.join(xs[shown:])}</details>" if xs[shown:] else ""))
            continue
        if g == DOUBTFUL:
            row = lambda f: (x := r["sentences"][f["sentence"]]) and (f"<blockquote>{e(clean(x['quote']))}<small>{e(doc.where(index_of[x['file']], x['start']))} · "
                                                                     f"{e(f['text'])} ({f['confidence']:.0%} sure)</small></blockquote>")
            o += map(row, sorted(fs, key=lambda f: -f["confidence"]))
            continue
        for f in sorted(fs, key=lambda f: (f["level"] != "block", f["concept"][0] == "$")):
            c = f["concept"]
            o.append(f"<h3>{e(c)}</h3>")
            if c not in ap:
                o.append(f"<p>{e(f['text'])}</p>")
                continue
            x = ap[c][r["concepts"][c]["introduced"]]
            if g == "order":
                o.append(f"<p>Introduced at {e(doc.where(*x[:2]))}, but it appears {len(f['uses'])} "
                         f"{'time' if len(f['uses']) == 1 else 'times'} before:</p>" + quotes(doc, [ap[c][k] for k in f["uses"]])
                         + "<p>It is introduced here:</p>" + quote(doc, x))
            else:
                o.append(quote(doc, x))
    o.append(f"<h2>All the concepts ({len(ap)})</h2><p class=g>Each line is the text from beginning to end: the dot is where the concept is introduced and each mark, a use. The light lines separate the files. Click on a concept to see its path.</p>"
             "<table><tr><th>Concept<th>Path<th class=n>Uses<th>State")
    for c in sorted(ap, key=lambda c: ap[c][r["concepts"][c]["introduced"]]):
        x = r["concepts"][c]
        q = sorted({f["rule"] for f in findings if f["concept"] == c})
        o.append(f"<tr><td><details><summary class=c>{e(' = '.join(x['forms']))}</summary>{concept_path(doc, r, ap, c)}</details>"
                 f"<td>{path_chart(doc, ap[c], x['introduced'])}<td class=n>{len(ap[c])}<td>{', '.join(f'<a href=#{e(g)}>{code(g)}</a>' for g in q) or 'fine'}")
    supported_ones = [x for x in r["sentences"] if x["kind"] == "claim" and x["state"] == "supported"]
    if supported_ones:
        o.append(f"</table><h2>Claims with evidence ({len(supported_ones)})</h2><p class=g>With the path to the evidence.</p><details><summary>Show the list</summary>")
        for x in supported_ones:
            steps = []
            for k, j in zip(x["path"], x["path"][1:]):
                steps.append(next(q for i, q in r["sentences"][k]["inherits"] if i == j) + " → «" + clean(r["sentences"][j]["quote"])[:90] + "…»")
            end = next(q + (f" {t}" if t.startswith("\\") else "") for f, q, t, *_ in r["sentences"][x["path"][-1]]["support"] if f == "strong")
            o.append(f"<blockquote>{e(clean(x['quote']))}<small>{e(doc.where(index_of[x['file']], x['start']))} · {e(' → '.join([*steps, end]))}</small></blockquote>")
        o.append("</details><table>")
    if sole := [(p, ks) for p, ks in r["sole_support"].items() if len(ks) > 1]:
        row = lambda k: (x := r["sentences"][k]) and f"<li>{e(clean(x['quote'])[:160])} <small>{e(doc.where(index_of[x['file']], x['start']))}</small>"
        o.append(f"</table><h2>What everything depends on</h2><p class=g>{sum(map(len, r['sole_support'].values()))} of the {len(supported_ones)} claims with evidence have "
                 "only one piece of it. If it does not hold, these are left with nothing.</p>")
        for p, ks in sole:
            o.append(f"<details><summary><b>{e(p)}</b>: {len(ks)} claims</summary><ul>{''.join(map(row, ks))}</ul></details>")
        o.append("<table>")
    others = Counter(x["kind"] for x in r["sentences"] if x["kind"] != "claim")
    if others:
        o.append(f"</table><p class=g>Sentences not counted as claims: {e(', '.join(f'{k} {v}' for k, v in others.most_common()))}.</p><table>")
    if r.get("rest"):
        o.append(f"</table><h2>What was not taken as a concept ({len(r['rest'])})</h2><p class=g>Words that nobody introduces and that are not "
                 "specific to this text, from more to less specific. If something is missing above, it is here.</p><details><summary>Show the list</summary><p>"
                 + ", ".join(e(t) for t, _ in r["rest"]) + "</p></details><table>")
    o.append("</table><h2>What was read</h2><table><tr><th>File<th class=n>Words<th class=n>Symbols<th>Where")
    for f in doc.fs:
        z = Counter(f.zone(t.pos) for t in f.tokens)
        o.append(f"<tr><td>{e(f.name)}<td class=n>{len(f.tokens)}<td class=n>{sum(p.is_symbol for ps in f.formulas for p in ps)}"
                 f"<td>{e(', '.join(f'{k} {v}' for k, v in sorted(z.items(), key=lambda y: (-y[1], y[0]))))}")
    o.append("</table><h3>What was not read</h3><ul>")
    for f in doc.fs:
        o += [f"<li>{e(f.name)}, lines {f.line(a)} to {f.line(b)}: {e(m)}</li>" for a, b, m in f.skipped]
    t = sum((f.hidden for f in doc.fs), Counter())
    no = [(k, t[k]) for k in ("comments", "preamble", "bibliography", "drawing commands", "\\rinline") if t[k]]
    if no:
        o.append("<li>" + e(", ".join(f"{k} ({v})" for k, v in no)) + "</li>")
    o.append("<li>Internal names of labels, citations and files, which are not visible in the PDF</li></ul>")
    if doc.conf.get("exception"):
        o.append("<h2>Accepted exceptions</h2><ul>" + "".join(
            f"<li>{e(x['concept'])}, rule {e(x['rule'])}: {e(x['reason'])}</li>" for x in doc.conf["exception"]) + "</ul>")
    o.append("<h2>What this report cannot know</h2><ul><li>Whether the introduction explains the concept well.</li>"
             "<li>Whether the evidence really proves the claim.</li>"
             "<li>Whether the same symbol means two things in different places.</li><li>A synonym that is not in the list.</li>"
             "<li>Whether a concept really depends on another: it assumes so when they share a paragraph.</li></ul>")
    return "\n".join(o) + "</html>\n"
