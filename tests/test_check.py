import copy
import hashlib
import itertools
import tempfile
import unittest
from pathlib import Path

from chejov.detect import complete
from chejov.check import analyse
from chejov.concepts import anchor, occurrences, load_decisions, cards, save_decisions, terms, empty_decisions, validate
from chejov.dictionary import load
from chejov.document import Document, InputError, read
from chejov.recognize import Recognizer, hide
from chejov.symbols import key, pieces
from chejov.verify import review_certificate

R = Recognizer(load())


def open_document(*texs, **conf):
    return Document([read(f"c{i}/t.tex", t, R) for i, t in enumerate(texs)], R, conf)


def decide(doc, *concepts, **undecided_ones):
    d = {"version": 1, "words": {}, "concepts": {c: {"synonyms": undecided_ones.get(c, [])} for c in concepts}}
    with_ = {l for ts in terms(d).values() for t in ts for l in doc.key(t)}
    d["words"] = {f["word"]: "concept" if f["word"] in with_ else "ordinary" for f in cards(doc)}
    return d


def rules(doc, d):
    r = analyse(doc, d)
    wrong, _ = review_certificate(r, {f.name: f.tex for f in doc.fs})
    assert not wrong, wrong
    # Claims are tested in test_claims.
    return {(f["rule"], f["concept"]) for f in r["findings"] if f["rule"] not in ("unsupported", "weak-support")}


