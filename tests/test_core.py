import os
import random
import shutil
import unittest

from chejov.check import analyse
from chejov.concepts import occurrences
from chejov.core import search, run_lean, verdicts, export
from tests.test_check import open_document, decide

LEAN = os.environ.get("LEAN") or shutil.which("lean")


def random_case(seed):
    """An abstract document and its verdicts from a naive version that shares nothing with the Lean one."""
    z, n = random.Random(seed), 120
    ds = [(z.randrange(900), z.randrange(n * 3),
           [(z.randrange(900), z.randrange(n * 3), int(z.random() < .02), int(z.random() < .3)) for _ in range(z.randrange(5))])
          for _ in range(n)]
    reached = {i for i, d in enumerate(ds) if any(u[2] for u in d[2])}
    while more := {i for i, d in enumerate(ds) if i not in reached and any(u[1] == ds[j][1] for j in reached for u in d[2])}:
        reached |= more
    wanted = [(int(all(a <= u[0] or u[3] for u in us)), int(any(a < u[0] and u[1] != p for u in us)), int(i in reached))
              for i, (a, p, us) in enumerate(ds)]
    return wanted, "\n".join(";".join([f"{a} {p}", *(" ".join(map(str, u)) for u in us)]) for a, p, us in ds)


@unittest.skipUnless(LEAN, "Lean is missing: set its path in LEAN")
class Core(unittest.TestCase):
    def test_random(self):
        for s in range(4):
            wanted, data = random_case(s)
            self.assertEqual(verdicts(LEAN, data), wanted)

    def test_search_random(self):
        z = random.Random(5)
        random_seq = lambda n: [z.randrange(3) for _ in range(z.randrange(1, n))]
        fs, ts = [random_seq(4) for _ in range(12)], [random_seq(20) for _ in range(60)]
        data = "".join(f"{c} {' '.join(map(str, x))}\n" for c, xs in (("f", fs), ("t", ts), ("m", ts)) for x in xs)
        wanted = []
        for formula in (False, True):
            for t in ts:
                r = []
                for k in range(len(t)):
                    js = [j for j, f in enumerate(fs) if t[k:k + len(f)] == f]
                    length = max((len(fs[j]) for j in js), default=0)
                    r += [f"{k}:{j}" for j in js if not formula or len(fs[j]) == length]
                wanted.append(" ".join(["a", *r]))
        self.assertEqual(run_lean(LEAN, data, "--search"), wanted)

    def test_search_document(self):
        doc = open_document("O erro do bagging e o bagging. Vale $n_A+n$ e $2n$.\n\nO erro.")
        ts = {"bagging": ["bagging"], "erro": ["erro", "erro do bagging"], "$n$": ["$n$"], "$n_A$": ["$n_A$"]}
        r = search(LEAN, doc, ts)
        self.assertEqual({c: len(v) for c, v in r.items()}, {"bagging": 2, "erro": 3, "$n$": 2, "$n_A$": 1})
        self.assertEqual(r, {c: set(v) for c, v in occurrences(doc, ts).items()})

    def test_document(self):
        doc = open_document("Úsase boosting.\n\nChámase \\emph{bagging}.\n\nChámase \\emph{boosting}, un tipo de bagging.\n\n",
                    "Úsase boosting.", roots=["c1/t.tex"])
        cs, data = export(doc, analyse(doc, decide(doc, "bagging", "boosting")))
        self.assertEqual(dict(zip(cs, verdicts(LEAN, data))), {"bagging": (1, 1, 1), "boosting": (0, 1, 1)})


if __name__ == "__main__":
    unittest.main()
