"""Layout invariants for every screen (ADR-024): what the K10 firmware and the touch rules need."""

import os
import sys
import unittest

import ui
import view

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import preview  # noqa: E402

STRIP = 2  # draw_text clears font_size + 2 px


def frames():
    for name, _, nav, ctx in preview.scenarios():
        yield name, nav, ctx, view.frame(nav, ctx)


def overlap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


class LayoutTest(unittest.TestCase):
    def test_every_scenario_renders_inside_the_screen(self):
        names = set()
        for name, nav, ctx, (sid, regions, _) in frames():
            names.add(sid)
            for rname, x, y, w, h, bg, ops in regions:
                self.assertTrue(0 <= x and x + w <= view.W and 0 <= y and y + h <= view.H, (name, rname))
                for op in ops:
                    if op[0] == "r":
                        _, rx, ry, rw, rh, _ = op
                        self.assertTrue(x <= rx and rx + rw <= x + w and y <= ry and ry + rh <= y + h, (name, rname, op))
                    else:
                        _, tx, ty, size, _, text = op
                        self.assertIn(size, (view.SMALL, view.BIG))
                        self.assertTrue(x <= tx < x + w and y <= ty and ty + size + STRIP <= y + h, (name, rname, op))
                        self.assertLessEqual(tx + view.est_w(text, size), view.W, (name, op))  # no firmware wrap
        self.assertEqual(names, {"home", "question", "send", "confirm", "session", "system", "voice"})

    def test_text_strips_never_erase_earlier_drawing(self):
        """draw_text clears [x, 240) x [y, y+size+2). main.py paints regions in order and a region's
        texts first: a text must not clear an earlier region or an earlier text of its region."""
        for name, nav, ctx, (_, regions, _) in frames():
            for j, (rname, x, y, w, h, bg, ops) in enumerate(regions):
                texts = [op for op in ops if op[0] == "t"]
                for k, (_, tx, ty, size, _, text) in enumerate(texts):
                    strip = (tx, ty, view.W - tx, size + STRIP)
                    for other in regions[:j]:
                        self.assertFalse(overlap(strip, other[1:5]), (name, rname, text, other[0]))
                    for _, px, py, psize, _, ptext in texts[:k]:
                        glyphs = (px, py, view.est_w(ptext, psize), psize)
                        self.assertFalse(overlap(strip, glyphs), (name, rname, text, ptext))

    def test_touch_targets_follow_the_rules(self):
        for name, nav, ctx, (_, _, targets) in frames():
            self.assertLessEqual(len(targets), 3, name)
            for i, (x, y, w, h, tap, hold) in enumerate(targets):
                self.assertGreaterEqual(min(w, h), 60, name)
                self.assertTrue(x >= 6 and y >= 6 and x + w <= view.W - 6 and y + h <= view.H - 6, name)
                self.assertIn(tap, ("a", "b"))  # every target is a key action: nothing touch-only
                self.assertIn(hold, (None, "a_long", "b_long"))
                for other in targets[i + 1 :]:
                    gap = (x - 4, y - 4, w + 8, h + 8)
                    self.assertFalse(overlap(gap, other[:4]), name)

    def test_every_screen_has_a_way_out_on_a(self):
        for name, nav, ctx, _ in frames():
            (a_label, _), _ = nav.keys()
            self.assertTrue(a_label, name)

    def test_hold_screens_show_progress_only_while_held(self):
        nav = ui.Nav()
        nav.set_summary({"sessions": [], "actions": [{"id": "x", "preview": "Start"}]})
        nav.press_b()
        def bar(ctx):
            key_b = [r for r in view.frame(nav, ctx)[1] if r[0] == "key_b"][0]
            return [op for op in key_b[6] if op[0] == "r" and op[2] == view.KEY_Y + view.KEY_H - 7]
        self.assertEqual(len(bar({})), 1)  # the empty track
        self.assertEqual(len(bar({"down": "b", "hold": 0.5})), 2)  # track + fill
        self.assertEqual(bar({"down": "b", "hold": 0.5})[1][3], (view.KEY_W - 16) // 2)

    def test_ops_budget(self):
        for name, nav, ctx, (_, regions, _) in frames():
            self.assertLessEqual(sum(len(r[6]) for r in regions), 450, name)


class KeysTest(unittest.TestCase):
    def test_short_press_and_hold_fire_once(self):
        k = ui.Keys()
        k.press("a", 0)
        self.assertIsNone(k.poll(100))
        self.assertEqual(k.release("a", 150), "a")
        k.press("b", 1000)
        self.assertEqual(k.held(1400), ("b", 0.5))
        self.assertEqual(k.poll(1000 + ui.HOLD_MS), "b_long")  # fires while still down
        self.assertIsNone(k.poll(3000))
        self.assertIsNone(k.release("b", 3000))  # and the release is swallowed
        self.assertEqual(k.held(3000), (None, 0))

    def test_chord_tap_talks_and_hold_toggles_touch(self):
        k = ui.Keys()
        k.press("a", 0)
        k.press("b", 60)
        self.assertIsNone(k.release("a", 300))
        self.assertEqual(k.release("b", 320), "ab")
        k.press("b", 1000)
        k.press("a", 1050)
        self.assertIsNone(k.poll(1050 + ui.HOLD_MS))  # no single-key hold inside a chord
        self.assertEqual(k.poll(1050 + ui.CHORD_HOLD_MS), "ab_long")
        self.assertIsNone(k.release("a", 3000))
        self.assertIsNone(k.release("b", 3000))

    def test_a_held_key_does_not_start_a_chord(self):
        k = ui.Keys()
        k.press("a", 0)
        self.assertEqual(k.poll(ui.HOLD_MS), "a_long")
        k.press("b", 900)
        self.assertEqual(k.release("b", 950), "b")
        self.assertIsNone(k.release("a", 1000))

    def test_wraparound_diff(self):
        k = ui.Keys(diff=lambda a, b: (a - b) % 1000)
        k.press("a", 990)
        self.assertEqual(k.release("a", 40), "a")


class TouchTest(unittest.TestCase):
    TARGETS = [(8, 252, 108, 60, "a", "a_long"), (124, 252, 108, 60, "b", "b_long"), (8, 138, 224, 70, "b", None)]

    def test_tap_and_hold(self):
        t = ui.Touch()
        self.assertIsNone(t.update((50, 280), 0, self.TARGETS))
        self.assertEqual(t.update(None, 120, self.TARGETS), "a")
        self.assertIsNone(t.update((150, 280), 1000, self.TARGETS))
        self.assertEqual(t.held(1600), ("b", 0.5))
        self.assertEqual(t.update((152, 281), 1000 + ui.TOUCH_HOLD_MS, self.TARGETS), "b_long")
        self.assertIsNone(t.update(None, 2500, self.TARGETS))  # no tap after the hold

    def test_noise_drift_outside_and_debounce(self):
        t = ui.Touch()
        t.update((50, 280), 0, self.TARGETS)
        self.assertIsNone(t.update(None, 10, self.TARGETS))  # too short
        t.update((50, 280), 500, self.TARGETS)
        t.update((50, 200), 550, self.TARGETS)  # dragged off the key
        self.assertIsNone(t.update(None, 600, self.TARGETS))
        self.assertIsNone(t.update((120, 20), 1000, self.TARGETS))  # top bar: no target
        self.assertIsNone(t.update(None, 1100, self.TARGETS))
        t.update((50, 280), 1200, self.TARGETS)  # within the debounce after the last lift
        self.assertIsNone(t.update(None, 1300, self.TARGETS))
        t.update((100, 160), 2000, self.TARGETS)  # the card: tap only
        self.assertIsNone(t.update((100, 160), 2000 + 5000, self.TARGETS))
        self.assertEqual(t.update(None, 7100, self.TARGETS), "b")


class TouchLockTest(unittest.TestCase):
    """Pocket/carabiner safety (ADR-024): touch starts locked; A+B hold unlocks; idle relocks."""

    def setUp(self):
        self.nav = ui.Nav()
        self.nav.set_summary({"sessions": []})

    def test_without_a_panel_the_combo_only_explains(self):
        self.nav.handle("ab_long")
        self.assertFalse(self.nav.touch_on)
        self.assertEqual(self.nav.message, "No touchscreen here.")

    def test_unlock_and_idle_relock(self):
        self.nav.has_touch = True
        self.nav.handle("ab_long")
        self.assertTrue(self.nav.touch_on)
        self.assertFalse(self.nav.tick(ui.TOUCH_IDLE_MS - 1000))
        self.nav.touched()
        self.assertFalse(self.nav.tick(ui.TOUCH_IDLE_MS - 1000))
        self.assertTrue(self.nav.tick(1000))
        self.assertFalse(self.nav.touch_on)
        self.nav.handle("ab_long")
        self.nav.handle("ab_long")
        self.assertFalse(self.nav.touch_on)

    def test_talk_needs_voice_and_server(self):
        self.assertIsNone(self.nav.handle("ab"))
        self.assertEqual(self.nav.message, "Voice is not set up.")
        self.nav.has_voice = True
        self.assertEqual(self.nav.handle("ab"), ("talk",))
        self.assertEqual(view.frame(self.nav)[0], "voice")
        self.nav.voice_heard("status")
        self.nav.say("All quiet.")
        self.assertEqual(self.nav.voice["state"], "speaking")
        self.assertTrue(self.nav.tick(ui.SPEAK_MS))
        self.assertIsNone(self.nav.voice)
        self.nav.set_offline("x")
        self.assertIsNone(self.nav.handle("ab"))


if __name__ == "__main__":
    unittest.main()


class FakeScreen:
    def __init__(self):
        self.calls = []

    def draw_rect(self, x, y, w, h, bcolor, fcolor):
        self.calls.append(("rect", x, y, w, h))

    def draw_text(self, text, x, y, font_size, color):
        self.calls.append(("text", text, x, y))

    def show_draw(self):
        self.calls.append(("flush",))


class PainterTest(unittest.TestCase):
    def setUp(self):
        self.nav = ui.Nav()
        self.nav.set_summary({"sessions": [{"k": "c:1", "a": "claude-code", "p": "web", "s": "idle", "t": "", "att": None, "why": "", "ago": 1}]})
        self.scr = FakeScreen()
        self.p = view.Painter(self.scr)

    def paint(self, t=1000, **ctx):
        self.scr.calls = []
        ctx["t"] = t
        self.p.paint(view.frame(self.nav, ctx))
        return self.scr.calls

    def test_first_frame_full_then_nothing_when_unchanged(self):
        calls = self.paint()
        self.assertEqual(calls[0], ("rect", 0, 0, view.W, view.H))
        self.assertEqual(calls[-1], ("flush",))
        self.assertEqual(calls.count(("flush",)), 1)
        self.assertEqual(self.paint(), [])  # same state: no drawing, no flush

    def test_blink_repaints_only_the_face(self):
        self.paint(1000)
        calls = self.paint(ui.BLINK_EVERY_MS + 10)
        fx, fy, fw, fh = view.face_box(view.ROBOT_X, view.ROBOT_Y)
        rects = [c for c in calls if c[0] == "rect"]
        self.assertEqual(rects[0], ("rect", fx, fy, fw, fh))
        for _, x, y, w, h in rects:
            self.assertTrue(fx <= x and x + w <= fx + fw and fy <= y and y + h <= fy + fh)
        self.assertFalse([c for c in calls if c[0] == "text"])

    def test_pressing_a_repaints_key_a_and_the_damaged_key_b(self):
        self.paint()
        calls = self.paint(down="a")
        texts = [c[1] for c in calls if c[0] == "text"]
        self.assertIn("next", texts)
        self.assertIn("open", texts)  # key_b sits in key_a's text strip, so it is redrawn after
        self.assertNotIn("VibeOS", texts)

    def test_screen_change_repaints_everything(self):
        self.paint()
        self.nav.press_a()  # to the system row
        self.nav.press_b()  # system screen
        calls = self.paint()
        self.assertEqual(calls[0], ("rect", 0, 0, view.W, view.H))