class Rules(unittest.TestCase):
    def shown(self, tex, expected, *c, **conf):
        doc = open_document(*([tex] if isinstance(tex, str) else tex), **conf)
        self.assertEqual(rules(doc, decide(doc, *(c or ["bagging"]))), set(expected))

    def test_fine(self):
        self.shown("Chámase \\emph{bagging}.\n\nÚsase bagging.", [])

    def test_order(self):
        self.shown("Úsase bagging.\n\nChámase \\emph{bagging}.\n\nÚsase bagging.", [("order", "bagging")])

    def test_order_between_files(self):
        self.shown(["Úsase bagging.", "Chámase \\emph{bagging}.\n\nÚsase bagging."], [("order", "bagging")])

    def test_order_with_pointer(self):
        self.shown("Úsase bagging (sección~\\ref{s}).\n\n\\section{Un}\\label{s}\nChámase \\emph{bagging}.\n\nÚsase bagging.", [])

    def test_pointing_to_another_section_does_not_count(self):
        self.shown("\\section{Un}\\label{s}\nÚsase bagging (sección~\\ref{s}).\n\n\\section{Dous}\nChámase \\emph{bagging}.\n\n"
                 "Úsase bagging.", [("order", "bagging")])

    def test_heading_is_not_a_use(self):
        self.shown("\\section{Bagging}\nChámase \\emph{bagging}.\n\n\\section{Bagging}", [("not-reused", "bagging")])

    def test_the_verifier_reads_the_same(self):
        for t in ("Chámase \\emph{odds ratio}.\n\nÚsase o odds ratio.\n\nOdds\n\nRatio", "Chámase \\emph{AUC}.\n\nÚsase AUC e AUC\\_test.",
                  "Chámase \\emph{bagging}.\n\n\\begin{itemize}\\item[bagging] Úsase.\\end{itemize}", "Chámase \\emph{φa}.\n\nÚsase φa e ϕa."):
            doc = open_document(t)
            d, clues, _ = complete(doc, empty_decisions())
            r = analyse(doc, d, clues)
            self.assertTrue(r["concepts"], t)
            self.assertEqual(review_certificate(r, {f.name: f.tex for f in doc.fs})[0], [], t)

    def test_not_reused(self):
        self.shown("Chámase \\emph{bagging}. Úsase bagging.", [("not-reused", "bagging")])

    def test_comment_does_not_split_paragraph(self):
        self.shown("Chámase \\emph{bagging}.\n% nada\nÚsase bagging.", [("not-reused", "bagging")])

    def test_comment_does_not_split_concept(self):
        self.shown("Chámase \\emph{matriz de confusión}.\n\nA matriz de % nota\n% outra\nconfusión.", [], "matriz de confusión")

    def test_leads_nowhere(self):
        base = "Chámase \\emph{bagging}.\n\nChámase \\emph{boosting}, un tipo de bagging.\n\n"
        self.shown([base, "Úsase boosting."], [], "bagging", "boosting", roots=["c1/t.tex"])
        self.shown([base + "Boosting.", "Úsase bagging."], [("leads-nowhere", "boosting")], "bagging", "boosting", roots=["c1/t.tex"])

    def test_custom_rule_and_conclusions(self):
        g = {"id": "x", "introduced_in": ["c0/t.tex"], "used_in": ["c1/t.tex"], "level": "warn"}
        self.shown(["Chámase \\emph{bagging}.\n\nÚsase bagging.", "Fin."], [("x", "bagging")], rule=[g])
        self.shown(["Nada.", "Chámase \\emph{bagging}.\n\nÚsase bagging."], [("new-at-end", "bagging")],
                 conclusions=["c1/t.tex"])

    def test_exceptions(self):
        e = {"rule": "not-reused", "concept": "bagging", "reason": "só se menciona"}
        self.shown("Chámase \\emph{bagging}.", [], exception=[e])
        self.shown("Chámase \\emph{bagging}.\n\nBagging.", [("stale-exception", "bagging")], exception=[e])
        for bad in ({**e, "reason": " "}, {**e, "rule": "undecided"}, {"rule": "order"}):
            with self.assertRaises(InputError):
                self.shown("Chámase \\emph{bagging}.", [], exception=[bad])

    def test_undecided(self):
        doc = open_document("Chámase \\emph{bagging}.\n\nBagging.")
        d = decide(doc, "bagging")
        d["words"] = {}
        self.assertEqual(rules(doc, d), {("undecided", "bagging")})
        d = decide(doc)
        d["words"]["bagging"] = "concept"  # marked, but no concept uses it
        self.assertEqual(rules(doc, d), {("undecided", "bagging")})

    def test_synonyms_and_plural(self):
        doc = open_document("Chámase \\emph{curva ROC}.\n\nAs curvas ROC e a característica operativa.")
        d = decide(doc, "curva ROC", **{"curva ROC": ["característica operativa"]})
        self.assertEqual(len(occurrences(doc, terms(d))["curva ROC"]), 3)

    def test_same_term_in_two_concepts(self):
        doc = open_document("Bagging e boosting.")
        with self.assertRaises(InputError):
            occurrences(doc, {"bagging": ["bagging"], "boosting": ["boosting", "bagging"]})

    def test_exhaustive(self):
        """Every text of three paragraphs with up to two sentences, against a naive definition."""
        ors = {"": (), "D": ("Chámase \\emph{bagging}.", 2), "U": ("Úsase bagging.", 1), "N": ("Nada.", 0)}
        paragraphs = [p for p in itertools.product(ors, repeat=2) if p[0] or not p[1]]
        n = 0
        for ps in itertools.product(paragraphs, repeat=3):
            uses = [(i, k) for i, p in enumerate(ps) for k in p if k in ("D", "U")]
            if not uses:
                continue
            n += 1
            intro = next((q for q, u in enumerate(uses) if u[1] == "D"), 0)
            wanted = set()
            if intro > 0:
                wanted.add(("order", "bagging"))
            if not any(i != uses[intro][0] for i, _ in uses[intro + 1:]):
                wanted.add(("not-reused", "bagging"))
            doc = open_document("\n\n".join(" ".join(ors[k][0] for k in p if k) for p in ps))
            self.assertEqual(rules(doc, decide(doc, "bagging")), wanted, ps)
        self.assertGreater(n, 1000)


class Anchors(unittest.TestCase):
    def test_follows_the_text_and_expires(self):
        t = "Úsase bagging.\n\nChámase \\emph{bagging}.\n\nÚsase bagging."
        doc = open_document(t)
        d = decide(doc, "bagging")
        ap = occurrences(doc, terms(d))["bagging"]
        for x in ap:  # every occurrence has its anchor, and comes back to it
            d["concepts"]["bagging"]["introduced"] = anchor(doc, *x)
            r = analyse(doc, d)["concepts"]["bagging"]
            self.assertEqual((r["introduced"], r["confirmed"]), (ap.index(x), True))
        d["concepts"]["bagging"]["introduced"] = {"file": "c0/t.tex", "quote": "Chámase \\emph{bagging}", "offset": 14}
        self.assertEqual(analyse(open_document("Nada.\n\n" + t), d)["concepts"]["bagging"]["introduced"], 1)
        for other in (t.replace("Chámase", "Dise"), t + "\n\nChámase \\emph{bagging}."):
            with self.assertRaises(InputError):
                analyse(open_document(other), d)


