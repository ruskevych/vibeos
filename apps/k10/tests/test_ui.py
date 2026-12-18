import unittest

import ui
from vibeos_client import parse_response

SUMMARY = {
    "v": 1,
    "active": 3,
    "attention": 1,
    "indicator": "attention",
    "sessions": [
        {"k": "codex:t1", "a": "codex", "p": "billing", "s": "waiting_for_approval", "t": "Migrate", "att": "approval", "why": "Run: rm", "ago": 5},
        {"k": "claude-code:s1", "a": "claude-code", "p": "vibeos", "s": "working", "t": "Fix", "att": None, "why": "", "ago": 70},
        {"k": "claude-code:s2", "a": "claude-code", "p": "web", "s": "idle", "t": "", "att": None, "why": "", "ago": 4000},
    ],
}


class NavTest(unittest.TestCase):
    def setUp(self):
        self.nav = ui.Nav()
        self.nav.set_summary(SUMMARY)

    def test_screen_cycle_and_selection(self):
        self.nav.press_a()
        self.assertEqual(self.nav.screen, "sessions")
        self.nav.press_a()
        self.assertEqual(self.nav.selected()["k"], "claude-code:s1")
        self.nav.press_b()
        self.assertEqual(self.nav.screen, "detail")
        self.nav.press_b()
        self.assertEqual(self.nav.screen, "sessions")

    def test_overview_b_jumps_to_attention_and_long_b_dismisses(self):
        self.nav.press_b()
        self.assertEqual(self.nav.screen, "attention")
        self.assertEqual(self.nav.long_b(), "codex:t1")
        self.nav.press_b()
        self.assertEqual(self.nav.screen, "detail")
        self.assertEqual(self.nav.long_b(), "codex:t1")

    def test_render_and_led(self):
        title, lines = ui.render(self.nav)
        self.assertEqual(title, "VIBEOS")
        self.assertIn("3 active sessions", lines[0][0])
        self.assertEqual(ui.led_color(SUMMARY, True), 0xFFB000)
        self.assertIsNone(ui.led_color(SUMMARY, False))
        self.assertIsNone(ui.led_color(dict(SUMMARY, indicator="idle"), True))
        self.nav.set_offline("timeout")
        self.assertEqual(ui.render(self.nav)[0], "OFFLINE")

    def test_cursor_clamped_when_sessions_disappear(self):
        self.nav.screen = "sessions"
        self.nav.cursor = 2
        self.nav.set_summary(dict(SUMMARY, sessions=SUMMARY["sessions"][:1]))
        self.assertEqual(self.nav.cursor, 0)
        self.assertTrue(all(len(t) <= ui.MAX_CHARS for t, _ in ui.render(self.nav)[1]))

    def test_fmt_and_parse(self):
        self.assertEqual(ui.fmt_ago(70), "1m")
        self.assertEqual(ui.clip("x" * 40)[-1], "~")
        status, body = parse_response(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{"v":1}')
        self.assertEqual((status, body), (200, {"v": 1}))
        self.assertEqual(parse_response(b"HTTP/1.1 401 Unauthorized\r\n\r\nnope"), (401, None))


class PendingOverQuestionTest(unittest.TestCase):
    """Merge rule: a pending action's confirm screen wins over an open question."""

    def setUp(self):
        self.nav = ui.Nav()
        view = {"id": "q1", "questions": [{"question": "DB?", "options": [{"label": "pg"}], "multiSelect": False}]}
        self.nav.open_question(view)
        self.nav.set_pending("act1", "Start claude in demo?")

    def test_a_confirms_the_action_not_the_question(self):
        self.assertEqual(self.nav.press_a(), ("confirm", "act1"))
        self.assertEqual(self.nav.screen, "question")
        self.assertIsNone(self.nav.pending)

    def test_b_cancels_and_hold_b_is_ignored(self):
        self.assertIsNone(self.nav.long_b())
        self.assertEqual(self.nav.press_b(), ("cancel", "act1"))
        self.assertEqual(self.nav.screen, "question")


if __name__ == "__main__":
    unittest.main()
