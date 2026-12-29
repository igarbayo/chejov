import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from chejov.classify import Session, server


class Page(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        (self.d / "a.tex").write_text("Úsase bagging.\n\nChámase \\emph{bagging}.", encoding="utf-8")
        (self.d / "doc.toml").write_text('files = ["a.tex"]\nlanguage = "gl"', encoding="utf-8")
        self.h = server(Session(self.d / "doc.toml", self.d / "decisions.json"), 0)
        threading.Thread(target=self.h.serve_forever, daemon=True).start()
        self.addCleanup(self.h.server_close)
        self.addCleanup(self.h.shutdown)

    def request(self, method, file_path, body=None, **head):
        c = http.client.HTTPConnection("127.0.0.1", self.h.server_address[1], timeout=10)
        head = {k.replace("_", "-"): v for k, v in head.items()}
        c.request(method, file_path, None if body is None else json.dumps(body), head)
        r = c.getresponse()
        b = r.read()
        c.close()
        return r.status, (json.loads(b) if "json" in r.getheader("Content-Type", "") else b)

    def save(self, d, rev=""):
        return self.request("POST", "/save", {"decisions": d, "rev": rev}, X_Chejov="1")

    def test_save_and_confirm(self):
        x = self.request("GET", "/data")[1]
        self.assertEqual([f["word"] for f in x["cards"]], ["bagging"])
        d = {"version": 1, "words": {"bagging": "concept"}, "concepts": {"bagging": {"synonyms": []}}}
        e, r = self.save(d)
        self.assertEqual((e, r["keys"]), (200, {"bagging": ["bagging"]}))
        p = self.request("GET", "/introductions")[1][0]
        self.assertEqual((p["chosen"], p["confirmed"], len(p["places"])), (1, False, 2))
        d["concepts"]["bagging"]["introduced"] = p["places"][0]["anchor"]
        self.assertEqual(self.save(d, r["rev"])[0], 200)
        p = self.request("GET", "/introductions")[1][0]
        self.assertEqual((p["chosen"], p["confirmed"]), (0, True))
        self.assertEqual(self.request("GET", "/data")[1]["decisions"], d)

    def test_does_not_overwrite_changes(self):
        d = {"version": 1, "words": {}, "concepts": {}}
        self.assertEqual(self.save(d)[0], 200)
        before = (self.d / "decisions.json").read_bytes()
        self.assertEqual(self.save(d, "")[0], 409)
        rev = self.request("GET", "/data")[1]["rev"]
        (self.d / "a.tex").write_text("Outro.", encoding="utf-8")
        self.assertEqual(self.save(d, rev)[0], 409)
        self.assertEqual((self.d / "decisions.json").read_bytes(), before)

    def test_rejects(self):
        fine = {"decisions": {"version": 1, "words": {}, "concepts": {}}, "rev": ""}
        self.assertEqual(self.request("GET", "/data", Host="malo.example")[0], 403)
        self.assertEqual(self.request("POST", "/save", fine)[0], 403)
        self.assertEqual(self.request("POST", "/save", fine, X_Chejov="1", Host="malo.example")[0], 403)
        self.assertEqual(self.request("GET", "/../a.tex")[0], 404)
        for bad in ([], {"decisions": {}, "rev": ""}, {"decisions": None, "rev": ""},
                     {"decisions": {"version": 1, "words": [], "concepts": []}, "rev": ""},
                     {"decisions": {"version": 1, "words": {}, "concepts": {"de a": {}}}, "rev": ""}):
            self.assertEqual(self.request("POST", "/save", bad, X_Chejov="1")[0], 400, bad)
        self.assertFalse((self.d / "decisions.json").exists())


if __name__ == "__main__":
    unittest.main()
