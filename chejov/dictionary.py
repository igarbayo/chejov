"""FreeLing dictionaries (Galician, Spanish and English): download with fixed commit and checksums, and loading."""
import hashlib
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

COMMIT = "0bae6b7f6d1b405e67658895de54b59bfb3b6338"
URL = "https://raw.githubusercontent.com/TALP-UPC/FreeLing/" + COMMIT + "/data/{}/dictionary/entries/{}"
FILES = {
    "gl": ("adjs", "adv", "nouns", "other", "verbs"),
    "es": ("MM.adj", "MM.adv", "MM.int", "MM.nom", "MM.tanc", "MM.vaux", "MM.verb"),
    "en": ("adjs", "adv", "noms", "tanc", "verbs", "verbs.aux"),
}
DATA = Path(__file__).resolve().parent.parent / "data"
# The English tags, turned into the ones the other two use: the first letter is the class, and V?I, V?P, V?N the form.
PENN = {"NN": "NC", "NNS": "NC", "NP": "NP", "JJ": "AQ", "JJR": "AQ", "JJS": "AQ", "VB": "VMN", "VBP": "VMI", "VBZ": "VMI", "VBD": "VMI",
        "VBG": "VMP", "VBN": "VMP", "MD": "VMI", "RB": "RG", "RBR": "RG", "RBS": "RG", "CC": "CC", "DT": "DA", "EX": "PP", "IN": "SP",
        "TO": "SP", "RP": "SP", "POS": "SP", "PRP": "PP", "PRP$": "DP", "WDT": "PR", "WP": "PR", "WP$": "PR", "WRB": "PR", "UH": "I", "CD": "Z"}


def checksum(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def download_dictionary(language: str) -> None:
    """Downloads the dictionary of a language. If its checksums are known, they have to match."""
    (DATA / language).mkdir(parents=True, exist_ok=True)
    checksums = DATA / f"{language}.sha256.json"
    pinned = json.loads(checksums.read_text()) if checksums.exists() else None
    with ThreadPoolExecutor(6) as h:
        bs = dict(zip(FILES[language], h.map(lambda f: urllib.request.urlopen(URL.format(language, f), timeout=60).read(), FILES[language])))
    fetched = {f: checksum(b) for f, b in bs.items()}
    if pinned and pinned != fetched:
        sys.exit(f"{language}: the checksums do not match {checksums.name}")
    for f, b in bs.items():
        (DATA / language / f).write_bytes(b)
    if not pinned:
        checksums.write_text(json.dumps(fetched, indent=1) + "\n", newline="\n")


def load(language: str = "gl") -> dict:
    """form -> set of (lemma, tag). Fails if a file is missing or has changed."""
    if not (DATA / language).exists():
        raise ValueError(f"the dictionary is missing: py -3 -m chejov.dictionary {language}")
    pinned = json.loads((DATA / f"{language}.sha256.json").read_text())
    d: dict = {}
    for f in FILES[language]:
        b = (DATA / language / f).read_bytes()
        if checksum(b) != pinned[f]:
            raise ValueError(f"{f}: the dictionary has changed")
        for n, line in enumerate(b.decode("utf-8").splitlines(), 1):
            p = line.split()
            if not p:
                continue
            if len(p) % 2 == 0:
                raise ValueError(f"{f}:{n}: malformed line: {line!r}")
            d.setdefault(p[0].lower(), set()).update(
                (p[i].lower(), PENN[p[i + 1]] if language == "en" else p[i + 1]) for i in range(1, len(p), 2))
    return d


if __name__ == "__main__":
    for x in sys.argv[1:] or FILES:
        download_dictionary(x)
