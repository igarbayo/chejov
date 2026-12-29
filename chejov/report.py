"""The report as an HTML page: what is wrong, where, why, and what was read."""
import re
from collections import Counter
from html import escape as e

from .messages import DUDA, REGLAS, codigo

CSS = """:root{color-scheme:light dark;--f:light-dark(#fff,#17181a);--t:light-dark(#1b1d20,#e8e9eb);--s:light-dark(#5c636b,#a0a7af);
--l:light-dark(#d9dce0,#363a3f);--m:light-dark(#ffe58a,#6a5510);--e:light-dark(#b3261e,#ff9d94)}
body{margin:0 auto;max-width:860px;padding:32px 20px 80px;background:var(--f);color:var(--t);font:16px/1.55 system-ui,sans-serif;overflow-wrap:anywhere}
h1{font-size:28px;margin:0 0 8px}h2{font-size:21px;margin:44px 0 4px}h3{font-size:17px;margin:24px 0 4px}p{margin:4px 0 10px}
.g,small{color:var(--s)}.mal{color:var(--e);font-weight:600}blockquote{margin:6px 0;padding:0 0 0 12px;border-left:2px solid var(--l)}
blockquote small{display:block}mark{background:var(--m);color:inherit;border-radius:2px}a{color:inherit}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:5px 10px 5px 0;border-bottom:1px solid var(--l);vertical-align:top}
svg{color:var(--s)}svg .u{stroke:currentColor;stroke-width:1.5}svg .r{stroke:var(--l)}svg circle{fill:var(--e)}summary.c{color:inherit}td p{color:var(--s);margin:2px 0}
th{white-space:nowrap}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}summary{cursor:pointer;color:var(--s)}"""
MAX = 6  # citas a la vista; las demás, plegadas


def limpia(s: str) -> str:
    s = re.sub(r"(?m)(?<!\\)%.*$", "", s)
    s = re.sub(r"\\(?:label|includegraphics)(?:\[[^\]]*\])?\{[^{}]*\}|\\(?:begin|end)\{[^{}]*\}(?:\[[^\]]*\])?|\\(?:item|centering|hline)\b", "", s)
    s = re.sub(r"\\(?:emph|textbf|textit|texttt)\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\(?:emph|textbf|textit|texttt)\{$", "", re.sub(r"^\}", "", s))
    s = re.sub(r"\\caption(?:\[[^\]]*\])?\{", "", s).replace("\\,\\%", " %").replace("\\%", "%")
    s = re.sub(r"\\(?:eq)?ref\{[^{}]*\}", "(ref.)", s)
    return re.sub(r"\s+", " ", s.replace("~", " ").replace("{,}", ","))


def cita(doc, x) -> str:
    i, a, b = x
    f = doc.fs[i]
    u, v = f.tramo(f.oraciones, a)
    antes, tras = limpia(f.tex[u:a]), limpia(f.tex[b:max(b, v)])
    antes = "… " + antes[-220:] if len(antes) > 220 else antes
    tras = tras[:220] + " …" if len(tras) > 220 else tras
    z = f.zona(a)
    return (f"<blockquote>{e(antes)}<mark>{e(f.tex[a:b])}</mark>{e(tras)}"
            f"<small>{e(doc.donde(i, a))}{'' if z == 'text' else ', ' + z}</small></blockquote>")


def citas(doc, xs) -> str:
    c = [cita(doc, x) for x in xs]
    resto = f"<details><summary>Show {len(c) - MAX} more</summary>{''.join(c[MAX:])}</details>" if len(c) > MAX else ""
    return "".join(c[:MAX]) + resto


def tira(doc, xs, k) -> str:
    """The path at a glance: marks at their position in the document."""
    largo = [0]
    for f in doc.fs:
        largo.append(largo[-1] + len(f.tex))
    en = lambda x: round((largo[x[0]] + x[1]) / (largo[-1] or 1) * 236 + 2, 1)
    usos = "".join(f"M{p} 5v8" for p in sorted({en(x) for j, x in enumerate(xs) if j != k}))
    rayas = "".join(f"M{en((i, 0))} 0v18" for i in range(1, len(doc.fs)))
    return (f"<svg viewBox='0 0 240 18' width=240 height=18 role=img aria-label='path'><path d='{rayas}' class=r />"
            f"<path d='{usos}' class=u /><circle cx={en(xs[k])} cy=9 r=4 /></svg>")