class Inputs(unittest.TestCase):
    def test_bad_decisions(self):
        fine = {"version": 1, "words": {"a": "ordinary"}, "concepts": {"b": {"synonyms": []}}}
        validate(fine)
        for file_path, v in ((("version",), 2), (("words", "a"), "quizá"), (("concepts", "b"), []),
                        (("concepts", "b", "synonyms"), "x"), (("concepts", "b", "synonyms"), [""]),
                        (("concepts", "b", "introduced"), {"file": "x"}), (("concepts", "b", "otro"), 1), (("sobra",), 1)):
            d = copy.deepcopy(fine)
            x = d
            for k in file_path[:-1]:
                x = x[k]
            x[file_path[-1]] = v
            with self.assertRaises(InputError, msg=file_path):
                validate(d)

    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as t:
            f, d = Path(t) / "d.json", {"version": 1, "words": {"é": "known"}, "concepts": {}}
            save_decisions(f, d)
            self.assertEqual(load_decisions(f), d)
            self.assertEqual([x.name for x in Path(t).iterdir()], ["d.json"])

    def test_unbalanced_latex(self):
        for t in ("prezo $x e nada", "a $x$ b$ c", "un $x\n\nou $y$ z", "\\emph{sen pechar"):
            with self.assertRaises(InputError, msg=t):
                read("x", t, R)
        self.assertIn("bagging", hide("a \\\\[2pt] bagging \\[x\\] b")[0])  # \\[2pt] does not open a formula

    def test_repeated_label(self):
        with self.assertRaises(InputError):
            open_document("\\label{a}", "\\label{a}")

    def test_symbols(self):
        def s(t):
            return [p.key for p in pieces(t, 0, len(t)) if p.is_symbol]
        self.assertEqual(s("\\hat\\beta_j+\\hat{\\beta}_{j}+\\widehat{ \\beta }"), ["\\hat{\\beta}", "j"] * 2 + ["\\hat{\\beta}"])
        self.assertEqual(s("\\log\\frac{\\pi(x)}{1-\\pi(x)}"), ["\\pi", "x"] * 2)
        self.assertEqual(s("\\boldsymbol{\\pi(x)}+\\widehat{\\mathrm{CV}}+\\mathrm{B}+\\operatorname{AUC}"), ["\\pi", "x", "\\mathrm{B}"])
        self.assertEqual(s("\\raro+x"), ["\\raro", "x"])  # an unknown command has to be decided
        self.assertEqual(key("$n_{\\min}$"), ("$n$", "$_$", "$\\min$"))
        for bad in ("$=$", "$2$"):
            with self.assertRaises(ValueError):
                key(bad)

    def shown(self, tex, expected, *c):
        doc = open_document(tex)
        self.assertEqual(rules(doc, decide(doc, *c)), set(expected), tex)

    def test_inside_formulas(self):
        self.shown("Úsase \\[ \\hat n_A = 2 \\]\n\nO tamaño $n_A$ da mostra.\n\nVale $n_{A}$.", [], "$n_A$")
        self.shown("O tamaño $n_A$.\n\nVale $n$.\n\nE $n$ e $n_{A}$.", [], "$n_A$", "$n$")  # n_A is not a use of n
        self.shown("O tamaño $n$.\n\nVale $n_A$.", [("not-reused", "$n$"), ("not-reused", "$n_A$")], "$n_A$", "$n$")
        self.shown("Vale $\\operatorname{AUC}(x)$.\n\nChámase \\emph{AUC}.\n\nO AUC.", [("order", "AUC")], "AUC")
        self.shown("Chámase \\emph{AUC}.\n\n\\begin{align}y&=\\text{AUC}\\end{align}", [], "AUC")

    def test_inside_tables_figures_and_drawings(self):
        d = "Chámase \\emph{matriz de confusión}, $n$.\n\n"
        for t in ("\\begin{tabular}{|*{2}{>{\\bfseries}p{0.1\\textwidth}|}}a & %s \\\\ b & c\\end{tabular}",
                  "\\begin{table}\\caption[Curto]{Unha %s.}\\end{table}",
                  "\\begin{tikzpicture}[x=1mm]\\node[left] (a) at (0,1) {%s}; \\draw (0,0) -- (1,1) node[right] {b};\\end{tikzpicture}",
                  "\\begin{tikzpicture}\\node {a} child {node[x] {%s}};\\end{tikzpicture}",
                  "\\begin{tabular}{l}\\multicolumn{2}{|c|}{%s}\\end{tabular}"):
            self.shown(d + t % "matriz de confusión $n$", [], "matriz de confusión", "$n$")
            self.shown(d + t % "nada", [("not-reused", "matriz de confusión"), ("not-reused", "$n$")], "matriz de confusión", "$n$")
            self.shown(t % "matriz de confusión" + "\n\n" + d + "matriz de confusión e $n$",
                     [("order", "matriz de confusión")], "matriz de confusión", "$n$")
        self.shown("\\begin{theorem}[Matriz de confusión]Nada.\\end{theorem}\n\n\\begin{itemize}[bagging]\\item Matriz de confusión e bagging."
                 "\\end{itemize}\n\nBagging.", [], "matriz de confusión", "bagging")
        self.shown(d + "\\begin{figurelabel}matriz de confusión\\\\ n = 500\\end{figurelabel}", [], "matriz de confusión", "$n$")
        self.shown(d + "\\begin{tabular}{l}matriz de & confusión\\end{tabular} $n$", [("not-reused", "matriz de confusión")],
                 "matriz de confusión", "$n$")  # two cells are not one phrase

    def test_stops_at_what_it_cannot_read(self):
        for t in ("\\begin{verbatim}x\\end{verbatim}", "\\verb|x|", "$\\text{a \\emph{bagging} b}$", "\\caption[a {b} c"):
            with self.assertRaises(InputError, msg=t):
                read("x", t, R)

    def test_skip(self):
        t = "INI bagging. FIN Boosting."
        self.assertEqual([k.text for k in read("x", t, R, [("INI", "FIN", "m")]).tokens], ["FIN", "Boosting"])
        for x in (("INI", "NON", "m"), ("FIN", "INI", "m")):
            with self.assertRaises(InputError):
                read("x", t, R, [x])



