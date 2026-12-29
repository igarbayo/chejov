import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from chejov.classify import Sesion, servidor


class Pagina(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        (self.d / "a.tex").write_text("Úsase bagging.\n\nChámase \\emph{bagging}.", encoding="utf-8")
        (self.d / "doc.toml").write_text('files = ["a.tex"]\nlanguage = "gl"', encoding="utf-8")
        self.h = servidor(Sesion(self.d / "doc.toml", self.d / "decisions.json"), 0)
        threading.Thread(target=self.h.serve_forever, daemon=True).start()
        self.addCleanup(self.h.server_close)
        self.addCleanup(self.h.shutdown)

    def pide(self, metodo, ruta, cuerpo=None, **cab):
        c = http.client.HTTPConnection("127.0.0.1", self.h.server_address[1], timeout=10)
        cab = {k.replace("_", "-"): v for k, v in cab.items()}
        c.request(metodo, ruta, None if cuerpo is None else json.dumps(cuerpo), cab)
        r = c.getresponse()
        b = r.read()
        c.close()
        return r.status, (json.loads(b) if "json" in r.getheader("Content-Type", "") else b)

    def guarda(self, d, rev=""):
        return self.pide("POST", "/save", {"decisions": d, "rev": rev}, X_Chejov="1")

    def test_guardar_y_confirmar(self):
        x = self.pide("GET", "/data")[1]
        self.assertEqual([f["word"] for f in x["cards"]], ["bagging"])
        d = {"version": 1, "words": {"bagging": "concept"}, "concepts": {"bagging": {"synonyms": []}}}
        e, r = self.guarda(d)
        self.assertEqual((e, r["keys"]), (200, {"bagging": ["bagging"]}))
        p = self.pide("GET", "/introductions")[1][0]
        self.assertEqual((p["chosen"], p["confirmed"], len(p["places"])), (1, False, 2))
        d["concepts"]["bagging"]["introduced"] = p["places"][0]["anchor"]
        self.assertEqual(self.guarda(d, r["rev"])[0], 200)
        p = self.pide("GET", "/introductions")[1][0]
        self.assertEqual((p["chosen"], p["confirmed"]), (0, True))
        self.assertEqual(self.pide("GET", "/data")[1]["decisions"], d)

    def test_no_pisa_cambios(self):
        d = {"version": 1, "words": {}, "concepts": {}}
        self.assertEqual(self.guarda(d)[0], 200)
        antes = (self.d / "decisions.json").read_bytes()
        self.assertEqual(self.guarda(d, "")[0], 409)
        rev = self.pide("GET", "/data")[1]["rev"]
        (self.d / "a.tex").write_text("Outro.", encoding="utf-8")
        self.assertEqual(self.guarda(d, rev)[0], 409)
        self.assertEqual((self.d / "decisions.json").read_bytes(), antes)

    def test_rechaza(self):
        bien = {"decisions": {"version": 1, "words": {}, "concepts": {}}, "rev": ""}
        self.assertEqual(self.pide("GET", "/data", Host="malo.example")[0], 403)
        self.assertEqual(self.pide("POST", "/save", bien)[0], 403)
        self.assertEqual(self.pide("POST", "/save", bien, X_Chejov="1", Host="malo.example")[0], 403)
        self.assertEqual(self.pide("GET", "/../a.tex")[0], 404)
        for malo in ([], {"decisions": {}, "rev": ""}, {"decisions": None, "rev": ""},
                     {"decisions": {"version": 1, "words": [], "concepts": []}, "rev": ""},
                     {"decisions": {"version": 1, "words": {}, "concepts": {"de a": {}}}, "rev": ""}):
            self.assertEqual(self.pide("POST", "/save", malo, X_Chejov="1")[0], 400, malo)
        self.assertFalse((self.d / "decisions.json").exists())


if __name__ == "__main__":
    unittest.main()
