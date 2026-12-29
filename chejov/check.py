"""Checks the rules. Exit code: 0 all is well, 1 something blocks, 2 something could not be read."""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from .claims import ficha, oraciones, sosten
from .detect import completar
from .concepts import apariciones, cargar_decisiones, presentado, terminos
from .document import Documento, ErrorEntrada
from .report import informe
from .messages import DUDA, REGLAS, codigo, mensaje
from .opinion import opinar

BLOQUEA, AVISA = "block", "warn"


def zonas(doc: Documento, nombres: list[str]) -> list[tuple[int, int, int]]:
    """Each name is a section label (\\label) or a file."""
    r = []
    for n in nombres:
        if n in doc.etiquetas:
            i, p = doc.etiquetas[n]
            r.append((i, *doc.fs[i].seccion(p)))
        else:
            fs = [i for i, f in enumerate(doc.fs) if f.nombre == n]
            if not fs:
                raise ErrorEntrada(f"«{n}» is neither a label nor a file")
            r.append((fs[0], 0, len(doc.fs[fs[0]].tex)))
    return r


def en(x: tuple, zs: list) -> bool:
    return any(x[0] == i and a <= x[1] < b for i, a, b in zs)


def avisado(doc: Documento, x: tuple, intro: tuple) -> bool:
    """The sentence points with \\ref to the section where it is introduced, or it is a formula explained in its own paragraph."""
    f = doc.fs[x[0]]
    if f.zona(x[1]) == "formula" and en(intro, [(x[0], *f.tramo(f.parrafos, x[1]))]):
        return True
    a, b = f.tramo(f.oraciones, x[1])
    for p, e in f.refs:
        if a <= p < b and e in doc.etiquetas:
            i, q = doc.etiquetas[e]
            if en(intro, [(i, *doc.fs[i].seccion(q))]):
                return True
    return False


def analizar(doc: Documento, d: dict, pistas: dict | None = None) -> dict:
    """Facts and findings, all in a fixed order. Without automatic clues, everything has to be classified by hand."""
    fallos = []

    def fallo(regla, nivel, concepto, lugares, texto):
        fallos.append({"rule": regla, "level": nivel, "concept": concepto, "places": lugares, "text": texto})

    pal, vistas = d["words"], {}
    for k, i, a, _ in doc.por_decidir():
        vistas.setdefault(k, (i, a))
    for l, x in sorted(vistas.items(), key=lambda z: z[1]):
        if l not in pal and pistas is None:
            fallo("undecided", BLOQUEA, l, [doc.donde(*x)], "not classified")
    ts = terminos(d)
    en_terminos = {l for fs in ts.values() for t in fs for l in doc.clave(t)}
    for l in sorted(l for l, t in pal.items() if t == "concept" and l in vistas and l not in en_terminos):
        fallo("undecided", BLOQUEA, l, [doc.donde(*vistas[l])], "marked as a concept, but no concept uses it")

    ap, intro, conf = apariciones(doc, ts), {}, {}
    pistas = pistas or {}
    candidatos = {c: p for c, p in pistas.items() if p.grado == "B"}
    for c, p in candidatos.items():
        usos = [x for x in ap[c] if not doc.fs[x[0]].en_titulo(x[1])]
        if usos:
            fallo("not-introduced", AVISA, c, [doc.donde(*x[:2]) for x in usos],
                  f"used {len(usos)} {'time' if len(usos) == 1 else 'times'} and never introduced")
    for c in ts:
        if c in candidatos:
            continue
        if not ap[c]:
            fallo("not-found", AVISA, c, [], "in the list, but not in the text")
            continue
        intro[c], conf[c] = presentado(doc, c, d["concepts"][c], ap[c])
        if c in pistas and not conf[c] and pistas[c].intro in ap[c]:
            intro[c] = pistas[c].intro
    parrafo = {c: (x[0], *doc.fs[x[0]].tramo(doc.fs[x[0]].parrafos, x[1])) for c, x in intro.items()}
    texto = {c: [x for x in ap[c] if not doc.fs[x[0]].en_titulo(x[1])] for c in intro}  # los títulos no cuentan

    for c, x in intro.items():
        antes = [y for y in texto[c] if y < x and not avisado(doc, y, x)]
        if antes:
            fallo("order", AVISA if c in pistas and c[0] == "$" else BLOQUEA, c, [doc.donde(*y[:2]) for y in antes] + [doc.donde(*x[:2])],
                  f"used {len(antes)} {'time' if len(antes) == 1 else 'times'} before it is introduced (in the last place)")
            fallos[-1]["uses"] = [ap[c].index(y) for y in antes]
        if not any(y > x and not en(y, [parrafo[c]]) for y in texto[c]):
            fallo("not-reused", AVISA, c, [doc.donde(*x[:2])], "introduced and not used again in another paragraph")

    # Vivo: se usa en una raíz, o en el párrafo que presenta algo vivo.
    caminos: dict = {}
    if doc.conf.get("roots"):
        rs = zonas(doc, doc.conf["roots"])
        cola = [c for c in intro if any(en(y, rs) for y in texto[c])]
        caminos = {c: [c] for c in cola}
        while cola:
            c = cola.pop(0)
            for b in intro:
                if b not in caminos and any(en(y, [parrafo[c]]) for y in texto[b]):
                    caminos[b] = [b, *caminos[c]]
                    cola.append(b)
        for c in intro:
            if c not in caminos:
                fallo("leads-nowhere", AVISA, c, [doc.donde(*intro[c][:2])], "does not lead to any root")
    if doc.conf.get("conclusions"):
        zs = zonas(doc, doc.conf["conclusions"])
        for c, x in intro.items():
            if en(x, zs):
                fallo("new-at-end", AVISA, c, [doc.donde(*x[:2])], "introduced in the conclusions")
    for g in doc.conf.get("rule", []):
        if set(g) != {"id", "introduced_in", "used_in", "level"} or g["level"] not in (BLOQUEA, AVISA):
            raise ErrorEntrada(f"malformed rule: {g}")
        za, zb = zonas(doc, g["introduced_in"]), zonas(doc, g["used_in"])
        for c, x in intro.items():
            if en(x, za) and not any(en(y, zb) for y in texto[c]):
                fallo(g["id"], g["level"], c, [doc.donde(*x[:2])], "not used where the rule asks for it")

    for k, o in enumerate(os := oraciones(doc, doc.conf.get("supported", []))):
        if o.clase == "claim" and o.estado != "supported":
            f = doc.fs[o.i]
            fallo("unsupported" if o.estado == "unsupported" else "weak-support", AVISA, " ".join(f.tex[o.ini:o.fin].split())[:90],
                  [doc.donde(o.i, o.ini)], "; ".join(q for _, q, *_ in o.apoyos) or "no evidence in sight")
            fallos[-1]["sentence"] = k

    # Excepciones: con motivo, y si sobran, fallan.
    quedan = []
    exc = {}
    for e in doc.conf.get("exception", []):
        if set(e) != {"rule", "concept", "reason"} or not e["reason"].strip() or e["rule"] in ("undecided", "unsupported", "weak-support", DUDA):
            raise ErrorEntrada(f"malformed exception: {e}")
        exc[e["rule"], e["concept"]] = False
    for f in fallos:
        k = f["rule"], f["concept"]
        if k in exc:
            exc[k] = True
        else:
            quedan.append(f)
    for (r, c), usada in exc.items():
        if not usada:
            quedan.append({"rule": "stale-exception", "level": BLOQUEA, "concept": c, "places": [],
                           "text": f"the exception to «{r}» is no longer needed"})
    return {"hashes": doc.huella(), "findings": quedan, "paths": caminos, "exceptions": sorted(map(list, exc)),
            "concepts": {c: {"forms": ts[c], "occurrences": [[doc.fs[i].nombre, a, b, doc.fs[i].tex[a:b]] for i, a, b in ap[c]],
                              "introduced": ap[c].index(intro[c]), "confirmed": conf[c],
                              "evidence": pistas[c].pruebas if c in pistas else ["a person says so"]} for c in intro},
            "candidates": {c: {"occurrences": [[doc.fs[i].nombre, a, b, doc.fs[i].tex[a:b]] for i, a, b in ap[c]],
                               "strength": round(p.fuerza, 3), "weight": round(p.peso, 3), "evidence": p.pruebas} for c, p in candidatos.items()},
            "sentences": [ficha(doc, o) for o in os], "sole_support": sosten(doc, os)}


