"""Ejecuta el R de los capítulos y deja en tecido/ el texto que ve el lector: cifras, tablas, pies y texto de las figuras.

Los fuentes no se tocan. orixe.json guarda sus sumas y de qué línea viene cada línea tejida.
"""
import argparse
import difflib
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from .reconocer import cerrar_llave
from .revisar import descifrar

CALCULO = re.compile(r"\\rinline(?=\{)")
GRAFICO = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^{}]*)\}")


def corto(ruta: str) -> str:
    return "/".join(Path(ruta).parts[-2:])


def suma(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def lineas(fuente: str, tejido: str) -> list[int]:
    """Para cada línea tejida, su línea en el fuente."""
    a, b = fuente.split("\n"), tejido.split("\n")
    r = [1] * len(b)
    for _, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        for j in range(j1, j2):
            r[j] = max(1, min(i1 + j - j1, max(i1, i2 - 1)) + 1)
    return r


def calculos(fuente: str, tejido: str, mapa: list[int]) -> list[tuple[int, int, int, str]]:
    """Dónde ha quedado cada \\rinline{...}: (inicio, fin, línea del fuente, código). Corrige con ellos el mapa de líneas. Se para si alguno no cuadra."""
    a, b, r = fuente.split("\n"), tejido.split("\n"), []
    inicio = [0]
    for l in b:
        inicio.append(inicio[-1] + len(l) + 1)
    for n, l in enumerate(a, 1):
        pat, cods, i = "", [], 0
        if l.lstrip().startswith("%"):
            continue
        while m := CALCULO.search(l, i):
            fin = cerrar_llave(l, m.end())
            pat, i = pat + re.escape(l[i:m.start()]) + "(.*?)", fin
            cods.append(l[m.end() + 1:fin - 1])
        if not cods:
            continue
        ms = [(j, m) for j, k in enumerate(b) if (m := re.fullmatch(pat + re.escape(l[i:]), k))]
        if len(ms) != 1:
            raise SystemExit(f"no encuentro lo calculado en la línea {n}")
        j, m = ms[0]
        mapa[j] = n
        r += [(inicio[j] + m.start(k + 1), inicio[j] + m.end(k + 1), n, c) for k, c in enumerate(cods)]
    return r


def con_figuras(tex: str, base: Path) -> tuple[str, int]:
    """Añade tras cada figura el texto que lleva dibujado, una línea por etiqueta."""
    n = 0

    def f(m):
        nonlocal n
        rutas = [base / (m[1] + s) for s in ("", ".pdf")]
        pdf = next((r for r in rutas if r.is_file()), None)
        if pdf is None or pdf.suffix.lower() != ".pdf":
            raise SystemExit(f"no puedo leer el texto de la figura {m[1]}")
        t = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, check=True)
        etiquetas = [re.sub(r"[\\{}$%&#_^~]", " ", x).strip()
                     for l in descifrar(t.stdout).splitlines() for x in re.split(r"\s{2,}", l)]
        n += 1
        return m[0] + "\\begin{textofigura}" + "\\\\ ".join(x for x in etiquetas if x) + "\\end{textofigura}"
    return GRAFICO.sub(f, tex), n


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("documento", type=Path)
    x = a.parse_args()
    d = x.documento.resolve().parent
    conf = tomllib.loads(x.documento.read_text(encoding="utf-8"))
    if "tecido" not in conf:
        print("el documento no pide tejer nada", file=sys.stderr)
        return 2
    fuentes = [(d / n).resolve() for n in conf["ficheros"]]
    depende = [(d / n).resolve() for n in conf["tecido"]["depende"]]
    sumas = {str(n): suma(p) for n, p in zip(conf["ficheros"] + conf["tecido"]["depende"], fuentes + depende)}
    rscript = shutil.which("Rscript")
    if not rscript or not shutil.which("pdftotext"):
        print("ERROR: hacen falta Rscript y pdftotext en el PATH", file=sys.stderr)
        return 2
    mapa, cifras, figuras = {}, {}, 0
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        trabajos = []
        for p in fuentes:
            (t / corto(str(p))).parent.mkdir(parents=True, exist_ok=True)
            if re.search(r"(?m)^\s*%+\s*begin\.rcode", p.read_text(encoding="utf-8")):
                cod = "library(knitr); a <- commandArgs(TRUE); knit(a[1], output=a[2], quiet=TRUE, envir=new.env(parent=globalenv()))"
                # En orden y de uno en uno, como la compilación de la memoria.
                r = subprocess.run([rscript, "-e", cod, p.as_posix(), corto(str(p))], cwd=t, capture_output=True)
                if r.returncode:
                    print(f"ERROR al ejecutar el R de {corto(str(p))}:\n" + r.stderr.decode("utf-8", "replace")[-3000:], file=sys.stderr)
                    return 2
            else:
                shutil.copyfile(p, t / corto(str(p)))
            trabajos.append(p)
        salida = d / "tecido"
        salida.mkdir(exist_ok=True)
        for p in trabajos:
            n = corto(str(p))
            tex = (t / n).read_text(encoding="utf-8").replace("\r\n", "\n")
            if "\\begin{document}" not in tex:
                tex, k = con_figuras(tex, t)
                figuras += k
            (salida / n).parent.mkdir(parents=True, exist_ok=True)
            (salida / n).write_text(tex, encoding="utf-8", newline="\n")
            fuente = p.read_text(encoding="utf-8").replace("\r\n", "\n")
            mapa[n] = lineas(fuente, tex)
            cifras[n] = calculos(fuente, tex, mapa[n])
    if any(suma(p) != sumas[n] for n, p in zip(conf["ficheros"] + conf["tecido"]["depende"], fuentes + depende)):
        print("ERROR: un fuente ha cambiado mientras se tejía", file=sys.stderr)
        return 2
    (salida / "orixe.json").write_text(json.dumps({"sumas": sumas, "lineas": mapa, "calculos": cifras}) + "\n", encoding="utf-8", newline="\n")
    print(f"tejidos {len(mapa)} ficheros, {figuras} figuras leídas, {sum(map(len, cifras.values()))} cifras calculadas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
