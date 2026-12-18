import unittest

import ui
from tests.test_ui import fits

SUMMARY = {
    "v": 1,
    "active": 1,
    "attention": 2,
    "indicator": "attention",
    "questions": 1,
    "sessions": [
        {"k": "codex:t1", "a": "codex", "p": "billing", "s": "completed", "t": "", "att": "review", "why": "Done", "ago": 9, "q": None},
        {"k": "claude-code:s1", "a": "claude-code", "p": "demo", "s": "waiting_for_input", "t": "", "att": "input", "why": "Question: Which framework?", "ago": 2, "q": "q_abc"},
    ],
}

VIEW = {
    "id": "q_abc",
    "sessionKey": "claude-code:s1",
    "agent": "claude-code",
    "project": "demo",
    "expiresInS": 55,
    "questions": [
        {"header": "Framework", "question": "Which framework?", "multiSelect": False, "allowOther": True,
         "options": [{"label": "React", "description": ""}, {"label": "Vue", "description": ""}]},
        {"header": "Extras", "question": "Which extras?", "multiSelect": True, "allowOther": True,
         "options": [{"label": "Tests", "description": ""}, {"label": "Lint", "description": ""}]},
    ],
}


class QuestionTest(unittest.TestCase):
    def setUp(self):
        self.nav = ui.Nav()
        self.nav.set_summary(SUMMARY)

    def open(self):
        self.assertEqual(self.nav.press_b(), ("open", "q_abc"))
        self.nav.open_question(VIEW)
        self.assertEqual(self.nav.screen, "question")

    def test_question_sessions_come_first(self):
        self.assertEqual(self.nav.selected()["k"], "claude-code:s1")
        _, lines, _ = ui.render(self.nav)
        self.assertEqual(lines[1][0], ">? demo        question")  # below the robot band

    def test_session_without_question_opens_detail(self):
        self.nav.press_a()
        self.assertIsNone(self.nav.press_b())
        self.assertEqual(self.nav.screen, "detail")

    def test_pick_confirm_and_hold_to_send(self):
        self.open()
        self.assertIsNone(self.nav.long_b())  # a hold never sends before the confirm screen
        self.nav.press_a()  # -> Vue
        self.assertIsNone(self.nav.press_b())
        self.assertEqual(self.nav.qi, 1)
        self.nav.press_b()  # Tests (multi-select: one option on the K10)
        self.assertTrue(self.nav.confirming)
        title, lines, hint = ui.render(self.nav)
        self.assertEqual(title, "SEND ANSWER?")
        self.assertEqual([t for t, _ in lines[1:3]], ["Framework: Vue", "Extras: Tests"])
        self.assertIn(("hold B  send", ui.YELLOW), lines)
        self.assertEqual(self.nav.long_b(), ("answer", "q_abc", [{"option": 1}, {"option": 0}]))
        self.nav.close_question(ui.answer_message(200, {"status": "answered", "duplicate": False}))
        self.assertEqual(self.nav.screen, "home")
        self.assertEqual(self.nav.message, "Answer sent.")

    def test_short_b_or_a_on_confirm_starts_over(self):
        self.open()
        self.nav.press_b()
        self.nav.press_b()
        self.assertTrue(self.nav.confirming)
        self.nav.press_b()
        self.assertFalse(self.nav.confirming)
        self.assertEqual((self.nav.qi, self.nav.picks), (0, []))
        self.nav.press_b()
        self.nav.press_b()
        self.nav.press_a()
        self.assertEqual((self.nav.confirming, self.nav.qi), (False, 0))

    def test_terminal_and_back_entries(self):
        self.open()
        entries = self.nav.question_entries()
        self.assertEqual([e[0] for e in entries], ["opt", "opt", "term", "back"])
        self.nav.long_a()  # up from the first entry wraps to Back
        self.assertEqual(self.nav.qcur, 3)
        self.nav.long_a()
        self.assertEqual(self.nav.press_b(), ("release", "q_abc"))
        self.nav.qcur = 3
        self.assertIsNone(self.nav.press_b())
        self.assertEqual(self.nav.screen, "home")
        self.assertIsNone(self.nav.question)

    def test_answer_from_detail_returns_to_detail(self):
        self.nav.select_key("claude-code:s1")
        self.assertEqual([e[0] for e in self.nav.detail_entries()], ["answer", "dismiss", "back"])
        self.assertEqual(self.nav.press_b(), ("open", "q_abc"))
        self.nav.open_question(VIEW)
        self.nav.qcur = 3
        self.nav.press_b()  # Back
        self.assertEqual(self.nav.screen, "detail")

    def test_closed_when_question_disappears(self):
        self.open()
        gone = dict(SUMMARY, sessions=[SUMMARY["sessions"][0], dict(SUMMARY["sessions"][1], q=None)])
        self.nav.set_summary(gone)
        self.assertEqual(self.nav.screen, "home")
        self.assertEqual(self.nav.message, "Question closed.")

    def test_render_fits_screen(self):
        self.open()
        title, lines, hint = ui.render(self.nav)
        self.assertEqual(title, "? Framework 1/2")
        self.assertTrue(fits((title, lines, hint)))
        self.assertEqual(lines[0][0], "Which framework?")
        self.assertEqual(lines[2], ("> 1. React", ui.SELECT))
        self.assertEqual(lines[4][0], "  3. Answer in terminal")
        long_view = dict(VIEW, questions=[dict(VIEW["questions"][0], question="word " * 40,
                                               options=[{"label": "option %d" % i} for i in range(9)])])
        self.nav.open_question(long_view)
        for _ in range(10):
            self.nav.press_a()
        rendered = ui.render(self.nav)
        self.assertTrue(fits(rendered))
        self.assertTrue(any(t.startswith("> 11. Back") for t, _ in rendered[1]))

    def test_answer_messages(self):
        self.assertEqual(ui.answer_message(200, {"duplicate": True}), "Already sent.")
        self.assertEqual(ui.answer_message(409, None), "Already answered or closed.")
        self.assertEqual(ui.answer_message(404, None), "Question closed.")
        self.assertEqual(ui.answer_message(500, None), "Send failed (HTTP 500)")


if __name__ == "__main__":
    unittest.main()
