"""Put DataHub REST proposals into the shape the Beacon controller reads.

The agent ingress forwards REST proposals as they arrive. The controller reads
aspects as {"json": {...}}, the shape the collector sink writes. Without this step
it keeps only the entity key and drops every other aspect.

Plugins -> this service -> agent ingress. Patch aspects pass through unchanged.
"""

from __future__ import annotations

import json
import os
import ssl
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

JSON_CONTENT_TYPE = "application/json"
FORWARDED_HEADERS = ("authorization", "content-type", "x-restli-protocol-version")


class ProposalNormalizer:
    def normalize_body(self, body: Any) -> Any:
        if not isinstance(body, dict):
            return body
        if isinstance(body.get("proposal"), dict):
            body["proposal"] = self.normalize(body["proposal"])
        if isinstance(body.get("proposals"), list):
            body["proposals"] = [self.normalize(p) if isinstance(p, dict) else p for p in body["proposals"]]
        return body

    def normalize(self, proposal: dict[str, Any]) -> dict[str, Any]:
        aspect = proposal.get("aspect")
        if (
            isinstance(aspect, dict)
            and aspect.get("contentType") == JSON_CONTENT_TYPE
            and isinstance(aspect.get("value"), str)
        ):
            proposal["aspect"] = {"json": json.loads(aspect["value"])}
        return proposal


class IngressForwarder:
    def __init__(self, upstream: str) -> None:
        self.upstream = upstream.rstrip("/")
        self.normalizer = ProposalNormalizer()
        self.tls = ssl.create_default_context()
        self.tls.check_hostname = False
        self.tls.verify_mode = ssl.CERT_NONE

    def forward(self, method: str, path: str, headers: dict[str, str], body: bytes) -> tuple[int, bytes]:
        if method == "POST" and body and "/aspects" in path:
            body = json.dumps(self.normalizer.normalize_body(json.loads(body))).encode()
        request = urllib.request.Request(f"{self.upstream}{path}", data=body or None, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, context=self.tls, timeout=60) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()


class ProxyHandler(BaseHTTPRequestHandler):
    forwarder: IngressForwarder

    def read_body(self) -> bytes:
        if self.headers.get("transfer-encoding", "").lower() == "chunked":
            chunks = []
            while size := int(self.rfile.readline().split(b";")[0].strip() or b"0", 16):
                chunks.append(self.rfile.read(size))
                self.rfile.readline()
            self.rfile.readline()
            return b"".join(chunks)
        return self.rfile.read(int(self.headers.get("content-length", 0)))

    def relay(self) -> None:
        headers = {name: self.headers[name] for name in FORWARDED_HEADERS if self.headers.get(name)}
        status, payload = self.forwarder.forward(self.command, self.path, headers, self.read_body())
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_POST = relay

    def log_message(self, format: str, *args: Any) -> None:
        pass


def main() -> None:
    ProxyHandler.forwarder = IngressForwarder(os.environ.get("INGRESS_UPSTREAM", "https://host.docker.internal:9001"))
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "9002"))), ProxyHandler).serve_forever()


if __name__ == "__main__":
    main()
