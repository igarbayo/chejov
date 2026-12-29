"""Second opinion on the claims, off by default. The rules decide; this only marks as doubtful the sentences where it disagrees.

It uses a language model that runs on this computer (multilingual-e5-base, MIT): nothing is sent anywhere. The model turns
the sentence into numbers, and a logistic regression (`data/opinion.json`) combines them with what the rules say. It never
changes the kind, the state or the other findings. Each sentence is looked at on its own, so editing one does not affect
another.

py -3 -m chejov.opinion           downloads the model (1.1 GB), with fixed commit and SHA-256
"""
import hashlib
import json
import math
import re
import sys
from pathlib import Path

from .dictionary import DATOS
from .document import ErrorEntrada
from .messages import DUDA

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
NO_OPINA = ("note",)
FALTA = "the second opinion needs «pip install torch transformers» and «py -3 -m chejov.opinion»"


def llano(s: str) -> str:
    """The sentence without LaTeX, as a person would read it."""
    s = re.sub(r"(?m)(?<!\\)%.*$", " ", s)
    s = re.sub(r"\\(?:label|cite|ref|eqref|autoref|[cC]ref)(?:\[[^\]]*\])?\{[^{}]*\}", " ", s)
    s = re.sub(r"\\(?:item|begin|end)\b(?:\{\w+\*?\})?", " ", s).replace("\\%", "%").replace("\\,", " ")
    s = " ".join(re.sub(r"[{}$~\\^_&]", " ", re.sub(r"\\[a-zA-Z]+", " ", s)).split())
    return re.sub(r"\s+([.,;:)])", r"\1", s)


def buscar(bajar: bool = False) -> Path:
    """The folder of the model. Stops if something is missing or is not exactly the expected file."""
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
                raise ErrorEntrada(f"{f}: not the expected model")
    return p


def lector():
    """sentence -> 768 numbers."""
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
    """How likely it finds that the sentence is a claim, also knowing what the rules said."""
    z = acotar(sum(a * b for a, b in zip(pesos["vector"], x, strict=True)) + pesos["bias"])
    return 1 / (1 + math.exp(-(pesos["model"] * z + pesos["kinds"][clase])))


def contraria(p: float, afirma: bool) -> bool:
    """It disagrees with the rules, and is fairly sure."""
    return (1 - p if afirma else p) > SEGURO


def opinar(r: dict, leer=None, pesos: dict | None = None) -> None:
    """Adds to a result of `analizar` one warning per sentence where the model disagrees with the rules."""
    leer, pesos = leer or lector(), pesos or json.loads(PESOS.read_text(encoding="utf-8"))
    for k, o in enumerate(r["sentences"]):
        t = llano(o["quote"])
        if o["kind"] in NO_OPINA or len(t.split()) < PALABRAS:
            continue
        p = probabilidad(pesos, leer(t), o["kind"])
        if contraria(p, o["kind"] == "claim"):
            r["findings"].append({"rule": DUDA, "level": "warn", "concept": t[:90], "places": [], "sentence": k, "confidence": round(max(p, 1 - p), 2),
                                "text": f"the rules say «{o['kind']}»; the second opinion says it {'claims' if p > .5 else 'does not claim'} something"})


if __name__ == "__main__":
    try:
        print("model in", buscar(bajar=True))
    except ErrorEntrada as e:
        sys.exit(f"ERROR: {e}")
