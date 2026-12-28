import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from chejov.clasificar import Sesion, servidor


class Pagina(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        (self.d / "a.tex").write_text("Úsase bagging.\n\nChámase \\emph{bagging}.", encoding="utf-8")
        (self.d / "doc.toml").write_text('ficheros = ["a.tex"]\nidioma = "gl"', encoding="utf-8")
        self.h = servidor(Sesion(self.d / "doc.toml", self.d / "decisiones.json"), 0)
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
        return self.pide("POST", "/guardar", {"decisiones": d, "rev": rev}, X_Chejov="1")

    def test_guardar_y_confirmar(self):
        x = self.pide("GET", "/datos")[1]
        self.assertEqual([f["palabra"] for f in x["fichas"]], ["bagging"])
        d = {"version": 1, "palabras": {"bagging": "concepto"}, "conceptos": {"bagging": {"sinonimos": []}}}
        e, r = self.guarda(d)
        self.assertEqual((e, r["claves"]), (200, {"bagging": ["bagging"]}))
        p = self.pide("GET", "/presentaciones")[1][0]
        self.assertEqual((p["elegido"], p["confirmado"], len(p["lugares"])), (1, False, 2))
        d["conceptos"]["bagging"]["presentado"] = p["lugares"][0]["ancla"]
        self.assertEqual(self.guarda(d, r["rev"])[0], 200)
        p = self.pide("GET", "/presentaciones")[1][0]
        self.assertEqual((p["elegido"], p["confirmado"]), (0, True))
        self.assertEqual(self.pide("GET", "/datos")[1]["decisiones"], d)

    def test_no_pisa_cambios(self):
        d = {"version": 1, "palabras": {}, "conceptos": {}}
        self.assertEqual(self.guarda(d)[0], 200)
        antes = (self.d / "decisiones.json").read_bytes()
        self.assertEqual(self.guarda(d, "")[0], 409)
        rev = self.pide("GET", "/datos")[1]["rev"]
        (self.d / "a.tex").write_text("Outro.", encoding="utf-8")
        self.assertEqual(self.guarda(d, rev)[0], 409)
        self.assertEqual((self.d / "decisiones.json").read_bytes(), antes)

    def test_rechaza(self):
        bien = {"decisiones": {"version": 1, "palabras": {}, "conceptos": {}}, "rev": ""}
        self.assertEqual(self.pide("GET", "/datos", Host="malo.example")[0], 403)
        self.assertEqual(self.pide("POST", "/guardar", bien)[0], 403)
        self.assertEqual(self.pide("POST", "/guardar", bien, X_Chejov="1", Host="malo.example")[0], 403)
        self.assertEqual(self.pide("GET", "/../a.tex")[0], 404)
        for malo in ([], {"decisiones": {}, "rev": ""}, {"decisiones": None, "rev": ""},
                     {"decisiones": {"version": 1, "palabras": [], "conceptos": []}, "rev": ""},
                     {"decisiones": {"version": 1, "palabras": {}, "conceptos": {"de a": {}}}, "rev": ""}):
            self.assertEqual(self.pide("POST", "/guardar", malo, X_Chejov="1")[0], 400, malo)
        self.assertFalse((self.d / "decisiones.json").exists())


if __name__ == "__main__":
    unittest.main()
