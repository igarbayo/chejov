import unittest

from chejov.afirmaciones import numero, oraciones, sosten
from chejov.comprobar import analizar
from chejov.conceptos import vacias
from chejov.documento import ErrorEntrada
from chejov.tecer import calculos
from chejov.verificar import repasar
from tests.test_comprobar import abrir

TABLA = "\\begin{table}\\begin{tabular}{l}0{,}825\\end{tabular}\\caption{Resultados.}\\label{t}\\end{table}\n\n"


def leer(tex, fundadas=()):
    return [(o.clase, o.estado) for o in oraciones(abrir(tex), fundadas)]


def uno(tex):
    return leer(tex)[-1]


class Afirmaciones(unittest.TestCase):
    def test_que_es(self):
        for t, c in (("O bagging reduce a varianza.", "afirmación"), ("Reduce o bagging a varianza?", "pregunta"),
                     ("Isto chámase bagging.", "definición"), ("Sexa $x$ un vector.", "definición"),
                     ("Suponse que a mostra é aleatoria.", "supuesto"), ("Neste capítulo explícase o bagging.", "del texto"),
                     ("Úsase validación cruzada.", "paso"), ("Obsérvase unha mellora.", "afirmación"),
                     ("Unha táboa de valores.", "sin verbo"), ("\\pendente{O bagging reduce a varianza.}", "nota")):
            self.assertEqual(uno(t)[0], c, t)

    def test_habla_do_texto_e_afirma(self):
        for t, c in (("Este traballo demostra que o bagging reduce a varianza.", "afirmación"), ("Neste capítulo obsérvase que o erro baixa.", "afirmación"),
                     ("Neste capítulo preséntanse os resultados.", "del texto"), ("Calculamos o erro.", "paso"), ("Vemos que o erro baixa.", "afirmación"),
                     ("Adestraranse os modelos.", "paso"), ("Asumimos que a mostra é aleatoria.", "supuesto"), ("A distancia pódese medir.", "afirmación"),
                     ("Figura 4.4: Clasificación que reduce a varianza.", "sin verbo"), ("Zona na que o erro baixa.", "sin verbo"),
                     ("O que importa é a varianza.", "afirmación")):
            self.assertEqual(uno(t)[0], c, t)

    def test_sin_nada(self):
        self.assertEqual(uno("O bagging é mellor."), ("afirmación", "sin fundar"))
        self.assertEqual(uno("O bagging mellora, é dicir, gaña.\n\nO \\emph{bagging} é mellor."), ("afirmación", "sin fundar"))

    def test_pruebas(self):
        for t in ("O bagging é mellor \\cite[p.~3]{ESL}.", TABLA + "O bagging é mellor (táboa~\\ref{t}).",
                  TABLA + "O bagging chega a un valor de 0{,}825.", TABLA + "O bagging chega a un valor de $0{,}825$."):
            self.assertEqual(uno(t), ("afirmación", "fundada"), t)

    def test_flojo(self):
        for t in ("O bagging é mellor porque promedia.", "O bagging é mellor. A rede é peor \\cite{ESL}."):
            self.assertEqual(leer(t)[0], ("afirmación", "débil"), t)

    def test_cifra_a_mano(self):
        o = oraciones(abrir(TABLA + "O bagging chega a un valor de 0{,}9."))[-1]
        self.assertEqual((o.sueltas, o.estado), (["0{,}9"], "sin fundar"))
        self.assertEqual(oraciones(abrir("A variable toma valores en $\\{0,1\\}$."))[-1].sueltas, [])

    def test_hereda(self):
        self.assertEqual(leer("A rede é peor \\cite{ESL}. Por iso o bagging é mellor. Isto é importante.")[1:], [("afirmación", "fundada")] * 2)
        self.assertEqual(uno("A rede é peor \\cite{ESL}.\n\nPor iso o bagging é mellor.")[1], "sin fundar")
        self.assertEqual(uno("A rede é peor. Por iso o bagging é mellor.")[1], "sin fundar")
        t = "A rede é peor por dous motivos \\cite{ESL}:\\begin{itemize}\\item O custo é maior.\\item A escala é importante.\\end{itemize}"
        self.assertEqual(leer(t), [("afirmación", "fundada")] * 3)

    def test_sosten(self):
        t = ("A rede é peor \\cite{ESL}. Por iso o bagging é mellor.\n\nO erro é maior \\cite[p.~3]{ESL}.\n\n"
             "O custo é menor \\cite{ESL,RAM}.\n\nA escala é importante \\cite{RAM}. Isto é relevante \\cite{ESL}.\n\nO modelo é bo.")
        doc = abrir(t)
        self.assertEqual(sosten(doc, oraciones(doc)), {"ESL": [0, 1, 2], "RAM": [4]})
        r = analizar(doc, vacias(), {})
        textos = {f.nombre: f.tex for f in doc.fs}
        self.assertEqual(repasar(r, textos)[0], [])
        for malo in ({"ESL": [0, 1]}, {"ESL": [0, 1, 2, 3]}):
            self.assertTrue(repasar({**r, "sosten": malo}, textos)[0])

    def test_persona(self):
        t = "O bagging é mellor. Isto é importante."
        f = [{"cita": "O bagging é mellor", "motivo": "coñecido"}]
        self.assertEqual(leer(t, f), [("afirmación", "fundada")] * 2)
        for mal in ([{"cita": "non está", "motivo": "x"}], [{"cita": "é", "motivo": "x"}], [{"cita": "O bagging", "motivo": " "}]):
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
        self.assertEqual([f["regla"] for f in r["fallos"]], ["sin-fundar"])
        for k, campo, valor in ((0, "estado", "sin fundar"), (1, "camino", [1]), (1, "estado", "débil"), (2, "cita", "outra")):
            malo = {**r, "oraciones": [dict(o) for o in r["oraciones"]]}
            malo["oraciones"][k][campo] = valor
            self.assertTrue(repasar(malo, textos)[0], campo)


if __name__ == "__main__":
    unittest.main()
