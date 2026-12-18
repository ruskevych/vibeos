# Minimal HTTP/1.0 client over raw sockets. Works on MicroPython and CPython.
# Raw sockets are used because urequests availability on the K10 firmware is unconfirmed.
import json

try:
    import socket
except ImportError:  # pragma: no cover - very old MicroPython
    import usocket as socket

try:
    import os
except ImportError:  # pragma: no cover
    import uos as os

CHUNK = 1024


def _head(method, path, host, port, token, device_id, content_type, length):
    return (
        "%s %s HTTP/1.0\r\nHost: %s:%d\r\nAuthorization: Bearer %s\r\n"
        "X-Device-Id: %s\r\n%sContent-Length: %d\r\nConnection: close\r\n\r\n"
    ) % (
        method,
        path,
        host,
        port,
        token,
        device_id,
        ("Content-Type: %s\r\n" % content_type) if content_type else "",
        length,
    )


def _exchange(host, port, timeout, head, send_body):
    addr = socket.getaddrinfo(host, port)[0][-1]
    s = socket.socket()
    s.settimeout(timeout)
    try:
        s.connect(addr)
        s.send(head.encode())
        send_body(s)
        chunks = []
        while True:
            data = s.recv(CHUNK)
            if not data:
                break
            chunks.append(data)
    finally:
        s.close()
    return parse_response(b"".join(chunks))


def _send_all(s, data):
    view = memoryview(data)
    while len(view):
        n = s.send(view)
        view = view[n:]


def request(host, port, method, path, token, device_id, timeout=5, body=None):
    """Returns (status_code, parsed_json_or_None). `body` is JSON-encoded if given.
    Raises OSError on network failure."""
    payload = json.dumps(body).encode() if body is not None else b""
    head = _head(method, path, host, port, token, device_id, "application/json" if payload else None, len(payload))
    return _exchange(host, port, timeout, head, lambda s: payload and _send_all(s, payload))


def request_file(host, port, path, token, device_id, file_path, content_type, timeout=30):
    """POST a file (e.g. a recorded WAV) in CHUNK-sized pieces, so it never sits in RAM whole.
    Returns (status_code, parsed_json_or_None); raises OSError on network failure."""
    size = os.stat(file_path)[6]
    head = _head("POST", path, host, port, token, device_id, content_type, size)

    def send_body(s):
        buf = bytearray(CHUNK)
        with open(file_path, "rb") as f:
            while True:
                n = f.readinto(buf)
                if not n:
                    break
                _send_all(s, memoryview(buf)[:n])

    return _exchange(host, port, timeout, head, send_body)


def parse_response(raw):
    head, _, body = raw.partition(b"\r\n\r\n")
    status_line = head.split(b"\r\n", 1)[0].decode()
    parts = status_line.split(" ")
    status = int(parts[1]) if len(parts) > 1 else 0
    try:
        return status, json.loads(body) if body else None
    except ValueError:
        return status, None
