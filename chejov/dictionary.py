"""FreeLing dictionaries (Galician, Spanish and English): download with fixed commit and checksums, and loading."""
import hashlib
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

COMMIT = "0bae6b7f6d1b405e67658895de54b59bfb3b6338"
URL = "https://raw.githubusercontent.com/TALP-UPC/FreeLing/" + COMMIT + "/data/{}/dictionary/entries/{}"
FICHEROS = {
    "gl": ("adjs", "adv", "nouns", "other", "verbs"),
    "es": ("MM.adj", "MM.adv", "MM.int", "MM.nom", "MM.tanc", "MM.vaux", "MM.verb"),
    "en": ("adjs", "adv", "noms", "tanc", "verbs", "verbs.aux"),
}
DATOS = Path(__file__).resolve().parent.parent / "data"
# Las etiquetas inglesas, pasadas a las que usan los otros dos: la primera letra es la clase y V?I, V?P, V?N la forma.
PENN = {"NN": "NC", "NNS": "NC", "NP": "NP", "JJ": "AQ", "JJR": "AQ", "JJS": "AQ", "VB": "VMN", "VBP": "VMI", "VBZ": "VMI", "VBD": "VMI",
        "VBG": "VMP", "VBN": "VMP", "MD": "VMI", "RB": "RG", "RBR": "RG", "RBS": "RG", "CC": "CC", "DT": "DA", "EX": "PP", "IN": "SP",
        "TO": "SP", "RP": "SP", "POS": "SP", "PRP": "PP", "PRP$": "DP", "WDT": "PR", "WP": "PR", "WP$": "PR", "WRB": "PR", "UH": "I", "CD": "Z"}


def suma(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def descargar(idioma: str) -> None:
    (DATOS / idioma).mkdir(parents=True, exist_ok=True)
    sumas = DATOS / f"{idioma}.sha256.json"
    fijas = json.loads(sumas.read_text()) if sumas.exists() else None
    with ThreadPoolExecutor(6) as h:
        bs = dict(zip(FICHEROS[idioma], h.map(lambda f: urllib.request.urlopen(URL.format(idioma, f), timeout=60).read(), FICHEROS[idioma])))
    nuevas = {f: suma(b) for f, b in bs.items()}
    if fijas and fijas != nuevas:
        sys.exit(f"{idioma}: the checksums do not match {sumas.name}")
    for f, b in bs.items():
        (DATOS / idioma / f).write_bytes(b)
    if not fijas:
        sumas.write_text(json.dumps(nuevas, indent=1) + "\n", newline="\n")


def cargar(idioma: str = "gl") -> dict:
    """form -> set of (lemma, tag). Fails if a file is missing or has changed."""
    if not (DATOS / idioma).exists():
        raise ValueError(f"the dictionary is missing: py -3 -m chejov.dictionary {idioma}")
    fijas = json.loads((DATOS / f"{idioma}.sha256.json").read_text())
    d: dict = {}
    for f in FICHEROS[idioma]:
        b = (DATOS / idioma / f).read_bytes()
        if suma(b) != fijas[f]:
            raise ValueError(f"{f}: the dictionary has changed")
        for n, linea in enumerate(b.decode("utf-8").splitlines(), 1):
            p = linea.split()
            if not p:
                continue
            if len(p) % 2 == 0:
                raise ValueError(f"{f}:{n}: malformed line: {linea!r}")
            d.setdefault(p[0].lower(), set()).update(
                (p[i].lower(), PENN[p[i + 1]] if idioma == "en" else p[i + 1]) for i in range(1, len(p), 2))
    return d


if __name__ == "__main__":
    for x in sys.argv[1:] or FICHEROS:
        descargar(x)
