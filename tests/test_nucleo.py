import os
import random
import shutil
import unittest

from chejov.comprobar import analizar
from chejov.conceptos import apariciones
from chejov.nucleo import buscar, correr, ejecutar, exportar
from tests.test_comprobar import abrir, decidir

LEAN = os.environ.get("LEAN") or shutil.which("lean")


def al_azar(semilla):
    """Un documento abstracto y sus veredictos según una versión ingenua, sin nada en común con la de Lean."""
    z, n = random.Random(semilla), 120
    ds = [(z.randrange(900), z.randrange(n * 3),
           [(z.randrange(900), z.randrange(n * 3), int(z.random() < .02), int(z.random() < .3)) for _ in range(z.randrange(5))])
          for _ in range(n)]
    vivos = {i for i, d in enumerate(ds) if any(u[2] for u in d[2])}
    while mas := {i for i, d in enumerate(ds) if i not in vivos and any(u[1] == ds[j][1] for j in vivos for u in d[2])}:
        vivos |= mas
    quiero = [(int(all(a <= u[0] or u[3] for u in us)), int(any(a < u[0] and u[1] != p for u in us)), int(i in vivos))
              for i, (a, p, us) in enumerate(ds)]
    return quiero, "\n".join(";".join([f"{a} {p}", *(" ".join(map(str, u)) for u in us)]) for a, p, us in ds)


@unittest.skipUnless(LEAN, "falta Lean: pon su ruta en LEAN")
class Nucleo(unittest.TestCase):
    def test_al_azar(self):
        for s in range(4):
            quiero, datos = al_azar(s)
            self.assertEqual(ejecutar(LEAN, datos), quiero)

    def test_buscar_al_azar(self):
        z = random.Random(5)
        su = lambda n: [z.randrange(3) for _ in range(z.randrange(1, n))]
        fs, ts = [su(4) for _ in range(12)], [su(20) for _ in range(60)]
        datos = "".join(f"{c} {' '.join(map(str, x))}\n" for c, xs in (("f", fs), ("t", ts), ("m", ts)) for x in xs)
        quiero = []
        for formula in (False, True):
            for t in ts:
                r = []
                for k in range(len(t)):
                    js = [j for j, f in enumerate(fs) if t[k:k + len(f)] == f]
                    largo = max((len(fs[j]) for j in js), default=0)
                    r += [f"{k}:{j}" for j in js if not formula or len(fs[j]) == largo]
                quiero.append(" ".join(["a", *r]))
        self.assertEqual(correr(LEAN, datos, "--buscar")[:len(quiero)], quiero)

    def test_buscar_documento(self):
        doc = abrir("O erro do bagging e o bagging. Vale $n_A+n$ e $2n$.\n\nO erro.")
        ts = {"bagging": ["bagging"], "erro": ["erro", "erro do bagging"], "$n$": ["$n$"], "$n_A$": ["$n_A$"]}
        r = buscar(LEAN, doc, ts)
        self.assertEqual({c: len(v) for c, v in r.items()}, {"bagging": 2, "erro": 3, "$n$": 2, "$n_A$": 1})
        self.assertEqual(r, {c: set(v) for c, v in apariciones(doc, ts).items()})

    def test_documento(self):
        doc = abrir("Úsase boosting.\n\nChámase \\emph{bagging}.\n\nChámase \\emph{boosting}, un tipo de bagging.\n\n",
                    "Úsase boosting.", raices=["c1/t.tex"])
        cs, datos = exportar(doc, analizar(doc, decidir(doc, "bagging", "boosting")))
        self.assertEqual(dict(zip(cs, ejecutar(LEAN, datos))), {"bagging": (1, 1, 1), "boosting": (0, 1, 1)})


if __name__ == "__main__":
    unittest.main()
