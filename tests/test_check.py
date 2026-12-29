import copy
import hashlib
import itertools
import tempfile
import unittest
from pathlib import Path

from chejov.detect import completar
from chejov.check import analizar
from chejov.concepts import ancla, apariciones, cargar_decisiones, fichas, guardar_decisiones, terminos, vacias, validar
from chejov.dictionary import cargar
from chejov.document import Documento, ErrorEntrada, leer
from chejov.recognize import Reconocedor, tapar
from chejov.symbols import clave, piezas
from chejov.verify import repasar

R = Reconocedor(cargar())


def abrir(*texs, **conf):
    return Documento([leer(f"c{i}/t.tex", t, R) for i, t in enumerate(texs)], R, conf)


def decidir(doc, *conceptos, **sin):
    d = {"version": 1, "words": {}, "concepts": {c: {"synonyms": sin.get(c, [])} for c in conceptos}}
    con = {l for ts in terminos(d).values() for t in ts for l in doc.clave(t)}
    d["words"] = {f["word"]: "concept" if f["word"] in con else "ordinary" for f in fichas(doc)}
    return d


def reglas(doc, d):
    r = analizar(doc, d)
    mal, _ = repasar(r, {f.nombre: f.tex for f in doc.fs})
    assert not mal, mal
    # Las afirmaciones se prueban en test_afirmaciones.
    return {(f["rule"], f["concept"]) for f in r["findings"] if f["rule"] not in ("unsupported", "weak-support")}


