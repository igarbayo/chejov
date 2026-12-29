"""Writes the list to classify: one row per word, with the phrases it appears in."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

from .dictionary import load
from .language import LANGUAGES, detect_language
from .recognize import Recognizer, hide


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("tex", nargs="+", type=Path)
    a.add_argument("--output", type=Path, required=True)
    a.add_argument("--language", choices=sorted(LANGUAGES), help="detected if missing")
    x = a.parse_args()
    x.output.mkdir(parents=True, exist_ok=True)
    language = x.language or detect_language("\n".join(f.read_text(encoding="utf-8") for f in x.tex))
    if not language:
        a.error("cannot tell the language: add --language")
    r, kinds, hidden = Recognizer(load(language), LANGUAGES[language]), Counter(), Counter()
    docs = []
    for f in x.tex:
        t, c = hide(f.read_text(encoding="utf-8"))
        hidden += c
        docs.append((f, t, r.tokens(t)))
    forms = {k.text.lower() for _, _, ks in docs for k in ks}
    rows, uses, first, set_apart, maximal = defaultdict(set), Counter(), {}, Counter(), set()
    for f, t, ks in docs:
        kinds.update(k.kind for k in ks)
        set_apart.update((k.kind, k.text.lower()) for k in ks if k.kind != "nominal")
        for s in r.phrases(t, ks):
            sentence = " ".join(k.text.lower() for k in s)
            maximal.add(sentence)
            for k in s:
                if k.kind == "nominal":
                    l = r.lemma(k.text, forms)
                    rows[l].add(sentence)
                    uses[l] += 1
                    first.setdefault(l, f"{f.parent.name}/{f.name}:{t.count(chr(10), 0, k.pos) + 1}")
    with open(x.output / "words.tsv", "w", encoding="utf-8", newline="\n") as g:
        g.write("decision\tword\tuses\tfirst\tphrases\n")
        for l in sorted(rows, key=lambda l: (-uses[l], l)):
            g.write(f"\t{l}\t{uses[l]}\t{first[l]}\t{' | '.join(sorted(rows[l]))}\n")
    with open(x.output / "discarded.tsv", "w", encoding="utf-8", newline="\n") as g:
        g.write("reason\twhat\ttimes\n")
        set_apart.update({("hidden", k): n for k, n in hidden.items()})
        for (m, k), n in sorted(set_apart.items(), key=lambda z: (z[0][0], -z[1], z[0][1])):
            g.write(f"{m}\t{k}\t{n}\n")
    print(f"words read {sum(kinds.values())}: {dict(sorted(kinds.items()))}")
    print(f"words to classify {len(rows)}; maximal phrases {len(maximal)}; discarded forms {len(set_apart)}")


if __name__ == "__main__":
    main()
