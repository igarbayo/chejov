"""Segunda opinión sobre las afirmaciones, apagada por defecto. Las reglas deciden; esto solo marca «dudosa» donde no está de acuerdo.

Usa un modelo de lenguaje que se ejecuta en el ordenador (multilingual-e5-base, MIT): no manda nada a ningún sitio.
El modelo pasa la frase a números y una regresión logística (`datos/opinion.json`) junta esos números con lo que dicen las
reglas. Nunca cambia la clase, el estado ni los demás fallos. Cada frase se mira sola, así que tocar una no cambia otra.

py -3 -m chejov.opinion           descarga el modelo (1,1 GB), con commit y SHA-256 fijos
"""
import hashlib
import json
import math
import re
import sys
from pathlib import Path

from .diccionario import DATOS
from .documento import ErrorEntrada
from .mensajes import DUDA

REPO, COMMIT = "intfloat/multilingual-e5-base", "d128750597153bb5987e10b1c3493a34e5a4502a"
SUMAS = {"config.json": "9dab198f24c8c0879e481cf7822005d5ecbceedbacb390ffafa594e28d31bac4",
         "model.safetensors": "a18a44fad1d0b46ded15928144138cff1135d5cc8233bdd90be5f18822de09a7",
         "special_tokens_map.json": "06e405a36dfe4b9604f484f6a1e619af1a7f7d09e34a8555eb0b77b66318067f",
         "tokenizer.json": "62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626",
         "tokenizer_config.json": "efb5c0d09722e5fe59a462cd2a9976ee216d55b037597d997cd3fe833216da15"}
CAPAS = 9        # de 12: en las del medio se nota más qué hace la frase que de qué habla
SEGURO = .6     # por debajo de esto se calla: acierta poco más que al azar
PALABRAS = 4     # las frases más cortas no dan para opinar
PESOS = DATOS / "opinion.json"
NO_OPINA = ("nota",)
FALTA = "la segunda opinión necesita «pip install torch transformers» y «py -3 -m chejov.opinion»"


def llano(s: str) -> str:
    """La frase sin LaTeX, como la leería una persona."""
    s = re.sub(r"(?m)(?<!\\)%.*$", " ", s)
    s = re.sub(r"\\(?:label|cite|ref|eqref|autoref|[cC]ref)(?:\[[^\]]*\])?\{[^{}]*\}", " ", s)
    s = re.sub(r"\\(?:item|begin|end)\b(?:\{\w+\*?\})?", " ", s).replace("\\%", "%").replace("\\,", " ")
    s = " ".join(re.sub(r"[{}$~\\^_&]", " ", re.sub(r"\\[a-zA-Z]+", " ", s)).split())
    return re.sub(r"\s+([.,;:)])", r"\1", s)


def buscar(bajar: bool = False) -> Path:
    """La carpeta del modelo. Para si falta algo o no es exactamente el fichero esperado."""
    try:
        from huggingface_hub import snapshot_download
        p = Path(snapshot_download(REPO, revision=COMMIT, allow_patterns=list(SUMAS), local_files_only=not bajar))
    except (ImportError, FileNotFoundError) as e:
        raise ErrorEntrada(FALTA) from e
    for f, s in SUMAS.items():
        if not (p / f).is_file():
            raise ErrorEntrada(FALTA)
        with open(p / f, "rb") as h:
            if hashlib.file_digest(h, "sha256").hexdigest() != s:
                raise ErrorEntrada(f"{f}: no es el modelo esperado")
    return p


def lector():
    """frase -> 768 números."""
    p = buscar()
    try:
        import torch
        from transformers import AutoModel, AutoTokenizer
        from transformers.utils import logging
    except ImportError as e:
        raise ErrorEntrada(FALTA) from e
    logging.disable_progress_bar()
    torch.set_num_threads(4)
    t = AutoTokenizer.from_pretrained(p, local_files_only=True)
    m = AutoModel.from_pretrained(p, local_files_only=True, dtype=torch.float32).eval()
    m.encoder.layer = m.encoder.layer[:CAPAS]

    def leer(frase: str) -> list[float]:
        with torch.no_grad():
            return m(**t("query: " + frase, truncation=True, max_length=160, return_tensors="pt")).last_hidden_state[0].mean(0).tolist()
    return leer


def acotar(z: float) -> float:
    return max(-4.6, min(4.6, z))


def probabilidad(pesos: dict, x: list[float], clase: str) -> float:
    """Cuánto cree que la frase es una afirmación, sabiendo también qué han dicho las reglas."""
    z = acotar(sum(a * b for a, b in zip(pesos["vector"], x, strict=True)) + pesos["fijo"])
    return 1 / (1 + math.exp(-(pesos["modelo"] * z + pesos["clases"][clase])))


def contraria(p: float, afirma: bool) -> bool:
    """Lleva la contraria a las reglas, y con cierta seguridad."""
    return (1 - p if afirma else p) > SEGURO


def opinar(r: dict, leer=None, pesos: dict | None = None) -> None:
    """Añade a un resultado de «analizar» un aviso por cada frase en la que el modelo lleva la contraria a las reglas."""
    leer, pesos = leer or lector(), pesos or json.loads(PESOS.read_text(encoding="utf-8"))
    for k, o in enumerate(r["oraciones"]):
        t = llano(o["cita"])
        if o["clase"] in NO_OPINA or len(t.split()) < PALABRAS:
            continue
        p = probabilidad(pesos, leer(t), o["clase"])
        if contraria(p, o["clase"] == "afirmación"):
            r["fallos"].append({"regla": DUDA, "nivel": "avisa", "concepto": t[:90], "lugares": [], "oracion": k, "seguro": round(max(p, 1 - p), 2),
                                "texto": f"las reglas dicen «{o['clase']}»; la segunda opinión, que {'sí' if p > .5 else 'no'} afirma algo"})


if __name__ == "__main__":
    try:
        print("modelo en", buscar(bajar=True))
    except ErrorEntrada as e:
        sys.exit(f"ERROR: {e}")
