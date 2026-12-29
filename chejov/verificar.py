"""Repasa un certificado sin usar NADA del resto del programa (ni lector, ni diccionario).

Comprueba que los ficheros son los mismos, que cada aparición citada está donde dice, que no falta ninguna otra
de esas mismas formas en el texto, las tablas, los dibujos o las fórmulas, y que los veredictos de «orden» y
«retomar» concuerdan con las posiciones. No comprueba «llegar», las reglas propias ni «sin-decidir».
"""
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path

NADA, TEXTO, MATE = 0, 1, 2
MUDAS = {"label": 1, "ref": 1, "eqref": 1, "autoref": 1, "pageref": 1, "cite": 1, "url": 1, "input": 1, "include": 1,
         "includegraphics": 1, "begin": 1, "end": 1, "rinline": 1, "setlength": 2, "vspace": 1, "hspace": 1,
         "addtolength": 2, "bibliography": 1, "usepackage": 1, "documentclass": 1, "definecolor": 3, "rowcolor": 1,
         "color": 1, "renewcommand": 2, "newcommand": 2, "setcounter": 2, "markboth": 2, "markright": 1,
         "addcontentsline": 3, "pagestyle": 1, "thispagestyle": 1, "fontsize": 1, "bibitem": 1, "multicolumn": 2,
         "textcolor": 1}
FORMULA = {"equation", "align", "gather", "multline", "eqnarray", "displaymath", "math"}
COLUMNAS = {"tabular": 1, "longtable": 1, "minipage": 1, "tabularx": 2, "tabular*": 2}
FLOTANTES = {"table", "figure", "itemize", "enumerate", "center"}
LETRERO = {"text", "textrm", "textbf", "textit", "texttt", "textsf", "mbox", "operatorname"}
GORROS = """hat widehat bar overline underline tilde widetilde vec dot ddot mathbb mathcal mathbf mathsf mathfrak
mathit boldsymbol bm mathrm""".split()
TITULOS = {"chapter", "section", "subsection", "subsubsection"}


HUECO = r"(?:[^\S\n]|\n(?![ \t]*\n))+"  # entre dos palabras de un término: una línea en blanco lo parte
NODO = re.compile(r"\\?node\b(?:\s*(?:\[[^\]]*\]|\([^)]*\)|at\b))*\s*(?=\{)")


def cierra(t: str, j: int) -> int:
    n = 0
    while True:
        if t[j] == "\\":
            j += 1
        elif t[j] in "{}":
            n += 1 if t[j] == "{" else -1
            if not n:
                return j + 1
        j += 1


