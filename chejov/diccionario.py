"""Diccionario gallego de FreeLing: descarga con commit y suma fijos, y carga."""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

COMMIT = "0bae6b7f6d1b405e67658895de54b59bfb3b6338"
URL = "https://raw.githubusercontent.com/TALP-UPC/FreeLing/" + COMMIT + "/data/gl/dictionary/entries/"
FICHEROS = ("adjs", "adv", "nouns", "other", "verbs")
DATOS = Path(__file__).resolve().parent.parent / "datos"
SUMAS = DATOS / "gl.sha256.json"


def suma(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def descargar() -> None:
    (DATOS / "gl").mkdir(parents=True, exist_ok=True)
    fijas = json.loads(SUMAS.read_text()) if SUMAS.exists() else None
    nuevas = {}
    for f in FICHEROS:
        b = urllib.request.urlopen(URL + f, timeout=60).read()
        nuevas[f] = suma(b)
        if fijas and fijas[f] != nuevas[f]:
            sys.exit(f"{f}: la suma no coincide con {SUMAS.name}")
        (DATOS / "gl" / f).write_bytes(b)
    if not fijas:
        SUMAS.write_text(json.dumps(nuevas, indent=1) + "\n")


def cargar() -> dict:
    """forma -> conjunto de (lema, etiqueta). Falla si falta un fichero o ha cambiado."""
    fijas = json.loads(SUMAS.read_text())
    d: dict = {}
    for f in FICHEROS:
        b = (DATOS / "gl" / f).read_bytes()
        if suma(b) != fijas[f]:
            raise ValueError(f"{f}: el diccionario ha cambiado")
        for n, linea in enumerate(b.decode("utf-8").splitlines(), 1):
            p = linea.split()
            if not p:
                continue
            if len(p) % 2 == 0:
                raise ValueError(f"{f}:{n}: línea mal formada: {linea!r}")
            d.setdefault(p[0].lower(), set()).update(
                (p[i].lower(), p[i + 1]) for i in range(1, len(p), 2))
    return d


if __name__ == "__main__":
    descargar()
