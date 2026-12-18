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


def fits(rendered):
    title, lines, (hint, _) = rendered
    return (
        len(title) <= ui.TITLE_CHARS
        and len(lines) <= ui.BODY_ROWS
        and all(len(t) <= ui.MAX_CHARS for t, _ in lines)
        and len(hint) <= ui.MAX_CHARS
    )


class HomeTest(unittest.TestCase):
    def setUp(self):
        self.nav = ui.Nav()
        self.nav.set_summary(SUMMARY)

    def test_a_moves_b_opens_detail_and_back(self):
        self.assertEqual(self.nav.screen, "home")
        self.assertEqual(self.nav.selected()["k"], "codex:t1")
        self.nav.press_a()
        self.assertEqual(self.nav.selected()["k"], "claude-code:s1")
        self.nav.long_a()
        self.assertEqual(self.nav.selected()["k"], "codex:t1")
        self.nav.press_a()
        self.assertIsNone(self.nav.press_b())
        self.assertEqual((self.nav.screen, self.nav.detail_key), ("detail", "claude-code:s1"))
        self.assertEqual([e[0] for e in self.nav.detail_entries()], ["back"])
        self.nav.press_b()  # Back
        self.assertEqual(self.nav.screen, "home")

    def test_a_wraps_through_system_row(self):
        for _ in range(3):
            self.nav.press_a()
        self.assertIsNone(self.nav.selected())  # the system row
        self.nav.press_b()
        self.assertEqual(self.nav.screen, "system")
        self.nav.press_a()
        self.nav.press_a()
        self.nav.press_b()  # Back
        self.assertEqual(self.nav.screen, "home")
        self.nav.press_a()
        self.assertEqual(self.nav.cursor, 0)  # wrapped from system to the first session
        self.nav.long_a()
        self.assertIsNone(self.nav.selected())  # and back up to system

    def test_detail_dismiss_needs_a_hold(self):
        self.nav.press_b()
        self.assertEqual(self.nav.screen, "detail")
        self.assertEqual([e[0] for e in self.nav.detail_entries()], ["dismiss", "back"])
        self.assertIsNone(self.nav.press_b())  # short B on Dismiss only explains
        self.assertEqual(self.nav.message, "Hold B to dismiss.")
        self.assertEqual(self.nav.long_b(), "codex:t1")
        self.assertIsNone(ui.Nav().long_b())  # home: a hold does nothing

    def test_cursor_follows_session_when_order_changes(self):
        self.nav.press_a()  # vibeos
        reordered = dict(SUMMARY, sessions=[SUMMARY["sessions"][1], SUMMARY["sessions"][0]])
        self.nav.set_summary(reordered)
        self.assertEqual(self.nav.selected()["k"], "claude-code:s1")

    def test_cursor_clamped_when_sessions_disappear(self):
        self.nav.cursor = 3
        self.nav.cursor_key = "gone"
        self.nav.set_summary(dict(SUMMARY, sessions=SUMMARY["sessions"][:1]))
        self.assertEqual(self.nav.cursor, 1)  # the system row
        self.assertTrue(fits(ui.render(self.nav)))

    def test_detail_closes_when_session_disappears(self):
        self.nav.press_b()
        self.nav.set_summary(dict(SUMMARY, sessions=SUMMARY["sessions"][1:]))
        self.assertEqual(self.nav.screen, "home")
        self.assertEqual(self.nav.message, "Session closed.")

    def test_system_toggles(self):
        self.nav.cursor = 3
        self.nav.press_b()
        self.nav.press_b()  # Mute
        self.assertTrue(self.nav.muted)
        self.nav.press_a()
        self.nav.press_b()  # Focus
        self.assertTrue(self.nav.focus)
        _, lines, _ = ui.render(self.nav, ["server 10.0.0.2:7420"])
        texts = [t for t, _ in lines]
        self.assertIn("  Mute: on", texts)
        self.assertIn("> Focus: on", texts)
        self.nav.screen = "home"
        self.assertEqual(ui.render(self.nav)[0], "VIBEOS  [MF]")

    def test_render_home_and_led(self):
        title, lines, hint = ui.render(self.nav)
        self.assertEqual(title, "VIBEOS")
        # Below the robot band (VOS-052): status, then the sessions without a spacer.
        self.assertEqual(lines[0], ("3 active  1 need you", ui.YELLOW))
        self.assertEqual(lines[1], (">! billing     approval", ui.SELECT))
        self.assertEqual(lines[2][0], " * vibeos      working")
        self.assertEqual(lines[-1][0], "  = System")
        self.assertLessEqual(len(lines), ui.BODY_ROWS - ui.BAND_ROWS)
        self.assertEqual(hint, ("A move  B open  hold A up", ui.DIM))
        self.assertTrue(fits((title, lines, hint)))
        self.assertEqual(ui.led_color(SUMMARY, True), 0xFFB000)
        self.assertIsNone(ui.led_color(SUMMARY, False))
        self.assertIsNone(ui.led_color(dict(SUMMARY, indicator="idle"), True))

    def test_offline_b_opens_system(self):
        self.nav.set_offline("timeout")
        title, lines, _ = ui.render(self.nav)
        self.assertEqual(title, "VIBEOS  offline")
        self.assertIn(("timeout", ui.DIM), lines)
        self.nav.press_b()
        self.assertEqual(self.nav.screen, "system")
        self.assertEqual(ui.render(self.nav)[1][0], ("x offline", ui.RED))

    def test_long_lists_scroll_and_fit(self):
        many = [dict(SUMMARY["sessions"][1], k="claude-code:%d" % i, p="project-with-long-name-%d" % i) for i in range(12)]
        self.nav.set_summary(dict(SUMMARY, sessions=many))
        for _ in range(11):
            self.nav.press_a()
        _, lines, _ = ui.render(self.nav)
        self.assertTrue(any(t.startswith(">") for t, _ in lines))
        self.assertTrue(fits(ui.render(self.nav)))
        self.nav.say("A long toast message that does not fit the screen width")
        rendered = ui.render(self.nav)
        self.assertTrue(fits(rendered))
        self.assertEqual(rendered[1][-1][1], ui.ACCENT)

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
        self.assertEqual(ui.render(self.nav)[0], "CONFIRM ACTION")
        self.assertEqual(self.nav.press_a(), ("confirm", "act1"))
        self.assertEqual(self.nav.screen, "question")
        self.assertIsNone(self.nav.pending)

    def test_b_cancels_and_holds_are_ignored(self):
        self.assertIsNone(self.nav.long_b())
        self.assertIsNone(self.nav.long_a())
        self.assertEqual(self.nav.qcur, 0)
        self.assertEqual(self.nav.press_b(), ("cancel", "act1"))
        self.assertEqual(self.nav.screen, "question")


if __name__ == "__main__":
    unittest.main()