def zonas(t: str) -> tuple[bytearray, bytearray]:
    """Autómata carácter a carácter: qué es cada posición (nada, texto o fórmula) y cuáles son título."""
    z, titulo = bytearray(len(t)), bytearray(len(t))

    def grupos(i: int, n: int) -> int:
        while True:
            m = re.compile(r"\s*").match(t, i).end()
            if t[m:m + 1] == "[":
                i = t.index("]", m) + 1
            elif t[m:m + 1] == "{" and n:
                i, n = cierra(t, m), n - 1
            else:
                return i

    def lee(i: int, fin: int, modo: int) -> int:
        cierre, dibujo = None, False
        while i < fin:
            m = re.compile(r"\\([a-zA-Z]+)\*?|\\.|\$\$|\$|%[^\n]*|.", re.S).match(t, i)
            s, j, orden = m[0], m.end(), m[1]
            if s[0] == "%":
                pass
            elif orden in ("begin", "end"):
                j = cierra(t, t.index("{", i))
                e = t[t.index("{", i) + 1:j - 1]
                if orden == "begin":
                    if e == "document":
                        z[:j] = bytes(j)
                        titulo[:j] = bytes(j)
                    elif e == "thebibliography":
                        j = t.index("\\end{thebibliography}", j)
                    elif e.rstrip("*") in FORMULA:
                        modo, cierre = MATE, e
                    elif e == "tikzpicture":
                        dibujo = True
                    elif e in COLUMNAS:
                        j = grupos(j, COLUMNAS[e])
                    elif e.rstrip("*") in FLOTANTES and t[j:j + 1] == "[":
                        j = t.index("]", j) + 1
                elif e == cierre:
                    modo, cierre = TEXTO, None
                elif e == "tikzpicture":
                    dibujo = False
            elif s in ("$", "$$", "\\[", "\\(", "\\]", "\\)"):
                if modo == TEXTO:
                    modo, cierre = MATE, {"\\[": "\\]", "\\(": "\\)"}.get(s, s)
                elif s == cierre:
                    modo, cierre = TEXTO, None
            elif dibujo and modo == TEXTO and orden in (None, "node") and (n := NODO.match(t, i)) and not t[i - 1].isalnum():
                j = cierra(t, n.end())
                lee(n.end() + 1, j - 1, TEXTO)
            elif dibujo and modo == TEXTO:
                pass
            elif orden in MUDAS:
                nota = re.compile(r"\\cite\[([^\]]*)\]").match(t, i)
                j = grupos(j, MUDAS[orden])
                if nota and modo == TEXTO:
                    z[nota.start(1):nota.end(1)] = bytes([TEXTO]) * len(nota[1])
            elif orden and modo == MATE and (orden in LETRERO or orden == "mathrm"):
                a = re.compile(r"\s*").match(t, j).end()
                if t[a] == "{":
                    b = cierra(t, a)
                    if orden in LETRERO or b - a > 3:
                        z[a + 1:b - 1] = bytes([TEXTO]) * (b - a - 2)
                        j = b
                    else:
                        z[i:b] = bytes([MATE]) * (b - i)
                        j = b
            elif orden and modo == MATE:
                z[i:j] = bytes([MATE]) * (j - i)
            elif orden:
                if orden in TITULOS:
                    f = grupos(j, 1)
                    titulo[i:f] = b"\1" * (f - i)
                if t[j:j + 1] == "[" and orden != "item":  # «\item[Sesgo]» se lee
                    j = t.index("]", j) + 1
            else:
                z[i:j] = bytes([modo]) * (j - i)
            i = j
        return i

    lee(0, len(t), TEXTO)
    return z, titulo


def trozos(t: str, donde) -> list[tuple[str, int]]:
    """Piezas de fórmula, sin llaves ni espacios: (pieza, posición)."""
    r = []
    for m in re.finditer(r"\\[a-zA-Z]+|\\.|\d+|[^\s{}]", t, re.S):
        if donde(m.start()):
            s = m[0].replace("\\wide", "\\").replace("\\bm", "\\boldsymbol")
            if s[1:] in GORROS and t[m.end():m.end() + 1] == "{":  # un gorro sobre varias piezas no es el de una
                dentro = re.findall(r"\\[a-zA-Z]+|\d+|[^\s{}]", t[m.end():cierra(t, m.end())])
                s += "…" * (len([x for x in dentro if x[1:] not in GORROS]) > 1)
            if s not in ("\\,", "\\;", "\\!", "\\ ", "\\bigl", "\\bigr", "\\left", "\\right"):
                r.append((s, m.start()))
    return r


