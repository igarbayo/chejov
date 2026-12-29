"""Comprueba los criterios. Salida: 0 bien, 1 hay fallos que bloquean, 2 no se ha podido leer algo."""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from .afirmaciones import ficha, oraciones, sosten
from .automatico import completar
from .conceptos import apariciones, cargar_decisiones, presentado, terminos
from .documento import Documento, ErrorEntrada
from .informe import informe
from .mensajes import DUDA, REGLAS, codigo, mensaje
from .opinion import opinar

BLOQUEA, AVISA = "bloquea", "avisa"


def zonas(doc: Documento, nombres: list[str]) -> list[tuple[int, int, int]]:
    """Cada nombre es una etiqueta de sección (\\label) o un fichero."""
    r = []
    for n in nombres:
        if n in doc.etiquetas:
            i, p = doc.etiquetas[n]
            r.append((i, *doc.fs[i].seccion(p)))
        else:
            fs = [i for i, f in enumerate(doc.fs) if f.nombre == n]
            if not fs:
                raise ErrorEntrada(f"«{n}» no es una etiqueta ni un fichero")
            r.append((fs[0], 0, len(doc.fs[fs[0]].tex)))
    return r


def en(x: tuple, zs: list) -> bool:
    return any(x[0] == i and a <= x[1] < b for i, a, b in zs)


def avisado(doc: Documento, x: tuple, intro: tuple) -> bool:
    """La oración remite con \\ref a la sección donde se presenta, o es una fórmula que se explica en su mismo párrafo."""
    f = doc.fs[x[0]]
    if f.zona(x[1]) == "fórmula" and en(intro, [(x[0], *f.tramo(f.parrafos, x[1]))]):
        return True
    a, b = f.tramo(f.oraciones, x[1])
    for p, e in f.refs:
        if a <= p < b and e in doc.etiquetas:
            i, q = doc.etiquetas[e]
            if en(intro, [(i, *doc.fs[i].seccion(q))]):
                return True
    return False


def analizar(doc: Documento, d: dict, pistas: dict | None = None) -> dict:
    """Hechos y fallos, todo en orden fijo. Sin pistas automáticas, todo tiene que estar clasificado a mano."""
    fallos = []

    def fallo(regla, nivel, concepto, lugares, texto):
        fallos.append({"regla": regla, "nivel": nivel, "concepto": concepto, "lugares": lugares, "texto": texto})

    pal, vistas = d["palabras"], {}
    for k, i, a, _ in doc.por_decidir():
        vistas.setdefault(k, (i, a))
    for l, x in sorted(vistas.items(), key=lambda z: z[1]):
        if l not in pal and pistas is None:
            fallo("sin-decidir", BLOQUEA, l, [doc.donde(*x)], "sin clasificar")
    ts = terminos(d)
    en_terminos = {l for fs in ts.values() for t in fs for l in doc.clave(t)}
    for l in sorted(l for l, t in pal.items() if t == "concepto" and l in vistas and l not in en_terminos):
        fallo("sin-decidir", BLOQUEA, l, [doc.donde(*vistas[l])], "marcada como concepto, pero ningún concepto la usa")

    ap, intro, conf = apariciones(doc, ts), {}, {}
    pistas = pistas or {}
    candidatos = {c: p for c, p in pistas.items() if p.grado == "B"}
    for c, p in candidatos.items():
        usos = [x for x in ap[c] if not doc.fs[x[0]].en_titulo(x[1])]
        if usos:
            fallo("sin-presentar", AVISA, c, [doc.donde(*x[:2]) for x in usos],
                  f"se usa {len(usos)} {'vez' if len(usos) == 1 else 'veces'} y no se presenta en ningún sitio")
    for c in ts:
        if c in candidatos:
            continue
        if not ap[c]:
            fallo("no-aparece", AVISA, c, [], "está en la lista, pero no en el texto")
            continue
        intro[c], conf[c] = presentado(doc, c, d["conceptos"][c], ap[c])
        if c in pistas and not conf[c] and pistas[c].intro in ap[c]:
            intro[c] = pistas[c].intro
    parrafo = {c: (x[0], *doc.fs[x[0]].tramo(doc.fs[x[0]].parrafos, x[1])) for c, x in intro.items()}
    texto = {c: [x for x in ap[c] if not doc.fs[x[0]].en_titulo(x[1])] for c in intro}  # los títulos no cuentan

    for c, x in intro.items():
        antes = [y for y in texto[c] if y < x and not avisado(doc, y, x)]
        if antes:
            fallo("orden", AVISA if c in pistas and c[0] == "$" else BLOQUEA, c, [doc.donde(*y[:2]) for y in antes] + [doc.donde(*x[:2])],
                  f"se usa {len(antes)} {'vez' if len(antes) == 1 else 'veces'} antes de presentarse (en el último lugar)")
            fallos[-1]["usos"] = [ap[c].index(y) for y in antes]
        if not any(y > x and not en(y, [parrafo[c]]) for y in texto[c]):
            fallo("retomar", AVISA, c, [doc.donde(*x[:2])], "se presenta y no se retoma en otro párrafo")

    # Vivo: se usa en una raíz, o en el párrafo que presenta algo vivo.
    caminos: dict = {}
    if doc.conf.get("raices"):
        rs = zonas(doc, doc.conf["raices"])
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
                fallo("llegar", AVISA, c, [doc.donde(*intro[c][:2])], "no lleva a ninguna raíz")
    if doc.conf.get("conclusiones"):
        zs = zonas(doc, doc.conf["conclusiones"])
        for c, x in intro.items():
            if en(x, zs):
                fallo("nuevo-al-final", AVISA, c, [doc.donde(*x[:2])], "se presenta en las conclusiones")
    for g in doc.conf.get("regla", []):
        if set(g) != {"id", "presentado_en", "usado_en", "nivel"} or g["nivel"] not in (BLOQUEA, AVISA):
            raise ErrorEntrada(f"regla mal formada: {g}")
        za, zb = zonas(doc, g["presentado_en"]), zonas(doc, g["usado_en"])
        for c, x in intro.items():
            if en(x, za) and not any(en(y, zb) for y in texto[c]):
                fallo(g["id"], g["nivel"], c, [doc.donde(*x[:2])], "no se usa donde pide la regla")

    for k, o in enumerate(os := oraciones(doc, doc.conf.get("fundada", []))):
        if o.clase == "afirmación" and o.estado != "fundada":
            f = doc.fs[o.i]
            fallo("sin-fundar" if o.estado == "sin fundar" else "apoyo-flojo", AVISA, " ".join(f.tex[o.ini:o.fin].split())[:90],
                  [doc.donde(o.i, o.ini)], "; ".join(q for _, q, *_ in o.apoyos) or "no hay ninguna prueba a la vista")
            fallos[-1]["oracion"] = k

    # Excepciones: con motivo, y si sobran, fallan.
    quedan = []
    exc = {}
    for e in doc.conf.get("excepcion", []):
        if set(e) != {"regla", "concepto", "motivo"} or not e["motivo"].strip() or e["regla"] in ("sin-decidir", "sin-fundar", "apoyo-flojo", DUDA):
            raise ErrorEntrada(f"excepción mal formada: {e}")
        exc[e["regla"], e["concepto"]] = False
    for f in fallos:
        k = f["regla"], f["concepto"]
        if k in exc:
            exc[k] = True
        else:
            quedan.append(f)
    for (r, c), usada in exc.items():
        if not usada:
            quedan.append({"regla": "excepcion-sobra", "nivel": BLOQUEA, "concepto": c, "lugares": [],
                           "texto": f"la excepción a «{r}» ya no hace falta"})
    return {"huella": doc.huella(), "fallos": quedan, "caminos": caminos, "excepciones": sorted(map(list, exc)),
            "conceptos": {c: {"formas": ts[c], "apariciones": [[doc.fs[i].nombre, a, b, doc.fs[i].tex[a:b]] for i, a, b in ap[c]],
                              "presentado": ap[c].index(intro[c]), "confirmado": conf[c],
                              "pruebas": pistas[c].pruebas if c in pistas else ["lo dice la persona"]} for c in intro},
            "candidatos": {c: {"apariciones": [[doc.fs[i].nombre, a, b, doc.fs[i].tex[a:b]] for i, a, b in ap[c]],
                               "fuerza": round(p.fuerza, 3), "peso": round(p.peso, 3), "pruebas": p.pruebas} for c, p in candidatos.items()},
            "oraciones": [ficha(doc, o) for o in os], "sosten": sosten(doc, os)}


