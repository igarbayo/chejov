import unittest

from chejov.automatico import c_value, completar, detectar
from chejov.comprobar import analizar
from chejov.conceptos import vacias
from chejov.verificar import repasar
from tests.test_comprobar import abrir


def grados(tex):
    return {p.texto: p.grado for p in detectar(abrir(tex))[0]}


def fallos(tex, d=None):
    doc = abrir(tex)
    d, pistas, _ = completar(doc, d or vacias())
    r = analizar(doc, d, pistas)
    assert not repasar(r, {f.nombre: f.tex for f in doc.fs})[0]
    return {(f["regla"], f["concepto"]) for f in r["fallos"]}


class Automatico(unittest.TestCase):
    def test_se_presenta_sin_formato(self):
        for t in ("Isto chámase matriz de confusión.", "O bagging é un método de remostraxe.", "Denomínase curva ROC.",
                  "A retropropagación, isto é, o cálculo do gradiente."):
            self.assertIn("A", grados(t).values(), t)

    def test_no_lo_presenta(self):
        for t in ("Úsase o bagging. O bagging axuda.", "A segunda é a mellor.", "\\section{O bagging é un método}Vale."):
            self.assertNotIn("A", grados(t).values(), t)

    def test_destacado_exacto(self):
        g = grados("Úsase \\emph{matriz de confusión} aquí.")
        self.assertEqual(g.get("matriz de confusión"), "A")
        self.assertNotIn("confusión", g)

    def test_propio_del_texto(self):
        self.assertEqual(grados("Úsase o bagging e a hessiana. A casa é grande.")["hessiana"], "B")
        self.assertNotIn("casa", grados("Úsase o bagging e a hessiana. A casa é grande."))

    def test_simbolos(self):
        for t, k in (("O número $m$ de árbores.", "$m$"), ("Sexa $x$ un vector.", "$x$"), ("A mostra (de test) $T$.", "$T$"),
                     ("Vale $q=2$.", "$q$"), ("Con $z\\in\\mathbb{R}$.", "$z$"),
                     ("Vale $2+J$, con $J$ a suma dos pesos.", "$J$"), ("Vale $2+c$, onde $c$ é o tamaño.", "$c$"),
                     ("Xéranse $B$ mostras.", "$B$")):
            self.assertEqual(grados(t).get(k), "A", t)
        self.assertEqual(grados("Vale $2+w$.")["$w$"], "B")
        self.assertNotIn("$\\mathbb{R}$", grados("Con $z\\in\\mathbb{R}$."))

    def test_simbolos_sin_nombre(self):
        for t in ("Permite aumentar $B$.", "Combina linealmente $B$.", "A clase escolle $B$.", "Con $B$ aumenta a varianza."):
            self.assertEqual(grados(t).get("$B$"), "B", t)

    def test_rotulo(self):
        t = "\\begin{itemize}\\item \\textbf{%s:} vale.\\end{itemize}"
        self.assertNotIn("casa", grados(t % "Casa"))
        self.assertEqual(grados(t % "Bagging").get("bagging"), "A")

    def test_siglas(self):
        doc = abrir("A característica operativa do receptor (COR) é útil. A COR mide.")
        d, _, _ = completar(doc, vacias())
        self.assertEqual(d["conceptos"].get("característica operativa do receptor", {}).get("sinonimos"), ["COR"])

    def test_reglas(self):
        self.assertIn(("orden", "bagging"), fallos("Úsase bagging.\n\nChámase bagging.\n\nBagging."))
        self.assertIn(("retomar", "bagging"), fallos("Chámase bagging."))
        self.assertIn(("sin-presentar", "bagging"), fallos("Úsase bagging.\n\nBagging."))
        self.assertEqual(fallos("Chámase bagging.\n\nÚsase bagging."), set())

    def test_formula_explicada_en_su_parrafo(self):
        self.assertNotIn(("orden", "$J$"), fallos("Vale $2+J$, con $J$ a suma dos pesos.\n\nVale $J$."))
        self.assertIn(("orden", "$J$"), fallos("Vale $2+J$.\n\nUsamos $3+J$, con $J$ a suma dos pesos.\n\nVale $J$."))

    def test_orden_de_los_avisos(self):
        v = c_value({("a",): 5, ("a", "b"): 4, ("a", "b", "c"): 3, ("d",): 5, ("e", "a"): 1})
        self.assertAlmostEqual(v[("d",)], 5)
        self.assertAlmostEqual(v[("a",)], 5 - (4 + 3) / 2)       # lo que sale una vez no resta
        self.assertAlmostEqual(v[("a", "b", "c")], 6)
        self.assertEqual(max(v, key=v.get), ("a", "b", "c"))
        r = detectar(abrir("O $x$ e o $x$ e o $y$ son fixos."))[0]
        self.assertEqual({p.texto: p.peso for p in r if p.texto[0] == "$"}, {"$x$": 2, "$y$": 1})

    def test_manda_la_persona(self):
        d = vacias()
        d["palabras"]["bagging"] = "conocido"
        self.assertEqual(fallos("Úsase bagging.\n\nBagging.", d), set())
        d = {**vacias(), "conceptos": {"bagging": {"sinonimos": ["embolsado"]}}}
        self.assertEqual(fallos("Bagging.\n\nEmbolsado.", d), set())


if __name__ == "__main__":
    unittest.main()
