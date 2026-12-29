import shutil
import tempfile
import unittest
from pathlib import Path

from chejov.claims import sentences
from chejov.detect import detect
from chejov.dictionary import load
from chejov.document import Document, InputError, read
from chejov.language import LANGUAGES, detect_language
from chejov.recognize import Recognizer
from chejov.review import convert, from_txt, decode, included, prepare, without_bibliography

R = {k: Recognizer(load(k), LANGUAGES[k]) for k in ("es", "en")}


def open_document(k, tex):
    return Document([read("a.tex", tex, R[k])], R[k])


class Languages(unittest.TestCase):
    def test_detect_language(self):
        self.assertEqual(detect_language("A mostra non se usa, e unha das partes é a que máis pesa."), "gl")
        self.assertEqual(detect_language("La muestra no se usa, y una de las partes es la que más pesa."), "es")
        self.assertEqual(detect_language("The sample is not used and that part of it is the largest."), "en")
        self.assertIsNone(detect_language("x y z 1 2 3"))

    def test_concepts(self):
        for k, t, c in (("es", "Esto se llama bagging.", "bagging"), ("es", "El bagging es un método de remuestreo.", "bagging"),
                        ("en", "This is called bootstrap aggregation.", "bootstrap aggregation"), ("en", "Heteroscedasticity is a property of the data.", "heteroscedasticity"),
                        ("en", "The random forest (RF) works.", "random forest"),
                        ("es", "Vale $2+J$, con $J$ la suma de los pesos.", "$J$"), ("en", "Let $x$ be a vector.", "$x$"),
                        ("en", "It holds $2+n$, where $n$ is the sample size.", "$n$")):
            g = {p.text.lower() if p.text[0] != "$" else p.text: p.grade for p in detect(open_document(k, t))[0]}
            self.assertEqual(g.get(c), "A", (t, g))

    def test_claims(self):
        for k, t, c, e in (("es", "El bagging es mejor.", "claim", "unsupported"), ("en", "Bagging is better.", "claim", "unsupported"),
                           ("es", "El bagging es mejor (Breiman, 2001).", "claim", "supported"), ("en", "Bagging is better [12, 14].", "claim", "supported"),
                           ("es", "Está en el intervalo [1, 2].", "claim", "unsupported"),
                           ("en", "This study shows that bagging is better.", "claim", "unsupported"),
                           ("es", "Este trabajo demuestra que el bagging es mejor.", "claim", "unsupported"),
                           ("es", "Las bacterias se encuentran en el suelo.", "claim", "unsupported"),
                           ("es", "El error se puede reducir con más datos.", "claim", "unsupported"),
                           ("en", "An astronomer is a scientist in the field of astronomy.", "definition", ""),
                           ("es", "Una esfera es una superficie cerrada.", "definition", ""),
                           ("en", "The algorithm is a success.", "claim", "unsupported"),
                           ("en", "We estimated that the error is large.", "claim", "unsupported"),
                           ("en", "A less researched area is the role of reading.", "claim", "unsupported"),
                           ("en", "In this case, we obtain a pilot model.", "step", ""),
                           ("en", "We find that the error is large.", "claim", "unsupported"),
                           ("en", "Table 2 shows the bias of each method.", "about the text", ""),
                           ("en", "Table 2 shows that bagging is better.", "claim", "supported"),
                           ("es", "Se usa validación cruzada.", "step", ""), ("en", "We use the bootstrap.", "step", ""),
                           ("en", "This paper studies bagging.", "about the text", ""), ("es", "¿Es mejor el bagging?", "question", ""),
                           ("en", "Patients were randomly assigned to two groups.", "step", ""),
                           ("en", "To evaluate the effect of the dose on the error.", "about the text", ""),
                           ("en", "The aim of this study was to measure the error.", "about the text", ""),
                           ("en", "The error was lower in the second group.", "claim", "unsupported"),
                           ("es", "Dado que hay error, construimos un intervalo.", "step", ""),
                           ("es", "Líneas discontinuas: medias de los datos.", "no verb", ""),
                           ("es", "El papel del modelo es esencial, ya que se usa siempre.", "claim", "weak"),
                           ("es", "El calor es una forma de energía.", "definition", ""),
                           ("en", "Bagging is called an ensemble.", "definition", ""), ("en", "Assume that the sample is random.", "assumption", "")):
            o = sentences(open_document(k, t))[-1]
            self.assertEqual((o.kind, o.state if e else ""), (c, e), t)
        self.assertEqual(sentences(open_document("en", "Trees are unstable [3]. Therefore, bagging is better."))[1].state, "supported")


