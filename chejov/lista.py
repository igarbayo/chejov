"""Escribe la lista para clasificar: una fila por palabra, con los sintagmas en los que sale."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

from .diccionario import cargar
from .reconocer import Reconocedor, tapar


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("tex", nargs="+", type=Path)
    a.add_argument("--salida", type=Path, required=True)
    x = a.parse_args()
    x.salida.mkdir(parents=True, exist_ok=True)
    r, clases, tapado = Reconocedor(cargar()), Counter(), Counter()
    docs = []
    for f in x.tex:
        t, c = tapar(f.read_text(encoding="utf-8"))
        tapado += c
        docs.append((f, t, r.tokens(t)))
    formas = {k.texto.lower() for _, _, ks in docs for k in ks}
    filas, usos, primera, aparte, maximos = defaultdict(set), Counter(), {}, Counter(), set()
    for f, t, ks in docs:
        clases.update(k.clase for k in ks)
        aparte.update((k.clase, k.texto.lower()) for k in ks if k.clase != "nominal")
        for s in r.sintagmas(t, ks):
            frase = " ".join(k.texto.lower() for k in s)
            maximos.add(frase)
            for k in s:
                if k.clase == "nominal":
                    l = r.lema(k.texto, formas)
                    filas[l].add(frase)
                    usos[l] += 1
                    primera.setdefault(l, f"{f.parent.name}/{f.name}:{t.count(chr(10), 0, k.pos) + 1}")
    with open(x.salida / "palabras.tsv", "w", encoding="utf-8", newline="\n") as g:
        g.write("decision\tpalabra\tusos\tprimera\tsintagmas\n")
        for l in sorted(filas, key=lambda l: (-usos[l], l)):
            g.write(f"\t{l}\t{usos[l]}\t{primera[l]}\t{' | '.join(sorted(filas[l]))}\n")
    with open(x.salida / "descartado.tsv", "w", encoding="utf-8", newline="\n") as g:
        g.write("motivo\tque\tveces\n")
        aparte.update({("tapado", k): n for k, n in tapado.items()})
        for (m, k), n in sorted(aparte.items(), key=lambda z: (z[0][0], -z[1], z[0][1])):
            g.write(f"{m}\t{k}\t{n}\n")
    print(f"palabras leídas {sum(clases.values())}: {dict(sorted(clases.items()))}")
    print(f"palabras que clasificar {len(filas)}; sintagmas máximos {len(maximos)}; formas descartadas {len(aparte)}")


if __name__ == "__main__":
    main()
