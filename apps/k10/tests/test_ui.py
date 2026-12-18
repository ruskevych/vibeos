import unittest

import ui
import view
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
ACTION = {"id": "act1", "preview": "Start Claude in web", "exp": 90}


def texts(nav, ctx=None):
    return [op[5] for region in view.frame(nav, ctx)[1] for op in region[6] if op[0] == "t"]


class HomeTest(unittest.TestCase):
    def setUp(self):
        self.nav = ui.Nav()
        self.nav.set_summary(SUMMARY)

    def test_a_moves_hold_a_goes_up_b_opens_session_a_backs_out(self):
        self.assertEqual(self.nav.selected()["k"], "codex:t1")
        self.nav.press_a()
        self.assertEqual(self.nav.selected()["k"], "claude-code:s1")
        self.nav.long_a()
        self.assertEqual(self.nav.selected()["k"], "codex:t1")
        self.nav.press_a()
        self.assertIsNone(self.nav.press_b())
        self.assertEqual((self.nav.screen, self.nav.detail_key), ("session", "claude-code:s1"))
        self.assertEqual(self.nav.keys(), (("back", ""), ("next", "", False)))
        self.nav.press_b()  # B on a plain session: the next one
        self.assertEqual(self.nav.detail_key, "claude-code:s2")
        self.nav.press_a()  # A: back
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
        self.assertIsNone(self.nav.selected())

    def test_session_dismiss_needs_a_hold(self):
        self.nav.press_b()
        self.assertEqual(self.nav.screen, "session")
        self.assertEqual(self.nav.keys()[1], ("dismiss", "hold", True))
        self.assertIsNone(self.nav.press_b())  # short B only explains
        self.assertEqual(self.nav.message, "Hold B to dismiss.")
        self.assertEqual(self.nav.long_b(), ("dismiss", "codex:t1"))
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
        view.frame(self.nav)

    def test_session_closes_when_it_disappears(self):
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
        shown = texts(self.nav, {"sys": ["server 10.0.0.2:7420"]})
        pairs = list(zip(shown, shown[1:]))  # label, then its value on the same row
        self.assertIn(("mute", "on"), pairs)
        self.assertIn(("focus", "on"), pairs)
        self.assertIn(("server", "10.0.0.2:7420"), pairs)
        self.nav.screen = "home"
        self.nav.clear_message()
        self.assertIn("MF", texts(self.nav))

    def test_home_shows_needs_you_card_and_led(self):
        shown = texts(self.nav)
        self.assertIn("needs you", shown)
        self.assertIn("billing", shown)  # the card title
        self.assertIn("vibeos", shown)  # next row
        self.assertEqual(self.nav.keys(), (("next", "hold: prev"), ("open", "", False)))
        self.assertEqual(ui.led_color(SUMMARY, True), 0xFFB000)
        self.assertIsNone(ui.led_color(SUMMARY, False))
        self.assertIsNone(ui.led_color(dict(SUMMARY, indicator="idle"), True))
        self.assertEqual(ui.led_color(dict(SUMMARY, indicator="idle", actions=[ACTION]), True), 0xFFB000)

    def test_offline_a_retries_b_opens_system(self):
        self.nav.set_offline("timeout")
        self.assertIn("timeout", texts(self.nav))
        self.assertIn("offline", texts(self.nav))
        self.assertEqual(self.nav.press_a(), ("poll",))
        self.nav.press_b()
        self.assertEqual(self.nav.screen, "system")
        self.assertIn("offline", texts(self.nav))

    def test_long_names_are_clipped(self):
        many = [dict(SUMMARY["sessions"][1], k="claude-code:%d" % i, p="project-with-a-long-name-%d" % i, t="x " * 80) for i in range(12)]
        self.nav.set_summary(dict(SUMMARY, sessions=many))
        for _ in range(11):
            self.nav.press_a()
        self.nav.say("A long toast message that does not fit the screen width at all")
        for region in view.frame(self.nav)[1]:
            for op in region[6]:
                if op[0] == "t":
                    self.assertLessEqual(op[1] + view.est_w(op[5], op[3]), view.W, op)

    def test_fmt_and_parse(self):
        self.assertEqual(ui.fmt_ago(70), "1m")
        self.assertEqual(ui.clip("x" * 40, 26)[-1], "~")
        self.assertEqual(ui.wrap("a " * 30, 5, 2), ["a a a", "a a ~"])
        status, body = parse_response(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{"v":1}')
        self.assertEqual((status, body), (200, {"v": 1}))
        self.assertEqual(parse_response(b"HTTP/1.1 401 Unauthorized\r\n\r\nnope"), (401, None))


class ConfirmActionTest(unittest.TestCase):
    """ADR-017/ADR-024: an execute action is confirmed only by holding B; A cancels."""

    def setUp(self):
        self.nav = ui.Nav()
        self.nav.set_summary(dict(SUMMARY, actions=[ACTION]))

    def test_actions_come_first_and_open_the_confirm_screen(self):
        self.assertEqual(self.nav.selected_row(), ("action", ACTION))
        self.assertEqual(ui.mood_of(self.nav), "alert")
        self.assertIsNone(self.nav.press_b())
        self.assertEqual(view.frame(self.nav)[0], "confirm")
        self.assertEqual(self.nav.keys(), (("cancel", ""), ("confirm", "hold", True)))

    def test_short_b_never_confirms(self):
        self.nav.press_b()
        self.assertIsNone(self.nav.handle("b"))
        self.assertEqual(self.nav.message, "Hold B to confirm.")
        self.assertIsNone(self.nav.handle("a_long"))
        self.assertIsNone(self.nav.handle("ab"))  # no voice turn over a confirm screen
        self.assertEqual(self.nav.handle("b_long"), ("confirm", "act1"))
        self.assertIsNone(self.nav.pending)

    def test_a_cancels(self):
        self.nav.press_b()
        self.assertEqual(self.nav.handle("a"), ("cancel", "act1"))

    def test_closes_when_the_action_is_gone(self):
        self.nav.press_b()
        self.nav.set_summary(dict(SUMMARY, actions=[]))
        self.assertIsNone(self.nav.pending)
        self.assertEqual(self.nav.message, "Action closed.")
        self.nav.set_pending("act9", "x")  # a summary without the field never closes it
        self.nav.set_summary(SUMMARY)
        self.assertIsNotNone(self.nav.pending)


class PendingOverQuestionTest(unittest.TestCase):
    """Merge rule: a pending action's confirm screen wins over an open question."""

    def setUp(self):
        self.nav = ui.Nav()
        q = {"id": "q1", "questions": [{"question": "DB?", "options": [{"label": "pg"}], "multiSelect": False}]}
        self.nav.open_question(q)
        self.nav.set_pending("act1", "Start claude in demo?")

    def test_hold_b_confirms_the_action_not_the_question(self):
        self.assertEqual(view.frame(self.nav)[0], "confirm")
        self.assertEqual(self.nav.long_b(), ("confirm", "act1"))
        self.assertEqual(self.nav.screen, "question")
        self.assertIsNone(self.nav.pending)

    def test_a_cancels_and_other_keys_do_not_touch_the_question(self):
        self.assertIsNone(self.nav.long_a())
        self.assertIsNone(self.nav.press_b())
        self.assertEqual(self.nav.qcur, 0)
        self.assertEqual(self.nav.picks, [])
        self.assertEqual(self.nav.press_a(), ("cancel", "act1"))
        self.assertEqual(self.nav.screen, "question")


if __name__ == "__main__":
    unittest.main()
