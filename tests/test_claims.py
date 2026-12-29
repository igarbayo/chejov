import unittest

from chejov.claims import normal_number, sentences, sole_support
from chejov.check import analyse
from chejov.concepts import empty_decisions
from chejov.document import InputError
from chejov.weave import computed
from chejov.verify import review_certificate
from tests.test_check import open_document

TABLE = "\\begin{table}\\begin{tabular}{l}0{,}825\\end{tabular}\\caption{Resultados.}\\label{t}\\end{table}\n\n"


def read(tex, supported=()):
    return [(o.kind, o.state) for o in sentences(open_document(tex), supported)]


def last_one(tex):
    return read(tex)[-1]


class Claims(unittest.TestCase):
    def test_kinds(self):
        for t, c in (("O bagging reduce a varianza.", "claim"), ("Reduce o bagging a varianza?", "question"),
                     ("Isto chámase bagging.", "definition"), ("Sexa $x$ un vector.", "definition"),
                     ("Suponse que a mostra é aleatoria.", "assumption"), ("Neste capítulo explícase o bagging.", "about the text"),
                     ("Úsase validación cruzada.", "step"), ("Obsérvase unha mellora.", "claim"),
                     ("Unha táboa de valores.", "no verb"), ("\\pendente{O bagging reduce a varianza.}", "note")):
            self.assertEqual(last_one(t)[0], c, t)

    def test_about_the_text_but_claims(self):
        for t, c in (("Este traballo demostra que o bagging reduce a varianza.", "claim"), ("Neste capítulo obsérvase que o erro baixa.", "claim"),
                     ("Neste capítulo preséntanse os resultados.", "about the text"), ("Calculamos o erro.", "step"), ("Vemos que o erro baixa.", "claim"),
                     ("Adestraranse os modelos.", "step"), ("Asumimos que a mostra é aleatoria.", "assumption"), ("A distancia pódese medir.", "claim"),
                     ("Figura 4.4: Clasificación que reduce a varianza.", "no verb"), ("Zona na que o erro baixa.", "no verb"),
                     ("O que importa é a varianza.", "claim")):
            self.assertEqual(last_one(t)[0], c, t)

    def test_unsupported(self):
        self.assertEqual(last_one("O bagging é mellor."), ("claim", "unsupported"))
        self.assertEqual(last_one("O bagging mellora, é dicir, gaña.\n\nO \\emph{bagging} é mellor."), ("claim", "unsupported"))

    def test_evidence(self):
        for t in ("O bagging é mellor \\cite[p.~3]{ESL}.", TABLE + "O bagging é mellor (táboa~\\ref{t}).",
                  TABLE + "O bagging chega a un valor de 0{,}825.", TABLE + "O bagging chega a un valor de $0{,}825$."):
            self.assertEqual(last_one(t), ("claim", "supported"), t)

    def test_weak(self):
        for t in ("O bagging é mellor porque promedia.", "O bagging é mellor. A rede é peor \\cite{ESL}."):
            self.assertEqual(read(t)[0], ("claim", "weak"), t)

    def test_number_typed_by_hand(self):
        o = sentences(open_document(TABLE + "O bagging chega a un valor de 0{,}9."))[-1]
        self.assertEqual((o.loose, o.state), (["0{,}9"], "unsupported"))
        self.assertEqual(sentences(open_document("A variable toma valores en $\\{0,1\\}$."))[-1].loose, [])

    def test_inherits(self):
        self.assertEqual(read("A rede é peor \\cite{ESL}. Por iso o bagging é mellor. Isto é importante.")[1:], [("claim", "supported")] * 2)
        self.assertEqual(last_one("A rede é peor \\cite{ESL}.\n\nPor iso o bagging é mellor.")[1], "unsupported")
        self.assertEqual(last_one("A rede é peor. Por iso o bagging é mellor.")[1], "unsupported")
        t = "A rede é peor por dous motivos \\cite{ESL}:\\begin{itemize}\\item O custo é maior.\\item A escala é importante.\\end{itemize}"
        self.assertEqual(read(t), [("claim", "supported")] * 3)

    def test_sole_support(self):
        t = ("A rede é peor \\cite{ESL}. Por iso o bagging é mellor.\n\nO erro é maior \\cite[p.~3]{ESL}.\n\n"
             "O custo é menor \\cite{ESL,RAM}.\n\nA escala é importante \\cite{RAM}. Isto é relevante \\cite{ESL}.\n\nO modelo é bo.")
        doc = open_document(t)
        self.assertEqual(sole_support(doc, sentences(doc)), {"ESL": [0, 1, 2], "RAM": [4]})
        r = analyse(doc, empty_decisions(), {})
        texts = {f.name: f.tex for f in doc.fs}
        self.assertEqual(review_certificate(r, texts)[0], [])
        for bad in ({"ESL": [0, 1]}, {"ESL": [0, 1, 2, 3]}):
            self.assertTrue(review_certificate({**r, "sole_support": bad}, texts)[0])

    def test_person(self):
        t = "O bagging é mellor. Isto é importante."
        f = [{"quote": "O bagging é mellor", "reason": "coñecido"}]
        self.assertEqual(read(t, f), [("claim", "supported")] * 2)
        for wrong in ([{"quote": "non está", "reason": "x"}], [{"quote": "é", "reason": "x"}], [{"quote": "O bagging", "reason": " "}]):
            with self.assertRaises(InputError):
                read(t, wrong)
        with self.assertRaises(InputError):
            read("O bagging é mellor \\cite{ESL}.", f)

    def test_number(self):
        self.assertEqual({normal_number(x) for x in ("42\\,484", "42.484", "42484")}, {"42484"})
        self.assertEqual({normal_number(x) for x in ("0{,}252", "0.252", "0,252")}, {"0.252"})

    def test_computed(self):
        mapping = [1, 1]
        self.assertEqual(computed("A\nVale \\rinline{f({1})} e \\rinline{b}.", "A\nVale 12 e 3.", mapping), [(7, 9, 2, "f({1})"), (12, 13, 2, "b")])
        self.assertEqual(mapping, [1, 2])
        with self.assertRaises(SystemExit):
            computed("Vale \\rinline{a}.", "Outra cousa.", [1])

    def test_verifier(self):
        doc = open_document("A rede é peor \\cite{ESL}. Por iso o bagging é mellor.\n\nO bagging é importante.")
        texts = {f.name: f.tex for f in doc.fs}
        r = analyse(doc, empty_decisions(), {})
        self.assertEqual(review_certificate(r, texts)[0], [])
        self.assertEqual([f["rule"] for f in r["findings"]], ["unsupported"])
        for k, field_name, value in ((0, "state", "unsupported"), (1, "path", [1]), (1, "state", "weak"), (2, "quote", "outra")):
            bad = {**r, "sentences": [dict(o) for o in r["sentences"]]}
            bad["sentences"][k][field_name] = value
            self.assertTrue(review_certificate(bad, texts)[0], field_name)


if __name__ == "__main__":
    unittest.main()
