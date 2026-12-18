import unittest

import ui
import voice
import view
from tests.test_ui import SUMMARY, texts


class VoiceTest(unittest.TestCase):
    def setUp(self):
        self.nav = ui.Nav()
        self.nav.set_summary(SUMMARY)

    def test_command_table_follows_engine_constraints(self):
        ids = [c[0] for c in voice.COMMANDS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(0 <= i <= 199 for i in ids))
        self.assertTrue(all(len(c[1].split()) >= 2 for c in voice.COMMANDS))

    def test_local_commands_work_without_server(self):
        self.assertIsNone(voice.handle_command(1, self.nav))  # next session
        self.assertEqual((self.nav.screen, self.nav.cursor), ("home", 1))
        voice.handle_command(2, self.nav)  # previous
        self.assertEqual(self.nav.cursor, 0)
        voice.handle_command(2, self.nav)  # previous wraps over sessions, not the system row
        self.assertEqual(self.nav.cursor, 2)
        voice.handle_command(4, self.nav)
        self.assertTrue(self.nav.focus)
        voice.handle_command(5, self.nav)
        self.assertTrue(self.nav.muted)
        self.assertEqual(self.nav.message, "Notifications muted.")
        self.nav.clear_message()
        voice.handle_command(6, self.nav)  # repeat
        self.assertEqual(self.nav.message, "Notifications muted.")
        self.assertIsNone(voice.handle_command(99, self.nav))

    def test_server_commands_and_responses(self):
        self.assertEqual(voice.handle_command(0, self.nav), "GET_AGENT_STATUS")
        self.nav.cursor = 2
        self.assertEqual(voice.handle_command(3, self.nav), "GET_ATTENTION_QUEUE")
        self.assertEqual((self.nav.screen, self.nav.selected()["k"]), ("home", "codex:t1"))
        voice.apply_response(
            {"speech": "Showing Claude on vibeos.", "deviceAction": {"type": "select_session", "key": "claude-code:s1"}},
            self.nav,
        )
        self.assertEqual((self.nav.screen, self.nav.selected()["k"]), ("session", "claude-code:s1"))
        self.assertEqual(self.nav.message, "Showing Claude on vibeos.")
        voice.handle_command(1, self.nav)  # next session while on a session shows the next one
        self.assertEqual((self.nav.screen, self.nav.selected()["k"]), ("session", "claude-code:s2"))
        voice.apply_response({"speech": "Focus mode on.", "deviceAction": {"type": "focus", "on": True}}, self.nav)
        self.assertTrue(self.nav.focus)
        voice.apply_response(None, self.nav)
        self.assertEqual(self.nav.message, "No answer from server.")

    def test_unknown_device_actions_are_ignored(self):
        before = (self.nav.screen, self.nav.cursor, self.nav.muted, self.nav.focus)
        voice.apply_response({"speech": "x", "deviceAction": {"type": "approve", "key": "codex:t1"}}, self.nav)
        self.assertEqual(before, (self.nav.screen, self.nav.cursor, self.nav.muted, self.nav.focus))


class ConfirmFlowTest(unittest.TestCase):
    def setUp(self):
        self.nav = ui.Nav()
        self.nav.set_summary(SUMMARY)

    def response(self):
        return {
            "speech": "Send to Claude (api): run tests. Hold B on the device to confirm.",
            "deviceAction": {"type": "confirm_action", "actionId": "act-1", "preview": 'Send to Claude (api): "run tests"'},
        }

    def test_confirm_screen_then_hold_b_confirms(self):
        voice.apply_response(self.response(), self.nav)
        self.assertEqual(view.frame(self.nav)[0], "confirm")
        self.assertIn("Hold B to confirm.", texts(self.nav))
        self.assertIsNone(self.nav.press_b())  # a short press never confirms (ADR-024)
        self.assertEqual(self.nav.long_b(), ("confirm", "act-1"))
        self.assertIsNone(self.nav.pending)
        self.assertIsNone(self.nav.press_a())  # back to normal navigation (moves the cursor)
        self.assertEqual(self.nav.cursor, 1)

    def test_a_cancels_and_stop_speech_clears_message(self):
        voice.apply_response(self.response(), self.nav)
        self.assertEqual(self.nav.press_a(), ("cancel", "act-1"))
        self.nav.say("long answer")
        voice.apply_response({"speech": "", "deviceAction": {"type": "stop_speech"}}, self.nav)
        self.assertEqual(self.nav.message, "")


class ButtonFallbackTest(unittest.TestCase):
    def setUp(self):
        self.nav = ui.Nav()
        self.nav.set_summary(SUMMARY)

    def test_buttons_cover_voice_commands(self):
        self.nav.long_a()  # previous: up from the first session lands on the system row
        self.assertIsNone(self.nav.selected())
        self.nav.press_b()  # system screen: Mute, Focus
        self.nav.press_b()
        self.assertTrue(self.nav.muted)
        self.nav.press_a()
        self.nav.press_b()
        self.assertTrue(self.nav.focus)
        self.nav.press_a()
        self.nav.press_b()  # Back
        self.assertEqual(self.nav.screen, "home")
        self.nav.press_a()  # next session
        self.assertEqual(self.nav.selected()["k"], "codex:t1")

    def test_focus_mode_led_ignores_review_only(self):
        review_only = dict(SUMMARY, sessions=[dict(SUMMARY["sessions"][1], att="review")])
        self.assertEqual(ui.led_color(review_only, True, focus=False), 0xFFB000)
        self.assertEqual(ui.led_color(review_only, True, focus=True), 0x00FF40)
        self.assertEqual(ui.led_color(SUMMARY, True, focus=True), 0xFFB000)  # approval still alerts


if __name__ == "__main__":
    unittest.main()
