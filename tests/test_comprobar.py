import copy
import hashlib
import itertools
import tempfile
import unittest
from pathlib import Path

from chejov.automatico import completar
from chejov.comprobar import analizar
from chejov.conceptos import ancla, apariciones, cargar_decisiones, fichas, guardar_decisiones, terminos, vacias, validar
from chejov.diccionario import cargar
from chejov.documento import Documento, ErrorEntrada, leer
from chejov.reconocer import Reconocedor, tapar
from chejov.simbolos import clave, piezas
from chejov.verificar import repasar

R = Reconocedor(cargar())


def abrir(*texs, **conf):
    return Documento([leer(f"c{i}/t.tex", t, R) for i, t in enumerate(texs)], R, conf)


def decidir(doc, *conceptos, **sin):
    d = {"version": 1, "palabras": {}, "conceptos": {c: {"sinonimos": sin.get(c, [])} for c in conceptos}}
    con = {l for ts in terminos(d).values() for t in ts for l in doc.clave(t)}
    d["palabras"] = {f["palabra"]: "concepto" if f["palabra"] in con else "corriente" for f in fichas(doc)}
    return d


def reglas(doc, d):
    r = analizar(doc, d)
    mal, _ = repasar(r, {f.nombre: f.tex for f in doc.fs})
    assert not mal, mal
    # Las afirmaciones se prueban en test_afirmaciones.
    return {(f["regla"], f["concepto"]) for f in r["fallos"] if f["regla"] not in ("sin-fundar", "apoyo-flojo")}


