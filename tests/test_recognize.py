import random
import re
import unittest

from chejov.dictionary import load
from chejov.recognize import WORD, Recognizer, hide

R = Recognizer(load())


def sentences(tex):
    t, _ = hide(tex)
    return [" ".join(k.text for k in s) for s in R.phrases(t, R.tokens(t))]


class Recognize(unittest.TestCase):
    def test_hiding_moves_nothing(self):
        pieces = ["a \\emph{matriz de confusión} ", "$x_i$", "% nota\n", "\\cite[sec.~2]{ESL}", "\n\n",
                  "\\begin{equation}y=1\\end{equation}", "erro \\% ", "{", "}", "\\section{Curva ROC}"]
        rng = random.Random(0)
        for _ in range(2000):
            tex = "".join(rng.choice(pieces) for _ in range(rng.randint(0, 12)))
            t, _ = hide(tex)
            self.assertEqual(len(t), len(tex))
            self.assertEqual([i for i, c in enumerate(t) if c == "\n"], [i for i, c in enumerate(tex) if c == "\n"])
            for k in R.tokens(t):
                self.assertEqual(tex[k.pos:k.pos + len(k.text)], k.text)

    def test_every_nominal_is_in_a_phrase(self):
        rng = random.Random(1)
        ws = "a matriz de confusión é unha táboa , función activación usa bagging rapidamente LiDAR .".split()
        for _ in range(2000):
            t = " ".join(rng.choice(ws) for _ in range(rng.randint(0, 15)))
            ks = R.tokens(t)
            self.assertEqual(len(ks), len(WORD.findall(t)))
            nominals = [k for k in ks if k.kind == "nominal"]
            self.assertEqual(nominals, [k for s in R.phrases(t, ks) for k in s if k.kind == "nominal"])

    def test_single_occurrence(self):
        self.assertIn("función de activación", sentences("Chámase \\emph{función de activación}."))

    def test_formatting_does_not_matter(self):
        self.assertEqual(sentences("a \\emph{taxa de Bayes} é"), sentences("a taxa de Bayes é"))

    def test_homographs_and_unknown_words(self):
        self.assertTrue(any("acordo" in f for f in sentences("Mídese o acordo entre árbores.")))
        self.assertTrue(any("LiDAR" in f for f in sentences("Datos obtidos con LiDAR.")))
        self.assertTrue(any("retropropagación" in f for f in sentences("Úsase retropropagación.")))

    def test_nested_braces(self):
        self.assertEqual(sentences("o erro \\rinline{f(function(x) {mtry})} redúcese"), ["erro"])
        with self.assertRaises(ValueError):
            hide("\\cite{abc")

    def test_function_words(self):
        self.assertEqual(sentences("clases que non son matriz"), ["clases", "matriz"])

    def test_noun_in_one_place_noun_everywhere(self):
        self.assertEqual(sentences("Redúcese o nesgo. Hai nesgo e varianza."), ["nesgo", "nesgo e varianza"])

    def test_after_a_number(self):
        self.assertIn("pregues", sentences("validación cruzada de 10 pregues"))

    def test_does_not_cross_boundaries(self):
        for tex in ("erro. matriz", "erro $x$ matriz", "erro\n\nmatriz", "erro, matriz"):
            self.assertEqual(sentences(tex), ["erro", "matriz"])


if __name__ == "__main__":
    unittest.main()
