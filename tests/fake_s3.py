"""A bucket to try the file store against: a small server on this machine that speaks as much S3 as the store asks.

It keeps what it is given in memory, by bucket and name; lists it a page at a time; refuses what comes with neither
a signature nor a link (it does not check the signature itself: the library that makes it is not ours to test); and
can be made not to answer (`down`), as a bucket that is unreachable.
"""
from __future__ import annotations

import hashlib
import threading
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit
from xml.sax.saxutils import escape


class FakeBucket:
    def __init__(self) -> None:
        self.objects: dict[str, dict[str, tuple[bytes, str]]] = {}      # bucket -> name -> (what is in it, its type)
        self.down = False           # answers 503 to everything, as a service that is away
        self.open_to_all = False    # gives its files to anybody: what a bucket must not do
        self.page = 1000            # how many names a listing gives at a time
        self.asked: list[str] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def _answer(self, status: int, body: bytes = b"", headers: dict | None = None, head: bool = False) -> None:
                self.send_response(status)
                for k, v in {"Content-Length": str(len(body)), **(headers or {})}.items():
                    self.send_header(k, v)
                self.end_headers()
                if not head:
                    self.wfile.write(body)

            def _error(self, status: int, code: str, head: bool = False) -> None:
                self._answer(status, b"" if head else f"<Error><Code>{code}</Code><Message>{code}</Message></Error>".encode(),
                             {"Content-Type": "application/xml"}, head)

            def _handle(self) -> None:
                url = urlsplit(self.path)
                query = {k: v[0] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
                bucket, _, name = unquote(url.path).lstrip("/").partition("/")
                head = self.command == "HEAD"
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                fake.asked.append(f"{self.command} {name or bucket}")
                if fake.down:
                    return self._error(503, "ServiceUnavailable", head)
                signed = self.headers.get("Authorization", "").startswith("AWS4-HMAC-SHA256") or "X-Amz-Signature" in query
                if not signed and not fake.open_to_all:
                    return self._error(403, "AccessDenied", head)
                kept = fake.objects.setdefault(bucket, {})
                if self.command == "PUT":
                    kept[name] = (body, self.headers.get("Content-Type", "binary/octet-stream"))
                    return self._answer(200, headers={"ETag": f'"{hashlib.md5(body).hexdigest()}"'})
                if self.command == "DELETE":
                    kept.pop(name, None)
                    return self._answer(204)
                if not name and query.get("list-type") == "2":
                    names = sorted(n for n in kept if n.startswith(query.get("prefix", "")))
                    start = int(query.get("continuation-token") or 0)
                    page = names[start:start + fake.page]
                    more = start + fake.page < len(names)
                    xml = ('<?xml version="1.0" encoding="UTF-8"?><ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
                           f"<Name>{escape(bucket)}</Name><Prefix>{escape(query.get('prefix', ''))}</Prefix>"
                           f"<KeyCount>{len(page)}</KeyCount><MaxKeys>{fake.page}</MaxKeys><IsTruncated>{str(more).lower()}</IsTruncated>"
                           + (f"<NextContinuationToken>{start + fake.page}</NextContinuationToken>" if more else "")
                           + "".join(f"<Contents><Key>{escape(n)}</Key><LastModified>2026-11-30T00:00:00.000Z</LastModified>"
                                     f'<ETag>"{hashlib.md5(kept[n][0]).hexdigest()}"</ETag><Size>{len(kept[n][0])}</Size>'
                                     "<StorageClass>STANDARD</StorageClass></Contents>" for n in page)
                           + "</ListBucketResult>")
                    return self._answer(200, xml.encode(), {"Content-Type": "application/xml"})
                if name not in kept:
                    return self._error(404, "NoSuchKey", head)
                data, kind = kept[name]
                return self._answer(200, data, {"Content-Type": query.get("response-content-type", kind), "Last-Modified": formatdate(usegmt=True),
                                                "ETag": f'"{hashlib.md5(data).hexdigest()}"'}, head)

            do_GET = do_PUT = do_HEAD = do_DELETE = _handle

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.endpoint = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def names(self, bucket: str) -> dict[str, int]:
        return {n: len(d) for n, (d, _) in self.objects.get(bucket, {}).items()}

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
