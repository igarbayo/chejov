import copy
import json
import unittest
from unittest import mock

from chejov import opinion
from chejov.check import analizar
from chejov.concepts import vacias
from chejov.document import ErrorEntrada
from chejov.report import informe
from chejov.messages import mensaje
from chejov.opinion import PESOS, llano, opinar, probabilidad
from chejov.verify import repasar
from tests.test_check import abrir

TEXTO = "O bagging reduce a varianza do erro.\n\nÚsase validación cruzada con dez partes.\n\nÉ mellor así."
PLANO = {"vector": [1.0], "bias": 0.0, "model": 1.0, "kinds": {"claim": 0.0, "step": 0.0}}


class Opinion(unittest.TestCase):
    def setUp(self):
        self.doc = abrir(TEXTO)
        self.r = analizar(self.doc, vacias(), {})
        self.antes = copy.deepcopy(self.r)

    def dudas(self, leer):
        opinar(self.r, leer, PLANO)
        return [f for f in self.r["findings"] if f["rule"] == "doubtful"]

    def test_solo_anade_avisos(self):
        d = self.dudas(lambda t: [-3.0 if "bagging" in t else 3.0])
        self.assertEqual([self.r["sentences"][f["sentence"]]["kind"] for f in d], ["claim", "step"])
        self.assertEqual({f["level"] for f in d}, {"warn"})
        self.r["findings"] = [f for f in self.r["findings"] if f not in d]
        self.assertEqual(self.r, self.antes)

    def test_calla_si_esta_de_acuerdo_o_no_esta_seguro(self):
        self.assertEqual(self.dudas(lambda t: [3.0 if "bagging" in t else -3.0]), [])
        self.assertEqual(self.dudas(lambda t: [-0.2 if "bagging" in t else 0.2]), [])

    def test_no_mira_frases_muy_cortas(self):
        vistas = []
        self.dudas(lambda t: vistas.append(t) or [0.0])
        self.assertEqual(len(vistas), 2)

    def test_sale_en_consola_informe_y_cuadra(self):
        d = self.dudas(lambda t: [-3.0])
        self.assertIn("warning[CH11]", mensaje(self.doc, self.r, d[0]))
        self.assertIn("the second opinion says it does not claim something", informe(self.doc, vacias(), self.r))
        self.assertEqual(repasar(self.r, {f.nombre: f.tex for f in self.doc.fs})[0], [])

    def test_llano(self):
        self.assertEqual(llano("\\item O \\emph{bagging} baixa un 5\\,\\% \\cite[p.~3]{ESL}. % nota"), "O bagging baixa un 5 %.")

    def test_pesos(self):
        w = json.loads(PESOS.read_text(encoding="utf-8"))
        self.assertEqual(len(w["vector"]), 768)
        clases = {"claim", "definition", "assumption", "about the text", "step", "question", "no verb"}
        self.assertEqual(set(w["kinds"]), clases)
        self.assertGreater(probabilidad(w, [0.0] * 768, "claim"), probabilidad(w, [0.0] * 768, "step"))

    def test_sin_modelo_lo_dice(self):
        with mock.patch.object(opinion, "buscar", side_effect=ErrorEntrada(opinion.FALTA)), self.assertRaises(ErrorEntrada):
            opinar(self.r)
        self.assertEqual(self.r, self.antes)


if __name__ == "__main__":
    unittest.main()