class Criterios(unittest.TestCase):
    def ver(self, tex, esperado, *c, **conf):
        doc = abrir(*([tex] if isinstance(tex, str) else tex), **conf)
        self.assertEqual(reglas(doc, decidir(doc, *(c or ["bagging"]))), set(esperado))

    def test_bien(self):
        self.ver("Chámase \\emph{bagging}.\n\nÚsase bagging.", [])

    def test_orden(self):
        self.ver("Úsase bagging.\n\nChámase \\emph{bagging}.\n\nÚsase bagging.", [("orden", "bagging")])

    def test_orden_entre_ficheros(self):
        self.ver(["Úsase bagging.", "Chámase \\emph{bagging}.\n\nÚsase bagging."], [("orden", "bagging")])

    def test_orden_con_aviso(self):
        self.ver("Úsase bagging (sección~\\ref{s}).\n\n\\section{Un}\\label{s}\nChámase \\emph{bagging}.\n\nÚsase bagging.", [])

    def test_aviso_a_otra_seccion_no_vale(self):
        self.ver("\\section{Un}\\label{s}\nÚsase bagging (sección~\\ref{s}).\n\n\\section{Dous}\nChámase \\emph{bagging}.\n\n"
                 "Úsase bagging.", [("orden", "bagging")])

    def test_titulo_no_es_uso(self):
        self.ver("\\section{Bagging}\nChámase \\emph{bagging}.\n\n\\section{Bagging}", [("retomar", "bagging")])

    def test_el_verificador_lee_lo_mismo(self):
        for t in ("Chámase \\emph{odds ratio}.\n\nÚsase o odds ratio.\n\nOdds\n\nRatio", "Chámase \\emph{AUC}.\n\nÚsase AUC e AUC\\_test.",
                  "Chámase \\emph{bagging}.\n\n\\begin{itemize}\\item[bagging] Úsase.\\end{itemize}", "Chámase \\emph{φa}.\n\nÚsase φa e ϕa."):
            doc = abrir(t)
            d, pistas, _ = completar(doc, vacias())
            r = analizar(doc, d, pistas)
            self.assertTrue(r["conceptos"], t)
            self.assertEqual(repasar(r, {f.nombre: f.tex for f in doc.fs})[0], [], t)

    def test_retomar(self):
        self.ver("Chámase \\emph{bagging}. Úsase bagging.", [("retomar", "bagging")])

    def test_comentario_no_parte_parrafo(self):
        self.ver("Chámase \\emph{bagging}.\n% nada\nÚsase bagging.", [("retomar", "bagging")])

    def test_comentario_no_parte_concepto(self):
        self.ver("Chámase \\emph{matriz de confusión}.\n\nA matriz de % nota\n% outra\nconfusión.", [], "matriz de confusión")

    def test_llegar(self):
        base = "Chámase \\emph{bagging}.\n\nChámase \\emph{boosting}, un tipo de bagging.\n\n"
        self.ver([base, "Úsase boosting."], [], "bagging", "boosting", raices=["c1/t.tex"])
        self.ver([base + "Boosting.", "Úsase bagging."], [("llegar", "boosting")], "bagging", "boosting", raices=["c1/t.tex"])

    def test_regla_propia_y_conclusiones(self):
        g = {"id": "x", "presentado_en": ["c0/t.tex"], "usado_en": ["c1/t.tex"], "nivel": "avisa"}
        self.ver(["Chámase \\emph{bagging}.\n\nÚsase bagging.", "Fin."], [("x", "bagging")], regla=[g])
        self.ver(["Nada.", "Chámase \\emph{bagging}.\n\nÚsase bagging."], [("nuevo-al-final", "bagging")],
                 conclusiones=["c1/t.tex"])

    def test_excepciones(self):
        e = {"regla": "retomar", "concepto": "bagging", "motivo": "só se menciona"}
        self.ver("Chámase \\emph{bagging}.", [], excepcion=[e])
        self.ver("Chámase \\emph{bagging}.\n\nBagging.", [("excepcion-sobra", "bagging")], excepcion=[e])
        for malo in ({**e, "motivo": " "}, {**e, "regla": "sin-decidir"}, {"regla": "orden"}):
            with self.assertRaises(ErrorEntrada):
                self.ver("Chámase \\emph{bagging}.", [], excepcion=[malo])

    def test_sin_decidir(self):
        doc = abrir("Chámase \\emph{bagging}.\n\nBagging.")
        d = decidir(doc, "bagging")
        d["palabras"] = {}
        self.assertEqual(reglas(doc, d), {("sin-decidir", "bagging")})
        d = decidir(doc)
        d["palabras"]["bagging"] = "concepto"  # marcada, pero sin concepto que la use
        self.assertEqual(reglas(doc, d), {("sin-decidir", "bagging")})

    def test_sinonimos_y_plural(self):
        doc = abrir("Chámase \\emph{curva ROC}.\n\nAs curvas ROC e a característica operativa.")
        d = decidir(doc, "curva ROC", **{"curva ROC": ["característica operativa"]})
        self.assertEqual(len(apariciones(doc, terminos(d))["curva ROC"]), 3)

    def test_mismo_termino_en_dos_conceptos(self):
        doc = abrir("Bagging e boosting.")
        with self.assertRaises(ErrorEntrada):
            apariciones(doc, {"bagging": ["bagging"], "boosting": ["boosting", "bagging"]})

    def test_exhaustivo(self):
        """Todos los textos de tres párrafos con hasta dos oraciones, contra una definición ingenua."""
        ors = {"": (), "D": ("Chámase \\emph{bagging}.", 2), "U": ("Úsase bagging.", 1), "N": ("Nada.", 0)}
        parrafos = [p for p in itertools.product(ors, repeat=2) if p[0] or not p[1]]
        n = 0
        for ps in itertools.product(parrafos, repeat=3):
            usos = [(i, k) for i, p in enumerate(ps) for k in p if k in ("D", "U")]
            if not usos:
                continue
            n += 1
            intro = next((q for q, u in enumerate(usos) if u[1] == "D"), 0)
            quiero = set()
            if intro > 0:
                quiero.add(("orden", "bagging"))
            if not any(i != usos[intro][0] for i, _ in usos[intro + 1:]):
                quiero.add(("retomar", "bagging"))
            doc = abrir("\n\n".join(" ".join(ors[k][0] for k in p if k) for p in ps))
            self.assertEqual(reglas(doc, decidir(doc, "bagging")), quiero, ps)
        self.assertGreater(n, 1000)


class Anclas(unittest.TestCase):
    def test_sigue_al_texto_y_caduca(self):
        t = "Úsase bagging.\n\nChámase \\emph{bagging}.\n\nÚsase bagging."
        doc = abrir(t)
        d = decidir(doc, "bagging")
        ap = apariciones(doc, terminos(d))["bagging"]
        for x in ap:  # cada aparición tiene su ancla, y vuelve a ella
            d["conceptos"]["bagging"]["presentado"] = ancla(doc, *x)
            r = analizar(doc, d)["conceptos"]["bagging"]
            self.assertEqual((r["presentado"], r["confirmado"]), (ap.index(x), True))
        d["conceptos"]["bagging"]["presentado"] = {"fichero": "c0/t.tex", "cita": "Chámase \\emph{bagging}", "desde": 14}
        self.assertEqual(analizar(abrir("Nada.\n\n" + t), d)["conceptos"]["bagging"]["presentado"], 1)
        for otro in (t.replace("Chámase", "Dise"), t + "\n\nChámase \\emph{bagging}."):
            with self.assertRaises(ErrorEntrada):
                analizar(abrir(otro), d)