def recorrido(doc, r, ap, c) -> str:
    """What introduces it, where it goes through and where it ends."""
    x = r["concepts"][c]
    q = ap[c][x["introduced"]]
    f = doc.fs[q[0]]
    a, b = f.tramo(f.parrafos, q[1])
    con = [d for d in ap if d != c and any(y[0] == q[0] and a <= y[1] < b for y in ap[d])]
    por = Counter(doc.fs[y[0]].nombre for y in ap[c])
    camino = r["paths"].get(c)
    dice = [f"Introduced at {e(doc.donde(*q[:2]))}{'' if x['confirmed'] else ' (proposed by the program: ' + e('; '.join(x['evidence'])) + ')'}.",
            "Appears in: " + ", ".join(f"{e(n)} ({k})" for n, k in por.items()) + f". Last time: {e(doc.donde(*ap[c][-1][:2]))}."]
    if con:
        dice.append("Introduced in the same paragraph as: " + e(", ".join(con[:12])) + (" …" if len(con) > 12 else "") + ".")
    if camino:
        dice.append("Leads to the root: " + (e(" → ".join(camino)) if len(camino) > 1 else "used in it") + ".")
    return "".join(f"<p>{d}</p>" for d in dice)


def afirmacion(doc, ind, x) -> str:
    dice = []
    if x["loose"]:
        dice.append("number typed by hand that is not in any table or figure: " + ", ".join(limpia(s) for s in x["loose"]))
    dice += [q for _, q, *_ in x["support"]]
    return (f"<blockquote>{e(limpia(x['quote']))}<small>{e(doc.donde(ind[x['file']], x['start']))} · {e(', '.join(x['types']))}"
            f"{' · ' + e('; '.join(dice)) if dice else ''}</small></blockquote>")


