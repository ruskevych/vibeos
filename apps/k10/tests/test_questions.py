import unittest

import ui

SUMMARY = {
    "v": 1,
    "active": 1,
    "attention": 1,
    "indicator": "attention",
    "questions": 1,
    "sessions": [
        {"k": "claude-code:s1", "a": "claude-code", "p": "demo", "s": "waiting_for_input", "t": "", "att": "input", "why": "Question: Which framework?", "ago": 2, "q": "q_abc"},
        {"k": "codex:t1", "a": "codex", "p": "billing", "s": "completed", "t": "", "att": "review", "why": "Done", "ago": 9, "q": None},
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
        self.nav.press_b()  # overview -> attention
        self.assertEqual(self.nav.screen, "attention")

    def open(self):
        self.assertEqual(self.nav.press_b(), ("open", "q_abc"))
        self.nav.open_question(VIEW)
        self.assertEqual(self.nav.screen, "question")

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
        title, lines = ui.render(self.nav)
        self.assertEqual(title, "CONFIRM")
        self.assertEqual([t for t, _ in lines[1:3]], ["> Vue", "> Tests"])
        self.assertEqual(self.nav.long_b(), ("answer", "q_abc", [{"option": 1}, {"option": 0}]))
        self.nav.close_question(ui.answer_message(200, {"status": "answered", "duplicate": False}))
        self.assertEqual(self.nav.screen, "attention")
        self.assertEqual(self.nav.message, "Answer sent.")

    def test_short_b_on_confirm_starts_over(self):
        self.open()
        self.nav.press_b()
        self.nav.press_b()
        self.assertTrue(self.nav.confirming)
        self.nav.press_b()
        self.assertFalse(self.nav.confirming)
        self.assertEqual((self.nav.qi, self.nav.picks), (0, []))

    def test_terminal_and_back_entries(self):
        self.open()
        entries = self.nav.question_entries()
        self.assertEqual([e[0] for e in entries], ["opt", "opt", "term", "back"])
        self.nav.qcur = 2
        self.assertEqual(self.nav.press_b(), ("release", "q_abc"))
        self.nav.qcur = 3
        self.assertIsNone(self.nav.press_b())
        self.assertEqual(self.nav.screen, "attention")
        self.assertIsNone(self.nav.question)

    def test_closed_when_question_disappears(self):
        self.open()
        gone = dict(SUMMARY, sessions=[dict(SUMMARY["sessions"][0], q=None)])
        self.nav.set_summary(gone)
        self.assertEqual(self.nav.screen, "attention")
        self.assertEqual(self.nav.message, "Question closed.")

    def test_render_fits_screen(self):
        self.open()
        title, lines = ui.render(self.nav)
        self.assertTrue(title.startswith("Q1/2 Framework"))
        self.assertLessEqual(len(lines), 8)
        self.assertTrue(all(len(t) <= ui.MAX_CHARS for t, _ in lines))
        self.assertEqual(lines[2][0], ">React")
        self.nav.long_a()  # no-op on the question screen
        self.assertEqual(self.nav.screen, "question")

    def test_answer_messages(self):
        self.assertEqual(ui.answer_message(200, {"duplicate": True}), "Already sent.")
        self.assertEqual(ui.answer_message(409, None), "Already answered or closed.")
        self.assertEqual(ui.answer_message(404, None), "Question closed.")
        self.assertEqual(ui.answer_message(500, None), "Send failed (HTTP 500)")

    def test_list_marks_questions(self):
        _, lines = ui.render(self.nav)
        self.assertIn("demo ask", lines[0][0])


if __name__ == "__main__":
    unittest.main()
