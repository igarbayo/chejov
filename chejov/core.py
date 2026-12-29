"""Runs the document through the core proved in Lean and checks that the verdicts match."""
import argparse
import subprocess
import sys
import tempfile
from bisect import bisect_right
from pathlib import Path

from .claims import oraciones, para_lean
from .detect import completar
from .check import analizar, avisado, en, zonas
from .concepts import apariciones, cargar_decisiones, terminos
from .document import Documento, ErrorEntrada
from .symbols import como_clave

FUENTE = Path(__file__).resolve().parent.parent / "core" / "Chejov.lean"


def exportar(doc: Documento, r: dict) -> tuple[list[str], str]:
    ind = {f.nombre: i for i, f in enumerate(doc.fs)}
    ap = {c: [(ind[n], a, b) for n, a, b, _ in x["occurrences"]] for c, x in r["concepts"].items()}
    puesto = {x: k for k, x in enumerate(sorted({x for v in ap.values() for x in v}))}
    base = [0]
    for f in doc.fs:
        base.append(base[-1] + len(f.parrafos))
    par = lambda x: base[x[0]] + bisect_right(doc.fs[x[0]].parrafos, x[1]) - 1
    rs = zonas(doc, doc.conf.get("roots", []))
    filas = []
    for c, v in ap.items():
        x = v[r["concepts"][c]["introduced"]]
        usos = [f"{puesto[y]} {par(y)} {int(en(y, rs))} {int(avisado(doc, y, x))}"
                for y in v if not doc.fs[y[0]].en_titulo(y[1])]
        filas.append(";".join([f"{puesto[x]} {par(x)}", *usos]))
    return list(ap), "\n".join(filas) + "\n"


def correr(lean: str, datos: str, *opciones: str) -> list[str]:
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "data.txt"
        p.write_text(datos, encoding="utf-8", newline="\n")
        s = subprocess.run([lean, "--run", str(FUENTE), str(p), *opciones], capture_output=True, text=True, encoding="utf-8")
    if s.returncode:
        raise ErrorEntrada(f"the Lean core failed: {s.stdout[-500:]}{s.stderr[-500:]}")
    return [l for l in s.stdout.splitlines() if not l.startswith("'")]  # sin la lista de axiomas


def ejecutar(lean: str, datos: str) -> list[tuple[int, int, int]]:
    return [tuple(map(int, l.split()[1:])) for l in correr(lean, datos) if l[:1].isdigit()]


def buscar(lean: str, doc: Documento, ts: dict[str, list[str]]) -> dict[str, set]:
    """The occurrences of each concept according to the proved search."""
    num: dict = {}
    pon = lambda xs: " ".join(str(num.setdefault(x, len(num))) for x in xs)
    formas = [(c, doc.clave(t)) for c, v in ts.items() for t in v]
    texto, formulas = {}, {}  # cada sucesión distinta se busca una vez
    for i, f in enumerate(doc.fs):
        for s in f.sintagmas:
            n = [t for t in s if t.clase == "nominal"]
            texto.setdefault(tuple(doc.lema(t.texto) for t in n), []).append([(i, t.pos, t.pos + len(t.texto)) for t in n])
        for ps in f.formulas:
            formulas.setdefault(tuple(como_clave(p) for p in ps), []).append([(i, p.ini, p.fin) for p in ps])
    datos = [f"f {pon(k)}" for _, k in formas] + [f"t {pon(s)}" for s in texto] + [f"m {pon(s)}" for s in formulas]
    sale = correr(lean, "\n".join(datos) + "\n", "--buscar")
    r: dict = {c: set() for c in ts}
    for l, sitios in zip(sale, [*texto.values(), *formulas.values()], strict=True):
        for x in l.split()[1:]:
            k, j = map(int, x.split(":"))
            c, forma = formas[j]
            for ps in sitios:
                r[c].add((ps[k][0], ps[k][1], ps[k + len(forma) - 1][2]))
    return r


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("document", type=Path)
    a.add_argument("--decisions", type=Path)
    a.add_argument("--lean", default="lean", help="path to lean")
    x = a.parse_args()
    try:
        doc = Documento.abrir(x.document)
        doc.conf.pop("exception", None)  # se comparan los veredictos antes de perdonar nada
        d = cargar_decisiones(x.decisions or x.document.with_name("decisions.json"))
        d, pistas, _ = completar(doc, d)
        r = analizar(doc, d, pistas)
        cs, datos = exportar(doc, r)
        os = oraciones(doc, doc.conf.get("supported", []))
        lean = ejecutar(x.lean, datos)
        ts = terminos(d)
        mias, suyas = apariciones(doc, ts), buscar(x.lean, doc, ts)
        lean_os = ejecutar(x.lean, para_lean(os)) if os else []
    except (ErrorEntrada, OSError, ValueError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    fallos = {(f["rule"], f["concept"]) for f in r["findings"]}
    reglas = ("order", "not-reused", "leads-nowhere") if doc.conf.get("roots") else ("order", "not-reused")
    mal = [(c, g) for c, v in zip(cs, lean, strict=True) for g, bien in zip(reglas, v) if ((g, c) in fallos) == bool(bien)]
    mal += [(f"{doc.donde(o.i, o.ini)}", "supported") for o, v in zip(os, lean_os, strict=True) if (o.estado == "supported") != bool(v[2])]
    mal += [(c, "occurrences") for c in ts if set(mias[c]) != suyas[c]]
    for c, g in mal:
        print(f"MISMATCH {g}: {c}")
    print(f"{len(cs)} concepts, {len(cs) * len(reglas)} verdicts; {len(os)} sentences; {sum(map(len, mias.values()))} occurrences of {len(ts)} terms: {'THEY DO NOT MATCH' if mal else 'they match the Lean core'}")
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
