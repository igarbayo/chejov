"""Informe de la revisión en una página HTML: qué está mal, dónde, por qué y qué se ha leído."""
import re
from collections import Counter
from html import escape as e

from .mensajes import DUDA, REGLAS, codigo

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
            f"<small>{e(doc.donde(i, a))}{'' if z == 'texto' else ', ' + z}</small></blockquote>")


def citas(doc, xs) -> str:
    c = [cita(doc, x) for x in xs]
    resto = f"<details><summary>Ver {len(c) - MAX} más</summary>{''.join(c[MAX:])}</details>" if len(c) > MAX else ""
    return "".join(c[:MAX]) + resto


def tira(doc, xs, k) -> str:
    """El recorrido de un vistazo: marcas en su posición dentro del documento."""
    largo = [0]
    for f in doc.fs:
        largo.append(largo[-1] + len(f.tex))
    en = lambda x: round((largo[x[0]] + x[1]) / (largo[-1] or 1) * 236 + 2, 1)
    usos = "".join(f"M{p} 5v8" for p in sorted({en(x) for j, x in enumerate(xs) if j != k}))
    rayas = "".join(f"M{en((i, 0))} 0v18" for i in range(1, len(doc.fs)))
    return (f"<svg viewBox='0 0 240 18' width=240 height=18 role=img aria-label='recorrido'><path d='{rayas}' class=r />"
            f"<path d='{usos}' class=u /><circle cx={en(xs[k])} cy=9 r=4 /></svg>")


def recorrido(doc, r, ap, c) -> str:
    """Con qué se presenta, por dónde pasa y a dónde llega."""
    x = r["conceptos"][c]
    q = ap[c][x["presentado"]]
    f = doc.fs[q[0]]
    a, b = f.tramo(f.parrafos, q[1])
    con = [d for d in ap if d != c and any(y[0] == q[0] and a <= y[1] < b for y in ap[d])]
    por = Counter(doc.fs[y[0]].nombre for y in ap[c])
    camino = r["caminos"].get(c)
    dice = [f"Se presenta en {e(doc.donde(*q[:2]))}{'' if x['confirmado'] else ' (lo propone el programa: ' + e('; '.join(x['pruebas'])) + ')'}.",
            "Sale en: " + ", ".join(f"{e(n)} ({k})" for n, k in por.items()) + f". Última vez: {e(doc.donde(*ap[c][-1][:2]))}."]
    if con:
        dice.append("Comparte párrafo de presentación con: " + e(", ".join(con[:12])) + (" …" if len(con) > 12 else "") + ".")
    if camino:
        dice.append("Llega a la raíz: " + (e(" → ".join(camino)) if len(camino) > 1 else "se usa en ella") + ".")
    return "".join(f"<p>{d}</p>" for d in dice)


def afirmacion(doc, ind, x) -> str:
    dice = []
    if x["sueltas"]:
        dice.append("cifra escrita a mano que no sale en ninguna tabla ni figura: " + ", ".join(limpia(s) for s in x["sueltas"]))
    dice += [q for _, q, *_ in x["apoyos"]]
    return (f"<blockquote>{e(limpia(x['cita']))}<small>{e(doc.donde(ind[x['fichero']], x['ini']))} · {e(', '.join(x['tipos']))}"
            f"{' · ' + e('; '.join(dice)) if dice else ''}</small></blockquote>")