def informe(doc, d: dict, r: dict, nota: str = "") -> str:
    ind = {f.nombre: i for i, f in enumerate(doc.fs)}
    ap = {c: [(ind[n], a, b) for n, a, b, _ in x["occurrences"]] for c, x in r["concepts"].items()}
    fallos = r["findings"]
    sin = [f for f in fallos if f["rule"] == "undecided"]
    bloquean = [f for f in fallos if f["level"] == "block"]
    afirma = Counter(x["state"] for x in r["sentences"] if x["kind"] == "claim")
    malos = {f["concept"] for f in fallos}
    bien = [c for c in ap if c not in malos]
    por_confirmar = sum(not x["confirmed"] for x in r["concepts"].values())
    o = ["<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'>"
         f"<title>Review report</title><style>{CSS}</style><h1>Review report</h1>"]
    if nota:
        o.append(f"<p class=mal>{e(nota)}</p>")
    if sin:
        o.append(f"<p class=mal>Incomplete: {len(sin)} words or symbols are not classified. Whatever is not classified has not been checked.</p>")
    o.append(f"<p>{len(ap)} concepts checked: {len(bien)} fine and {len(ap) - len(bien)} with something to look at. "
             f"{len(bloquean) - len(sin)} errors and {len(fallos) - len(bloquean)} warnings.</p>")
    if afirma:
        o.append(f"<p>{sum(afirma.values())} claims: {afirma['supported']} lead to some evidence, {afirma['weak']} have weak support "
                 f"and {afirma['unsupported']} have nothing behind them.</p>")
    if por_confirmar:
        o.append(f"<p>For {por_confirmar} concepts, the place where they are introduced is proposed by the program and nobody has confirmed it.</p>")
    orden = [*REGLAS, *sorted({f["rule"] for f in fallos} - set(REGLAS))]
    grupos = [(g, [f for f in fallos if f["rule"] == g]) for g in orden]
    grupos = sorted([g for g in grupos if g[1]], key=lambda g: (g[1][0]["level"] != "block", orden.index(g[0])))
    o.append("<ul>" + "".join(f"<li><a href='#{e(g)}'>{codigo(g)}: {e(REGLAS.get(g, ('', 'Rule ' + g))[1])}</a>: {len(fs)}"
                              f"{' (blocks)' if fs[0]['level'] == 'block' else ''}</li>" for g, fs in grupos) + "</ul>")
    propias = {g["id"]: g for g in doc.conf.get("rule", [])}
    for g, fs in grupos:
        titulo, que = REGLAS.get(g, ("", f"Rule {g}", ""))[1:]
        if g in propias:
            que = f"What is introduced in {', '.join(propias[g]['introduced_in'])} has to be used in {', '.join(propias[g]['used_in'])}."
        o.append(f"<h2 id='{e(g)}'>{e(titulo)} ({len(fs)}) <small>{codigo(g)}</small></h2><p class=g>{e(que)}</p>")
        if g == "undecided":
            o.append("<p>" + ", ".join(f"{e(f['concept'])} <small>({e(f['places'][0])})</small>" for f in fs) + "</p>")
            continue
        if g == "not-introduced":
            x = r["candidates"]
            fs = sorted(fs, key=lambda f: (-x[f["concept"]]["weight"], f["concept"]))
            filas = [f"<tr><td>{e(f['concept'])}<td class=n>{len(f['places'])}<td>{e(f['places'][0])}<td>{e('; '.join(x[f['concept']]['evidence']))}" for f in fs]
            cab = "<table><tr><th>Expression<th class=n>Uses<th>First time<th>Why it looks like a concept"
            o.append(cab + "".join(filas[:40]) + "</table>")
            if filas[40:]:
                o.append(f"<details><summary>Show {len(filas) - 40} more</summary>{cab}{''.join(filas[40:])}</table></details>")
            continue
        if g in ("unsupported", "weak-support"):
            os = [r["sentences"][f["sentence"]] for f in fs]
            peso = lambda x: (-bool(x["loose"]), -len([t for t in x["types"] if t != "fact"]))
            fila = lambda x: afirmacion(doc, ind, x)
            o.append("<p class=g>First, the ones that give a number with no source and the ones that claim the most.</p>")
            xs = [fila(x) for x in sorted(os, key=peso)]
            ver = 25 if g == "unsupported" else 8
            o.append("".join(xs[:ver]) + (f"<details><summary>Show {len(xs) - ver} more</summary>{''.join(xs[ver:])}</details>" if xs[ver:] else ""))
            continue
        if g == DUDA:
            fila = lambda f: (x := r["sentences"][f["sentence"]]) and (f"<blockquote>{e(limpia(x['quote']))}<small>{e(doc.donde(ind[x['file']], x['start']))} · "
                                                                     f"{e(f['text'])} ({f['confidence']:.0%} sure)</small></blockquote>")
            o += map(fila, sorted(fs, key=lambda f: -f["confidence"]))
            continue
        for f in sorted(fs, key=lambda f: (f["level"] != "block", f["concept"][0] == "$")):
            c = f["concept"]
            o.append(f"<h3>{e(c)}</h3>")
            if c not in ap:
                o.append(f"<p>{e(f['text'])}</p>")
                continue
            x = ap[c][r["concepts"][c]["introduced"]]
            if g == "order":
                o.append(f"<p>Introduced at {e(doc.donde(*x[:2]))}, but it appears {len(f['uses'])} "
                         f"{'time' if len(f['uses']) == 1 else 'times'} before:</p>" + citas(doc, [ap[c][k] for k in f["uses"]])
                         + "<p>It is introduced here:</p>" + cita(doc, x))
            else:
                o.append(cita(doc, x))
    o.append(f"<h2>All the concepts ({len(ap)})</h2><p class=g>Each line is the text from beginning to end: the dot is where the concept is introduced and each mark, a use. The light lines separate the files. Click on a concept to see its path.</p>"
             "<table><tr><th>Concept<th>Path<th class=n>Uses<th>State")
    for c in sorted(ap, key=lambda c: ap[c][r["concepts"][c]["introduced"]]):
        x = r["concepts"][c]
        q = sorted({f["rule"] for f in fallos if f["concept"] == c})
        o.append(f"<tr><td><details><summary class=c>{e(' = '.join(x['forms']))}</summary>{recorrido(doc, r, ap, c)}</details>"
                 f"<td>{tira(doc, ap[c], x['introduced'])}<td class=n>{len(ap[c])}<td>{', '.join(f'<a href=#{e(g)}>{codigo(g)}</a>' for g in q) or 'fine'}")
    buenas = [x for x in r["sentences"] if x["kind"] == "claim" and x["state"] == "supported"]
    if buenas:
        o.append(f"</table><h2>Claims with evidence ({len(buenas)})</h2><p class=g>With the path to the evidence.</p><details><summary>Show the list</summary>")
        for x in buenas:
            pasos = []
            for k, j in zip(x["path"], x["path"][1:]):
                pasos.append(next(q for i, q in r["sentences"][k]["inherits"] if i == j) + " → «" + limpia(r["sentences"][j]["quote"])[:90] + "…»")
            fin = next(q + (f" {t}" if t.startswith("\\") else "") for f, q, t, *_ in r["sentences"][x["path"][-1]]["support"] if f == "strong")
            o.append(f"<blockquote>{e(limpia(x['quote']))}<small>{e(doc.donde(ind[x['file']], x['start']))} · {e(' → '.join([*pasos, fin]))}</small></blockquote>")
        o.append("</details><table>")
    if solas := [(p, ks) for p, ks in r["sole_support"].items() if len(ks) > 1]:
        fila = lambda k: (x := r["sentences"][k]) and f"<li>{e(limpia(x['quote'])[:160])} <small>{e(doc.donde(ind[x['file']], x['start']))}</small>"
        o.append(f"</table><h2>What everything depends on</h2><p class=g>{sum(map(len, r['sole_support'].values()))} of the {len(buenas)} claims with evidence have "
                 "only one piece of it. If it does not hold, these are left with nothing.</p>")
        for p, ks in solas:
            o.append(f"<details><summary><b>{e(p)}</b>: {len(ks)} claims</summary><ul>{''.join(map(fila, ks))}</ul></details>")
        o.append("<table>")
    otras = Counter(x["kind"] for x in r["sentences"] if x["kind"] != "claim")
    if otras:
        o.append(f"</table><p class=g>Sentences not counted as claims: {e(', '.join(f'{k} {v}' for k, v in otras.most_common()))}.</p><table>")
    if r.get("rest"):
        o.append(f"</table><h2>What was not taken as a concept ({len(r['rest'])})</h2><p class=g>Words that nobody introduces and that are not "
                 "specific to this text, from more to less specific. If something is missing above, it is here.</p><details><summary>Show the list</summary><p>"
                 + ", ".join(e(t) for t, _ in r["rest"]) + "</p></details><table>")
    o.append("</table><h2>What was read</h2><table><tr><th>File<th class=n>Words<th class=n>Symbols<th>Where")
    for f in doc.fs:
        z = Counter(f.zona(t.pos) for t in f.tokens)
        o.append(f"<tr><td>{e(f.nombre)}<td class=n>{len(f.tokens)}<td class=n>{sum(p.simbolo for ps in f.formulas for p in ps)}"
                 f"<td>{e(', '.join(f'{k} {v}' for k, v in sorted(z.items(), key=lambda y: (-y[1], y[0]))))}")
    o.append("</table><h3>What was not read</h3><ul>")
    for f in doc.fs:
        o += [f"<li>{e(f.nombre)}, lines {f.linea(a)} to {f.linea(b)}: {e(m)}</li>" for a, b, m in f.fuera]
    t = sum((f.tapado for f in doc.fs), Counter())
    no = [(k, t[k]) for k in ("comments", "preamble", "bibliography", "drawing commands", "\\rinline") if t[k]]
    o.append("<li>" + e(", ".join(f"{k} ({v})" for k, v in no)) + "</li><li>Internal names of labels, citations and files, which are not visible in the PDF</li></ul>")
    if doc.conf.get("exception"):
        o.append("<h2>Accepted exceptions</h2><ul>" + "".join(
            f"<li>{e(x['concept'])}, rule {e(x['rule'])}: {e(x['reason'])}</li>" for x in doc.conf["exception"]) + "</ul>")
    o.append("<h2>What this report cannot know</h2><ul><li>Whether the introduction explains the concept well.</li>"
             "<li>Whether the evidence really proves the claim.</li>"
             "<li>Whether the same symbol means two things in different places.</li><li>A synonym that is not in the list.</li>"
             "<li>Whether a concept really depends on another: it assumes so when they share a paragraph.</li></ul>")
    return "\n".join(o) + "</html>\n"
