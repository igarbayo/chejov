"""How many Wikipedia articles each word appears in: the reference for general language.

The table is versioned because the Wikimedia dumps change. To rebuild it, with the beginning of a dump:
    py -3 -m chejov.reference gl glwiki-latest-pages-articles.xml.bz2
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

DATA = Path(__file__).resolve().parent.parent / "data" / "reference"
MINIMUM = 4  # with fewer articles, the word counts as if it were not there


@lru_cache
def load(language: str) -> tuple[int, dict]:
    """(number of articles, word -> articles it appears in)."""
    t = gzip.decompress((DATA / f"{language}.tsv.gz").read_bytes()).decode("utf-8").splitlines()
    return int(t[0]), {p: int(n) for p, n in (x.split("\t") for x in t[1:])}


def count_words(dump: Path, seconds: int = 90) -> tuple[int, Counter]:
    """(articles, word -> articles it appears in), from the beginning of a Wikipedia dump."""
    df, n, rest, t0 = Counter(), 0, "", time.time()
    d, dec = bz2.BZ2Decompressor(), codecs.getincrementaldecoder("utf-8")("ignore")
    with open(dump, "rb") as f:
        while (b := f.read(1 << 20)) and time.time() - t0 < seconds:
            while b:
                rest += dec.decode(d.decompress(b))
                b = d.unused_data if d.eof else b""
                if d.eof:
                    d = bz2.BZ2Decompressor()
            *pages, rest = rest.split("</page>")
            for x in pages:
                t = re.search(r"<text[^>]*>(.*?)</text>", x, re.S)
                if "<ns>0</ns>" not in x or "<redirect" in x or not t:
                    continue
                s = re.sub(r"\{\{[^{}]*\}\}|&lt;.*?&gt;|\[\[[^\]|]*:[^\]]*\]\]|https?:\S+", " ", t[1], flags=re.S)
                s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", s)
                n += 1
                df.update({w.lower() for w in re.findall(r"[^\W\d_]+", s)})
    return n, df


def main() -> None:
    language, dump = sys.argv[1], Path(sys.argv[2])
    n, df = count_words(dump)
    DATA.mkdir(parents=True, exist_ok=True)
    t = "\n".join([str(n), *(f"{p}\t{k}" for p, k in sorted(df.items()) if k >= MINIMUM)]) + "\n"
    (DATA / f"{language}.tsv.gz").write_bytes(gzip.compress(t.encode("utf-8"), 9, mtime=0))
    print(language, n, "articles;", t.count("\n") - 1, "words")


if __name__ == "__main__":
    main()
