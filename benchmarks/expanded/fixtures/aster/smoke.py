import json

from aster import Client


class Example:
    def request(self, method, path, headers, body):
        assert len(headers["X-Aster-Mac"]) == 64
        if path == "/grant":
            assert json.loads(body)["account"] == "example"
            return 200, {}, b'{"ticket":"first"}'
        assert headers["X-Aster-Ticket"] == "first" and method == "GET"
        return 200, {}, b'{"schema":2,"rows":[{"uid":"z","rev":2,"label":"Pen"}],"next":null}'


client = Client(Example(), "example", b"local-test", clock=lambda: 24, sleep=lambda _: None)
assert client.pull() == [{"id": "z", "revision": 2, "title": "Pen"}]
