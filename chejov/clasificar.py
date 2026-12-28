"""Página local para clasificar las palabras y señalar dónde se presenta cada concepto."""
import argparse
import hashlib
import json
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from .conceptos import ancla, apariciones, cargar_decisiones, fichas, guardar_decisiones, presentado, propuesta, terminos, validar
from .diccionario import cargar
from .documento import Documento, ErrorEntrada
from .reconocer import Reconocedor

PAGINA = Path(__file__).with_name("clasificar.html")


class Conflicto(Exception):
    """Lo guardado o el texto han cambiado por otro lado: no se pisa nada."""


class Sesion:
    def __init__(self, documento: Path, decisiones: Path):
        self.documento, self.decisiones, self.cerrojo = documento, decisiones, Lock()
        self.doc = Documento.abrir(documento, Reconocedor(cargar()))
        self.fichas = fichas(self.doc)
        self.rutas = [documento.parent / n for n in self.doc.conf["ficheros"] + self.doc.conf.get("tecido", {}).get("depende", [])]
        self.texto = self.sellos()
        cargar_decisiones(decisiones)

    def sellos(self) -> list:
        return [hashlib.sha256(r.read_bytes()).hexdigest() for r in self.rutas]

    def rev(self) -> str:
        return hashlib.sha256(self.decisiones.read_bytes()).hexdigest() if self.decisiones.exists() else ""

    def claves(self, d: dict) -> dict:
        return {t: list(self.doc.clave(t)) for ts in terminos(d).values() for t in ts}

    def datos(self) -> dict:
        d = cargar_decisiones(self.decisiones)
        return {"titulo": self.documento.parent.name, "fichas": self.fichas, "decisiones": d, "rev": self.rev(),
                "claves": self.claves(d)}

    def guardar(self, d: dict, rev: str) -> dict:
        with self.cerrojo:
            if self.rev() != rev:
                raise Conflicto("las decisiones han cambiado en otra pestaña o a mano; recarga la página")
            if self.sellos() != self.texto:
                raise Conflicto("el texto del documento ha cambiado; cierra el programa y vuelve a abrirlo")
            validar(d)
            nada = [c for c, a in apariciones(self.doc, terminos(d)).items() if not a]
            guardar_decisiones(self.decisiones, d)
            return {"rev": self.rev(), "claves": self.claves(d), "no_aparecen": nada}

    def presentaciones(self) -> list[dict]:
        d, r = cargar_decisiones(self.decisiones), []
        for c, ap in apariciones(self.doc, terminos(d)).items():
            if not ap:
                continue
            aviso = ""
            try:
                x, confirmado = presentado(self.doc, c, d["conceptos"][c], ap)
            except ErrorEntrada as e:
                x, confirmado, aviso = propuesta(self.doc, ap), False, str(e)
            lugares = []
            for i, a, b in ap:
                f = self.doc.fs[i]
                u, v = f.tramo(f.oraciones, a)
                lugares.append({"donde": self.doc.donde(i, a), "antes": f.tex[u:a], "palabra": f.tex[a:b],
                                "despues": f.tex[b:max(b, v)], "titulo": f.en_titulo(a), "ancla": ancla(self.doc, i, a, b)})
            r.append({"concepto": c, "elegido": ap.index(x), "confirmado": confirmado, "aviso": aviso, "lugares": lugares})
        return r


def servidor(s: Sesion, puerto: int) -> ThreadingHTTPServer:
    class Manejador(BaseHTTPRequestHandler):
        def responder(self, codigo: int, cuerpo: bytes, tipo: str = "application/json") -> None:
            self.send_response(codigo)
            self.send_header("Content-Type", tipo + "; charset=utf-8")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                             "script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(cuerpo)

        def json(self, codigo: int, x) -> None:
            self.responder(codigo, json.dumps(x, ensure_ascii=False).encode())

        def de_aqui(self) -> bool:
            n = self.server.server_address[1]
            if self.headers.get("Host") in (f"127.0.0.1:{n}", f"localhost:{n}"):
                return True
            if self.headers.get("Content-Length", "").isdigit() and int(self.headers["Content-Length"]) <= 5_000_000:
                self.rfile.read(int(self.headers["Content-Length"]))
            self.json(403, {"error": "solo se puede abrir desde este ordenador"})
            return False

        def do_GET(self) -> None:
            if not self.de_aqui():
                return
            try:
                if self.path == "/":
                    self.responder(200, PAGINA.read_bytes(), "text/html")
                elif self.path == "/datos":
                    self.json(200, s.datos())
                elif self.path == "/presentaciones":
                    self.json(200, s.presentaciones())
                else:
                    self.json(404, {"error": "no existe"})
            except (ErrorEntrada, OSError, ValueError) as e:
                self.json(400, {"error": str(e)})

        def do_POST(self) -> None:
            if not self.de_aqui():
                return
            n = self.headers.get("Content-Length", "")
            # Otra web no puede poner esta cabecera sin permiso, y no se da.
            if self.path != "/guardar" or "X-Chejov" not in self.headers or not n.isdigit() or int(n) > 5_000_000:
                if n.isdigit() and int(n) <= 5_000_000:
                    self.rfile.read(int(n))  # si no se lee, Windows corta la conexión antes de la respuesta
                self.close_connection = True
                return self.json(403, {"error": "petición no admitida"})
            try:
                x = json.loads(self.rfile.read(int(n)))
                if not isinstance(x, dict) or set(x) != {"decisiones", "rev"}:
                    raise ErrorEntrada("petición mal formada")
                self.json(200, s.guardar(x["decisiones"], x["rev"]))
            except Conflicto as e:
                self.json(409, {"error": str(e)})
            except (ErrorEntrada, OSError, ValueError, TypeError, AttributeError, KeyError) as e:
                self.json(400, {"error": str(e)})

        def log_message(self, *a) -> None:
            pass

    return ThreadingHTTPServer(("127.0.0.1", puerto), Manejador)


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("documento", type=Path)
    a.add_argument("--decisiones", type=Path, help="por defecto, decisiones.json junto al documento")
    a.add_argument("--puerto", type=int, default=8737)
    a.add_argument("--sin-abrir", action="store_true")
    x = a.parse_args()
    try:
        s = Sesion(x.documento, x.decisiones or x.documento.with_name("decisiones.json"))
        h = servidor(s, x.puerto)
    except (ErrorEntrada, OSError, ValueError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    url = f"http://127.0.0.1:{h.server_address[1]}/"
    print(f"{url}\nSe guarda solo en {s.decisiones}. Control + C para cerrar.", flush=True)
    if not x.sin_abrir:
        webbrowser.open(url)
    try:
        h.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
