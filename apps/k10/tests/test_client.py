import os
import socket
import tempfile
import threading
import unittest

from vibeos_client import request, request_file


class LoopbackServer:
    """One-shot HTTP server on 127.0.0.1 that records the raw request."""

    def __init__(self, reply):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(1)
        self.port = self.sock.getsockname()[1]
        self.reply = reply
        self.raw = b""
        self.thread = threading.Thread(target=self.serve)
        self.thread.start()

    def serve(self):
        conn, _ = self.sock.accept()
        data = b""
        while b"\r\n\r\n" not in data:
            data += conn.recv(4096)
        head, _, body = data.partition(b"\r\n\r\n")
        length = int([l for l in head.split(b"\r\n") if l.lower().startswith(b"content-length")][0].split(b":")[1])
        while len(body) < length:
            body += conn.recv(4096)
        self.raw = head + b"\r\n\r\n" + body
        conn.sendall(self.reply)
        conn.close()
        self.sock.close()


class ClientTest(unittest.TestCase):
    def test_json_request(self):
        srv = LoopbackServer(b'HTTP/1.0 200 OK\r\n\r\n{"ok": true}')
        status, body = request("127.0.0.1", srv.port, "POST", "/api/x", "tok", "k10", body={"a": 1})
        srv.thread.join()
        self.assertEqual((status, body), (200, {"ok": True}))
        self.assertIn(b"Authorization: Bearer tok", srv.raw)
        self.assertIn(b"Content-Type: application/json", srv.raw)
        self.assertTrue(srv.raw.endswith(b'{"a": 1}'))

    def test_file_upload_streams_the_whole_file(self):
        data = bytes(range(256)) * 20  # 5 KB: several chunks
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as f:
            f.write(data)
        try:
            srv = LoopbackServer(b'HTTP/1.0 200 OK\r\n\r\n{"transcript": "hi", "speech": "Hello."}')
            status, body = request_file("127.0.0.1", srv.port, "/api/voice/audio", "tok", "k10", f.name, "audio/wav")
            srv.thread.join()
        finally:
            os.unlink(f.name)
        self.assertEqual(status, 200)
        self.assertEqual(body["transcript"], "hi")
        self.assertIn(b"Content-Type: audio/wav", srv.raw)
        self.assertIn(b"Content-Length: %d" % len(data), srv.raw)
        self.assertTrue(srv.raw.endswith(data))


if __name__ == "__main__":
    unittest.main()
