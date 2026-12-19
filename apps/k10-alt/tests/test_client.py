"""The K10 HTTP client under CPython: the WAV it builds and the bytes it puts on the wire."""
import io
import unittest
import wave
from unittest.mock import patch

import vibeos_client


class FakeSocket:
    def __init__(self, reply):
        self.sent, self.reply = bytearray(), [reply, b""]

    def settimeout(self, _):
        pass

    def connect(self, _):
        pass

    def send(self, data):
        self.sent += bytes(data[:700])  # Short writes: the client must send the rest.
        return min(len(data), 700)

    def recv(self, _):
        return self.reply.pop(0)

    def close(self):
        pass


class Client(unittest.TestCase):
    def test_wav_header_reads_back_as_16_khz_mono_pcm(self):
        pcm = bytes(range(256)) * 25
        clip = vibeos_client.wav_header(len(pcm), 16000) + pcm
        with wave.open(io.BytesIO(clip)) as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()),
                             (1, 2, 16000, len(pcm) // 2))
            self.assertEqual(w.readframes(w.getnframes()), pcm)

    def test_post_pcm_sends_header_then_samples_from_ram(self):
        pcm = memoryview(bytearray(b"\x01\x02" * 1500))
        sock = FakeSocket(b'HTTP/1.0 200 OK\r\nContent-Type: application/json\r\n\r\n{"transcript": "hi"}')
        with patch.object(vibeos_client.socket, "socket", return_value=sock), \
                patch.object(vibeos_client.socket, "getaddrinfo", return_value=[(0, 0, 0, "", ("h", 1))]):
            status, data = vibeos_client.post_pcm("10.0.0.2", 7420, "/api/voice/prompt/k", "tok", "k10",
                                                  pcm, 16000)
        self.assertEqual((status, data), (200, {"transcript": "hi"}))
        head, _, body = bytes(sock.sent).partition(b"\r\n\r\n")
        self.assertIn(b"POST /api/voice/prompt/k HTTP/1.0", head)
        self.assertIn(b"Content-Type: audio/wav", head)
        self.assertIn(b"Content-Length: %d" % (44 + 3000), head)
        self.assertEqual(body, vibeos_client.wav_header(3000, 16000) + bytes(pcm))


if __name__ == "__main__":
    unittest.main()
