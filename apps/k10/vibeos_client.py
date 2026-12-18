# Minimal HTTP/1.0 client over raw sockets. Works on MicroPython and CPython.
# Raw sockets are used because urequests availability on the K10 firmware is unconfirmed.
import json

try:
    import socket
except ImportError:  # pragma: no cover - very old MicroPython
    import usocket as socket


def request(host, port, method, path, token, device_id, timeout=5, body=None):
    """Returns (status_code, parsed_json_or_None). `body` is JSON-encoded if given.
    Raises OSError on network failure."""
    payload = json.dumps(body).encode() if body is not None else b""
    addr = socket.getaddrinfo(host, port)[0][-1]
    s = socket.socket()
    s.settimeout(timeout)
    try:
        s.connect(addr)
        req = (
            "%s %s HTTP/1.0\r\nHost: %s:%d\r\nAuthorization: Bearer %s\r\n"
            "X-Device-Id: %s\r\n%sContent-Length: %d\r\nConnection: close\r\n\r\n"
        ) % (
            method,
            path,
            host,
            port,
            token,
            device_id,
            "Content-Type: application/json\r\n" if payload else "",
            len(payload),
        )
        s.send(req.encode() + payload)
        chunks = []
        while True:
            data = s.recv(1024)
            if not data:
                break
            chunks.append(data)
    finally:
        s.close()
    return parse_response(b"".join(chunks))


def parse_response(raw):
    head, _, body = raw.partition(b"\r\n\r\n")
    status_line = head.split(b"\r\n", 1)[0].decode()
    parts = status_line.split(" ")
    status = int(parts[1]) if len(parts) > 1 else 0
    try:
        return status, json.loads(body) if body else None
    except ValueError:
        return status, None
