"""Aster catalogue client using an injected transport."""
import hashlib
import hmac
import json
import re
from urllib.parse import quote


class ServiceError(RuntimeError):
    pass


def encode(document):
    return json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def decode(body):
    try:
        value = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeError) as exc:
        raise ServiceError("invalid JSON response") from exc
    if not isinstance(value, dict):
        raise ServiceError("expected response object")
    return value


def normalized(row, fields):
    if not isinstance(row, dict) or row.keys() != set(fields):
        raise ValueError("invalid row fields")
    identity, rev, title = (row[key] for key in fields)
    if not isinstance(identity, str) or not identity or type(rev) is not int or rev < 0 or not isinstance(title, str):
        raise ValueError("invalid row values")
    return {"id": identity, "revision": rev, "title": title}


V1 = ("id", "revision", "title")
V2 = ("uid", "rev", "label")
TOKEN = re.compile(r"[!-~]{1,80}")


class Client:
    def __init__(self, transport, account, secret, *, clock, sleep):
        self.transport = transport
        self.account = account
        self.secret = secret
        self.clock = clock
        self.sleep = sleep
        self.ticket = None

    def grant(self):
        response = self.call("POST", "/grant", encode({"account": self.account, "at": int(self.clock())}),
                             granting=True)
        value = response.get("ticket")
        if not isinstance(value, str) or not TOKEN.fullmatch(value):
            raise ServiceError("invalid ticket")
        self.ticket = value

    def call(self, method, target, body=b"", *, granting=False, key=None):
        if not granting and self.ticket is None:
            self.grant()
        transient = 0
        refreshed = False
        while True:
            ticket = "" if granting else self.ticket
            signed = "\n".join((method, target, ticket, hashlib.sha256(body).hexdigest()))
            headers = {"X-Aster-Ticket": ticket,
                       "X-Aster-Mac": hmac.digest(self.secret, signed.encode(), "sha256").hex()}
            if key is not None:
                headers["X-Aster-Once"] = key
            if method == "POST":
                headers["Content-Type"] = "application/json"
            try:
                status, response_headers, raw = self.transport.request(method, target, headers, body)
            except OSError:
                status, response_headers, raw = 503, {}, b""
            if status == 200:
                return decode(raw)
            if status == 401 and not granting and not refreshed and decode(raw).get("code") == "aged":
                self.grant()
                refreshed = True
                continue
            if status not in (429, 503) or transient == 2:
                raise ServiceError(f"service status {status}")
            transient += 1
            if status == 429:
                pause = response_headers.get("retry-millis", "")
                if not re.fullmatch(r"0|[1-9][0-9]{0,3}", pause) or int(pause) > 1000:
                    raise ServiceError("invalid retry interval")
                self.sleep(int(pause) / 1000)

    def pull(self):
        target = "/rows"
        seen = set()
        versions = {}
        high = {}
        for _ in range(64):
            page = self.call("GET", target)
            version = page.get("schema")
            if type(version) is not int or version not in (1, 2) or not isinstance(page.get("rows"), list):
                raise ServiceError("unsupported catalogue schema")
            fields = V1 if version == 1 else V2
            for wire in page["rows"]:
                try:
                    row = normalized(wire, fields)
                except ValueError as exc:
                    raise ServiceError("invalid catalogue row") from exc
                identity, revision = row["id"], row["revision"]
                address = (identity, revision)
                if address in versions and versions[address] != row["title"]:
                    raise ServiceError("conflicting catalogue revision")
                versions[address] = row["title"]
                if identity not in high or high[identity]["revision"] < revision:
                    high[identity] = row
            if "next" not in page:
                raise ServiceError("missing continuation")
            next_handle = page["next"]
            if next_handle is None:
                return [high[name] for name in sorted(high)]
            if not isinstance(next_handle, str) or next_handle in seen:
                raise ServiceError("invalid continuation")
            seen.add(next_handle)
            target = "/rows?after=" + quote(next_handle, safe="")
        raise ServiceError("page limit exceeded")

    def submit(self, rows, key):
        if not isinstance(key, str) or not TOKEN.fullmatch(key) or not isinstance(rows, list):
            raise ValueError("invalid submission")
        staged = [normalized(row, V1) for row in rows]
        receipt = self.call("POST", "/exports", encode({"rows": staged}), key=key).get("receipt")
        if not isinstance(receipt, str) or not receipt:
            raise ServiceError("invalid receipt")
        return receipt
