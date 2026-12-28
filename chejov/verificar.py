"""Repasa un certificado sin usar NADA del resto del programa (ni lector, ni diccionario).

Comprueba que los ficheros son los mismos, que cada aparición citada está donde dice, que no falta ninguna
otra de esas mismas formas (las de zonas sin prosa se cuentan) y que los veredictos de «orden» y
«retomar» concuerdan con las posiciones. No comprueba «llegar» ni las reglas propias.
"""
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path

MUDAS = {"label", "ref", "eqref", "pageref", "cite", "url", "input", "include", "includegraphics", "begin", "end",
         "rinline", "texttt", "setlength", "vspace", "hspace", "addtolength", "bibliography", "usepackage",
         "documentclass"}
MUDOS = {"equation", "align", "gather", "tikzpicture", "tabular", "tabularx", "thebibliography", "verbatim", "lstlisting"}
TITULOS = {"chapter", "section", "subsection", "subsubsection"}


def zonas(t: str) -> tuple[bytearray, bytearray]:
    """Un autómata carácter a carácter: qué posiciones no son prosa y cuáles son título."""
    mudo, titulo = bytearray(len(t)), bytearray(len(t))
    i, mate, entorno = 0, None, None  # mate: cómo se cierra la fórmula abierta

    def argumento(j: int) -> int:
        """Fin de los [..] y del {..} que siguen a una orden."""
        while j < len(t) and t[j] == "[":
            j = t.index("]", j) + 1
        if j < len(t) and t[j] == "{":
            n = 0
            while True:
                if t[j] == "\\":
                    j += 1
                elif t[j] in "{}":
                    n += 1 if t[j] == "{" else -1
                    if not n:
                        return j + 1
                j += 1
        return j

    while i < len(t):
        fin, calla = i + 1, bool(mate or entorno)
        if t[i] == "%":
            fin = (t.find("\n", i) + 1 or len(t) + 1) - 1
            calla = True
        elif t[i] == "\\":
            m = re.compile(r"[a-zA-Z]+\*?").match(t, i + 1)
            if m:
                fin, nombre = m.end(), m[0].rstrip("*")
                calla = True
                if nombre in MUDAS:
                    a = fin
                    fin = argumento(fin)
                    if nombre in ("begin", "end"):
                        e = t[a:fin].strip("{}").rstrip("*")
                        if nombre == "begin" and not entorno and e in MUDOS:
                            entorno = e
                        elif nombre == "end" and e == entorno:
                            entorno = None
                elif nombre in TITULOS and not entorno:
                    f = argumento(fin)
                    titulo[i:f] = b"\1" * (f - i)
            else:
                fin = i + 2
                if t[i:fin] == "\\[" and not mate:
                    mate, calla = "\\]", True
                elif t[i:fin] == mate:
                    mate = None
        elif t[i] == "$" and not entorno:
            d = "$$" if t[i:i + 2] == "$$" and mate != "$" else "$"
            fin, calla = i + len(d), True
            mate = None if mate == d else mate or d
        if calla:
            mudo[i:fin] = b"\1" * (min(fin, len(t)) - i)
        i = fin
    return mudo, titulo


def repasar(cert: dict, textos: dict[str, str]) -> tuple[list[str], int]:
    mal, fuera = [], 0
    orden = list(textos)
    if {n: hashlib.sha256(t.encode()).hexdigest() for n, t in textos.items()} != cert["huella"]:
        return ["los ficheros no son los del certificado"], 0
    zs = {n: zonas(t) for n, t in textos.items()}
    salvo = {(r, c) for r, c in cert["excepciones"]}
    fallos = {(f["regla"], f["concepto"]) for f in cert["fallos"]}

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
        for s in {" ".join(y[3].split()).lower() for y in ap}:
            pat = re.compile(r"(?<![\w-])" + r"\s+".join(map(re.escape, s.split())) + r"(?![\w-])", re.I)
            for f, t in textos.items():
                for m in pat.finditer(t):
                    if (f, m.start()) not in tengo:
                        if zs[f][0][m.start()]:
                            fuera += 1
                        else:
                            mal.append(f"{c}: falta la aparición de {f}:{t.count(chr(10), 0, m.start()) + 1}")
        p = ap[x["presentado"]]
        prosa = [y for y in ap if not zs[y[0]][1][y[1]]]
        antes = [y for y in prosa if ap.index(y) < x["presentado"]]
        sin_remitir = [y for y in antes if not re.search(
            r"\\(?:eqref|autoref|[cC]ref|ref)\{", re.split(r"\n[ \t]*\n", textos[y[0]][y[1]:])[0]
            + re.split(r"\n[ \t]*\n", textos[y[0]][:y[1]])[-1])]
        if ("orden", c) in fallos and not antes:
            mal.append(f"{c}: fallo de «orden» sin ningún uso anterior")
        if ("orden", c) not in fallos | salvo and sin_remitir:
            mal.append(f"{c}: se usa antes de presentarse y el certificado no lo dice")
        despues = [y for y in prosa if ap.index(y) > x["presentado"] and parrafos(p, y)]
        if ("retomar", c) in fallos and despues:
            mal.append(f"{c}: fallo de «retomar», pero sí se retoma")
        if ("retomar", c) not in fallos | salvo and not despues:
            mal.append(f"{c}: no se retoma y el certificado no lo dice")
    return mal, fuera


def main() -> int:
    if len(sys.argv) != 3:
        print("uso: verificar documento.toml certificado.json", file=sys.stderr)
        return 2
    d = Path(sys.argv[1])
    textos = {}
    for n in tomllib.loads(d.read_text(encoding="utf-8"))["ficheros"]:
        textos["/".join(Path(n).parts[-2:])] = (d.parent / n).read_bytes().decode("utf-8").replace("\r\n", "\n")
    mal, fuera = repasar(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")), textos)
    for m in mal:
        print("MAL ", m)
    print(f"{'NO CUADRA' if mal else 'CUADRA'}; {fuera} apariciones en zonas sin prosa")
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