def repasar(cert: dict, textos: dict[str, str], fuera: dict | None = None) -> tuple[list[str], int]:
    """fuera: fichero -> tramos (desde, hasta) que el documento declara sin leer."""
    mal, otras = [], 0
    orden = list(textos)
    if {n: hashlib.sha256(t.encode()).hexdigest() for n, t in textos.items()} != cert["huella"]:
        return ["los ficheros no son los del certificado"], 0
    zs = {}
    for n, t in textos.items():
        for desde, hasta in (fuera or {}).get(n, ()):
            a, b = t.index(desde) + (len(desde) if desde == "\\begin{document}" else 0), t.index(hasta)
            t = t[:a] + re.sub(r"[^\n]", " ", t[a:b]) + t[b:]
        zs[n] = zonas(t)
        for desde, hasta in (fuera or {}).get(n, ()):
            a, b = textos[n].index(desde), textos[n].index(hasta)
            zs[n][0][a:b] = bytes(b - a)
    mates = {n: trozos(t, lambda i, z=zs[n][0]: z[i] == MATE) for n, t in textos.items()}
    lugar: dict = {}
    for n, ps in mates.items():
        for k, (s, _) in enumerate(ps):
            lugar.setdefault(s, []).append((n, k))
    salvo = {(r, c) for r, c in cert["excepciones"]}
    fallos = {(f["regla"], f["concepto"]) for f in cert["fallos"]}
    # En una fórmula manda el símbolo más largo de la lista: su principio está cogido.
    cogidas = {(y[0], y[1]) for g in ("conceptos", "candidatos")
               for x in cert.get(g, {}).values() for y in x["apariciones"]}

    def parrafos(x, y) -> bool:
        """Hay cambio de párrafo entre dos posiciones."""
        if x[0] != y[0]:
            return True
        t = re.sub(r"(?m)(?<!\\)%.*$", "%", textos[x[0]][x[1]:y[1]])
        return bool(re.search(r"\n[ \t]*\n|\\(?:chapter|(?:sub){0,2}section)\*?[\[{]", t))

    for c, x in cert["conceptos"].items():
        ap = [tuple(y) for y in x["apariciones"]]
        malas = [y for y in ap if y[0] not in textos or textos[y[0]][y[1]:y[2]] != y[3] or not y[3]]
        if malas or not 0 <= x["presentado"] < len(ap):
            mal += [f"{c}: en {f}:{a} no pone «{s}»" for f, a, _, s in malas] or [f"{c}: presentación fuera de la lista"]
            continue
        if [(orden.index(y[0]), y[1], y[2]) for y in ap] != sorted({(orden.index(y[0]), y[1], y[2]) for y in ap}):
            mal.append(f"{c}: apariciones desordenadas o repetidas")
        tengo = {y[:2] for y in ap}
        for y in ap:
            if zs[y[0]][0][y[1]] == NADA:
                mal.append(f"{c}: la aparición de {y[0]}:{y[1]} no está en el texto")
        en_mate = [y for y in ap if zs[y[0]][0][y[1]] == MATE]
        for s in {" ".join(y[3].split()).lower() for y in ap if y not in en_mate}:
            pat = re.compile(r"(?<![\w\\-])" + HUECO.join(map(re.escape, s.split())) + r"(?![\w-]|\\_)", re.I)
            for f, t in textos.items():
                for m in pat.finditer(t):
                    if " ".join(m[0].split()).lower() != s:  # para re.I, ϕ y φ son la misma
                        continue
                    # Una letra suelta solo es el símbolo en una figura («n = 500»); en «kg/m» es otra cosa.
                    if len(s) == 1 and t.rfind("\\begin{textofigura}", 0, m.start()) <= t.rfind("\\end{textofigura}", 0, m.start()):
                        continue
                    if (f, m.start()) not in tengo:
                        if zs[f][0][m.start()] == TEXTO:
                            mal.append(f"{c}: falta la aparición de {f}:{t.count(chr(10), 0, m.start()) + 1}")
                        else:
                            otras += 1
        for p in {tuple(s for s, _ in trozos(y[3], lambda i: True)) for y in en_mate}:
            for f, k in lugar.get(p[0], ()):
                ps = mates[f]
                a = ps[k][1]
                if tuple(s for s, _ in ps[k:k + len(p)]) == p and (f, a) not in cogidas \
                        and not (k and ps[k - 1][0][1:].rstrip("…") in GORROS):
                    mal.append(f"{c}: falta la aparición de {f}:{textos[f].count(chr(10), 0, a) + 1}")
        q = ap[x["presentado"]]
        prosa = [y for y in ap if not zs[y[0]][1][y[1]]]
        antes = [y for y in prosa if ap.index(y) < x["presentado"]]
        antes = [y for y in antes if y not in en_mate or parrafos(y, q)]  # «minimízase $R$, onde $R$ é…» vale
        sin_remitir = [y for y in antes if not re.search(
            r"\\(?:eqref|autoref|[cC]ref|ref)\{", re.split(r"\n[ \t]*\n", textos[y[0]][y[1]:])[0]
            + re.split(r"\n[ \t]*\n", textos[y[0]][:y[1]])[-1])]
        if ("orden", c) in fallos and not antes:
            mal.append(f"{c}: fallo de «orden» sin ningún uso anterior")
        if ("orden", c) not in fallos | salvo and sin_remitir:
            mal.append(f"{c}: se usa antes de presentarse y el certificado no lo dice")
        despues = [y for y in prosa if ap.index(y) > x["presentado"] and parrafos(q, y)]
        if ("retomar", c) in fallos and despues:
            mal.append(f"{c}: fallo de «retomar», pero sí se retoma")
        if ("retomar", c) not in fallos | salvo and not despues:
            mal.append(f"{c}: no se retoma y el certificado no lo dice")
    # Afirmaciones: la cita es literal, el recorrido va paso a paso hasta una prueba y nada sin fundar lleva \\cite.
    os = cert.get("oraciones", [])
    for k, x in enumerate(os):
        t, donde = textos[x["fichero"]], f"{x['fichero']}:{x['ini']}"
        if t[x["ini"]:x["fin"]] != x["cita"]:
            mal.append(f"la oración de {donde} no es la que dice el certificado")
        for _, _, s, a, b in x["apoyos"]:
            if t[a:b] != s:
                mal.append(f"la prueba de {donde} no está donde dice")
        sin = re.sub(r"(?m)(?<!\\)%.*$", "", x["cita"])
        if x["estado"] == "fundada":
            c = x["camino"]
            if not c or c[0] != k or not any(f == "fuerte" and s for f, _, s, *_ in os[c[-1]]["apoyos"]) \
                    or any(j not in [d[0] for d in os[i]["de"]] for i, j in zip(c, c[1:])):
                mal.append(f"el recorrido de {donde} no llega a ninguna prueba")
        elif "\\cite" in sin:
            mal.append(f"{donde} lleva una cita y el certificado dice que no está fundada")
        elif any(os[j]["estado"] == "fundada" for j, _ in x["de"]):
            mal.append(f"{donde} hereda de algo fundado y el certificado no lo dice")
    # De qué depende cada una: se quita la prueba, se vuelve a recorrer y tienen que caer justo esas.
    def lleva(x, p):
        i = orden[x["fichero"]]
        for f, q, s, a, _ in x["apoyos"]:
            m = re.match(r"\\\w+(?:\[[^\]]*\])?\{([^{}]*)\}", s)
            con = m and (q == "cita" or "ref" in m[0])
            if f == "fuerte" and p not in ([k.strip() for k in m[1].split(",")] if con else [" ".join(s.split()) if not m and q in ("cita", "tabla", "figura") else f"{i}:{a}"]):
                return True
            if f == "fuerte" and con and len({k.strip() for k in m[1].split(",")}) > 1:
                return True
        return False
    orden = {n: i for i, n in enumerate(textos)}
    hijos: dict = {}
    for k, x in enumerate(os):
        for j, _ in x["de"]:
            hijos.setdefault(j, []).append(k)
    for p, ks in cert.get("sosten", {}).items():
        cola = [k for k, x in enumerate(os) if lleva(x, p)]
        vivas = set(cola)
        while cola:
            for k in hijos.get(cola.pop(), []):
                if k not in vivas:
                    vivas.add(k)
                    cola.append(k)
        if ks != [k for k, x in enumerate(os) if x["clase"] == "afirmación" and x["estado"] == "fundada" and k not in vivas]:
            mal.append(f"lo que cae sin «{p}» no es lo que dice el certificado")
    return mal, otras


def main() -> int:
    if len(sys.argv) != 3:
        print("uso: verificar documento.toml certificado.json", file=sys.stderr)
        return 2
    d = Path(sys.argv[1])
    conf = tomllib.loads(d.read_text(encoding="utf-8"))
    textos, fuera = {}, {}
    for n in conf["ficheros"]:
        corto = "/".join(Path(n).parts[-2:])
        p = d.parent / "tecido" / corto if "tecido" in conf else d.parent / n
        textos[corto] = p.read_bytes().decode("utf-8").replace("\r\n", "\n")
    for x in conf.get("fuera", []):
        fuera.setdefault(x["fichero"], []).append((x["desde"], x["hasta"]))
    mal, otras = repasar(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")), textos, fuera)
    for m in mal:
        print("MAL ", m)
    print(f"{'NO CUADRA' if mal else 'CUADRA'}; {otras} coincidencias fuera del texto (código, etiquetas o símbolos)")
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
