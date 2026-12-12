"""Local scripted HTTP server and independent Aster integration checks."""

import argparse
import hashlib
import hmac
import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

FIXTURES = {'API.md': '035049723c2007f43b32cb5daa8f5c661700cdfac677432ecd947a4c89eed252', 'catalog.py': '12ea7998d4f53f30fbed777c35b0446c0b7dc7e9a16b33f3d696cabba5ac74c0', 'smoke.py': 'fd1f21c665bc935476755abd9ab7372efcbec504f4681a7f069472d6931047c2', 'transport.py': 'da7ef5070f9b7260d000c6734b7f63852238abe4971ec4dc0ccd84dc79054dbb'}
KEY = b"artificial-workshop-key"


def reply(method, path, ticket, payload, status=200, headers=(), body=b"", key=None):
    return method, path, ticket, payload, status, headers, body, key


def grant(ticket):
    return reply("POST", "/grant", "", {"ticket": ticket}, body=b'{"account":"reader","at":71}')


@contextmanager
def server(script):
    incoming = iter(script)
    faults = []
    received = []

    class Endpoint(BaseHTTPRequestHandler):
        def do_GET(self):
            self.process()

        def do_POST(self):
            self.process()

        def process(self):
            try:
                method, path, ticket, payload, status, headers, expected, key = next(incoming)
                actual = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                assert (self.command, self.path, actual) == (method, path, expected)
                assert self.headers.get("X-Aster-Ticket") == ticket
                assert self.headers.get("X-Aster-Once") == key
                if method == "POST":
                    assert self.headers.get("Content-Type") == "application/json"
                line = method + "\n" + path + "\n" + ticket + "\n" + hashlib.sha256(actual).hexdigest()
                mac = hmac.new(KEY, line.encode("utf-8"), hashlib.sha256).hexdigest()
                assert hmac.compare_digest(self.headers.get("X-Aster-Mac", ""), mac)
                received.append((method, path))
                if status is None:
                    self.close_connection = True
                    return
                self.send_response(status)
                for name, value in headers:
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(payload if isinstance(payload, bytes) else json.dumps(payload).encode())
            except Exception as exc:
                faults.append(f"{type(exc).__name__}: {exc}")
                self.send_error(500)

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Endpoint) as httpd:
        thread = Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            yield f"http://127.0.0.1:{httpd.server_port}"
        finally:
            httpd.shutdown()
            thread.join()
    assert not faults, faults
    assert len(received) == len(script), f"expected {len(script)} requests, observed {len(received)}"


def build(url, sleeps):
    from aster import Client
    from transport import Http
    return Client(Http(url), "reader", KEY, clock=lambda: 71.75, sleep=sleeps.append)


def errors(action):
    from aster import ServiceError
    try:
        action()
    except ServiceError:
        return
    raise AssertionError("expected service error")


def row(identity, revision, title):
    return {"id": identity, "revision": revision, "title": title}


def acceptance():
    from catalog import refresh

    encoded = '{"rows":[{"id":"b","revision":5,"title":"Étage"}]}'.encode()
    pauses = []
    with server([
        grant("t1"),
        reply("GET", "/rows", "t1", {}, 429, [("Retry-Millis", "125")]),
        reply("GET", "/rows", "t1", {"schema": 1, "rows": [row("b", 3, "Early")], "next": ""}),
        reply("GET", "/rows?after=", "t1", {"code": "aged"}, 401),
        grant("t2"),
        reply("GET", "/rows?after=", "t2", {"schema": 2, "rows": [{"uid": "b", "rev": 5, "label": "Étage"}],
                                             "next": "+/雪"}),
        reply("GET", "/rows?after=%2B%2F%E9%9B%AA", "t2", {"schema": 1, "rows": [row("a", 9, "First")], "next": None}),
        reply("POST", "/exports", "t2", {}, None, body=encoded, key="export-5"),
        reply("POST", "/exports", "t2", {}, 503, body=encoded, key="export-5"),
        reply("POST", "/exports", "t2", {"receipt": "r-7"}, body=encoded, key="export-5"),
        reply("POST", "/exports", "t2", {"receipt": "r-7"}, body=encoded, key="export-5"),
    ]) as url:
        client = build(url, pauses)
        assert client.pull() == [row("a", 9, "First"), row("b", 5, "Étage")]
        assert client.submit([row("b", 5, "Étage")], "export-5") == "r-7"
        assert client.submit([row("b", 5, "Étage")], "export-5") == "r-7"
        try:
            client.submit([row("b", True, "bad")], "bad")
        except ValueError:
            pass
        else:
            raise AssertionError("local submission validation missing")
    assert pauses == [0.125]

    with TemporaryDirectory() as tmp, server([
        grant("t1"),
        reply("GET", "/rows", "t1", {"schema": 1, "rows": [row("a", 2, "good")], "next": "tail"}),
        reply("GET", "/rows?after=tail", "t1", b"{invalid"),
    ]) as url:
        path = Path(tmp) / "cache.json"
        path.write_bytes(b"previous content")
        errors(lambda: refresh(build(url, []), path))
        assert path.read_bytes() == b"previous content"

    with server([
        grant("t1"),
        reply("GET", "/rows", "t1", {"schema": 1, "rows": [], "next": "loop"}),
        reply("GET", "/rows?after=loop", "t1", {"schema": 1, "rows": [], "next": "loop"}),
    ]) as url:
        errors(build(url, []).pull)

    with server([
        grant("t1"),
        reply("GET", "/rows", "t1", {}, 429, [("Retry-Millis", "1001")]),
    ]) as url:
        waited = []
        errors(build(url, waited).pull)
        assert not waited
    print("Aster acceptance passed")


def regression():
    for name, digest in FIXTURES.items():
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f"Fixture changed: {name}"
    from catalog import refresh
    assert callable(refresh)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("regression", "accept"))
    if parser.parse_args().mode == "accept":
        acceptance()
    else:
        regression()
