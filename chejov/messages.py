"""Findings the way a compiler gives them: code, exact place, underlined sentence, where it is introduced and what to do."""
import re

from .document import Document

DOUBTFUL = "doubtful"
# rule -> (code, title, what to do). The codes never change: they are quoted in exceptions and in conversations.
RULES = {
    "order": ("CH01", "Used before it is introduced", "Introduce it earlier, or point with \\ref to the section where it is introduced."),
    "not-introduced": ("CH02", "Used and never introduced", "Say what it is in a sentence the first time, or mark it as known. The ones that repeat most on their own come first, and they tend to matter most."),
    "not-reused": ("CH03", "Introduced and never used again", "Use it later on, or remove it."),
    "leads-nowhere": ("CH04", "Leads nowhere", "It is not used in the roots, and it does not help introduce anything that is used in them."),
    "new-at-end": ("CH05", "New in the conclusions", "Introduce it earlier."),
    "unsupported": ("CH06", "Claims with nothing behind them", "Cite a source, point to the table or figure that shows it, or remove it. If it needs no support, say so in doc.toml with [[supported]]."),
    "weak-support": ("CH07", "Claims with weak support", "There is a reason or a citation nearby, but the sentence does not point to its evidence. Check that it is clear where it comes from."),
    "not-found": ("CH08", "In the list, but not in the text", "Remove it from the list, or check how it is spelled."),
    "undecided": ("CH09", "Not classified", "Classify it with chejov.classify. Until then, the report is not complete."),
    "stale-exception": ("CH10", "Exception that is no longer needed", "Remove it from doc.toml."),
    DOUBTFUL: ("CH11", "The second opinion disagrees", "Look at the sentence: either the rule got its kind wrong, or the sentence is hard to understand. No other result changes."),
}
WIDTH = 100


def code(rule: str) -> str:
    """Fixed code of a rule; custom rules use their own name."""
    return RULES[rule][0] if rule in RULES else f"CH:{rule}"


def fragment(doc: Document, i: int, a: int, b: int, says: str) -> list[str]:
    """The line of text with the relevant part underlined, cut to fit."""
    f = doc.fs[i]
    u, v = f.tex.rfind("\n", 0, a) + 1, f.tex.find("\n", a)
    v = len(f.tex) if v < 0 else v
    b = min(b, v)
    x = max(u, a - WIDTH // 2)
    y = min(v, max(b, x + WIDTH))
    before = ("…" if x > u else "") + f.tex[x:a]
    line = re.sub(r"\s", " ", before + f.tex[a:y] + ("…" if y < v else ""))
    n = str(f.line(a))
    m = " " * len(n)
    return [f"{m}--> {doc.where(i, a)}", f"{m} |", f"{n} | {line}", f"{m} | {' ' * len(before)}{'^' * max(1, b - a)} {says}"]


def message(doc: Document, r: dict, f: dict) -> str:
    """One finding as text, with the lines it refers to."""
    index_of = {x.name: i for i, x in enumerate(doc.fs)}
    heading, advice = RULES.get(f["rule"], ("", f"rule «{f['rule']}»", ""))[1:]
    level = "error" if f["level"] == "block" else "warning"
    o = [f"{level}[{code(f['rule'])}]: {heading[0].lower() + heading[1:]}: {f['concept']}"]
    c = r["concepts"].get(f["concept"]) or r.get("candidates", {}).get(f["concept"])
    if "sentence" in f:
        x = r["sentences"][f["sentence"]]
        o += fragment(doc, index_of[x["file"]], x["start"], x["end"], f["text"])
    elif c:
        ap = [(index_of[n], a, b) for n, a, b, _ in c["occurrences"]]
        if f["rule"] == "order":
            o += fragment(doc, *ap[f["uses"][0]], "used here" + (f", and {len(f['uses']) - 1} more" if len(f["uses"]) > 1 else ""))
        if "introduced" in c:
            o += fragment(doc, *ap[c["introduced"]], "introduced here: " + "; ".join(c["evidence"]))
        else:
            o += fragment(doc, *next(x for x in ap if not doc.fs[x[0]].in_heading(x[1])), "; ".join(c["evidence"]))
    else:
        o += [f"   --> {x}" for x in f["places"][:3]] + [f"   = {f['text']}"]
    return "\n".join(o + ([f"   = help: {advice}"] if advice else [])) + "\n"
