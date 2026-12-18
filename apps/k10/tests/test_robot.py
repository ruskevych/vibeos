import json
import os
import unittest

import faces
import ui
import view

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
        self.assertEqual(sorted(faces.FACES), sorted(data["moods"]))
        for mood, face in data["moods"].items():
            mine = faces.FACES[mood]
            self.assertEqual(list(mine["pixels"]), face["pixels"], mood)
            self.assertEqual(mine["color"], int(face["color"][1:], 16), mood)
            self.assertEqual(mine["accent"], int(face["accent"][1:], 16), mood)
            self.assertEqual(mine["say"], face["say"], mood)

    def test_mood_lines_fit_the_bubble(self):
        width = view.chars(view.BUBBLE_TEXT_W)
        navs = [nav_with([sess("a", "working"), sess("b", "working")]), nav_with([sess("a", att="approval")]),
                nav_with([sess("a", q="q1")]), nav_with([sess("a", att="input")]), nav_with([]),
                nav_with([sess("a", "failed", "error")]), nav_with([sess("a", "completed")]), ui.Nav()]
        for nav in navs:
            mood = ui.mood_of(nav)
            lines = ui.wrap(ui.mood_line(nav, mood), width, 3)
            self.assertTrue(lines and "~" not in lines[-1], (mood, lines))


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



class RobotViewTest(unittest.TestCase):
    def regions(self, nav, t=0):
        return {r[0]: r for r in view.frame(nav, {"t": t})[1]}

    def test_robot_on_home_and_voice_icon_elsewhere(self):
        nav = nav_with([sess("a", "working")])
        self.assertTrue({"head", "face", "lamp", "bubble"} <= set(self.regions(nav)))
        nav.press_b()  # session screen: only the mini robot in the top bar
        self.assertNotIn("head", self.regions(nav))
        nav.set_offline("timeout")
        nav.screen = "home"
        self.assertIn("head", self.regions(nav))  # the offline home keeps the robot
        bubble = [op[5] for op in self.regions(nav)["bubble"][6] if op[0] == "t"]
        self.assertEqual(bubble[:2], ["vibo", "offline"])

    def test_every_mood_draws_inside_its_regions(self):
        for mood in faces.FACES:
            if mood == "blink":
                continue
            for name, x, y, w, h, bg, ops in view.robot_regions(mood, view.ROBOT_X, view.ROBOT_Y, ui.anim(mood, 0)):
                for op in ops:
                    _, rx, ry, rw, rh, color = op
                    self.assertTrue(x <= rx and rx + rw <= x + w and y <= ry and ry + rh <= y + h, (mood, name, op))
                    self.assertTrue(0 <= color <= 0xFFFFFF)

    def test_blink_and_lamp_redraw_only_their_regions(self):
        nav = nav_with([sess("a")])  # idle: blinks
        self.assertEqual(ui.mood_of(nav), "idle")
        a, b = self.regions(nav, 1000), self.regions(nav, ui.BLINK_EVERY_MS + 10)
        self.assertEqual([n for n in a if a[n] != b[n]], ["face"])
        nav = nav_with([sess("a", "working")])  # thinking: lamp blinks, eyes look around
        a, b = self.regions(nav, 0), self.regions(nav, ui.LAMP_HALF_MS["thinking"])
        self.assertEqual([n for n in a if a[n] != b[n]], ["lamp"])
        a, b = self.regions(nav, 0), self.regions(nav, ui.LOOK_MS)
        self.assertIn("face", [n for n in a if a[n] != b[n]])

    def test_idle_blinks_at_varied_intervals(self):
        """VOS-065: about one blink per BLINK_EVERY_MS, but not on a metronome."""
        starts, prev = [], None
        for t in range(0, 60000, 10):
            face = ui.anim("idle", t)[0]
            if face == "blink" and prev != "blink":
                starts.append(t)
            prev = face
        gaps = [b - a for a, b in zip(starts, starts[1:])]
        self.assertLessEqual(abs(len(starts) - 60000 / ui.BLINK_EVERY_MS), 1)
        self.assertGreater(len(set(gaps)), 2)
        self.assertGreaterEqual(min(gaps), 2000)  # never a nervous double blink

    def test_thinking_eyes_pass_through_the_middle(self):
        looks = [ui.anim("thinking", t)[1] for t in range(0, 2 * ui.LOOK_MS, 10)]
        steps = [b for a, b in zip(looks, looks[1:]) if a != b]
        self.assertEqual(steps, [0, 1, 0])  # from -1: middle, right, middle (then -1 again)
        self.assertEqual(ui.anim("thinking", 2 * ui.LOOK_MS)[1], -1)

    def test_anim_frames_are_throttled(self):
        for mood in faces.FACES:
            changes = 0
            prev = ui.anim(mood, 0)
            for t in range(0, 10000, 10):
                cur = ui.anim(mood, t)
                changes += cur != prev
                prev = cur
            self.assertLessEqual(changes, 40, mood)  # <= 4 robot frames per second


if __name__ == "__main__":
    unittest.main()
