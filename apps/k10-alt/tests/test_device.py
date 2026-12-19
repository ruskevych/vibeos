"""Exercise the actual board entry points under CPython without using hardware or the LAN."""
import importlib
import sys
import unittest
from unittest.mock import Mock, patch

import ui
from tools.preview import ACTION, BUSY, EMPTY, QUESTION, WORKING, nav_for

PROPOSAL = {"transcript": "hi", "deviceAction": {
    "type": "confirm_action", "actionId": "act9", "preview": 'Send to Claude (vibeos): "hi"'}}
IDLE = dict(EMPTY, active=1, sessions=[{"k": "claude-code:s1", "a": "claude-code", "p": "vibeos",
                                        "s": "completed", "t": "x", "att": None, "ago": 30}])


class Device(unittest.TestCase):
    def setUp(self):
        self.board = Mock()
        config = Mock(VOICE=True, CHIME=True, SHAKE=False, RECORD_MAX_SECONDS=30)
        self.modules = patch.dict(sys.modules, {"config": config, "unihiker_k10": self.board, "k10_base": Mock()})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.client = importlib.import_module("main")
        self.client.api = Mock()
        self.client.post_pcm = Mock()
        self.client.nav = nav_for(BUSY)

    def held(self, chunks, a=1):
        """Fake the firmware Mic: B stays down for `chunks` 1 KB reads (32 ms each), then up.
        The first read after reinit() is the start-up click (0xEE); later reads count 1, 2, ..."""
        m, mic = self.client, self.board.mic
        mic.reset_mock()
        reads = []
        def readinto(view):
            view[:] = bytes([0xEE if not reads else len(reads) % 256]) * len(view)
            reads.append(len(view))
            return len(view)
        mic.i2s.readinto.side_effect = readinto
        self.reads = reads
        m.a, m.b = Mock(), Mock()  # The board mock hands both buttons the same object.
        m.a.status.return_value = a
        m.b.status.side_effect = [1] * chunks + [0] * 5

    def talk(self):
        """Details of an idle session with Talk selected, after the B hold went through."""
        m = self.client
        m.nav = nav_for(IDLE)
        m.nav.tap("b")
        self.assertEqual(m.nav.highlight, "Talk")
        return m.nav._send()

    def test_edges_only_and_single_flush(self):
        m = self.client
        m.b.event_pressed()
        m.b.event_released()
        self.assertEqual(m.events, [("b", True), ("b", False)])
        self.assertFalse(m.screen.mock_calls)
        m.draw(0)
        m.draw(0)
        self.assertEqual(m.screen.show_draw.call_count, 1)
        m.draw(2)
        self.assertEqual(m.screen.show_draw.call_count, 2)

    def test_question_get_and_post_payload(self):
        m = self.client
        m.api.return_value = (200, QUESTION)
        m.run(m.nav.tap("b"), 0)
        m.api.assert_called_once_with("GET", "/api/questions/q1")
        m.nav.tap("b")
        m.api.return_value = (200, {"status": "answered"})
        m.send(("answer", "q1", [{"option": 0}]))
        m.api.assert_called_with("POST", "/api/questions/q1/answer",
                                 {"answers": [{"option": 0}], "source": "k10"})
        self.assertEqual(m.nav.flash, "happy")

    def test_permission_review_is_a_get_and_only_the_hold_intent_posts(self):
        m = self.client
        view = {"id": "p_1", "project": "billing", "tool": "Bash", "detail": "pnpm db:migrate",
                "complete": True, "expiresInS": 90}
        m.api.return_value = (200, view)
        m.run(("permit", "p_1", "allow"), 0)
        m.api.assert_called_once_with("GET", "/api/permissions/p_1")
        self.assertEqual((m.nav.screen, m.nav.choice), ("permit", "allow"))
        m.api.reset_mock()
        m.api.return_value = (200, {"status": "allowed", "duplicate": False})
        m.send(("allow", "p_1"))
        m.api.assert_called_with("POST", "/api/permissions/p_1/decide", {"behavior": "allow"})
        self.assertEqual(m.nav.message, "Allowed.")
        m.api.return_value = (200, {"status": "denied", "duplicate": False})
        m.send(("deny", "p_1"))
        m.api.assert_called_with("POST", "/api/permissions/p_1/decide", {"behavior": "deny"})
        self.assertEqual(m.nav.message, "Denied.")
        m.api.return_value = (409, {"error": "permission request already released"})
        m.send(("allow", "p_1"))
        self.assertEqual(m.nav.message, "Already answered. Check the terminal.")
        m.api.return_value = (404, None)
        m.run(("permit", "p_2", "deny"), 0)
        self.assertEqual((m.nav.screen, m.nav.message), ("home", "Request closed."))

    def test_pending_decisions_release_and_encoded_session(self):
        m = self.client
        for kind, key, path in (("confirm", "a", "actions/a/confirm"), ("cancel", "b", "actions/b/cancel"),
                                ("release", "q", "questions/q/release"),
                                ("dismiss", "codex:2/?", "sessions/codex%3A2%2F%3F/dismiss")):
            m.api.return_value = (409, {})
            m.send((kind, key))
            m.api.assert_called_with("POST", "/api/" + path, None)
            self.assertEqual(m.nav.flash, "sad")

    def test_talk_records_in_ram_and_uploads_a_matching_wav_for_review(self):
        m = self.client
        self.held(40, a=0)  # A stays up throughout: a Talk recording follows B alone.
        m.post_pcm.return_value = (200, PROPOSAL)
        m.shown[0] = None
        m.rgb.reset_mock()
        intent = self.talk()
        self.assertEqual(intent, ("talk", "claude-code:s1"))
        m.run(intent, 0)
        self.board.mic.reinit.assert_called_once_with(bits=16, sample_rate=16000, channels=1)
        self.board.mic.recode_sys.assert_not_called()  # Nothing is written to flash.
        self.board.mic.write_wav_header.assert_not_called()
        self.assertEqual(self.reads, [1024] * 41)  # The click, then exactly what was held.
        self.board.mic.i2s.deinit.assert_called_once_with()
        args = m.post_pcm.call_args.args
        self.assertEqual(args[2], "/api/voice/prompt/claude-code%3As1")
        pcm, rate = args[5], args[6]
        self.assertEqual((len(pcm), rate), (40 * 1024, 16000))  # The header the client adds says 16 kHz mono.
        self.assertNotIn(0xEE, bytes(pcm))  # The start-up click is not uploaded.
        self.assertEqual(bytes(pcm[:2]), b"\x01\x01")
        red = [((), {"num": i, "color": ui.RED}) for i in range(3)]
        self.assertEqual([tuple(c) for c in m.rgb.write.call_args_list[:3]], red)  # Before the mic opens.
        self.assertEqual((m.nav.screen, m.nav.target_key), ("confirm", "claude-code:s1"))
        m.api.assert_not_called()  # Nothing is sent until the confirm hold.

    def test_talk_failures_stay_on_screen_and_send_nothing(self):
        m = self.client
        for result, reason in (
            ((409, {"error": "vibeos is busy. Try when it is done."}), "vibeos is busy. Try when it is done."),
            ((422, {"error": "No speech heard."}), "No speech heard."),
            ((502, None), "Server error (HTTP 502). Nothing was sent."),
            (OSError("timeout"), "No answer from the server. Nothing was sent."),
        ):
            with self.subTest(reason=reason):
                self.held(40, a=0)
                m.post_pcm.reset_mock()
                m.post_pcm.side_effect = result if isinstance(result, Exception) else None
                m.post_pcm.return_value = result
                m.run(self.talk(), 0)
                self.assertEqual((m.nav.screen, m.nav.stage, m.nav.reply), ("voice", "failed", reason))
                drawn = "".join(c.kwargs["text"] for c in self.board.screen.draw_text.call_args_list)
                self.assertIn("Writing it down", drawn)  # Shown while the server transcribes.
                m.nav.tap("a")
                self.assertEqual((m.nav.screen, m.nav.highlight), ("session", "Talk"))
        m.post_pcm.reset_mock()
        m.post_pcm.side_effect = None
        self.held(5, a=0)  # 160 ms: a tap, not words.
        m.run(self.talk(), 0)
        m.post_pcm.assert_not_called()  # A short clip is never uploaded.
        self.assertEqual((m.nav.stage, m.nav.reply), ("failed", "Too short. Keep holding while you speak."))
        self.held(40, a=0)
        self.board.mic.i2s.readinto.side_effect = OSError("i2s")
        m.run(self.talk(), 0)
        m.post_pcm.assert_not_called()
        self.assertEqual((m.nav.stage, m.nav.reply), ("failed", "The microphone failed. Nothing was sent."))
        self.board.mic.i2s.deinit.assert_called_once_with()

    def test_discarding_a_dictated_prompt_returns_to_talk(self):
        m = self.client
        self.held(40, a=0)
        m.post_pcm.return_value = (200, PROPOSAL)
        m.run(self.talk(), 0)
        m.nav.tap("a")
        self.assertEqual(m.nav.hold_label(), "Cancel")
        m.api.return_value = (200, {"status": "cancelled"})
        m.send(("cancel", "act9"))
        m.api.assert_called_once_with("POST", "/api/actions/act9/cancel", None)
        self.assertEqual((m.nav.screen, m.nav.highlight, m.nav.message), ("session", "Talk", "Discarded."))

    def test_suggested_prompt_is_proposed_by_the_server_and_waits_for_confirm(self):
        m = self.client
        s = {"k": "claude-code:s1", "a": "claude-code", "p": "vibeos", "s": "completed", "t": "x",
             "att": "review", "why": "Done.", "ago": 3, "nx": "Run the CI suite"}
        m.nav = nav_for({"v": 1, "active": 1, "attention": 1, "indicator": "attention",
                         "actions": [], "sessions": [s]})
        m.nav.tap("b")
        m.api.return_value = (200, {"deviceAction": {
            "type": "confirm_action", "actionId": "act8", "preview": 'Send to Claude (vibeos): "Run the CI suite"'}})
        m.run(m.nav.tap("b"), 0)
        m.api.assert_called_once_with("POST", "/api/next-prompt/claude-code%3As1")  # No body.
        self.assertEqual((m.nav.screen, m.nav.target_key), ("confirm", "claude-code:s1"))
        self.assertIsNone(m.nav.tap("b"))
        keys = ui.Keys()
        keys.edge(m.nav, "b", True)
        for _ in range(9):
            self.assertIsNone(keys.tick(m.nav, 80))
        self.assertEqual(m.api.call_count, 1)
        m.api.return_value = (200, {"status": "succeeded"})
        m.send(keys.tick(m.nav, 80))
        m.api.assert_called_with("POST", "/api/actions/act8/confirm", None)
        self.assertEqual((m.api.call_count, m.nav.screen, m.nav.message), (2, "home", "Sent to vibeos."))
        m.api.return_value = (409, {"error": "No suggested prompt any more."})
        m.nav.home()
        m.nav.tap("b")
        m.run(m.nav.tap("b"), 0)
        self.assertEqual((m.nav.screen, m.nav.message), ("home", "No suggested prompt any more."))

    def test_sent_prompt_names_its_session_on_home(self):
        m = self.client
        m.nav.screen, m.nav.target, m.nav.target_key = "voice", "web", "claude-code:1"
        m.nav.voice_result({"deviceAction": {"type": "confirm_action", "actionId": "act1",
                                             "preview": 'Send to Claude (web): "hi"'}})
        m.api.return_value = (200, {"status": "succeeded"})
        m.send(("confirm", "act1"))
        self.assertEqual((m.nav.screen, m.nav.message, m.nav.flash), ("home", "Sent to web.", "happy"))
        self.assertEqual(m.nav.track[m.nav.index], ("session", "claude-code:1"))

    def test_no_retry_after_failed_send(self):
        m = self.client
        m.api.side_effect = OSError("timeout")
        m.run(("dismiss", "codex:2"), 0)
        self.assertEqual(m.api.call_count, 1)
        self.assertEqual(m.nav.screen, "home")
        self.assertEqual(m.nav.flash, "sad")

    def test_release_or_length_cap_stops_and_the_clock_counts(self):
        m = self.client
        m.config.RECORD_MAX_SECONDS = 1
        self.held(10 ** 6)  # A stuck key: the cap stops it.
        m.run(m.nav.listen(), 0)
        drawn = "".join(c.kwargs["text"] for c in self.board.screen.draw_text.call_args_list)
        self.assertIn("Listening", drawn)  # Drawn before the loop.
        self.assertIn("of 0:01", drawn)
        self.assertEqual((m.nav.stage, len(self.reads)), ("recorded", 1 + 31))  # 31 x 1 KB fit in 1 s.
        m.nav = nav_for(BUSY)
        self.held(30, a=0)  # A is already up: a Home command reads nothing.
        m.run(m.nav.listen(), 0)
        self.assertEqual((len(self.reads), m.nav.stage), (1, "failed"))

    def test_the_clock_redraws_about_once_a_second_while_recording(self):
        m = self.client
        self.held(70, a=0)  # 2.24 s
        m.post_pcm.return_value = (200, PROPOSAL)
        self.board.screen.reset_mock()
        m.run(self.talk(), 0)
        clocks = [c.kwargs["text"] for c in self.board.screen.draw_text.call_args_list
                  if c.kwargs["text"] in ("0:00", "0:01", "0:02", "0:03")]
        self.assertEqual(clocks, ["0:00", "0:01", "0:02"])

    def test_home_command_records_then_waits_for_its_upload_hold(self):
        m = self.client
        self.held(40)
        m.run(m.nav.listen(), 0)
        self.assertEqual((m.nav.stage, m.nav.clip_ms), ("recorded", 1280))  # 40 x 32 ms.
        m.post_pcm.assert_not_called()
        m.post_pcm.return_value = (200, {"speech": "Yes", "deviceAction": {
            "type": "confirm_action", "actionId": "act1", "preview": "Run tests"}})
        keys = ui.Keys()
        keys.edge(m.nav, "b", True)
        for _ in range(10):
            intent = keys.tick(m.nav, 80)
        m.run(intent, 0)
        args = m.post_pcm.call_args.args
        self.assertEqual((args[2], len(args[5]), args[6]), ("/api/voice/audio", 40 * 1024, 16000))
        self.assertEqual(m.nav.screen, "confirm")
        m.api.assert_not_called()
        self.assertIsNone(keys.tick(m.nav, 80))

    def test_yes_commit_pins_the_recorded_session_until_a_fresh_confirm_hold(self):
        m = self.client
        s = {"k": "claude-code:one/a", "a": "claude-code", "p": "web", "s": "completed", "ago": 1}
        other = dict(s, k="claude-code:two")
        m.nav = nav_for({"sessions": [other, s], "actions": []})
        m.nav.tap("a")
        m.nav.listen()
        m.nav.stopped(1600)
        m.clip[:] = [bytearray(1600 * 32), 1600 * 32]  # What main.record() leaves in RAM.
        m.nav.update({"sessions": [other], "actions": []})
        keys = ui.Keys()
        keys.edge(m.nav, "b", True)
        for _ in range(10):
            intent = keys.tick(m.nav, 80)
        m.post_pcm.return_value = (200, {"intent": "COMMIT_CHANGES", "deviceAction": {
            "type": "confirm_action", "actionId": "act3",
            "preview": 'Send to Claude (web): "Commit the changes"'}})
        m.run(intent, 0)
        self.assertEqual(m.post_pcm.call_args.args[2], "/api/voice/audio?sessionKey=claude-code%3Aone%2Fa")
        self.assertEqual(m.nav.screen, "confirm")
        self.assertIsNone(keys.tick(m.nav, 800))
        self.assertIsNone(keys.edge(m.nav, "b", False))
        self.assertIsNone(m.nav.tap("b"))
        m.api.assert_not_called()
        keys.edge(m.nav, "b", True)
        for _ in range(9):
            self.assertIsNone(keys.tick(m.nav, 80))
        self.assertEqual(keys.tick(m.nav, 80), ("confirm", "act3"))
        self.assertEqual(m.nav.command_key, "")

    def test_unmatched_home_audio_shows_only_this_transcript_and_never_sends(self):
        m = self.client
        for words in ("Can you hear me?", "   ", "W" * 500):
            m.nav.listen()
            m.nav.stopped(2400)
            m.clip[:] = [bytearray(2400 * 32), 2400 * 32]
            m.post_pcm.return_value = (200, {"kind": "unknown", "understood": False,
                                               "transcript": words, "speech": "Sorry, I didn't get that."})
            m.run(m.nav._send(), 0)
            self.assertEqual((m.nav.stage, m.nav.unmatched), ("reply", words.strip()[:160]))
            self.assertIsNone(m.nav._send())
            m.nav.tap("a")
            self.assertEqual((m.nav.screen, m.nav.clip_ms, m.nav.unmatched), ("home", 0, None))
        m.api.assert_not_called()
        self.assertEqual(m.post_pcm.call_count, 3)

    def test_blocking_poll_cannot_replay_queued_buttons(self):
        m = self.client
        m.nav = nav_for(WORKING)
        def blocked(method, path):
            self.assertEqual((method, path), ("GET", "/api/device/summary"))
            m.b.event_pressed()
            m.b.event_released()
            return 200, ACTION
        m.api.side_effect = blocked
        m.time = Mock(ticks_ms=Mock(return_value=10000), ticks_add=lambda x, y: x+y,
                      ticks_diff=lambda x, y: x-y, sleep_ms=Mock(side_effect=StopIteration))
        with self.assertRaises(StopIteration):
            m.main()
        self.assertFalse(m.events)
        self.assertEqual(m.nav.screen, "home")
        self.assertEqual(m.api.call_count, 1)
        self.board.speaker.play_sys_music.assert_called_once_with("/beacon.wav")
        self.assertEqual(self.board.rgb.write.call_count, 3)
