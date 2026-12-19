"""Exercise the actual board entry points under CPython without using hardware or the LAN."""
import importlib
import itertools
import os
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import ui
from tools.preview import ACTION, BUSY, QUESTION, WORKING, nav_for


class Device(unittest.TestCase):
    def setUp(self):
        self.board = Mock()
        config = Mock(VOICE=True, CHIME=True, SHAKE=False, VOICE_SECONDS=4, RECORD_MAX_SECONDS=30)
        self.modules = patch.dict(sys.modules, {"config": config, "unihiker_k10": self.board, "k10_base": Mock()})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.client = importlib.import_module("main")
        self.client.api = Mock()
        self.client.request_file = Mock()
        self.client.remove_clip = Mock()
        self.client.nav = nav_for(BUSY)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.client.WAV = os.path.join(folder.name, "beacon-voice.wav")

    def held(self, chunks, a=1):
        """Fake the firmware Mic parts: B stays down for `chunks` 1 KB reads (32 ms each), then up."""
        m, mic = self.client, self.board.mic
        mic.bits, mic.sample_rate, mic.channels = 16, 16000, 1
        mic.i2s.readinto.return_value = 1024
        self.headers = []
        def header(f, samples):
            f.write(b"H" * 44)
            self.headers.append(samples)
        mic.write_wav_header.side_effect = header
        m.a, m.b = Mock(), Mock()  # The board mock hands both buttons the same object.
        m.a.status.return_value = a
        m.b.status.side_effect = [1] * chunks + [0] * 5
        clock = itertools.count(0, 32)
        m.time = Mock(ticks_ms=lambda: next(clock), ticks_diff=lambda x, y: x - y)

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

    def test_dictated_prompt_uploads_to_its_session_and_waits_for_confirm(self):
        m = self.client
        self.held(40)
        m.nav.screen, m.nav.stage, m.nav.target = "voice", "listening", "vibeos"
        m.request_file.return_value = (200, {"deviceAction": {
            "type": "confirm_action", "actionId": "act9", "preview": 'Send to Claude (vibeos): "hi"'}})
        m.run(("record", "claude-code:s1"), 0)
        self.board.mic.recode_sys.assert_not_called()
        self.assertEqual(self.headers, [0, 40 * 512])  # Exactly what was held: 40 x 32 ms.
        self.assertEqual(os.path.getsize(m.WAV), 44 + 40 * 1024)
        self.board.mic.i2s.deinit.assert_called_once_with()
        self.assertEqual(m.request_file.call_args[0][2], "/api/voice/prompt/claude-code%3As1")
        self.assertEqual(m.nav.screen, "confirm")
        m.api.assert_not_called()  # Nothing is sent until the confirm hold.
        m.request_file.return_value = (409, {"error": "vibeos is busy. Try when it is done."})
        m.nav.screen, m.nav.stage = "voice", "listening"
        self.held(40)
        m.run(("record", "claude-code:s1"), 0)
        self.assertEqual((m.nav.screen, m.nav.message), ("home", "vibeos is busy. Try when it is done."))

    def test_talk_button_records_while_b_alone_is_held(self):
        """ADR-041: started by B on Talk, the recording follows B; A stays up throughout."""
        m = self.client
        self.held(25, a=0)
        m.keys.down[:] = ["b"]
        m.nav.screen, m.nav.stage, m.nav.target = "voice", "listening", "vibeos"
        m.request_file.return_value = (200, {"deviceAction": {
            "type": "confirm_action", "actionId": "act9", "preview": 'Send to Claude (vibeos): "hi"'}})
        m.run(("record", "claude-code:s1"), 0)
        self.assertEqual(self.headers, [0, 25 * 512])  # Stopped when B came up, not on A.
        self.assertEqual(m.nav.screen, "confirm")
        m.api.assert_not_called()  # Still only the confirm hold sends.
        # Started by A+B, letting A go still stops it at once (ADR-033 unchanged).
        m.keys.down[:] = ["a", "b"]
        m.nav.screen, m.nav.stage = "voice", "listening"
        self.held(25, a=0)
        m.run(("record", "claude-code:s1"), 0)
        self.assertEqual(self.headers, [0, 0])
        m.keys.down.clear()

    def test_rerecord_discards_the_old_prompt_and_leds_show_the_microphone(self):
        m = self.client
        self.held(40)
        m.nav.screen, m.nav.stage, m.nav.target = "voice", "listening", "vibeos"
        m.api.return_value = (200, {"status": "cancelled"})
        m.request_file.return_value = (200, {"deviceAction": {
            "type": "confirm_action", "actionId": "act2", "preview": 'Send to Claude (vibeos): "hi"'}})
        red = [((), {"num": i, "color": ui.RED}) for i in range(3)]
        m.shown[0] = None
        m.rgb.reset_mock()
        m.run(("rerecord", "act1", "claude-code:s1"), 0)
        m.api.assert_called_once_with("POST", "/api/actions/act1/cancel")
        self.assertEqual([tuple(c) for c in m.rgb.write.call_args_list], red)
        self.assertEqual(m.request_file.call_args[0][2], "/api/voice/prompt/claude-code%3As1")
        self.assertEqual(m.nav.screen, "confirm")
        # A failed cancel still records; the old prompt then expires on its own.
        m.api.reset_mock()
        m.api.side_effect = OSError("timeout")
        m.nav.screen, m.nav.stage = "voice", "listening"
        self.held(40)
        m.run(("rerecord", "act2", "claude-code:s1"), 0)
        self.assertEqual(m.nav.screen, "confirm")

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

    def test_release_or_length_cap_stops_and_short_clips_are_dropped(self):
        m = self.client
        m.config.RECORD_MAX_SECONDS = 1
        self.held(10 ** 6)  # A stuck key: the cap stops it.
        m.run(m.nav.listen(), 0)
        drawn = "".join(c.kwargs["text"] for c in self.board.screen.draw_text.call_args_list)
        self.assertIn("Up to 1 s.", drawn)  # The recording panel, drawn before the loop (VOS-087).
        self.assertEqual((m.nav.stage, self.headers[-1]), ("recorded", 31 * 512))  # 31 x 32 ms fit under 1 s.
        m.nav = nav_for(BUSY)
        self.held(30, a=0)  # A is already up: nothing is read.
        m.run(m.nav.listen(), 0)
        self.assertEqual(self.headers, [0, 0])
        m.nav = nav_for(BUSY)
        self.held(15)  # 480 ms: a tap, not words.
        m.run(m.nav.listen(), 0)
        self.assertEqual((m.nav.screen, m.nav.message), ("home", "Too short. Hold A+B while you speak."))
        m.nav.screen, m.nav.stage, m.nav.target = "voice", "listening", "vibeos"
        self.held(5)
        m.run(("record", "claude-code:s1"), 0)
        m.request_file.assert_not_called()  # A short prompt is never uploaded.
        self.assertEqual(m.nav.screen, "home")
        self.held(40)
        self.board.mic.i2s.readinto.side_effect = OSError("i2s")
        m.nav.screen, m.nav.stage = "voice", "listening"
        m.run(("record", "claude-code:s1"), 0)
        self.assertEqual((m.nav.screen, m.nav.message), ("home", "Recording failed."))
        self.assertTrue(self.board.mic.i2s.deinit.called)

    def test_other_firmware_falls_back_to_a_fixed_length(self):
        m = self.client
        self.board.mic = Mock(spec=["recode_sys"])
        m.config.PROMPT_SECONDS = 8
        m.nav.screen, m.nav.stage, m.nav.target = "voice", "listening", "vibeos"
        m.request_file.return_value = (500, {})
        m.run(("record", "claude-code:s1"), 0)
        self.board.mic.recode_sys.assert_called_once_with(name=m.WAV, time=8)
        m.request_file.assert_called_once()

    def test_record_and_upload_are_separate(self):
        m = self.client
        self.held(40)
        m.run(m.nav.listen(), 0)
        self.board.mic.recode_sys.assert_not_called()
        self.assertEqual(m.nav.stage, "recorded")
        self.assertEqual(m.nav.clip_ms, 1280)  # 40 chunks of 512 mono samples at 16 kHz.
        m.request_file.assert_not_called()
        m.request_file.return_value = (200, {"speech": "Yes", "deviceAction": {
            "type": "confirm_action", "actionId": "act1", "preview": "Run tests"}})
        keys = ui.Keys()
        keys.edge(m.nav, "b", True)
        for _ in range(10):
            intent = keys.tick(m.nav, 80)
        m.run(intent, 0)
        self.assertEqual(m.request_file.call_args.args[2], "/api/voice/audio")
        self.assertEqual(m.request_file.call_args.args[-2:], (m.WAV, "audio/wav"))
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
        m.nav.recorded(1600)
        m.nav.update({"sessions": [other], "actions": []})
        keys = ui.Keys()
        keys.edge(m.nav, "b", True)
        for _ in range(10):
            intent = keys.tick(m.nav, 80)
        m.request_file.return_value = (200, {"intent": "COMMIT_CHANGES", "deviceAction": {
            "type": "confirm_action", "actionId": "act3",
            "preview": 'Send to Claude (web): "Commit the changes"'}})
        m.run(intent, 0)
        self.assertEqual(m.request_file.call_args.args[2], "/api/voice/audio?sessionKey=claude-code%3Aone%2Fa")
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
            m.nav.recorded(2400)
            m.request_file.return_value = (200, {"kind": "unknown", "understood": False,
                                               "transcript": words, "speech": "Sorry, I didn't get that."})
            m.run(m.nav._send(), 0)
            self.assertEqual((m.nav.stage, m.nav.unmatched), ("reply", words.strip()[:160]))
            self.assertIsNone(m.nav._send())
            m.nav.tap("a")
            self.assertEqual((m.nav.screen, m.nav.clip_ms, m.nav.unmatched), ("home", 0, None))
        m.api.assert_not_called()
        self.assertEqual(m.request_file.call_count, 3)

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
