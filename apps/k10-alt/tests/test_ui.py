import copy
import unittest

import ui
from tools.preview import ACTION, BUSY, EMPTY, QUESTION, WORKING, extras, nav_for, scenarios


def all_screens():
    return scenarios() + list(extras())


def hold(nav, key="b"):
    keys = ui.Keys()
    keys.edge(nav, key, True)
    for _ in range(10):
        intent = keys.tick(nav, 80)
    keys.edge(nav, key, False)
    return intent


class Safety(unittest.TestCase):
    def test_only_new_b_hold_sends_once_and_shows_progress(self):
        expected = {"confirm": ("confirm", "act1"), "cancel": ("cancel", "act1"),
                    "question-send": ("answer", "q1", [{"option": 0}]),
                    "terminal": ("release", "q1"), "session": ("dismiss", "codex:2"),
                    "voice-upload": ("upload",)}
        for name, nav, _ in all_screens():
            with self.subTest(name=name):
                keys = ui.Keys()
                self.assertIsNone(keys.edge(nav, "b", True))
                for i in range(1, 10):
                    self.assertIsNone(keys.tick(nav, 80))
                    self.assertEqual(keys.progress(nav), i if name in expected else 0)
                self.assertIsNone(keys.tick(nav, 79))
                self.assertEqual(keys.tick(nav, 1), expected.get(name))
                self.assertIsNone(keys.tick(nav, 800))
                self.assertIsNone(keys.edge(nav, "b", False))

    def test_taps_chords_motion_and_short_holds_never_post(self):
        for name, nav, _ in all_screens():
            for sequence in ("a", "b", "ab", "ba"):
                for ticks in (0, 9):
                    clone = copy.deepcopy(nav)
                    keys = ui.Keys()
                    for key in sequence:
                        self.assertIsNone(keys.edge(clone, key, True))
                    for _ in range(ticks):
                        self.assertIsNone(keys.tick(clone, 80))
                    for key in sequence:
                        result = keys.edge(clone, key, False)
                        if result:
                            self.assertIn(result[0], ("poll", "open", "record"), name)
                    self.assertIsInstance(clone.shake(), bool)
            self.assertIsNone(hold(nav, "a"))
            self.assertEqual(nav.screen, "home", name)

    def test_chord_near_threshold_and_stalled_loop(self):
        n = nav_for(ACTION)
        n.tap("b")
        k = ui.Keys()
        k.edge(n, "b", True)
        self.assertIsNone(k.tick(n, 10000))
        self.assertEqual(k.progress(n), 1)
        for _ in range(8):
            k.tick(n, 80)
        k.edge(n, "a", True)
        self.assertIsNone(k.tick(n, 80))
        self.assertIsNone(k.edge(n, "a", False))
        self.assertIsNone(k.edge(n, "b", False))
        self.assertEqual(n.screen, "confirm")

    def test_spoken_yes_can_only_open_review(self):
        n = nav_for(BUSY)
        self.assertEqual(n.tap("ab"), ("record",))
        n.stage = "recorded"
        self.assertEqual(hold(n), ("upload",))
        self.assertIsNone(n.voice_result({"transcript": "yes", "deviceAction": {
            "type": "confirm_action", "actionId": "act1", "preview": "Send?"}}))
        self.assertEqual(n.screen, "confirm")
        self.assertIsNone(n.tap("ab"))
        self.assertIsNone(n.tap("b"))
        self.assertEqual(hold(n), ("confirm", "act1"))

    def test_expired_or_replaced_request_cannot_send(self):
        n = nav_for(ACTION)
        n.tap("b")
        n.tick(104000)
        self.assertIsNone(hold(n))
        n.tap("b")
        n.update(dict(ACTION, actions=[dict(ACTION["actions"][0], preview="Changed")]))
        self.assertEqual(n.screen, "home")
        n.ask(QUESTION)
        n.tap("b")
        n.update(EMPTY)
        self.assertIsNone(hold(n))

    def test_multistep_review_requires_all_pages_and_can_edit(self):
        n = nav_for(BUSY)
        n.ask(dict(QUESTION, questions=QUESTION["questions"] * 5))
        for _ in range(5):
            n.tap("b")
        self.assertTrue(n.more())
        self.assertIsNone(hold(n))
        n.tap("b")
        n.tap("a")
        self.assertEqual(n.screen, "question")
        n.tap("a")
        n.tap("b")
        n.tap("b")
        self.assertEqual(hold(n), ("answer", "q1", [{"option": 0}] * 4 + [{"option": 1}]))

    def test_question_and_session_stay_distinct(self):
        n = nav_for(BUSY)
        self.assertEqual(n.needed, 3)
        self.assertEqual(n.tap("b"), ("open", "q1"))
        n.tap("a")
        n.tap("b")
        n.update(ACTION)
        self.assertEqual(n.item()["k"], "codex:2")
        self.assertFalse(n.shake())
        n.tap("a")
        self.assertTrue(n.shake())
        self.assertEqual(n.track[n.index], ("action", "act1"))
        n.offline("wifi")
        self.assertEqual(n.tap("a"), ("poll",))
        n.tap("b")
        self.assertEqual(n.screen, "system")

    def test_system_and_alerts(self):
        n = nav_for(EMPTY)
        n.tap("b")
        n.tap("b")
        self.assertTrue(n.muted)
        self.assertFalse(n.update(BUSY))
        n.tap("b")
        self.assertTrue(n.update(ACTION))
        self.assertFalse(n.update(ACTION))
        self.assertEqual(ui.lights(n), (ui.BLUE, ui.GOLD, ui.AMBER))
        n.tap("a")
        n.tap("b")
        self.assertTrue(n.focus)
        n.update(dict(EMPTY, sessions=[BUSY["sessions"][-1]]))
        self.assertEqual(ui.lights(n), (0, 0, 0))
        n.offline("timeout")
        self.assertEqual(ui.lights(n), (ui.VIOLET,) * 3)

    def test_mood_priority_and_reaction(self):
        self.assertEqual(ui.mood(nav_for(EMPTY)), "sleepy")
        self.assertEqual(ui.mood(nav_for(WORKING)), "thinking")
        n = nav_for(BUSY)
        self.assertEqual(ui.mood(n), "alert")
        n.update(dict(BUSY, sessions=BUSY["sessions"][:1]))
        self.assertEqual(ui.mood(n), "asking")
        n.home("Done", "happy")
        self.assertEqual(ui.mood(n), "happy")
        n.tick(3000)
        self.assertEqual(ui.mood(n), "asking")
        n.offline("wifi")
        self.assertEqual(ui.mood(n), "offline")
