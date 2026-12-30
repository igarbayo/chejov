import unittest

from chejov.detect import complete
from chejov.check import analyse
from chejov.concepts import empty_decisions
from chejov.report import report
from chejov.messages import RULES, message
from tests.test_check import open_document


def show_all(tex):
    doc = open_document(tex)
    d, clues, rest = complete(doc, empty_decisions())
    r = analyse(doc, d, clues)
    r["rest"] = rest
    return doc, d, r


class Messages(unittest.TestCase):
    def test_codes_are_different(self):
        self.assertEqual(len({c for c, *_ in RULES.values()}), len(RULES))

    def test_underlines_what_it_says(self):
        doc, _, r = show_all("Primeira liña.\nÚsase o bagging moito.\n\nChámase bagging.\n\nVale o bagging.")
        m = message(doc, r, next(f for f in r["findings"] if f["rule"] == "order")).splitlines()
        self.assertTrue(m[0].startswith("error[CH01]"))
        for k in (3, 7):
            u, v = m[k + 1].index("^"), m[k + 1].rindex("^") + 1
            self.assertEqual(m[k][u:v], "bagging")
        self.assertIn(":2", m[1])

    def test_every_finding_has_a_message(self):
        doc, d, r = show_all("O bagging é mellor. A hessiana é peor porque si.\n\nChámase \\emph{AUC}, e $B$.")
        self.assertTrue({"unsupported", "weak-support", "not-introduced", "not-reused"} <= {f["rule"] for f in r["findings"]})
        for f in r["findings"]:
            self.assertIn("-->", message(doc, r, f))
        h = report(doc, d, r)
        self.assertEqual(h.count("<table"), h.count("</table>"))
        self.assertEqual(h.count("<details"), h.count("</details>"))
        self.assertIn("<svg", h)
        self.assertNotIn("<li></li>", h)


if __name__ == "__main__":
    unittest.main()