class Formats(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)

    def test_text(self):
        (self.d / "a.txt").write_text("El 5 % de la muestra & más, y es así por una razón.\n\nBibliografía\nBreiman", encoding="utf-8")
        toml, warnings = prepare([self.d / "a.txt"], self.d / "s", None)
        doc = Document.open_document(toml)
        self.assertEqual(doc.l.code, "es")
        self.assertIn("5 \\% de la muestra \\&", doc.fs[0].tex)
        self.assertNotIn("Breiman", doc.fs[0].tex)
        self.assertEqual(len(warnings), 1)

    def test_bibliography_only_at_the_end(self):
        t = "Referencias\n" + "Texto. " * 50
        self.assertEqual(without_bibliography(t), (t, []))

    def test_included_latex(self):
        (self.d / "b.tex").write_text("B", encoding="utf-8")
        (self.d / "a.tex").write_text("\\input{b}% \\input{nada}\n", encoding="utf-8")
        self.assertEqual([p.name for p in included(self.d / "a.tex", [])], ["a.tex", "b.tex"])
        (self.d / "a.tex").write_text("\\input{nada}", encoding="utf-8")
        with self.assertRaises(InputError):
            included(self.d / "a.tex", [])

    def test_unclear_language(self):
        (self.d / "a.tex").write_text("x", encoding="utf-8")
        (self.d / "doc.toml").write_text('files = ["a.tex"]', encoding="utf-8")
        with self.assertRaises(InputError):
            Document.open_document(self.d / "doc.toml")

    def test_split_formula_letters(self):
        self.assertEqual(decode("el árbol ﬁno".encode() + b" con \xed\xa0\xb5\xed\xb1\x9d y \xed\xa0\xb5."), "el árbol fino con p y \ufffd.")

    def test_old_txt(self):
        (self.d / "a.txt").write_bytes("La regresión.".encode("cp1252"))
        t, warnings = from_txt(self.d / "a.txt")
        self.assertEqual((t, len(warnings)), ("La regresión.", 1))
        (self.d / "a.txt").write_text("La regresión.", encoding="utf-8")
        self.assertEqual(from_txt(self.d / "a.txt"), ("La regresión.", []))

    @unittest.skipUnless(shutil.which("pandoc"), "pandoc is needed")
    def test_checkboxes(self):
        (self.d / "a.md").write_text("- [x] Hecho.\n- [ ] Falta.\n", encoding="utf-8")
        t, _ = convert(self.d / "a.md")
        self.assertNotIn("$", t)
        self.assertIn("Falta.", t)

    @unittest.skipUnless(shutil.which("pandoc"), "pandoc is needed")
    def test_markdown(self):
        (self.d / "a.md").write_text("# T\n\nSe ve en [esta web](https://e.org/a_b) y [@br].\n\n| A | B |\n|---|---|\n| x | 0.8 |\n\n```\ncódigo\n```\n",
                                     encoding="utf-8")
        t, warnings = convert(self.d / "a.md")
        for s in ("\\section{T}", "esta web\\cite{https:--e.org-a_b}", "\\cite{br}", "x & 0.8", "\\begin{tabular}"):
            self.assertIn(s, t)
        self.assertNotIn("código", t)
        self.assertEqual(len(warnings), 1)


if __name__ == "__main__":
    unittest.main()
