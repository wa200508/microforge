"""HTTP link used by the import application."""
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Http:
    def __init__(self, base):
        address = urlsplit(base)
        if (address.scheme != "http" or address.hostname != "127.0.0.1"
                or address.path not in ("", "/") or address.username or address.query or address.fragment):
            raise ValueError("expected a loopback test service")
        self.base = base.rstrip("/")
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def request(self, method, target, headers, body):
        request = Request(self.base + target, method=method, headers=headers, data=body if body else None)
        try:
            response = self.opener.open(request, timeout=3)
        except HTTPError as exc:
            response = exc
        except URLError as exc:
            raise OSError("transport failure") from exc
        with response:
            return response.code, {key.lower(): value for key, value in response.headers.items()}, response.read(65536)