def resumen(doc: Documento, r: dict, todo: bool) -> int:
    """Lo que sale por la consola. Devuelve cuántos fallos bloquean."""
    sin = [f for f in r["fallos"] if f["regla"] == "sin-decidir"]
    for f in [f for f in r["fallos"] if f not in sin and (todo or f["nivel"] == BLOQUEA)] + sin[:10]:
        print(mensaje(doc, r, f))
    if len(sin) > 10:
        print(f"... y {len(sin) - 10} más sin clasificar")
    for g, k in Counter(f["regla"] for f in r["fallos"] if f["nivel"] == AVISA).items():
        print(f"aviso[{codigo(g)}]: {k} · {REGLAS.get(g, ('', 'regla ' + g))[1].lower()}")
    afirma = Counter(o["estado"] for o in r["oraciones"] if o["clase"] == "afirmación")
    if afirma:
        print(f"{sum(afirma.values())} afirmaciones: {afirma['fundada']} con una prueba detrás, {afirma['débil']} con apoyo flojo "
              f"y {afirma['sin fundar']} sin nada")
    n = sum(f["nivel"] == BLOQUEA for f in r["fallos"])
    p = sum(not c["confirmado"] for c in r["conceptos"].values())
    print(f"{len(r['conceptos'])} conceptos ({p} con el lugar de presentación sin confirmar); "
          f"{n} fallos que bloquean, {len(r['fallos']) - n} avisos")
    return n


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("documento", type=Path)
    a.add_argument("--decisiones", type=Path, help="por defecto, decisiones.json junto al documento")
    a.add_argument("--certificado", type=Path)
    a.add_argument("--estricto", action="store_true", help="sin detección automática: todo tiene que estar clasificado")
    a.add_argument("--informe", type=Path, help="informe en HTML con todo lo que está mal")
    a.add_argument("--todo", action="store_true", help="enseña también todos los avisos, no solo lo que bloquea")
    a.add_argument("--opinion", action="store_true", help="un modelo local marca las frases en las que no está de acuerdo con las reglas")
    a.add_argument("--nota", default="", help="aviso que encabeza el informe")
    x = a.parse_args()
    try:
        doc = Documento.abrir(x.documento)
        d = cargar_decisiones(x.decisiones or x.documento.with_name("decisiones.json"))
        pistas = None
        if not x.estricto:
            d, pistas, resto = completar(doc, d)
        r = analizar(doc, d, pistas)
        if x.opinion:
            opinar(r)
        r["resto"] = [] if x.estricto else [[t, round(v, 3)] for t, v in resto]
        if x.informe:
            x.informe.write_text(informe(doc, d, r, x.nota), encoding="utf-8", newline="\n")
    except (ErrorEntrada, OSError, ValueError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    if x.certificado:
        x.certificado.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    n = resumen(doc, r, x.todo)
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
