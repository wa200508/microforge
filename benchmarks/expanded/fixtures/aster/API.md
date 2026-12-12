# Aster catalogue service

Implement `aster.py` with `Client(transport, account, secret, *, clock, sleep)`,
`client.pull()` and `client.submit(rows, key)`. Use the existing transport
interface and integrate with `catalog.refresh`. The server is fictional.
`secret` is bytes and `account` is text. The clock returns whole seconds
or a float truncated toward zero. The sleep hook accepts seconds.

Transport uses `request(method, target, headers, body)`, returning status
as an integer, lower-case response header keys, and response bytes. All
request bodies are bytes. Raise `ServiceError` for service, protocol, or
transport failure. Raise ValueError on invalid local submit arguments
before any request. Successful JSON responses are UTF-8 objects.

## Grant and signing

Obtain a ticket on the first operation with POST `/grant`. Its body is
`{"account": ACCOUNT, "at": int(clock())}`. Its successful response is
`{"ticket": ASCII_TOKEN}`. Tokens contain one to 80 printable ASCII
characters and no spaces. Set `X-Aster-Ticket` to the empty string for
this request. Every other request uses the last granted ticket. Set
`X-Aster-Mac` to a lower-case hexadecimal HMAC-SHA256 with the client
secret. Its signing string is the ASCII method, exact request target,
ticket, and hex SHA-256 digest of the body, separated by newline
characters with no trailing newline. Encoding is UTF-8. The request
target includes any query. Encode request JSON as UTF-8, keys sorted
recursively, no ASCII escaping, no spaces, and no trailing newline.
Use `Content-Type: application/json` for POST. GET has an empty body.

A 401 JSON response with `{"code":"aged"}` on a granted request permits
one fresh grant for that request. Re-sign and retry with the new ticket.
Other 401s are permanent failures. Grant requests do not refresh tickets.

## Retry rules

A 429 uses the `Retry-Millis` header. It must contain a decimal integer
from 0 to 1,000 without leading zeros. Sleep exactly that interval in
seconds and retry.
A 503 and an OSError are also transient, with no sleep. At most two
transient retries per request are allowed, independent of the one ticket
refresh. Other non-200 responses, invalid retry headers, and schema
errors fail immediately. A retry preserves the method, target, and body.

## Catalogue traversal

GET `/rows` returns `{"schema":1 or 2,"rows":[...],"next":TOKEN_OR_NULL}`.
Version 1 rows use `id`, `revision`, and `title`. Version 2 rows rename
those keys to `uid`, `rev`, and `label`. They otherwise have the same
meaning. ID is nonempty text, revision is a nonnegative integer
excluding bool, and title is text. Reject extra or missing row fields.
Unknown schema versions are invalid. Normalize every output row to the
version 1 shape.

Send the initial request without a query. When next is a string, request
`/rows?after=TOKEN` using RFC 3986 percent encoding of UTF-8 with no
additional safe characters. An empty string is a valid continuation
token. Null terminates traversal. Reject repeated tokens and cap a
traversal at 64 pages. Merge rows by ID using the highest revision.
Conflicting titles at the same revision are invalid. Output rows sorted
by ID. A failure anywhere prevents `catalog.refresh` from writing a
partial catalogue.

## Submission

Validate an ASCII token key and a list of normalized version 1 rows.
Send POST `/exports` with `{"rows":ROWS}`. Set `X-Aster-Once` to the key.
Reuse the same key on every retry, including ticket refresh. A 200
response has `{"receipt":NONEMPTY_STRING}`. Return that string.
A caller may repeat an operation using the same key and body.

Run `python smoke.py` for a public signed-transport example. The
independent test server uses the supplied HTTP transport.