class Entradas(unittest.TestCase):
    def test_decisiones_malas(self):
        bien = {"version": 1, "palabras": {"a": "corriente"}, "conceptos": {"b": {"sinonimos": []}}}
        validar(bien)
        for ruta, v in ((("version",), 2), (("palabras", "a"), "quizá"), (("conceptos", "b"), []),
                        (("conceptos", "b", "sinonimos"), "x"), (("conceptos", "b", "sinonimos"), [""]),
                        (("conceptos", "b", "presentado"), {"fichero": "x"}), (("conceptos", "b", "otro"), 1), (("sobra",), 1)):
            d = copy.deepcopy(bien)
            x = d
            for k in ruta[:-1]:
                x = x[k]
            x[ruta[-1]] = v
            with self.assertRaises(ErrorEntrada, msg=ruta):
                validar(d)

    def test_ida_y_vuelta(self):
        with tempfile.TemporaryDirectory() as t:
            f, d = Path(t) / "d.json", {"version": 1, "palabras": {"é": "conocido"}, "conceptos": {}}
            guardar_decisiones(f, d)
            self.assertEqual(cargar_decisiones(f), d)
            self.assertEqual([x.name for x in Path(t).iterdir()], ["d.json"])

    def test_latex_que_no_cuadra(self):
        for t in ("prezo $x e nada", "a $x$ b$ c", "un $x\n\nou $y$ z", "\\emph{sen pechar"):
            with self.assertRaises(ErrorEntrada, msg=t):
                leer("x", t, R)
        self.assertIn("bagging", tapar("a \\\\[2pt] bagging \\[x\\] b")[0])  # \\[2pt] no abre fórmula

    def test_etiqueta_repetida(self):
        with self.assertRaises(ErrorEntrada):
            abrir("\\label{a}", "\\label{a}")

    def test_simbolos(self):
        def s(t):
            return [p.clave for p in piezas(t, 0, len(t)) if p.simbolo]
        self.assertEqual(s("\\hat\\beta_j+\\hat{\\beta}_{j}+\\widehat{ \\beta }"), ["\\hat{\\beta}", "j"] * 2 + ["\\hat{\\beta}"])
        self.assertEqual(s("\\log\\frac{\\pi(x)}{1-\\pi(x)}"), ["\\pi", "x"] * 2)
        self.assertEqual(s("\\boldsymbol{\\pi(x)}+\\widehat{\\mathrm{CV}}+\\mathrm{B}+\\operatorname{AUC}"), ["\\pi", "x", "\\mathrm{B}"])
        self.assertEqual(s("\\raro+x"), ["\\raro", "x"])  # una orden desconocida hay que decidirla
        self.assertEqual(clave("$n_{\\min}$"), ("$n$", "$_$", "$\\min$"))
        for malo in ("$=$", "$2$"):
            with self.assertRaises(ValueError):
                clave(malo)

    def ver(self, tex, esperado, *c):
        doc = abrir(tex)
        self.assertEqual(reglas(doc, decidir(doc, *c)), set(esperado), tex)

    def test_dentro_de_formulas(self):
        self.ver("Úsase \\[ \\hat n_A = 2 \\]\n\nO tamaño $n_A$ da mostra.\n\nVale $n_{A}$.", [], "$n_A$")
        self.ver("O tamaño $n_A$.\n\nVale $n$.\n\nE $n$ e $n_{A}$.", [], "$n_A$", "$n$")  # n_A no es un uso de n
        self.ver("O tamaño $n$.\n\nVale $n_A$.", [("retomar", "$n$"), ("retomar", "$n_A$")], "$n_A$", "$n$")
        self.ver("Vale $\\operatorname{AUC}(x)$.\n\nChámase \\emph{AUC}.\n\nO AUC.", [("orden", "AUC")], "AUC")
        self.ver("Chámase \\emph{AUC}.\n\n\\begin{align}y&=\\text{AUC}\\end{align}", [], "AUC")

    def test_dentro_de_tablas_figuras_y_dibujos(self):
        d = "Chámase \\emph{matriz de confusión}, $n$.\n\n"
        for t in ("\\begin{tabular}{|*{2}{>{\\bfseries}p{0.1\\textwidth}|}}a & %s \\\\ b & c\\end{tabular}",
                  "\\begin{table}\\caption[Curto]{Unha %s.}\\end{table}",
                  "\\begin{tikzpicture}[x=1mm]\\node[left] (a) at (0,1) {%s}; \\draw (0,0) -- (1,1) node[right] {b};\\end{tikzpicture}",
                  "\\begin{tikzpicture}\\node {a} child {node[x] {%s}};\\end{tikzpicture}",
                  "\\begin{tabular}{l}\\multicolumn{2}{|c|}{%s}\\end{tabular}"):
            self.ver(d + t % "matriz de confusión $n$", [], "matriz de confusión", "$n$")
            self.ver(d + t % "nada", [("retomar", "matriz de confusión"), ("retomar", "$n$")], "matriz de confusión", "$n$")
            self.ver(t % "matriz de confusión" + "\n\n" + d + "matriz de confusión e $n$",
                     [("orden", "matriz de confusión")], "matriz de confusión", "$n$")
        self.ver("\\begin{theorem}[Matriz de confusión]Nada.\\end{theorem}\n\n\\begin{itemize}[bagging]\\item Matriz de confusión e bagging."
                 "\\end{itemize}\n\nBagging.", [], "matriz de confusión", "bagging")
        self.ver(d + "\\begin{textofigura}matriz de confusión\\\\ n = 500\\end{textofigura}", [], "matriz de confusión", "$n$")
        self.ver(d + "\\begin{tabular}{l}matriz de & confusión\\end{tabular} $n$", [("retomar", "matriz de confusión")],
                 "matriz de confusión", "$n$")  # dos celdas no son una frase

    def test_lo_que_no_se_sabe_leer_para(self):
        for t in ("\\begin{verbatim}x\\end{verbatim}", "\\verb|x|", "$\\text{a \\emph{bagging} b}$", "\\caption[a {b} c"):
            with self.assertRaises(ErrorEntrada, msg=t):
                leer("x", t, R)

    def test_fuera(self):
        t = "INI bagging. FIN Boosting."
        self.assertEqual([k.texto for k in leer("x", t, R, [("INI", "FIN", "m")]).tokens], ["FIN", "Boosting"])
        for x in (("INI", "NON", "m"), ("FIN", "INI", "m")):
            with self.assertRaises(ErrorEntrada):
                leer("x", t, R, [x])