class Criterios(unittest.TestCase):
    def ver(self, tex, esperado, *c, **conf):
        doc = abrir(*([tex] if isinstance(tex, str) else tex), **conf)
        self.assertEqual(reglas(doc, decidir(doc, *(c or ["bagging"]))), set(esperado))

    def test_bien(self):
        self.ver("Chámase \\emph{bagging}.\n\nÚsase bagging.", [])

    def test_orden(self):
        self.ver("Úsase bagging.\n\nChámase \\emph{bagging}.\n\nÚsase bagging.", [("order", "bagging")])

    def test_orden_entre_ficheros(self):
        self.ver(["Úsase bagging.", "Chámase \\emph{bagging}.\n\nÚsase bagging."], [("order", "bagging")])

    def test_orden_con_aviso(self):
        self.ver("Úsase bagging (sección~\\ref{s}).\n\n\\section{Un}\\label{s}\nChámase \\emph{bagging}.\n\nÚsase bagging.", [])

    def test_aviso_a_otra_seccion_no_vale(self):
        self.ver("\\section{Un}\\label{s}\nÚsase bagging (sección~\\ref{s}).\n\n\\section{Dous}\nChámase \\emph{bagging}.\n\n"
                 "Úsase bagging.", [("order", "bagging")])

    def test_titulo_no_es_uso(self):
        self.ver("\\section{Bagging}\nChámase \\emph{bagging}.\n\n\\section{Bagging}", [("not-reused", "bagging")])

    def test_el_verificador_lee_lo_mismo(self):
        for t in ("Chámase \\emph{odds ratio}.\n\nÚsase o odds ratio.\n\nOdds\n\nRatio", "Chámase \\emph{AUC}.\n\nÚsase AUC e AUC\\_test.",
                  "Chámase \\emph{bagging}.\n\n\\begin{itemize}\\item[bagging] Úsase.\\end{itemize}", "Chámase \\emph{φa}.\n\nÚsase φa e ϕa."):
            doc = abrir(t)
            d, pistas, _ = completar(doc, vacias())
            r = analizar(doc, d, pistas)
            self.assertTrue(r["concepts"], t)
            self.assertEqual(repasar(r, {f.nombre: f.tex for f in doc.fs})[0], [], t)

    def test_retomar(self):
        self.ver("Chámase \\emph{bagging}. Úsase bagging.", [("not-reused", "bagging")])

    def test_comentario_no_parte_parrafo(self):
        self.ver("Chámase \\emph{bagging}.\n% nada\nÚsase bagging.", [("not-reused", "bagging")])

    def test_comentario_no_parte_concepto(self):
        self.ver("Chámase \\emph{matriz de confusión}.\n\nA matriz de % nota\n% outra\nconfusión.", [], "matriz de confusión")

    def test_llegar(self):
        base = "Chámase \\emph{bagging}.\n\nChámase \\emph{boosting}, un tipo de bagging.\n\n"
        self.ver([base, "Úsase boosting."], [], "bagging", "boosting", roots=["c1/t.tex"])
        self.ver([base + "Boosting.", "Úsase bagging."], [("leads-nowhere", "boosting")], "bagging", "boosting", roots=["c1/t.tex"])

    def test_regla_propia_y_conclusiones(self):
        g = {"id": "x", "introduced_in": ["c0/t.tex"], "used_in": ["c1/t.tex"], "level": "warn"}
        self.ver(["Chámase \\emph{bagging}.\n\nÚsase bagging.", "Fin."], [("x", "bagging")], rule=[g])
        self.ver(["Nada.", "Chámase \\emph{bagging}.\n\nÚsase bagging."], [("new-at-end", "bagging")],
                 conclusions=["c1/t.tex"])

    def test_excepciones(self):
        e = {"rule": "not-reused", "concept": "bagging", "reason": "só se menciona"}
        self.ver("Chámase \\emph{bagging}.", [], exception=[e])
        self.ver("Chámase \\emph{bagging}.\n\nBagging.", [("stale-exception", "bagging")], exception=[e])
        for malo in ({**e, "reason": " "}, {**e, "rule": "undecided"}, {"rule": "order"}):
            with self.assertRaises(ErrorEntrada):
                self.ver("Chámase \\emph{bagging}.", [], exception=[malo])

    def test_sin_decidir(self):
        doc = abrir("Chámase \\emph{bagging}.\n\nBagging.")
        d = decidir(doc, "bagging")
        d["words"] = {}
        self.assertEqual(reglas(doc, d), {("undecided", "bagging")})
        d = decidir(doc)
        d["words"]["bagging"] = "concept"  # marcada, pero sin concepto que la use
        self.assertEqual(reglas(doc, d), {("undecided", "bagging")})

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
                quiero.add(("order", "bagging"))
            if not any(i != usos[intro][0] for i, _ in usos[intro + 1:]):
                quiero.add(("not-reused", "bagging"))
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
            d["concepts"]["bagging"]["introduced"] = ancla(doc, *x)
            r = analizar(doc, d)["concepts"]["bagging"]
            self.assertEqual((r["introduced"], r["confirmed"]), (ap.index(x), True))
        d["concepts"]["bagging"]["introduced"] = {"file": "c0/t.tex", "quote": "Chámase \\emph{bagging}", "offset": 14}
        self.assertEqual(analizar(abrir("Nada.\n\n" + t), d)["concepts"]["bagging"]["introduced"], 1)
        for otro in (t.replace("Chámase", "Dise"), t + "\n\nChámase \\emph{bagging}."):
            with self.assertRaises(ErrorEntrada):
                analizar(abrir(otro), d)


