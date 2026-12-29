"""Local page to classify the words and point out where each concept is introduced."""
import argparse
import hashlib
import json
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from .concepts import anchor, occurrences, load_decisions, cards, save_decisions, introduced, proposal, terms, validate
from .document import Document, InputError

PAGE = Path(__file__).with_name("classify.html")


class Conflict(Exception):
    """The saved decisions or the text changed elsewhere: nothing is overwritten."""


class Session:
    """The document and the decisions while the page is open. It refuses to save if either changed on disk."""

    def __init__(self, document: Path, decisions: Path):
        self.document, self.decisions, self.lock = document, decisions, Lock()
        self.doc = Document.open_document(document)
        self.cards = cards(self.doc)
        self.file_paths = [document.parent / n for n in self.doc.conf["files"] + self.doc.conf.get("woven", {}).get("depends", [])]
        self.text = self.fingerprints()
        load_decisions(decisions)

    def fingerprints(self) -> list:
        """Checksums of the files of the document, to notice changes."""
        return [hashlib.sha256(r.read_bytes()).hexdigest() for r in self.file_paths]

    def rev(self) -> str:
        """Checksum of the decisions file: the page has to send it back when saving."""
        return hashlib.sha256(self.decisions.read_bytes()).hexdigest() if self.decisions.exists() else ""

    def keys_of(self, d: dict) -> dict:
        return {t: list(self.doc.key(t)) for ts in terms(d).values() for t in ts}

    def data(self) -> dict:
        d = load_decisions(self.decisions)
        return {"title": self.document.parent.name, "cards": self.cards, "decisions": d, "rev": self.rev(),
                "keys": self.keys_of(d)}

    def save_decisions_checked(self, d: dict, rev: str) -> dict:
        """Saves only if nothing changed since the page was loaded."""
        with self.lock:
            if self.rev() != rev:
                raise Conflict("the decisions changed in another tab or by hand; reload the page")
            if self.fingerprints() != self.text:
                raise Conflict("the text of the document has changed; close the program and open it again")
            validate(d)
            nothing = [c for c, a in occurrences(self.doc, terms(d)).items() if not a]
            save_decisions(self.decisions, d)
            return {"rev": self.rev(), "keys": self.keys_of(d), "not_found": nothing}

    def introductions(self) -> list[dict]:
        """For each concept, its occurrences and where it seems to be introduced."""
        d, r = load_decisions(self.decisions), []
        for c, ap in occurrences(self.doc, terms(d)).items():
            if not ap:
                continue
            warning = ""
            try:
                x, confirmed = introduced(self.doc, c, d["concepts"][c], ap)
            except InputError as e:
                x, confirmed, warning = proposal(self.doc, ap), False, str(e)
            places = []
            for i, a, b in ap:
                f = self.doc.fs[i]
                u, v = f.span(f.sentences, a)
                places.append({"where": self.doc.where(i, a), "before": f.tex[u:a], "word": f.tex[a:b],
                                "after": f.tex[b:max(b, v)], "title": f.in_heading(a), "anchor": anchor(self.doc, i, a, b)})
            r.append({"concept": c, "chosen": ap.index(x), "confirmed": confirmed, "warning": warning, "places": places})
        return r


def server(s: Session, port: int) -> ThreadingHTTPServer:
    """HTTP server for this computer only: it checks the host and a header no other website can send."""
    class Handler(BaseHTTPRequestHandler):
        def respond(self, code: int, body: bytes, type_name: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", type_name + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                             "script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def json(self, code: int, x) -> None:
            self.respond(code, json.dumps(x, ensure_ascii=False).encode())

        def is_local(self) -> bool:
            n = self.server.server_address[1]
            if self.headers.get("Host") in (f"127.0.0.1:{n}", f"localhost:{n}"):
                return True
            if self.headers.get("Content-Length", "").isdigit() and int(self.headers["Content-Length"]) <= 5_000_000:
                self.rfile.read(int(self.headers["Content-Length"]))
            self.json(403, {"error": "it can only be opened from this computer"})
            return False

        def do_GET(self) -> None:
            if not self.is_local():
                return
            try:
                if self.path == "/":
                    self.respond(200, PAGE.read_bytes(), "text/html")
                elif self.path == "/data":
                    self.json(200, s.data())
                elif self.path == "/introductions":
                    self.json(200, s.introductions())
                else:
                    self.json(404, {"error": "not found"})
            except (InputError, OSError, ValueError) as e:
                self.json(400, {"error": str(e)})

        def do_POST(self) -> None:
            if not self.is_local():
                return
            n = self.headers.get("Content-Length", "")
            # Another website cannot set this header without permission, and it is never given.
            if self.path != "/save" or "X-Chejov" not in self.headers or not n.isdigit() or int(n) > 5_000_000:
                if n.isdigit() and int(n) <= 5_000_000:
                    self.rfile.read(int(n))  # if it is not read, Windows drops the connection before the response
                self.close_connection = True
                return self.json(403, {"error": "request not allowed"})
            try:
                x = json.loads(self.rfile.read(int(n)))
                if not isinstance(x, dict) or set(x) != {"decisions", "rev"}:
                    raise InputError("malformed request")
                self.json(200, s.save_decisions_checked(x["decisions"], x["rev"]))
            except Conflict as e:
                self.json(409, {"error": str(e)})
            except (InputError, OSError, ValueError, TypeError, AttributeError, KeyError) as e:
                self.json(400, {"error": str(e)})

        def log_message(self, *a) -> None:
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("document", type=Path)
    a.add_argument("--decisions", type=Path, help="decisions.json next to the document by default")
    a.add_argument("--port", type=int, default=8737)
    a.add_argument("--no-open", action="store_true")
    x = a.parse_args()
    try:
        s = Session(x.document, x.decisions or x.document.with_name("decisions.json"))
        h = server(s, x.port)
    except (InputError, OSError, ValueError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    url = f"http://127.0.0.1:{h.server_address[1]}/"
    print(f"{url}\nSaved automatically in {s.decisions}. Control + C to close.", flush=True)
    if not x.no_open:
        webbrowser.open(url)
    try:
        h.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
