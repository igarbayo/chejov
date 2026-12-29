import shutil
import tempfile
import unittest
from pathlib import Path

from chejov.afirmaciones import oraciones
from chejov.automatico import detectar
from chejov.diccionario import cargar
from chejov.documento import Documento, ErrorEntrada, leer
from chejov.idioma import IDIOMAS, reconocer
from chejov.reconocer import Reconocedor
from chejov.revisar import convertir, de_txt, descifrar, incluidos, preparar, sin_bibliografia

R = {k: Reconocedor(cargar(k), IDIOMAS[k]) for k in ("es", "en")}


def abrir(k, tex):
    return Documento([leer("a.tex", tex, R[k])], R[k])


class Lenguas(unittest.TestCase):
    def test_reconocer(self):
        self.assertEqual(reconocer("A mostra non se usa, e unha das partes é a que máis pesa."), "gl")
        self.assertEqual(reconocer("La muestra no se usa, y una de las partes es la que más pesa."), "es")
        self.assertEqual(reconocer("The sample is not used and that part of it is the largest."), "en")
        self.assertIsNone(reconocer("x y z 1 2 3"))

    def test_conceptos(self):
        for k, t, c in (("es", "Esto se llama bagging.", "bagging"), ("es", "El bagging es un método de remuestreo.", "bagging"),
                        ("en", "This is called bootstrap aggregation.", "bootstrap aggregation"), ("en", "Heteroscedasticity is a property of the data.", "heteroscedasticity"),
                        ("en", "The random forest (RF) works.", "random forest"),
                        ("es", "Vale $2+J$, con $J$ la suma de los pesos.", "$J$"), ("en", "Let $x$ be a vector.", "$x$"),
                        ("en", "It holds $2+n$, where $n$ is the sample size.", "$n$")):
            g = {p.texto.lower() if p.texto[0] != "$" else p.texto: p.grado for p in detectar(abrir(k, t))[0]}
            self.assertEqual(g.get(c), "A", (t, g))

    def test_afirmaciones(self):
        for k, t, c, e in (("es", "El bagging es mejor.", "afirmación", "sin fundar"), ("en", "Bagging is better.", "afirmación", "sin fundar"),
                           ("es", "El bagging es mejor (Breiman, 2001).", "afirmación", "fundada"), ("en", "Bagging is better [12, 14].", "afirmación", "fundada"),
                           ("es", "Está en el intervalo [1, 2].", "afirmación", "sin fundar"),
                           ("en", "This study shows that bagging is better.", "afirmación", "sin fundar"),
                           ("es", "Este trabajo demuestra que el bagging es mejor.", "afirmación", "sin fundar"),
                           ("es", "Las bacterias se encuentran en el suelo.", "afirmación", "sin fundar"),
                           ("es", "El error se puede reducir con más datos.", "afirmación", "sin fundar"),
                           ("en", "An astronomer is a scientist in the field of astronomy.", "definición", ""),
                           ("es", "Una esfera es una superficie cerrada.", "definición", ""),
                           ("en", "The algorithm is a success.", "afirmación", "sin fundar"),
                           ("en", "We estimated that the error is large.", "afirmación", "sin fundar"),
                           ("en", "A less researched area is the role of reading.", "afirmación", "sin fundar"),
                           ("en", "In this case, we obtain a pilot model.", "paso", ""),
                           ("en", "We find that the error is large.", "afirmación", "sin fundar"),
                           ("en", "Table 2 shows the bias of each method.", "del texto", ""),
                           ("en", "Table 2 shows that bagging is better.", "afirmación", "fundada"),
                           ("es", "Se usa validación cruzada.", "paso", ""), ("en", "We use the bootstrap.", "paso", ""),
                           ("en", "This paper studies bagging.", "del texto", ""), ("es", "¿Es mejor el bagging?", "pregunta", ""),
                           ("en", "Patients were randomly assigned to two groups.", "paso", ""),
                           ("en", "To evaluate the effect of the dose on the error.", "del texto", ""),
                           ("en", "The aim of this study was to measure the error.", "del texto", ""),
                           ("en", "The error was lower in the second group.", "afirmación", "sin fundar"),
                           ("es", "Dado que hay error, construimos un intervalo.", "paso", ""),
                           ("es", "Líneas discontinuas: medias de los datos.", "sin verbo", ""),
                           ("es", "El papel del modelo es esencial, ya que se usa siempre.", "afirmación", "débil"),
                           ("es", "El calor es una forma de energía.", "definición", ""),
                           ("en", "Bagging is called an ensemble.", "definición", ""), ("en", "Assume that the sample is random.", "supuesto", "")):
            o = oraciones(abrir(k, t))[-1]
            self.assertEqual((o.clase, o.estado if e else ""), (c, e), t)
        self.assertEqual(oraciones(abrir("en", "Trees are unstable [3]. Therefore, bagging is better."))[1].estado, "fundada")


