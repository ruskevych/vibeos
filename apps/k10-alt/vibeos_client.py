# Minimal HTTP/1.0 client over raw sockets. Works on MicroPython and CPython.
# Raw sockets are used because urequests availability on the K10 firmware is unconfirmed.
import json

try:
    import socket
except ImportError:  # pragma: no cover - very old MicroPython
    import usocket as socket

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


def wav_header(data_bytes, rate, bits=16, channels=1):
    """The 44-byte RIFF/WAVE header of a PCM clip with `data_bytes` of samples."""
    block = channels * bits // 8
    return b"".join((
        b"RIFF", (36 + data_bytes).to_bytes(4, "little"), b"WAVEfmt ",
        (16).to_bytes(4, "little"), (1).to_bytes(2, "little"), channels.to_bytes(2, "little"),
        rate.to_bytes(4, "little"), (rate * block).to_bytes(4, "little"),
        block.to_bytes(2, "little"), bits.to_bytes(2, "little"),
        b"data", data_bytes.to_bytes(4, "little"),
    ))


def post_pcm(host, port, path, token, device_id, pcm, rate, timeout=30):
    """POST 16-bit mono samples held in RAM as one audio/wav body, header first, in CHUNK-sized
    pieces. Returns (status_code, parsed_json_or_None); raises OSError on network failure."""
    header = wav_header(len(pcm), rate)
    head = _head("POST", path, host, port, token, device_id, "audio/wav", len(header) + len(pcm))

    def send_body(s):
        _send_all(s, header)
        for i in range(0, len(pcm), CHUNK):
            _send_all(s, pcm[i:i + CHUNK])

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
