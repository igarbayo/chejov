import unittest

from chejov.automatico import completar
from chejov.comprobar import analizar
from chejov.conceptos import vacias
from chejov.informe import informe
from chejov.mensajes import REGLAS, mensaje
from tests.test_comprobar import abrir


def todo(tex):
    doc = abrir(tex)
    d, pistas, resto = completar(doc, vacias())
    r = analizar(doc, d, pistas)
    r["resto"] = resto
    return doc, d, r


class Mensajes(unittest.TestCase):
    def test_codigos_distintos(self):
        self.assertEqual(len({c for c, *_ in REGLAS.values()}), len(REGLAS))

    def test_subraya_lo_que_dice(self):
        doc, _, r = todo("Primeira liña.\nÚsase o bagging moito.\n\nChámase bagging.\n\nVale o bagging.")
        m = mensaje(doc, r, next(f for f in r["fallos"] if f["regla"] == "orden")).splitlines()
        self.assertTrue(m[0].startswith("error[CH01]"))
        for k in (3, 7):
            u, v = m[k + 1].index("^"), m[k + 1].rindex("^") + 1
            self.assertEqual(m[k][u:v], "bagging")
        self.assertIn(":2", m[1])

    def test_todos_los_fallos_tienen_mensaje(self):
        doc, d, r = todo("O bagging é mellor. A hessiana é peor porque si.\n\nChámase \\emph{AUC}, e $B$.")
        self.assertTrue({"sin-fundar", "apoyo-flojo", "sin-presentar", "retomar"} <= {f["regla"] for f in r["fallos"]})
        for f in r["fallos"]:
            self.assertIn("-->", mensaje(doc, r, f))
        h = informe(doc, d, r)
        self.assertEqual(h.count("<table"), h.count("</table>"))
        self.assertEqual(h.count("<details"), h.count("</details>"))
        self.assertIn("<svg", h)


if __name__ == "__main__":
    unittest.main()