class Entradas(unittest.TestCase):
    def test_decisiones_malas(self):
        bien = {"version": 1, "words": {"a": "ordinary"}, "concepts": {"b": {"synonyms": []}}}
        validar(bien)
        for ruta, v in ((("version",), 2), (("words", "a"), "quizá"), (("concepts", "b"), []),
                        (("concepts", "b", "synonyms"), "x"), (("concepts", "b", "synonyms"), [""]),
                        (("concepts", "b", "introduced"), {"file": "x"}), (("concepts", "b", "otro"), 1), (("sobra",), 1)):
            d = copy.deepcopy(bien)
            x = d
            for k in ruta[:-1]:
                x = x[k]
            x[ruta[-1]] = v
            with self.assertRaises(ErrorEntrada, msg=ruta):
                validar(d)

    def test_ida_y_vuelta(self):
        with tempfile.TemporaryDirectory() as t:
            f, d = Path(t) / "d.json", {"version": 1, "words": {"é": "known"}, "concepts": {}}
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
        self.ver("O tamaño $n$.\n\nVale $n_A$.", [("not-reused", "$n$"), ("not-reused", "$n_A$")], "$n_A$", "$n$")
        self.ver("Vale $\\operatorname{AUC}(x)$.\n\nChámase \\emph{AUC}.\n\nO AUC.", [("order", "AUC")], "AUC")
        self.ver("Chámase \\emph{AUC}.\n\n\\begin{align}y&=\\text{AUC}\\end{align}", [], "AUC")

    def test_dentro_de_tablas_figuras_y_dibujos(self):
        d = "Chámase \\emph{matriz de confusión}, $n$.\n\n"
        for t in ("\\begin{tabular}{|*{2}{>{\\bfseries}p{0.1\\textwidth}|}}a & %s \\\\ b & c\\end{tabular}",
                  "\\begin{table}\\caption[Curto]{Unha %s.}\\end{table}",
                  "\\begin{tikzpicture}[x=1mm]\\node[left] (a) at (0,1) {%s}; \\draw (0,0) -- (1,1) node[right] {b};\\end{tikzpicture}",
                  "\\begin{tikzpicture}\\node {a} child {node[x] {%s}};\\end{tikzpicture}",
                  "\\begin{tabular}{l}\\multicolumn{2}{|c|}{%s}\\end{tabular}"):
            self.ver(d + t % "matriz de confusión $n$", [], "matriz de confusión", "$n$")
            self.ver(d + t % "nada", [("not-reused", "matriz de confusión"), ("not-reused", "$n$")], "matriz de confusión", "$n$")
            self.ver(t % "matriz de confusión" + "\n\n" + d + "matriz de confusión e $n$",
                     [("order", "matriz de confusión")], "matriz de confusión", "$n$")
        self.ver("\\begin{theorem}[Matriz de confusión]Nada.\\end{theorem}\n\n\\begin{itemize}[bagging]\\item Matriz de confusión e bagging."
                 "\\end{itemize}\n\nBagging.", [], "matriz de confusión", "bagging")
        self.ver(d + "\\begin{figurelabel}matriz de confusión\\\\ n = 500\\end{figurelabel}", [], "matriz de confusión", "$n$")
        self.ver(d + "\\begin{tabular}{l}matriz de & confusión\\end{tabular} $n$", [("not-reused", "matriz de confusión")],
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
        x = bueno["concepts"]["bagging"]
        n = 0

        def tocado(f):
            nonlocal n
            c = copy.deepcopy(bueno)
            f(c, c["concepts"]["bagging"])
            self.assertTrue(repasar(c, textos)[0], f"cambio {n}")
            n += 1

        for i in range(len(x["occurrences"])):
            tocado(lambda c, y: y["occurrences"].pop(i))
            for k, d in ((1, 1), (2, -1), (2, 1)):
                tocado(lambda c, y: y["occurrences"][i].__setitem__(k, y["occurrences"][i][k] + d))
        tocado(lambda c, y: y["occurrences"].reverse())
        tocado(lambda c, y: y["occurrences"].append(y["occurrences"][-1]))
        tocado(lambda c, y: y.update(introduced=99))
        tocado(lambda c, y: y.update(introduced=0))
        tocado(lambda c, y: y.update(introduced=3))
        tocado(lambda c, y: c["findings"].clear())
        tocado(lambda c, y: c["findings"].append({"rule": "not-reused", "concept": "bagging"}))
        tocado(lambda c, y: c["hashes"].update({"c0/t.tex": hashlib.sha256(b"").hexdigest()}))


if __name__ == "__main__":
    unittest.main()