class Verifier(unittest.TestCase):
    def test_detects_tampered_certificates(self):
        doc = open_document("Úsase bagging.\n\nChámase \\emph{bagging}.\n\nÚsase bagging.\n\nÚsase bagging e $bagging$.")
        texts = {f.name: f.tex for f in doc.fs}
        good = analyse(doc, decide(doc, "bagging"))
        self.assertEqual(review_certificate(good, texts), ([], 1))
        x = good["concepts"]["bagging"]
        n = 0

        def tampered(f):
            nonlocal n
            c = copy.deepcopy(good)
            f(c, c["concepts"]["bagging"])
            self.assertTrue(review_certificate(c, texts)[0], f"cambio {n}")
            n += 1

        for i in range(len(x["occurrences"])):
            tampered(lambda c, y: y["occurrences"].pop(i))
            for k, d in ((1, 1), (2, -1), (2, 1)):
                tampered(lambda c, y: y["occurrences"][i].__setitem__(k, y["occurrences"][i][k] + d))
        tampered(lambda c, y: y["occurrences"].reverse())
        tampered(lambda c, y: y["occurrences"].append(y["occurrences"][-1]))
        tampered(lambda c, y: y.update(introduced=99))
        tampered(lambda c, y: y.update(introduced=0))
        tampered(lambda c, y: y.update(introduced=3))
        tampered(lambda c, y: c["findings"].clear())
        tampered(lambda c, y: c["findings"].append({"rule": "not-reused", "concept": "bagging"}))
        tampered(lambda c, y: c["hashes"].update({"c0/t.tex": hashlib.sha256(b"").hexdigest()}))


if __name__ == "__main__":
    unittest.main()
