import random
import re
import unittest

from chejov.diccionario import cargar
from chejov.reconocer import PALABRA, Reconocedor, tapar

R = Reconocedor(cargar())


def frases(tex):
    t, _ = tapar(tex)
    return [" ".join(k.texto for k in s) for s in R.sintagmas(t, R.tokens(t))]


class Reconocer(unittest.TestCase):
    def test_tapar_no_mueve_nada(self):
        piezas = ["a \\emph{matriz de confusión} ", "$x_i$", "% nota\n", "\\cite[sec.~2]{ESL}", "\n\n",
                  "\\begin{equation}y=1\\end{equation}", "erro \\% ", "{", "}", "\\section{Curva ROC}"]
        azar = random.Random(0)
        for _ in range(2000):
            tex = "".join(azar.choice(piezas) for _ in range(azar.randint(0, 12)))
            t, _ = tapar(tex)
            self.assertEqual(len(t), len(tex))
            self.assertEqual([i for i, c in enumerate(t) if c == "\n"], [i for i, c in enumerate(tex) if c == "\n"])
            for k in R.tokens(t):
                self.assertEqual(tex[k.pos:k.pos + len(k.texto)], k.texto)

    def test_todo_nominal_esta_en_un_sintagma(self):
        azar = random.Random(1)
        ws = "a matriz de confusión é unha táboa , función activación usa bagging rapidamente LiDAR .".split()
        for _ in range(2000):
            t = " ".join(azar.choice(ws) for _ in range(azar.randint(0, 15)))
            ks = R.tokens(t)
            self.assertEqual(len(ks), len(PALABRA.findall(t)))
            nominales = [k for k in ks if k.clase == "nominal"]
            self.assertEqual(nominales, [k for s in R.sintagmas(t, ks) for k in s if k.clase == "nominal"])

    def test_una_sola_aparicion(self):
        self.assertIn("función de activación", frases("Chámase \\emph{función de activación}."))

    def test_el_formato_no_influye(self):
        self.assertEqual(frases("a \\emph{taxa de Bayes} é"), frases("a taxa de Bayes é"))

    def test_homografos_y_desconocidas(self):
        self.assertTrue(any("acordo" in f for f in frases("Mídese o acordo entre árbores.")))
        self.assertTrue(any("LiDAR" in f for f in frases("Datos obtidos con LiDAR.")))
        self.assertTrue(any("retropropagación" in f for f in frases("Úsase retropropagación.")))

    def test_llaves_anidadas(self):
        self.assertEqual(frases("o erro \\rinline{f(function(x) {mtry})} redúcese"), ["erro"])
        with self.assertRaises(ValueError):
            tapar("\\cite{abc")

    def test_palabras_de_funcion(self):
        self.assertEqual(frases("clases que non son matriz"), ["clases", "matriz"])

    def test_nombre_en_un_sitio_nombre_en_todos(self):
        self.assertEqual(frases("Redúcese o nesgo. Hai nesgo e varianza."), ["nesgo", "nesgo e varianza"])

    def test_tras_cifra(self):
        self.assertIn("pregues", frases("validación cruzada de 10 pregues"))

    def test_no_cruza_fronteras(self):
        for tex in ("erro. matriz", "erro $x$ matriz", "erro\n\nmatriz", "erro, matriz"):
            self.assertEqual(frases(tex), ["erro", "matriz"])


if __name__ == "__main__":
    unittest.main()