def informe(doc, d: dict, r: dict, nota: str = "") -> str:
    ind = {f.nombre: i for i, f in enumerate(doc.fs)}
    ap = {c: [(ind[n], a, b) for n, a, b, _ in x["apariciones"]] for c, x in r["conceptos"].items()}
    fallos = r["fallos"]
    sin = [f for f in fallos if f["regla"] == "sin-decidir"]
    bloquean = [f for f in fallos if f["nivel"] == "bloquea"]
    afirma = Counter(x["estado"] for x in r["oraciones"] if x["clase"] == "afirmación")
    malos = {f["concepto"] for f in fallos}
    bien = [c for c in ap if c not in malos]
    por_confirmar = sum(not x["confirmado"] for x in r["conceptos"].values())
    o = ["<!doctype html><html lang=es><meta charset=utf-8><meta name=viewport content='width=device-width'>"
         f"<title>Informe de revisión</title><style>{CSS}</style><h1>Informe de revisión</h1>"]
    if nota:
        o.append(f"<p class=mal>{e(nota)}</p>")
    if sin:
        o.append(f"<p class=mal>Incompleto: quedan {len(sin)} palabras o símbolos sin clasificar. Lo que falte por clasificar no se ha revisado.</p>")
    o.append(f"<p>{len(ap)} conceptos revisados: {len(bien)} bien y {len(ap) - len(bien)} con algo que mirar. "
             f"{len(bloquean) - len(sin)} fallos y {len(fallos) - len(bloquean)} avisos.</p>")
    if afirma:
        o.append(f"<p>{sum(afirma.values())} afirmaciones: {afirma['fundada']} llegan a una prueba, {afirma['débil']} tienen un apoyo flojo "
                 f"y {afirma['sin fundar']} no tienen nada detrás.</p>")
    if por_confirmar:
        o.append(f"<p>En {por_confirmar} conceptos el lugar donde se presentan lo propone el programa y nadie lo ha confirmado.</p>")
    orden = [*REGLAS, *sorted({f["regla"] for f in fallos} - set(REGLAS))]
    grupos = [(g, [f for f in fallos if f["regla"] == g]) for g in orden]
    grupos = sorted([g for g in grupos if g[1]], key=lambda g: (g[1][0]["nivel"] != "bloquea", orden.index(g[0])))
    o.append("<ul>" + "".join(f"<li><a href='#{e(g)}'>{codigo(g)}: {e(REGLAS.get(g, ('', 'Regla ' + g))[1])}</a>: {len(fs)}"
                              f"{' (bloquea)' if fs[0]['nivel'] == 'bloquea' else ''}</li>" for g, fs in grupos) + "</ul>")
    propias = {g["id"]: g for g in doc.conf.get("regla", [])}
    for g, fs in grupos:
        titulo, que = REGLAS.get(g, ("", f"Regla {g}", ""))[1:]
        if g in propias:
            que = f"Lo que se presenta en {', '.join(propias[g]['presentado_en'])} tiene que usarse en {', '.join(propias[g]['usado_en'])}."
        o.append(f"<h2 id='{e(g)}'>{e(titulo)} ({len(fs)}) <small>{codigo(g)}</small></h2><p class=g>{e(que)}</p>")
        if g == "sin-decidir":
            o.append("<p>" + ", ".join(f"{e(f['concepto'])} <small>({e(f['lugares'][0])})</small>" for f in fs) + "</p>")
            continue
        if g == "sin-presentar":
            x = r["candidatos"]
            fs = sorted(fs, key=lambda f: (-x[f["concepto"]]["peso"], f["concepto"]))
            filas = [f"<tr><td>{e(f['concepto'])}<td class=n>{len(f['lugares'])}<td>{e(f['lugares'][0])}<td>{e('; '.join(x[f['concepto']]['pruebas']))}" for f in fs]
            cab = "<table><tr><th>Expresión<th class=n>Usos<th>Primera vez<th>Por qué parece un concepto"
            o.append(cab + "".join(filas[:40]) + "</table>")
            if filas[40:]:
                o.append(f"<details><summary>Ver {len(filas) - 40} más</summary>{cab}{''.join(filas[40:])}</table></details>")
            continue
        if g in ("sin-fundar", "apoyo-flojo"):
            os = [r["oraciones"][f["oracion"]] for f in fs]
            peso = lambda x: (-bool(x["sueltas"]), -len([t for t in x["tipos"] if t != "hecho"]))
            fila = lambda x: afirmacion(doc, ind, x)
            o.append("<p class=g>Primero las que dan una cifra sin origen y las que más afirman.</p>")
            xs = [fila(x) for x in sorted(os, key=peso)]
            ver = 25 if g == "sin-fundar" else 8
            o.append("".join(xs[:ver]) + (f"<details><summary>Ver {len(xs) - ver} más</summary>{''.join(xs[ver:])}</details>" if xs[ver:] else ""))
            continue
        if g == DUDA:
            fila = lambda f: (x := r["oraciones"][f["oracion"]]) and (f"<blockquote>{e(limpia(x['cita']))}<small>{e(doc.donde(ind[x['fichero']], x['ini']))} · "
                                                                     f"{e(f['texto'])} ({f['seguro']:.0%} seguro)</small></blockquote>")
            o += map(fila, sorted(fs, key=lambda f: -f["seguro"]))
            continue
        for f in sorted(fs, key=lambda f: (f["nivel"] != "bloquea", f["concepto"][0] == "$")):
            c = f["concepto"]
            o.append(f"<h3>{e(c)}</h3>")
            if c not in ap:
                o.append(f"<p>{e(f['texto'])}</p>")
                continue
            x = ap[c][r["conceptos"][c]["presentado"]]
            if g == "orden":
                o.append(f"<p>Se presenta en {e(doc.donde(*x[:2]))}, pero antes sale {len(f['usos'])} "
                         f"{'vez' if len(f['usos']) == 1 else 'veces'}:</p>" + citas(doc, [ap[c][k] for k in f["usos"]])
                         + "<p>Aquí se presenta:</p>" + cita(doc, x))
            else:
                o.append(cita(doc, x))
    o.append(f"<h2>Todos los conceptos ({len(ap)})</h2><p class=g>Cada línea es el texto de principio a fin: el punto es donde se presenta y cada marca, un uso. Las rayas claras separan los ficheros. Pulsa un concepto para ver su recorrido.</p>"
             "<table><tr><th>Concepto<th>Recorrido<th class=n>Usos<th>Estado")
    for c in sorted(ap, key=lambda c: ap[c][r["conceptos"][c]["presentado"]]):
        x = r["conceptos"][c]
        q = sorted({f["regla"] for f in fallos if f["concepto"] == c})
        o.append(f"<tr><td><details><summary class=c>{e(' = '.join(x['formas']))}</summary>{recorrido(doc, r, ap, c)}</details>"
                 f"<td>{tira(doc, ap[c], x['presentado'])}<td class=n>{len(ap[c])}<td>{', '.join(f'<a href=#{e(g)}>{codigo(g)}</a>' for g in q) or 'bien'}")
    buenas = [x for x in r["oraciones"] if x["clase"] == "afirmación" and x["estado"] == "fundada"]
    if buenas:
        o.append(f"</table><h2>Afirmaciones con prueba ({len(buenas)})</h2><p class=g>Con el recorrido hasta la prueba.</p><details><summary>Ver la lista</summary>")
        for x in buenas:
            pasos = []
            for k, j in zip(x["camino"], x["camino"][1:]):
                pasos.append(next(q for i, q in r["oraciones"][k]["de"] if i == j) + " → «" + limpia(r["oraciones"][j]["cita"])[:90] + "…»")
            fin = next(q + (f" {t}" if t.startswith("\\") else "") for f, q, t, *_ in r["oraciones"][x["camino"][-1]]["apoyos"] if f == "fuerte")
            o.append(f"<blockquote>{e(limpia(x['cita']))}<small>{e(doc.donde(ind[x['fichero']], x['ini']))} · {e(' → '.join([*pasos, fin]))}</small></blockquote>")
        o.append("</details><table>")
    if solas := [(p, ks) for p, ks in r["sosten"].items() if len(ks) > 1]:
        fila = lambda k: (x := r["oraciones"][k]) and f"<li>{e(limpia(x['cita'])[:160])} <small>{e(doc.donde(ind[x['fichero']], x['ini']))}</small>"
        o.append(f"</table><h2>De qué depende todo</h2><p class=g>{sum(map(len, r['sosten'].values()))} de las {len(buenas)} afirmaciones con prueba tienen "
                 "una sola. Si esa prueba no vale, estas se quedan sin nada.</p>")
        for p, ks in solas:
            o.append(f"<details><summary><b>{e(p)}</b>: {len(ks)} afirmaciones</summary><ul>{''.join(map(fila, ks))}</ul></details>")
        o.append("<table>")
    otras = Counter(x["clase"] for x in r["oraciones"] if x["clase"] != "afirmación")
    if otras:
        o.append(f"</table><p class=g>Oraciones que no se han contado como afirmaciones: {e(', '.join(f'{k} {v}' for k, v in otras.most_common()))}.</p><table>")
    if r.get("resto"):
        o.append(f"</table><h2>Lo que no se ha tomado como concepto ({len(r['resto'])})</h2><p class=g>Palabras que nadie presenta y que no son "
                 "propias de este texto, de más a menos propias. Si falta algo, está aquí.</p><details><summary>Ver la lista</summary><p>"
                 + ", ".join(e(t) for t, _ in r["resto"]) + "</p></details><table>")
    o.append("</table><h2>Qué se ha leído</h2><table><tr><th>Fichero<th class=n>Palabras<th class=n>Símbolos<th>Dónde")
    for f in doc.fs:
        z = Counter(f.zona(t.pos) for t in f.tokens)
        o.append(f"<tr><td>{e(f.nombre)}<td class=n>{len(f.tokens)}<td class=n>{sum(p.simbolo for ps in f.formulas for p in ps)}"
                 f"<td>{e(', '.join(f'{k} {v}' for k, v in sorted(z.items(), key=lambda y: (-y[1], y[0]))))}")
    o.append("</table><h3>Qué no se ha leído</h3><ul>")
    for f in doc.fs:
        o += [f"<li>{e(f.nombre)}, líneas {f.linea(a)} a {f.linea(b)}: {e(m)}</li>" for a, b, m in f.fuera]
    t = sum((f.tapado for f in doc.fs), Counter())
    no = [(k, t[k]) for k in ("comentario", "preámbulo", "bibliografía", "órdenes de dibujo", "\\rinline") if t[k]]
    o.append("<li>" + e(", ".join(f"{k} ({v})" for k, v in no)) + "</li><li>Nombres internos de etiquetas, citas y ficheros, que no se ven en el PDF</li></ul>")
    if doc.conf.get("excepcion"):
        o.append("<h2>Excepciones admitidas</h2><ul>" + "".join(
            f"<li>{e(x['concepto'])}, regla {e(x['regla'])}: {e(x['motivo'])}</li>" for x in doc.conf["excepcion"]) + "</ul>")
    o.append("<h2>Qué no puede saber este informe</h2><ul><li>Si la presentación explica bien el concepto.</li>"
             "<li>Si la prueba que se señala demuestra de verdad lo que se afirma.</li>"
             "<li>Si un mismo símbolo significa dos cosas en sitios distintos.</li><li>Un sinónimo que no esté en la lista.</li>"
             "<li>Si un concepto depende de verdad de otro: lo supone cuando comparten párrafo.</li></ul>")
    return "\n".join(o) + "</html>\n"