class Formatos(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)

    def test_texto(self):
        (self.d / "a.txt").write_text("El 5 % de la muestra & más, y es así por una razón.\n\nBibliografía\nBreiman", encoding="utf-8")
        toml, avisos = preparar([self.d / "a.txt"], self.d / "s", None)
        doc = Documento.abrir(toml)
        self.assertEqual(doc.l.codigo, "es")
        self.assertIn("5 \\% de la muestra \\&", doc.fs[0].tex)
        self.assertNotIn("Breiman", doc.fs[0].tex)
        self.assertEqual(len(avisos), 1)

    def test_bibliografia_solo_al_final(self):
        t = "Referencias\n" + "Texto. " * 50
        self.assertEqual(sin_bibliografia(t), (t, []))

    def test_latex_incluido(self):
        (self.d / "b.tex").write_text("B", encoding="utf-8")
        (self.d / "a.tex").write_text("\\input{b}% \\input{nada}\n", encoding="utf-8")
        self.assertEqual([p.name for p in incluidos(self.d / "a.tex", [])], ["a.tex", "b.tex"])
        (self.d / "a.tex").write_text("\\input{nada}", encoding="utf-8")
        with self.assertRaises(ErrorEntrada):
            incluidos(self.d / "a.tex", [])

    def test_lengua_dudosa(self):
        (self.d / "a.tex").write_text("x", encoding="utf-8")
        (self.d / "doc.toml").write_text('ficheros = ["a.tex"]', encoding="utf-8")
        with self.assertRaises(ErrorEntrada):
            Documento.abrir(self.d / "doc.toml")

    def test_letras_de_formula_partidas(self):
        self.assertEqual(descifrar("el árbol ﬁno".encode() + b" con \xed\xa0\xb5\xed\xb1\x9d y \xed\xa0\xb5."), "el árbol fino con p y \ufffd.")

    def test_txt_antiguo(self):
        (self.d / "a.txt").write_bytes("La regresión.".encode("cp1252"))
        t, avisos = de_txt(self.d / "a.txt")
        self.assertEqual((t, len(avisos)), ("La regresión.", 1))
        (self.d / "a.txt").write_text("La regresión.", encoding="utf-8")
        self.assertEqual(de_txt(self.d / "a.txt"), ("La regresión.", []))

    @unittest.skipUnless(shutil.which("pandoc"), "hace falta pandoc")
    def test_casillas(self):
        (self.d / "a.md").write_text("- [x] Hecho.\n- [ ] Falta.\n", encoding="utf-8")
        t, _ = convertir(self.d / "a.md")
        self.assertNotIn("$", t)
        self.assertIn("Falta.", t)

    @unittest.skipUnless(shutil.which("pandoc"), "hace falta pandoc")
    def test_markdown(self):
        (self.d / "a.md").write_text("# T\n\nSe ve en [esta web](https://e.org/a_b) y [@br].\n\n| A | B |\n|---|---|\n| x | 0.8 |\n\n```\ncódigo\n```\n",
                                     encoding="utf-8")
        t, avisos = convertir(self.d / "a.md")
        for s in ("\\section{T}", "esta web\\cite{https:--e.org-a_b}", "\\cite{br}", "x & 0.8", "\\begin{tabular}"):
            self.assertIn(s, t)
        self.assertNotIn("código", t)
        self.assertEqual(len(avisos), 1)


if __name__ == "__main__":
    unittest.main()
