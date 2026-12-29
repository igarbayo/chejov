import unittest

from chejov.claims import numero, oraciones, sosten
from chejov.check import analizar
from chejov.concepts import vacias
from chejov.document import ErrorEntrada
from chejov.weave import calculos
from chejov.verify import repasar
from tests.test_check import abrir

TABLA = "\\begin{table}\\begin{tabular}{l}0{,}825\\end{tabular}\\caption{Resultados.}\\label{t}\\end{table}\n\n"


def leer(tex, fundadas=()):
    return [(o.clase, o.estado) for o in oraciones(abrir(tex), fundadas)]


def uno(tex):
    return leer(tex)[-1]


class Afirmaciones(unittest.TestCase):
    def test_que_es(self):
        for t, c in (("O bagging reduce a varianza.", "claim"), ("Reduce o bagging a varianza?", "question"),
                     ("Isto chámase bagging.", "definition"), ("Sexa $x$ un vector.", "definition"),
                     ("Suponse que a mostra é aleatoria.", "assumption"), ("Neste capítulo explícase o bagging.", "about the text"),
                     ("Úsase validación cruzada.", "step"), ("Obsérvase unha mellora.", "claim"),
                     ("Unha táboa de valores.", "no verb"), ("\\pendente{O bagging reduce a varianza.}", "note")):
            self.assertEqual(uno(t)[0], c, t)

    def test_habla_do_texto_e_afirma(self):
        for t, c in (("Este traballo demostra que o bagging reduce a varianza.", "claim"), ("Neste capítulo obsérvase que o erro baixa.", "claim"),
                     ("Neste capítulo preséntanse os resultados.", "about the text"), ("Calculamos o erro.", "step"), ("Vemos que o erro baixa.", "claim"),
                     ("Adestraranse os modelos.", "step"), ("Asumimos que a mostra é aleatoria.", "assumption"), ("A distancia pódese medir.", "claim"),
                     ("Figura 4.4: Clasificación que reduce a varianza.", "no verb"), ("Zona na que o erro baixa.", "no verb"),
                     ("O que importa é a varianza.", "claim")):
            self.assertEqual(uno(t)[0], c, t)

    def test_sin_nada(self):
        self.assertEqual(uno("O bagging é mellor."), ("claim", "unsupported"))
        self.assertEqual(uno("O bagging mellora, é dicir, gaña.\n\nO \\emph{bagging} é mellor."), ("claim", "unsupported"))

    def test_pruebas(self):
        for t in ("O bagging é mellor \\cite[p.~3]{ESL}.", TABLA + "O bagging é mellor (táboa~\\ref{t}).",
                  TABLA + "O bagging chega a un valor de 0{,}825.", TABLA + "O bagging chega a un valor de $0{,}825$."):
            self.assertEqual(uno(t), ("claim", "supported"), t)

    def test_flojo(self):
        for t in ("O bagging é mellor porque promedia.", "O bagging é mellor. A rede é peor \\cite{ESL}."):
            self.assertEqual(leer(t)[0], ("claim", "weak"), t)

    def test_cifra_a_mano(self):
        o = oraciones(abrir(TABLA + "O bagging chega a un valor de 0{,}9."))[-1]
        self.assertEqual((o.sueltas, o.estado), (["0{,}9"], "unsupported"))
        self.assertEqual(oraciones(abrir("A variable toma valores en $\\{0,1\\}$."))[-1].sueltas, [])

    def test_hereda(self):
        self.assertEqual(leer("A rede é peor \\cite{ESL}. Por iso o bagging é mellor. Isto é importante.")[1:], [("claim", "supported")] * 2)
        self.assertEqual(uno("A rede é peor \\cite{ESL}.\n\nPor iso o bagging é mellor.")[1], "unsupported")
        self.assertEqual(uno("A rede é peor. Por iso o bagging é mellor.")[1], "unsupported")
        t = "A rede é peor por dous motivos \\cite{ESL}:\\begin{itemize}\\item O custo é maior.\\item A escala é importante.\\end{itemize}"
        self.assertEqual(leer(t), [("claim", "supported")] * 3)

    def test_sosten(self):
        t = ("A rede é peor \\cite{ESL}. Por iso o bagging é mellor.\n\nO erro é maior \\cite[p.~3]{ESL}.\n\n"
             "O custo é menor \\cite{ESL,RAM}.\n\nA escala é importante \\cite{RAM}. Isto é relevante \\cite{ESL}.\n\nO modelo é bo.")
        doc = abrir(t)
        self.assertEqual(sosten(doc, oraciones(doc)), {"ESL": [0, 1, 2], "RAM": [4]})
        r = analizar(doc, vacias(), {})
        textos = {f.nombre: f.tex for f in doc.fs}
        self.assertEqual(repasar(r, textos)[0], [])
        for malo in ({"ESL": [0, 1]}, {"ESL": [0, 1, 2, 3]}):
            self.assertTrue(repasar({**r, "sole_support": malo}, textos)[0])

    def test_persona(self):
        t = "O bagging é mellor. Isto é importante."
        f = [{"quote": "O bagging é mellor", "reason": "coñecido"}]
        self.assertEqual(leer(t, f), [("claim", "supported")] * 2)
        for mal in ([{"quote": "non está", "reason": "x"}], [{"quote": "é", "reason": "x"}], [{"quote": "O bagging", "reason": " "}]):
            with self.assertRaises(ErrorEntrada):
                leer(t, mal)
        with self.assertRaises(ErrorEntrada):
            leer("O bagging é mellor \\cite{ESL}.", f)

    def test_numero(self):
        self.assertEqual({numero(x) for x in ("42\\,484", "42.484", "42484")}, {"42484"})
        self.assertEqual({numero(x) for x in ("0{,}252", "0.252", "0,252")}, {"0.252"})

    def test_calculos(self):
        mapa = [1, 1]
        self.assertEqual(calculos("A\nVale \\rinline{f({1})} e \\rinline{b}.", "A\nVale 12 e 3.", mapa), [(7, 9, 2, "f({1})"), (12, 13, 2, "b")])
        self.assertEqual(mapa, [1, 2])
        with self.assertRaises(SystemExit):
            calculos("Vale \\rinline{a}.", "Outra cousa.", [1])

    def test_verificador(self):
        doc = abrir("A rede é peor \\cite{ESL}. Por iso o bagging é mellor.\n\nO bagging é importante.")
        textos = {f.nombre: f.tex for f in doc.fs}
        r = analizar(doc, vacias(), {})
        self.assertEqual(repasar(r, textos)[0], [])
        self.assertEqual([f["rule"] for f in r["findings"]], ["unsupported"])
        for k, campo, valor in ((0, "state", "unsupported"), (1, "path", [1]), (1, "state", "weak"), (2, "quote", "outra")):
            malo = {**r, "sentences": [dict(o) for o in r["sentences"]]}
            malo["sentences"][k][campo] = valor
            self.assertTrue(repasar(malo, textos)[0], campo)


if __name__ == "__main__":
    unittest.main()
