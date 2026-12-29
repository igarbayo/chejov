import copy
import json
import unittest
from unittest import mock

from chejov import opinion
from chejov.check import analyse
from chejov.concepts import empty_decisions
from chejov.document import InputError
from chejov.report import report
from chejov.messages import message
from chejov.opinion import WEIGHTS, plain, give_opinion, probability
from chejov.verify import review_certificate
from tests.test_check import open_document

TEXT = "O bagging reduce a varianza do erro.\n\nÚsase validación cruzada con dez partes.\n\nÉ mellor así."
FLAT = {"vector": [1.0], "bias": 0.0, "model": 1.0, "kinds": {"claim": 0.0, "step": 0.0}}


class Opinion(unittest.TestCase):
    def setUp(self):
        self.doc = open_document(TEXT)
        self.r = analyse(self.doc, empty_decisions(), {})
        self.before = copy.deepcopy(self.r)

    def doubts(self, read):
        give_opinion(self.r, read, FLAT)
        return [f for f in self.r["findings"] if f["rule"] == "doubtful"]

    def test_only_adds_warnings(self):
        d = self.doubts(lambda t: [-3.0 if "bagging" in t else 3.0])
        self.assertEqual([self.r["sentences"][f["sentence"]]["kind"] for f in d], ["claim", "step"])
        self.assertEqual({f["level"] for f in d}, {"warn"})
        self.r["findings"] = [f for f in self.r["findings"] if f not in d]
        self.assertEqual(self.r, self.before)

    def test_quiet_if_it_agrees_or_is_not_sure(self):
        self.assertEqual(self.doubts(lambda t: [3.0 if "bagging" in t else -3.0]), [])
        self.assertEqual(self.doubts(lambda t: [-0.2 if "bagging" in t else 0.2]), [])

    def test_skips_very_short_sentences(self):
        seen_at = []
        self.doubts(lambda t: seen_at.append(t) or [0.0])
        self.assertEqual(len(seen_at), 2)

    def test_shown_in_console_and_report_and_matches(self):
        d = self.doubts(lambda t: [-3.0])
        self.assertIn("warning[CH11]", message(self.doc, self.r, d[0]))
        self.assertIn("the second opinion says it does not claim something", report(self.doc, empty_decisions(), self.r))
        self.assertEqual(review_certificate(self.r, {f.name: f.tex for f in self.doc.fs})[0], [])

    def test_plain(self):
        self.assertEqual(plain("\\item O \\emph{bagging} baixa un 5\\,\\% \\cite[p.~3]{ESL}. % nota"), "O bagging baixa un 5 %.")

    def test_weights(self):
        w = json.loads(WEIGHTS.read_text(encoding="utf-8"))
        self.assertEqual(len(w["vector"]), 768)
        kinds = {"claim", "definition", "assumption", "about the text", "step", "question", "no verb"}
        self.assertEqual(set(w["kinds"]), kinds)
        self.assertGreater(probability(w, [0.0] * 768, "claim"), probability(w, [0.0] * 768, "step"))

    def test_says_so_without_the_model(self):
        with mock.patch.object(opinion, "search", side_effect=InputError(opinion.MISSING)), self.assertRaises(InputError):
            give_opinion(self.r)
        self.assertEqual(self.r, self.before)


if __name__ == "__main__":
    unittest.main()
