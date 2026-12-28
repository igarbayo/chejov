"""En cuántos artículos de la Wikipedia sale cada palabra: la referencia de lengua general.

La tabla se versiona porque los volcados de Wikimedia cambian. Para rehacerla, con el principio de un volcado:
    py -3 -m chejov.referencia gl glwiki-latest-pages-articles.xml.bz2
"""
import bz2
import codecs
import gzip
import re
import sys
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path

DATOS = Path(__file__).resolve().parent.parent / "datos" / "referencia"
MINIMO = 4  # con menos artículos la palabra cuenta como si no estuviera


@lru_cache
def cargar(idioma: str) -> tuple[int, dict]:
    """(número de artículos, palabra -> artículos en los que sale)."""
    t = gzip.decompress((DATOS / f"{idioma}.tsv.gz").read_bytes()).decode("utf-8").splitlines()
    return int(t[0]), {p: int(n) for p, n in (x.split("\t") for x in t[1:])}


def contar(volcado: Path, segundos: int = 90) -> tuple[int, Counter]:
    df, n, resto, t0 = Counter(), 0, "", time.time()
    d, dec = bz2.BZ2Decompressor(), codecs.getincrementaldecoder("utf-8")("ignore")
    with open(volcado, "rb") as f:
        while (b := f.read(1 << 20)) and time.time() - t0 < segundos:
            while b:
                resto += dec.decode(d.decompress(b))
                b = d.unused_data if d.eof else b""
                if d.eof:
                    d = bz2.BZ2Decompressor()
            *paginas, resto = resto.split("</page>")
            for x in paginas:
                t = re.search(r"<text[^>]*>(.*?)</text>", x, re.S)
                if "<ns>0</ns>" not in x or "<redirect" in x or not t:
                    continue
                s = re.sub(r"\{\{[^{}]*\}\}|&lt;.*?&gt;|\[\[[^\]|]*:[^\]]*\]\]|https?:\S+", " ", t[1], flags=re.S)
                s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", s)
                n += 1
                df.update({w.lower() for w in re.findall(r"[^\W\d_]+", s)})
    return n, df


def main() -> None:
    idioma, volcado = sys.argv[1], Path(sys.argv[2])
    n, df = contar(volcado)
    DATOS.mkdir(parents=True, exist_ok=True)
    t = "\n".join([str(n), *(f"{p}\t{k}" for p, k in sorted(df.items()) if k >= MINIMO)]) + "\n"
    (DATOS / f"{idioma}.tsv.gz").write_bytes(gzip.compress(t.encode("utf-8"), 9, mtime=0))
    print(idioma, n, "artículos;", t.count("\n") - 1, "palabras")


if __name__ == "__main__":
    main()
