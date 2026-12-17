#!/usr/bin/env python3
"""Minimal Chrome DevTools Protocol client for Ubisoft Connect (CEF).

No third-party packages: raw WebSocket framing over the standard library.
Usage:
    python3 uc_cdp.py pages
    python3 uc_cdp.py eval <page-title-or-url-substring> <javascript>
"""
import base64
import hashlib
import json
import os
import socket
import struct
import sys
import urllib.request

HOST = "127.0.0.1"
PORT = int(os.environ.get("UC_CDP_PORT", "9222"))


def http_json(path):
    with urllib.request.urlopen(f"http://{HOST}:{PORT}{path}", timeout=3) as r:
        return json.loads(r.read().decode("utf-8"))


class WS:
    def __init__(self, url):
        # ws://127.0.0.1:9222/devtools/page/XXXX
        rest = url.split("://", 1)[1]
        hostport, path = rest.split("/", 1)
        host, port = hostport.split(":")
        self.sock = socket.create_connection((host, int(port)), timeout=8)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET /{path} HTTP/1.1\r\n"
            f"Host: {hostport}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("WebSocket handshake closed")
            buf += chunk
        head, self.buf = buf.split(b"\r\n\r\n", 1)
        if b"101" not in head.split(b"\r\n")[0]:
            raise RuntimeError("WebSocket upgrade failed: " + head.decode(errors="replace"))
        expect = base64.b64encode(
            hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()
        ).decode()
        if expect not in head.decode(errors="replace"):
            raise RuntimeError("WebSocket accept key mismatch")
        self.seq = 0

    def _recv_exact(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RuntimeError("WebSocket connection closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send(self, obj):
        data = json.dumps(obj).encode()
        mask = os.urandom(4)
        n = len(data)
        if n < 126:
            header = bytes([0x81, 0x80 | n])
        elif n < 65536:
            header = bytes([0x81, 0x80 | 126]) + struct.pack(">H", n)
        else:
            header = bytes([0x81, 0x80 | 127]) + struct.pack(">Q", n)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.sock.sendall(header + mask + masked)

    def recv(self):
        b1, b2 = self._recv_exact(2)
        opcode = b1 & 0x0F
        n = b2 & 0x7F
        if n == 126:
            n = struct.unpack(">H", self._recv_exact(2))[0]
        elif n == 127:
            n = struct.unpack(">Q", self._recv_exact(8))[0]
        if b2 & 0x80:
            mask = self._recv_exact(4)
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(self._recv_exact(n)))
        else:
            payload = self._recv_exact(n)
        if opcode == 0x8:
            raise RuntimeError("WebSocket close frame")
        return json.loads(payload.decode())

    def call(self, method, params=None, timeout=15):
        self.seq += 1
        self.send({"id": self.seq, "method": method, "params": params or {}})
        self.sock.settimeout(timeout)
        while True:
            msg = self.recv()
            if msg.get("id") == self.seq:
                if "error" in msg:
                    raise RuntimeError("CDP error: " + json.dumps(msg["error"]))
                return msg.get("result", {})

    def evaluate(self, expression):
        r = self.call(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True},
        )
        if "exceptionDetails" in r:
            return {"__exception": str(r["exceptionDetails"])}
        return r.get("result", {}).get("value")

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


def find_page(selector):
    pages = [p for p in http_json("/json/list") if p.get("type") == "page"]
    for p in pages:
        if selector.lower() in (p.get("title", "") + " " + p.get("url", "")).lower():
            return p
    raise RuntimeError(
        "page not found: " + selector + "\navailable: " + json.dumps(
            [(p.get("title"), p.get("url")) for p in pages], ensure_ascii=False, indent=2
        )
    )


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    cmd = sys.argv[1]
    if cmd == "pages":
        for p in http_json("/json/list"):
            print(p.get("type"), "|", p.get("title"), "|", p.get("url", "")[:160])
        return 0
    if cmd == "eval" and len(sys.argv) >= 4:
        ws = WS(find_page(sys.argv[2])["webSocketDebuggerUrl"])
        try:
            out = ws.evaluate(sys.argv[3])
            print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
        finally:
            ws.close()
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
