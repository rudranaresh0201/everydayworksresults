"""A small Chrome DevTools Protocol client, standard library only."""
import base64
import json
import os
import socket
import struct
import urllib.request


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def targets(port, timeout=2):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=timeout) as r:
        return json.loads(r.read().decode())


class CDP:
    def __init__(self, ws_url, timeout=15):
        host, rest = ws_url.split("//")[1].split("/", 1)
        h, p = host.split(":")
        self.s = socket.create_connection((h, int(p)), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET /{rest} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(4096)
        if b" 101 " not in buf.split(b"\r\n")[0]:
            raise OSError(buf[:200])
        self.n = 0

    def _send(self, text):
        data = text.encode()
        head = bytearray([0x81])
        if len(data) < 126:
            head.append(0x80 | len(data))
        elif len(data) < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", len(data))
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", len(data))
        mask = os.urandom(4)
        head += mask
        self.s.sendall(bytes(head) + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _recvn(self, n):
        out = bytearray()
        while len(out) < n:
            c = self.s.recv(min(1 << 20, n - len(out)))
            if not c:
                raise OSError("closed")
            out += c
        return bytes(out)

    def _recv(self):
        msg = bytearray()
        while True:
            b0, b1 = self._recvn(2)
            ln = b1 & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", self._recvn(2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", self._recvn(8))[0]
            data = self._recvn(ln)
            if (b0 & 0x0F) == 9:  # ping
                continue
            msg += data
            if b0 & 0x80:
                return msg.decode()

    def call(self, method, params=None, timeout=15):
        self.s.settimeout(timeout)
        self.n += 1
        self._send(json.dumps({"id": self.n, "method": method, "params": params or {}}))
        while True:
            r = json.loads(self._recv())
            if r.get("id") == self.n:
                if "error" in r:
                    raise OSError(json.dumps(r["error"]))
                return r.get("result", {})

    def js(self, expr, timeout=15):
        r = self.call("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True}, timeout)
        return r.get("result", {}).get("value")

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass
