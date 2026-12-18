import json
import os
import unittest

import ui

FACES_JSON = os.path.join(os.path.dirname(__file__), "..", "..", "..", "assets", "robot", "faces.json")
SCREEN_W, SCREEN_H = 240, 320


def nav_with(sessions, **extra):
    nav = ui.Nav()
    nav.set_summary(dict({"active": len(sessions), "attention": 0, "sessions": sessions}, **extra))
    return nav


def sess(k, s="idle", att=None, q=None):
    return {"k": k, "a": "claude-code", "p": k, "s": s, "t": "", "att": att, "why": "", "ago": 1, "q": q}


class FacesTest(unittest.TestCase):
    def test_copy_matches_assets_faces_json(self):
        with open(FACES_JSON) as f:
            data = json.load(f)
        self.assertEqual(sorted(ui.FACES), sorted(data["moods"]))
        for mood, face in data["moods"].items():
            mine = ui.FACES[mood]
            self.assertEqual(list(mine["pixels"]), face["pixels"], mood)
            self.assertEqual(mine["color"], int(face["color"][1:], 16), mood)
            self.assertEqual(mine["accent"], int(face["accent"][1:], 16), mood)
            self.assertEqual(mine["say"], face["say"], mood)
            self.assertIn(mood, ui.FACE_TEXT)

    def test_captions_fit_two_lines(self):
        for mood, face in ui.FACES.items():
            lines = ui._wrap(face["say"], ui.CAPTION_CHARS, 2)
            self.assertLessEqual(len(lines), 2, mood)
            self.assertTrue(all(len(l) <= ui.CAPTION_CHARS and "~" not in l for l in lines), mood)


class MoodTest(unittest.TestCase):
    def test_urgency_order(self):
        self.assertEqual(ui.mood_of(ui.Nav()), "offline")  # never polled yet
        busy = [sess("a", "working"), sess("b", "failed", "error"), sess("c", att="input"), sess("d", att="approval")]
        nav = nav_with(busy)
        self.assertEqual(ui.mood_of(nav), "alert")
        nav.set_pending("act_1", "Start claude")
        self.assertEqual(ui.mood_of(nav), "alert")
        self.assertEqual(ui.mood_of(nav_with(busy[:3])), "asking")
        self.assertEqual(ui.mood_of(nav_with([sess("a", q="q_1")])), "asking")
        self.assertEqual(ui.mood_of(nav_with(busy[:2])), "sad")
        self.assertEqual(ui.mood_of(nav_with(busy[:1])), "thinking")
        self.assertEqual(ui.mood_of(nav_with([sess("a", "starting")])), "thinking")
        self.assertEqual(ui.mood_of(nav_with([])), "sleepy")
        self.assertEqual(ui.mood_of(nav_with([sess("a", "completed")])), "happy")
        self.assertEqual(ui.mood_of(nav_with([sess("a", "completed", "review"), sess("b")])), "happy")
        self.assertEqual(ui.mood_of(nav_with([sess("a", "completed"), sess("b")])), "idle")
        self.assertEqual(ui.mood_of(nav_with([sess("a", "failed")])), "idle")  # error dismissed
        nav = nav_with(busy)
        nav.set_offline("timeout")
        self.assertEqual(ui.mood_of(nav), "offline")

    def test_reaction_after_answer_then_back(self):
        nav = nav_with([sess("a", "working")])
        nav.answered(200, {"ok": True})
        self.assertEqual((ui.mood_of(nav), nav.message), ("happy", "Answer sent."))
        self.assertFalse(nav.tick(1000))
        self.assertTrue(nav.tick(ui.REACT_MS))
        self.assertEqual(ui.mood_of(nav), "thinking")
        self.assertFalse(nav.tick(50))
        nav.answered(409, None)
        self.assertEqual(ui.mood_of(nav), "sad")


class BandTest(unittest.TestCase):
    def test_band_only_on_home_and_offline(self):
        nav = nav_with([sess("a", "working")])
        mood, caption = ui.band(nav)
        self.assertEqual(mood, "thinking")
        self.assertEqual(caption[0], ("thinking", ui.FACES["thinking"]["color"]))
        self.assertEqual([t for t, _ in caption[1:]], ["Agents at", "work."])
        nav.press_b()  # detail
        self.assertIsNone(ui.band(nav))
        nav.set_offline("timeout")
        self.assertEqual(ui.band(nav)[0], "offline")  # the offline screen keeps the robot
        nav.screen = "system"
        self.assertIsNone(ui.band(nav))
        nav = nav_with([])
        nav.set_pending("act_1", "Start claude")
        self.assertIsNone(ui.band(nav))  # the confirm screen is modal

    def test_controls_unchanged_with_band(self):
        nav = nav_with([sess("a", q="q_1"), sess("b", "working")])
        self.assertEqual(nav.press_b(), ("open", "q_1"))  # B on a question opens it
        nav = nav_with([sess("a"), sess("b")])
        nav.press_a()
        self.assertEqual(nav.selected()["k"], "b")
        nav.long_a()
        self.assertEqual(nav.selected()["k"], "a")

    def test_home_fits_below_band_when_long(self):
        nav = nav_with([sess("s%d" % i, "working") for i in range(12)])
        for _ in range(9):
            nav.press_a()
        nav.say("A toast")
        _, lines, _ = ui.render(nav)
        self.assertLessEqual(len(lines), ui.BODY_ROWS - ui.BAND_ROWS)
        self.assertTrue(any(t.startswith(">") for t, _ in lines))
        self.assertEqual(lines[-1], ("A toast", ui.ACCENT))

    def test_empty_home_says_no_sessions(self):
        _, lines, _ = ui.render(nav_with([]))
        self.assertIn(("  no active sessions", ui.DIM), lines)
        self.assertEqual(lines[-1][0], "> = System")


class RectsTest(unittest.TestCase):
    def test_every_mood_draws_inside_the_band(self):
        x, y = 8, 38
        for mood in ui.FACES:
            rects = ui.robot_rects(mood, x, y)
            lit = sum(row.count("#") + row.count("o") for row in ui.FACES[mood]["pixels"])
            self.assertEqual(len(rects), 14 + lit, mood)
            for rx, ry, w, h, color in rects:
                self.assertTrue(x <= rx and rx + w <= x + ui.ROBOT_W <= SCREEN_W, mood)
                self.assertTrue(y <= ry and ry + h <= y + ui.BAND_ROWS * 22 - 4, mood)
                self.assertTrue(0 <= color <= 0xFFFFFF)


if __name__ == "__main__":
    unittest.main()
