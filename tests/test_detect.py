import unittest

from chejov.detect import c_value, complete, detect
from chejov.check import analyse
from chejov.concepts import empty_decisions
from chejov.verify import review_certificate
from tests.test_check import open_document


def grades(tex):
    return {p.text: p.grade for p in detect(open_document(tex))[0]}


def findings(tex, d=None):
    doc = open_document(tex)
    d, clues, _ = complete(doc, d or empty_decisions())
    r = analyse(doc, d, clues)
    assert not review_certificate(r, {f.name: f.tex for f in doc.fs})[0]
    return {(f["rule"], f["concept"]) for f in r["findings"]}


class Detect(unittest.TestCase):
    def test_introduced_without_formatting(self):
        for t in ("Isto chámase matriz de confusión.", "O bagging é un método de remostraxe.", "Denomínase curva ROC.",
                  "A retropropagación, isto é, o cálculo do gradiente."):
            self.assertIn("A", grades(t).values(), t)

    def test_not_introduced(self):
        for t in ("Úsase o bagging. O bagging axuda.", "A segunda é a mellor.", "\\section{O bagging é un método}Vale."):
            self.assertNotIn("A", grades(t).values(), t)

    def test_exact_highlight(self):
        g = grades("Úsase \\emph{matriz de confusión} aquí.")
        self.assertEqual(g.get("matriz de confusión"), "A")
        self.assertNotIn("confusión", g)

    def test_specific_to_the_text(self):
        self.assertEqual(grades("Úsase o bagging e a hessiana. A casa é grande.")["hessiana"], "B")
        self.assertNotIn("casa", grades("Úsase o bagging e a hessiana. A casa é grande."))

    def test_symbols(self):
        for t, k in (("O número $m$ de árbores.", "$m$"), ("Sexa $x$ un vector.", "$x$"), ("A mostra (de test) $T$.", "$T$"),
                     ("Vale $q=2$.", "$q$"), ("Con $z\\in\\mathbb{R}$.", "$z$"),
                     ("Vale $2+J$, con $J$ a suma dos pesos.", "$J$"), ("Vale $2+c$, onde $c$ é o tamaño.", "$c$"),
                     ("Xéranse $B$ mostras.", "$B$")):
            self.assertEqual(grades(t).get(k), "A", t)
        self.assertEqual(grades("Vale $2+w$.")["$w$"], "B")
        self.assertNotIn("$\\mathbb{R}$", grades("Con $z\\in\\mathbb{R}$."))

    def test_symbols_without_a_name(self):
        for t in ("Permite aumentar $B$.", "Combina linealmente $B$.", "A clase escolle $B$.", "Con $B$ aumenta a varianza."):
            self.assertEqual(grades(t).get("$B$"), "B", t)

    def test_label(self):
        t = "\\begin{itemize}\\item \\textbf{%s:} vale.\\end{itemize}"
        self.assertNotIn("casa", grades(t % "Casa"))
        self.assertEqual(grades(t % "Bagging").get("bagging"), "A")

    def test_acronyms(self):
        doc = open_document("A característica operativa do receptor (COR) é útil. A COR mide.")
        d, _, _ = complete(doc, empty_decisions())
        self.assertEqual(d["concepts"].get("característica operativa do receptor", {}).get("synonyms"), ["COR"])

    def test_rules(self):
        self.assertIn(("order", "bagging"), findings("Úsase bagging.\n\nChámase bagging.\n\nBagging."))
        self.assertIn(("not-reused", "bagging"), findings("Chámase bagging."))
        self.assertIn(("not-introduced", "bagging"), findings("Úsase bagging.\n\nBagging."))
        self.assertEqual(findings("Chámase bagging.\n\nÚsase bagging."), set())

    def test_formula_explained_in_its_paragraph(self):
        self.assertNotIn(("order", "$J$"), findings("Vale $2+J$, con $J$ a suma dos pesos.\n\nVale $J$."))
        self.assertIn(("order", "$J$"), findings("Vale $2+J$.\n\nUsamos $3+J$, con $J$ a suma dos pesos.\n\nVale $J$."))

    def test_order_of_the_warnings(self):
        v = c_value({("a",): 5, ("a", "b"): 4, ("a", "b", "c"): 3, ("d",): 5, ("e", "a"): 1})
        self.assertAlmostEqual(v[("d",)], 5)
        self.assertAlmostEqual(v[("a",)], 5 - (4 + 3) / 2)       # what appears once does not subtract
        self.assertAlmostEqual(v[("a", "b", "c")], 6)
        self.assertEqual(max(v, key=v.get), ("a", "b", "c"))
        r = detect(open_document("O $x$ e o $x$ e o $y$ son fixos."))[0]
        self.assertEqual({p.text: p.weight for p in r if p.text[0] == "$"}, {"$x$": 2, "$y$": 1})

    def test_the_person_wins(self):
        d = empty_decisions()
        d["words"]["bagging"] = "known"
        self.assertEqual(findings("Úsase bagging.\n\nBagging.", d), set())
        d = {**empty_decisions(), "concepts": {"bagging": {"synonyms": ["embolsado"]}}}
        self.assertEqual(findings("Bagging.\n\nEmbolsado.", d), set())


if __name__ == "__main__":
    unittest.main()
