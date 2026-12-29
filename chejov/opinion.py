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

from .dictionary import DATA
from .document import InputError
from .messages import DOUBTFUL

REPO, COMMIT = "intfloat/multilingual-e5-base", "d128750597153bb5987e10b1c3493a34e5a4502a"
CHECKSUMS = {"config.json": "9dab198f24c8c0879e481cf7822005d5ecbceedbacb390ffafa594e28d31bac4",
         "model.safetensors": "a18a44fad1d0b46ded15928144138cff1135d5cc8233bdd90be5f18822de09a7",
         "special_tokens_map.json": "06e405a36dfe4b9604f484f6a1e619af1a7f7d09e34a8555eb0b77b66318067f",
         "tokenizer.json": "62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626",
         "tokenizer_config.json": "efb5c0d09722e5fe59a462cd2a9976ee216d55b037597d997cd3fe833216da15"}
LAYERS = 9        # out of 12: the middle ones show better what the sentence does than what it is about
CONFIDENT = .6     # below this it stays quiet: little better than chance
MIN_WORDS = 4     # shorter sentences are not enough to have an opinion
WEIGHTS = DATA / "opinion.json"
SKIPPED_KINDS = ("note",)
MISSING = "the second opinion needs «pip install torch transformers» and «py -3 -m chejov.opinion»"


def plain(s: str) -> str:
    """The sentence without LaTeX, as a person would read it."""
    s = re.sub(r"(?m)(?<!\\)%.*$", " ", s)
    s = re.sub(r"\\(?:label|cite|ref|eqref|autoref|[cC]ref)(?:\[[^\]]*\])?\{[^{}]*\}", " ", s)
    s = re.sub(r"\\(?:item|begin|end)\b(?:\{\w+\*?\})?", " ", s).replace("\\%", "%").replace("\\,", " ")
    s = " ".join(re.sub(r"[{}$~\\^_&]", " ", re.sub(r"\\[a-zA-Z]+", " ", s)).split())
    return re.sub(r"\s+([.,;:)])", r"\1", s)


def search(download: bool = False) -> Path:
    """The folder of the model. Stops if something is missing or is not exactly the expected file."""
    try:
        from huggingface_hub import snapshot_download
        p = Path(snapshot_download(REPO, revision=COMMIT, allow_patterns=list(CHECKSUMS), local_files_only=not download))
    except (ImportError, FileNotFoundError) as e:
        raise InputError(MISSING) from e
    for f, s in CHECKSUMS.items():
        if not (p / f).is_file():
            raise InputError(MISSING)
        with open(p / f, "rb") as h:
            if hashlib.file_digest(h, "sha256").hexdigest() != s:
                raise InputError(f"{f}: not the expected model")
    return p


def embedder():
    """sentence -> 768 numbers."""
    p = search()
    try:
        import torch
        from transformers import AutoModel, AutoTokenizer
        from transformers.utils import logging
    except ImportError as e:
        raise InputError(MISSING) from e
    logging.disable_progress_bar()
    torch.set_num_threads(4)
    t = AutoTokenizer.from_pretrained(p, local_files_only=True)
    m = AutoModel.from_pretrained(p, local_files_only=True, dtype=torch.float32).eval()
    m.encoder.layer = m.encoder.layer[:LAYERS]

    def read(sentence: str) -> list[float]:
        with torch.no_grad():
            return m(**t("query: " + sentence, truncation=True, max_length=160, return_tensors="pt")).last_hidden_state[0].mean(0).tolist()
    return read


def clamp(z: float) -> float:
    """Keeps the score of the model within bounds, so that it never decides on its own."""
    return max(-4.6, min(4.6, z))


def probability(weights: dict, x: list[float], kind: str) -> float:
    """How likely it finds that the sentence is a claim, also knowing what the rules said."""
    z = clamp(sum(a * b for a, b in zip(weights["vector"], x, strict=True)) + weights["bias"])
    return 1 / (1 + math.exp(-(weights["model"] * z + weights["kinds"][kind])))


def disagrees(p: float, claims: bool) -> bool:
    """It disagrees with the rules, and is fairly sure."""
    return (1 - p if claims else p) > CONFIDENT


def give_opinion(r: dict, read=None, weights: dict | None = None) -> None:
    """Adds to a result of `analyse` one warning per sentence where the model disagrees with the rules."""
    read, weights = read or embedder(), weights or json.loads(WEIGHTS.read_text(encoding="utf-8"))
    for k, o in enumerate(r["sentences"]):
        t = plain(o["quote"])
        if o["kind"] in SKIPPED_KINDS or len(t.split()) < MIN_WORDS:
            continue
        p = probability(weights, read(t), o["kind"])
        if disagrees(p, o["kind"] == "claim"):
            r["findings"].append({"rule": DOUBTFUL, "level": "warn", "concept": t[:90], "places": [], "sentence": k, "confidence": round(max(p, 1 - p), 2),
                                "text": f"the rules say «{o['kind']}»; the second opinion says it {'claims' if p > .5 else 'does not claim'} something"})


if __name__ == "__main__":
    try:
        print("model in", search(download=True))
    except InputError as e:
        sys.exit(f"ERROR: {e}")
