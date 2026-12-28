import os
import random
import shutil
import unittest

from chejov.comprobar import analizar
from chejov.nucleo import ejecutar, exportar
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

    def test_documento(self):
        doc = abrir("Úsase boosting.\n\nChámase \\emph{bagging}.\n\nChámase \\emph{boosting}, un tipo de bagging.\n\n",
                    "Úsase boosting.", raices=["c1/t.tex"])
        cs, datos = exportar(doc, analizar(doc, decidir(doc, "bagging", "boosting")))
        self.assertEqual(dict(zip(cs, ejecutar(LEAN, datos))), {"bagging": (1, 1, 1), "boosting": (0, 1, 1)})


if __name__ == "__main__":
    unittest.main()