class Verificador(unittest.TestCase):
    def test_detecta_certificados_tocados(self):
        doc = abrir("Úsase bagging.\n\nChámase \\emph{bagging}.\n\nÚsase bagging.\n\nÚsase bagging e $bagging$.")
        textos = {f.nombre: f.tex for f in doc.fs}
        bueno = analizar(doc, decidir(doc, "bagging"))
        self.assertEqual(repasar(bueno, textos), ([], 1))
        x = bueno["conceptos"]["bagging"]
        n = 0

        def tocado(f):
            nonlocal n
            c = copy.deepcopy(bueno)
            f(c, c["conceptos"]["bagging"])
            self.assertTrue(repasar(c, textos)[0], f"cambio {n}")
            n += 1

        for i in range(len(x["apariciones"])):
            tocado(lambda c, y: y["apariciones"].pop(i))
            for k, d in ((1, 1), (2, -1), (2, 1)):
                tocado(lambda c, y: y["apariciones"][i].__setitem__(k, y["apariciones"][i][k] + d))
        tocado(lambda c, y: y["apariciones"].reverse())
        tocado(lambda c, y: y["apariciones"].append(y["apariciones"][-1]))
        tocado(lambda c, y: y.update(presentado=99))
        tocado(lambda c, y: y.update(presentado=0))
        tocado(lambda c, y: y.update(presentado=3))
        tocado(lambda c, y: c["fallos"].clear())
        tocado(lambda c, y: c["fallos"].append({"regla": "retomar", "concepto": "bagging"}))
        tocado(lambda c, y: c["huella"].update({"c0/t.tex": hashlib.sha256(b"").hexdigest()}))


if __name__ == "__main__":
    unittest.main()
