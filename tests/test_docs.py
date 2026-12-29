"""The documentation quotes real code, and its links lead somewhere."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = [p for p in [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")]]


def flat(s: str) -> str:
    return "\n".join(l.strip() for l in s.strip().splitlines())


class Docs(unittest.TestCase):
    def test_quoted_code(self):
        n = 0
        for p in PAGES:
            t = p.read_text(encoding="utf-8")
            quoted = [(m[1], m[2]) for m in re.finditer(r"From `([^`]+)`:\n\n```\w+\n(.*?)```", t, re.S)]
            quoted += [("core/Chejov.lean", m[1]) for m in re.finditer(r"```lean\n(.*?)```", t, re.S)]
            for source, code in quoted:
                n += 1
                self.assertIn(flat(code), flat((ROOT / source).read_text(encoding="utf-8")), f"{p.name}: not in {source}")
        self.assertGreater(n, 5)

    def test_links(self):
        for p in PAGES:
            for m in re.finditer(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", p.read_text(encoding="utf-8")):
                if not re.match(r"\w+:", m[1]):
                    self.assertTrue((p.parent / m[1]).exists(), f"{p.name}: {m[1]}")

    def test_every_file_is_explained(self):
        t = (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
        for p in (ROOT / "chejov").glob("*.*"):
            if p.stem != "__init__" and p.name != "latex.lua":
                self.assertIn(f"`{p.name}`", t)


if __name__ == "__main__":
    unittest.main()