def resumen(doc: Documento, r: dict, todo: bool) -> int:
    """What the console shows. Returns how many findings block."""
    sin = [f for f in r["findings"] if f["rule"] == "undecided"]
    for f in [f for f in r["findings"] if f not in sin and (todo or f["level"] == BLOQUEA)] + sin[:10]:
        print(mensaje(doc, r, f))
    if len(sin) > 10:
        print(f"... and {len(sin) - 10} more not classified")
    for g, k in Counter(f["rule"] for f in r["findings"] if f["level"] == AVISA).items():
        print(f"warning[{codigo(g)}]: {k} · {REGLAS.get(g, ('', 'rule ' + g))[1].lower()}")
    afirma = Counter(o["state"] for o in r["sentences"] if o["kind"] == "claim")
    if afirma:
        print(f"{sum(afirma.values())} claims: {afirma['supported']} with evidence behind them, {afirma['weak']} with weak support "
              f"and {afirma['unsupported']} with nothing")
    n = sum(f["level"] == BLOQUEA for f in r["findings"])
    p = sum(not c["confirmed"] for c in r["concepts"].values())
    print(f"{len(r['concepts'])} concepts ({p} with the place of introduction not confirmed); "
          f"{n} blocking errors, {len(r['findings']) - n} warnings")
    return n


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("document", type=Path)
    a.add_argument("--decisions", type=Path, help="decisions.json next to the document by default")
    a.add_argument("--certificate", type=Path)
    a.add_argument("--strict", action="store_true", help="no automatic detection: everything has to be classified")
    a.add_argument("--report", type=Path, help="HTML report with everything that is wrong")
    a.add_argument("--all", action="store_true", help="also show every warning, not only what blocks")
    a.add_argument("--opinion", action="store_true", help="a local model marks the sentences where it disagrees with the rules")
    a.add_argument("--note", default="", help="notice at the top of the report")
    x = a.parse_args()
    try:
        doc = Documento.abrir(x.document)
        d = cargar_decisiones(x.decisions or x.document.with_name("decisions.json"))
        pistas = None
        if not x.strict:
            d, pistas, resto = completar(doc, d)
        r = analizar(doc, d, pistas)
        if x.opinion:
            opinar(r)
        r["rest"] = [] if x.strict else [[t, round(v, 3)] for t, v in resto]
        if x.report:
            x.report.write_text(informe(doc, d, r, x.note), encoding="utf-8", newline="\n")
    except (ErrorEntrada, OSError, ValueError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    if x.certificate:
        x.certificate.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    n = resumen(doc, r, x.all)
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
