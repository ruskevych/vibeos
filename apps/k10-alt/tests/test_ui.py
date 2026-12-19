import copy
import unittest

import ui
import view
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
                    "session-dismiss": ("dismiss", "demo:8"), "session-next-send": ("confirm", "act8"),
                    "session-dismiss-tap": ("dismiss", "demo:8"),
                    "session-review": ("dismiss", "claude-code:4"), "session-error": ("dismiss", "demo:4"),
                    "session-input": ("dismiss", "claude-code:1"),
                    "voice-upload": ("upload",), "talk-send": ("confirm", "act9"),
                    "permit-allow-hold": ("allow", "p_7a1c"), "permit-allow-tap": ("allow", "p_7a1c"),
                    "permit-deny": ("deny", "p_7a1c")}
        for name, nav, _ in all_screens():
            with self.subTest(name=name):
                keys = ui.Keys()
                self.assertIsNone(keys.edge(nav, "b", True))
                if nav.talk_button():
                    # ADR-041: B on Talk is the talk hold. It records at 1.5 s and never decides.
                    self.assertNotIn(name, expected)
                    key, busy = nav.item()["k"], nav.item().get("s") in ui.BUSY
                    for i in range(1, 19):
                        self.assertIsNone(keys.tick(nav, 80))
                        self.assertEqual(keys.progress(nav), min(10, 80 * i // 150))
                    # A busy session is refused exactly as with A+B; nothing records.
                    self.assertEqual(keys.tick(nav, 80), None if busy else ("record", key))
                    self.assertIsNone(keys.tick(nav, 800))
                    self.assertIsNone(keys.edge(nav, "b", False))
                    continue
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
                        result = keys.edge(clone, key, True)
                        if result:  # Push-to-talk on Home only records; uploading needs a hold.
                            self.assertEqual((result, key), (("record",), sequence[1]), name)
                            self.assertTrue(nav.can_listen(), name)
                    for _ in range(ticks):
                        self.assertIsNone(keys.tick(clone, 80))
                    for key in sequence:
                        result = keys.edge(clone, key, False)
                        if result:
                            # "next" only asks for a proposal and "permit" only fetches a call to
                            # review; sending still needs a B hold.
                            self.assertIn(result[0], ("poll", "open", "record", "next", "permit"), name)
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
        self.assertTrue(n.can_listen())
        self.assertEqual(n.listen(), ("record",))
        n.recorded(2000)
        self.assertEqual(hold(n), ("upload",))
        self.assertIsNone(n.voice_result({"transcript": "yes", "deviceAction": {
            "type": "confirm_action", "actionId": "act1", "preview": "Send?"}}))
        self.assertEqual(n.screen, "confirm")
        self.assertIsNone(n.tap("ab"))
        self.assertIsNone(n.tap("b"))
        self.assertEqual(hold(n), ("confirm", "act1"))

    def test_home_push_to_talk_records_only_while_both_keys_are_down(self):
        n = nav_for(BUSY)
        keys = ui.Keys()
        self.assertIsNone(keys.edge(n, "b", True))
        self.assertEqual(keys.edge(n, "a", True), ("record",))  # Starts the moment both are down.
        self.assertEqual((n.screen, n.stage), ("voice", "listening"))
        self.assertEqual(ui.lights(n), (ui.RED,) * 3)
        self.assertIsNone(keys.tick(n, 5000))
        self.assertIsNone(keys.edge(n, "a", False))  # Letting go stops the recording, nothing more.
        self.assertIsNone(keys.edge(n, "b", False))
        n.recorded(ui.MIN_CLIP_MS - 1)  # A tap or a squeeze: too short, back Home, nothing uploads.
        self.assertEqual((n.screen, n.stage, n.message), ("home", "", "Too short. Hold A+B while you speak."))
        self.assertIsNone(n.hold_label() or None)
        n.listen()
        n.recorded(ui.MIN_CLIP_MS)
        self.assertEqual((n.stage, n.hold_label()), ("recorded", "Upload"))
        # Without voice, offline, or anywhere but Home the chord does not record at once.
        for n in (ui.Nav(False), nav_for(BUSY)):
            n.update(BUSY)
            if n.has_voice:
                n.offline("down")
            keys = ui.Keys()
            keys.edge(n, "a", True)
            self.assertIsNone(keys.edge(n, "b", True))
        n = nav_for(dict(EMPTY, active=1, sessions=[
            {"k": "claude-code:s1", "a": "claude-code", "p": "vibeos", "s": "completed", "t": "x",
             "att": None, "why": "", "ago": 30}]))
        n.tap("b")
        keys = ui.Keys()
        keys.edge(n, "a", True)
        self.assertIsNone(keys.edge(n, "b", True))  # Details keeps its 1.5 s talk hold (ADR-030).
        self.assertEqual(n.screen, "session")

    def test_dictated_prompt_too_short_is_dropped(self):
        n = nav_for(dict(EMPTY, active=1, sessions=[
            {"k": "claude-code:s1", "a": "claude-code", "p": "vibeos", "s": "completed", "t": "x",
             "att": None, "why": "", "ago": 30}]))
        n.tap("b")
        self.assertEqual(n.dictate(), ("record", "claude-code:s1"))
        n.recorded(200)
        self.assertEqual((n.screen, n.target_key), ("home", ""))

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

    def test_hold_a_and_b_on_details_dictates_to_that_session(self):
        done = dict(EMPTY, active=1, sessions=[
            {"k": "claude-code:s1", "a": "claude-code", "p": "vibeos", "s": "completed", "t": "x",
             "att": None, "why": "", "ago": 30}])

        def details(voice=True, summary=done):
            n = ui.Nav(voice)
            n.update(summary)
            n.tap("b")
            self.assertEqual(n.screen, "session")
            return n

        def chord(n, ms, first=0):
            keys = ui.Keys()
            keys.edge(n, "a", True)
            keys.tick(n, first)  # A alone first: the talk hold starts only with both keys.
            keys.edge(n, "b", True)
            got = None
            for _ in range(ms // 80):
                got = keys.tick(n, 80) or got
            return keys, got

        n = details()
        keys, got = chord(n, 1440, first=600)
        self.assertIsNone(got)
        self.assertTrue(keys.talking(n))
        self.assertEqual(ui.lights(n, keys.talking(n)), (ui.BLUE,) * 3)
        self.assertEqual(keys.progress(n), 9)  # The bar fills over 1.5 s.
        self.assertIsNone(keys.edge(n, "a", False))  # Let go early: nothing records.
        self.assertIsNone(keys.edge(n, "b", False))
        self.assertEqual(n.screen, "session")

        n = details()
        keys, got = chord(n, 1520)
        self.assertEqual(got, ("record", "claude-code:s1"))
        self.assertEqual((n.screen, n.stage, n.target), ("voice", "listening", "vibeos"))
        self.assertFalse(keys.talking(n))
        self.assertEqual(ui.lights(n), (ui.RED,) * 3)  # The microphone is on.
        self.assertIsNone(keys.edge(n, "a", False))
        self.assertIsNone(keys.edge(n, "b", False))
        # The server's reply is only a proposal: sending needs the usual confirm hold.
        n.voice_result({"deviceAction": {"type": "confirm_action", "actionId": "act9",
                                         "preview": 'Send to Claude (vibeos): "add tests"'}})
        self.assertEqual((n.screen, n.target, n.target_key), ("confirm", "vibeos", "claude-code:s1"))
        self.assertEqual(n.rows, [("body", "add tests")])  # The title names the session.
        self.assertEqual(n.labels(), ("Switch", "Send"))
        confirm = copy.deepcopy(n)
        self.assertEqual(hold(n), ("confirm", "act9"))
        # The same hold on the confirm screen records again and discards the older prompt.
        n = copy.deepcopy(confirm)
        keys, got = chord(n, 1520)
        self.assertEqual(got, ("rerecord", "act9", "claude-code:s1"))
        self.assertEqual((n.screen, n.stage, n.target), ("voice", "listening", "vibeos"))
        n = copy.deepcopy(confirm)
        n.tap("a")
        self.assertEqual(n.labels(), ("Switch", "Discard"))
        self.assertEqual(hold(n), ("cancel", "act9"))
        # A slow redraw counts in real time, but cannot skip past the bar.
        n = details()
        keys = ui.Keys()
        keys.edge(n, "a", True)
        keys.edge(n, "b", True)
        self.assertIsNone(keys.tick(n, 5000))
        self.assertEqual(keys.progress(n), 1)

        busy = dict(done, sessions=[dict(done["sessions"][0], s="working")])
        n = details(summary=busy)
        self.assertIsNone(chord(n, 1520)[1])
        self.assertEqual((n.screen, n.message), ("home", "vibeos is busy. Try when done."))
        n = details(voice=False)
        self.assertIsNone(chord(n, 1520)[1])
        self.assertEqual(n.screen, "session")

    def test_late_b_after_leaving_details_cannot_record_a_home_command(self):
        for att in ("review", None):
            for delay in (799, 800):
                with self.subTest(att=att, delay=delay):
                    n = ui.Nav(True)
                    n.update(dict(EMPTY, sessions=[{"k": "claude-code:s1", "p": "web",
                                                  "s": "completed", "att": att}]))
                    n.tap("b")
                    self.assertEqual(n.highlight, "Dismiss" if att else "Talk")
                    keys = ui.Keys()
                    keys.edge(n, "a", True)
                    for _ in range(9):
                        keys.tick(n, 80)
                    keys.tick(n, delay - 720)
                    self.assertIsNone(keys.edge(n, "b", True))
                    for _ in range(14):
                        self.assertIsNone(keys.tick(n, 100))
                    intent = keys.tick(n, 100)
                    if delay < ui.HOLD_MS:
                        self.assertEqual(intent, ("record", "claude-code:s1"))
                    else:
                        self.assertIsNone(intent)
                        self.assertEqual((n.screen, n.stage), ("home", ""))
                        self.assertIsNone(keys.edge(n, "b", False))
                        self.assertIsNone(keys.edge(n, "a", False))
                        keys.edge(n, "a", True)
                        self.assertEqual(keys.edge(n, "b", True), ("record",))

    def test_tap_b_on_details_proposes_the_suggested_prompt(self):
        s = {"k": "claude-code:s1", "a": "claude-code", "p": "vibeos", "s": "completed", "t": "x",
             "att": "review", "why": "Done.", "ago": 30, "nx": "Run the CI suite"}

        def details(**change):
            n = ui.Nav(True)
            n.update(dict(EMPTY, active=1, attention=1, sessions=[dict(s, **change)]))
            n.show("claude-code:s1")  # Past a question card, if any.
            n.tap("b")
            self.assertEqual(n.screen, "session")
            return n

        self.assertEqual(details(att=None, s="idle").labels(), ("Next", "Send suggestion"))
        n = details()
        self.assertEqual(n.tap("b"), ("next", "claude-code:s1"))  # A proposal, nothing sent.
        self.assertEqual((n.screen, n.target, n.target_key), ("session", "vibeos", "claude-code:s1"))
        n.voice_result({"deviceAction": {"type": "confirm_action", "actionId": "act8",
                                         "preview": 'Send to Claude (vibeos): "Run the CI suite"'}})
        self.assertEqual((n.screen, n.target_key), ("confirm", "claude-code:s1"))
        self.assertEqual(n.rows, [("body", "Run the CI suite")])
        self.assertEqual(n.labels(), ("Switch", "Send"))
        self.assertIsNone(n.tap("b"))  # A tap on the confirm never sends.
        self.assertEqual(hold(n), ("confirm", "act8"))
        # A hold on the suggestion itself can neither send nor dismiss.
        n = details()
        self.assertIsNone(hold(n))
        self.assertIsNone(n.tap("a"))
        self.assertEqual(n.highlight, "Dismiss")
        self.assertIsNone(n.tap("b"))
        self.assertEqual(hold(n), ("dismiss", "claude-code:s1"))
        # An open question wins the B tap; a busy session is refused on the device.
        self.assertEqual(details(q="q7").tap("b"), ("open", "q7"))
        n = details(s="working", att=None)
        self.assertIsNone(n.tap("b"))
        self.assertEqual((n.screen, n.message), ("home", "vibeos is busy. Try when done."))
        # Talk requires the chord. Back is always available.
        n = details(nx=None, att=None)
        self.assertIsNone(n.tap("b"))
        self.assertEqual((n.screen, n.highlight), ("session", "Talk"))
        n.tap("a")
        n.tap("b")
        self.assertEqual(n.screen, "home")

    def test_details_actions_cycle_and_hold_a_always_exits(self):
        for item, voice, expected in (
            (API_ASKS, True, ["Dismiss", "Talk", "Back"]),
            (s("w", "web", "waiting_for_input", "input"), False, ["Dismiss", "Back"]),
            (s("w", "web", "failed", "error"), True, ["Dismiss", "Talk", "Back"]),
            (WEB_DONE, False, ["Dismiss", "Back"]),
            (dict(WEB_DONE, nx="Go"), False, ["Send suggestion", "Dismiss", "Back"]),
            (dict(WEB, nx="Go"), True, ["Send suggestion", "Talk", "Back"]),
            (dict(WEB, q="q1"), False, ["Answer", "Back"]),
            (dict(WEB_DONE, q="q1", nx="Go"), True,
             ["Answer", "Send suggestion", "Dismiss", "Talk", "Back"]),
            (WEB, False, ["Back"]),
        ):
            n = ui.Nav(voice)
            n.update(poll(item))
            n.show(item["k"])
            n.tap("b")
            self.assertEqual(n.detail_actions(), expected)
            for label in expected:
                self.assertEqual(n.highlight, label)
                self.assertEqual(n.hold_label(), "Dismiss" if label == "Dismiss" else "")
                clone = copy.deepcopy(n)
                self.assertIsNone(hold(clone, "a"))
                self.assertEqual(clone.screen, "home")
                self.assertIsNone(n.tap("a"))
            self.assertEqual(n.highlight, expected[0])

    def test_hold_b_on_talk_dictates_like_a_and_b(self):
        """ADR-041: with Talk selected on Details, B alone held 1.5 s records for that session."""
        done = dict(EMPTY, active=1, sessions=[
            {"k": "claude-code:s1", "a": "claude-code", "p": "vibeos", "s": "completed", "t": "x",
             "att": None, "why": "", "ago": 30}])

        def details(voice=True):
            n = ui.Nav(voice)
            n.update(done)
            n.tap("b")
            while n.highlight != "Talk" and voice:
                n.tap("a")
            return n

        def hold_b(n, ms):
            keys = ui.Keys()
            keys.edge(n, "b", True)
            got = None
            for _ in range(ms // 80):
                got = keys.tick(n, 80) or got
            return keys, got

        n = details()
        self.assertEqual((n.screen, n.highlight), ("session", "Talk"))
        keys, got = hold_b(n, 1440)
        self.assertIsNone(got)  # Past the 0.8 s hold, still counting: nothing is sent.
        self.assertTrue(keys.talking(n))
        self.assertEqual(keys.progress(n), 9)
        self.assertEqual(view.frame(n, {"talk": keys.talking(n), "progress": 9})[0], "talk")
        self.assertIsNone(keys.edge(n, "b", False))  # Let go early: nothing records.
        self.assertEqual(n.screen, "session")

        n = details()
        keys, got = hold_b(n, 1520)
        self.assertEqual(got, ("record", "claude-code:s1"))
        self.assertEqual((n.screen, n.stage, n.target), ("voice", "listening", "vibeos"))
        self.assertFalse(keys.talking(n))  # Consumed: the release only stops the recording.
        self.assertIsNone(keys.edge(n, "b", False))

        # Only on Talk: a B hold on Back never records, and voice off never records.
        n = details()
        n.tap("a")
        self.assertEqual(n.highlight, "Back")
        keys, got = hold_b(n, 2000)
        self.assertIsNone(got)
        self.assertFalse(keys.talking(n))
        n = details(voice=False)
        self.assertNotEqual(n.highlight, "Talk")
        keys, got = hold_b(n, 2000)
        self.assertIsNone(got)
        self.assertNotEqual(n.screen, "voice")

    def test_b_tap_on_dismiss_or_talk_only_explains_the_hold(self):
        n = nav_for(poll(WEB_DONE))
        n.tap("b")
        keys = ui.Keys()
        for action, notice in (("Dismiss", "Hold B to dismiss"),
                               ("Talk", "Hold B to talk")):
            self.assertIsNone(keys.edge(n, "b", True))
            self.assertIsNone(keys.tick(n, 60))
            self.assertIsNone(keys.edge(n, "b", False))
            self.assertEqual((n.screen, n.highlight, n.item()["att"]), ("session", action, "review"))
            n.update(poll(WEB_DONE))
            n.tick(2999)
            self.assertEqual(n.message, notice)
            self.assertTrue(n.tick(1))
            self.assertEqual(n.message, "")
            self.assertIsNone(n.tap("b"))
            n.tap("a")
            self.assertEqual(n.message, "")

    def test_details_taps_only_open_review_and_a_fresh_hold_sends(self):
        n = nav_for(poll(dict(WEB_DONE, q="q1", nx="Go")))
        n.show("w")
        n.tap("b")
        keys = ui.Keys()
        def tap(key):
            self.assertIsNone(keys.edge(n, key, True))
            self.assertIsNone(keys.tick(n, 60))
            return keys.edge(n, key, False)

        # Visit every button, including taps on Dismiss and Talk, then wrap to Send suggestion.
        for action in ("Send suggestion", "Dismiss", "Talk", "Back", "Answer", "Send suggestion"):
            self.assertIsNone(tap("a"))
            self.assertEqual(n.highlight, action)
            if action in ("Dismiss", "Talk"):
                self.assertIsNone(tap("b"))
        self.assertEqual(tap("b"), ("next", "w"))
        n.voice_result({"deviceAction": {"type": "confirm_action", "actionId": "p",
                                        "preview": 'Send to Claude (web): "Go"'}})
        self.assertEqual((n.screen, n.rows), ("confirm", [("body", "Go")]))
        for key in ("b", "a", "b", "a", "b"):  # Tap both Send and Discard.
            self.assertIsNone(tap(key))
        self.assertIsNone(keys.edge(n, "b", True))
        for _ in range(9):
            self.assertIsNone(keys.tick(n, 80))
        self.assertIsNone(keys.tick(n, 79))
        self.assertEqual(keys.tick(n, 1), ("confirm", "p"))

    def test_details_poll_preserves_action_or_falls_back_to_back(self):
        n = nav_for(poll(WEB_DONE))
        n.tap("b")
        self.assertEqual(n.highlight, "Dismiss")
        n.tap("b")
        n.update(poll(WEB))
        self.assertEqual((n.highlight, n.message), ("Back", ""))
        n.update(poll(WEB_DONE))
        n.tap("a")
        for item, expected in ((dict(WEB_DONE, nx="Go"), "Dismiss"),
                               (dict(WEB, nx="Go"), "Back"),
                               (dict(WEB_DONE, nx="Go", q="q1"), "Back")):
            n.update(poll(API_ASKS, item))
            n.tick(10000)
            self.assertEqual((n.screen, n.item()["k"], n.highlight), ("session", "w", expected))
        n.tap("a")
        self.assertEqual(n.highlight, "Answer")
        n.update(poll(dict(WEB_DONE, nx="Go")))
        self.assertEqual(n.highlight, "Back")
        self.assertIsNone(hold(n))
        n.tap("a")
        self.assertEqual(n.highlight, "Send suggestion")
        n.update(poll(WEB_DONE))
        self.assertEqual(n.highlight, "Back")
        n.update(EMPTY)
        self.assertEqual((n.screen, n.message), ("home", "Session ended."))

    def test_question_and_session_stay_distinct(self):
        n = nav_for(BUSY)
        self.assertEqual(n.needed, 3)
        self.assertEqual(nav_for(ACTION).track, [
            ("action", "act1"), ("question", "q1"), ("session", "codex:2"),
            ("session", "claude-code:4"), ("session", "claude-code:1"),
            ("session", "claude-code:3"), ui.SYSTEM])
        self.assertEqual(n.tap("b"), ("open", "q1"))
        n.tap("a")
        n.tap("b")
        n.update(ACTION)
        self.assertEqual(n.item()["k"], "codex:2")
        self.assertFalse(n.shake())
        hold(n, "a")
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
        n.update(poll(s("w", "web", "failed", "error")))
        self.assertEqual(ui.lights(n), (0, 0, ui.RED))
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


def s(k, p, st="working", att=None, q=None):
    return {"k": k, "a": "claude-code", "p": p, "s": st, "t": "", "att": att, "why": "", "ago": 5, "q": q}


def poll(*sessions, actions=()):
    return dict(EMPTY, active=len(sessions), sessions=list(sessions), actions=list(actions))


WEB, API, DOCS = s("w", "web"), s("a", "api"), s("d", "docs")
WEB_DONE = s("w", "web", "completed", "review")
API_ASKS = s("a", "api", "waiting_for_approval", "approval")


class AutoFocus(unittest.TestCase):
    """ADR-035: Home brings an arrival that needs the user to the front by itself."""

    def started(self):
        n = nav_for(poll(DOCS, API, WEB))
        n.tick(0)
        self.assertEqual((n.track[n.index], n.pending), (("session", "d"), None))
        return n

    def test_finished_turn_comes_forward_with_a_line(self):
        n = self.started()
        self.assertFalse(n.update(poll(DOCS, API, WEB_DONE)))  # No chime for a review.
        self.assertTrue(n.tick(20))
        self.assertEqual((n.screen, n.item()["k"], ui.speech(n)), ("home", "w", "web finished."))
        self.assertFalse(n.tick(20))
        n.update(poll(DOCS, API, WEB_DONE))  # Seen before: stays where the user moves.
        n.tap("a")
        n.tick(ui.QUIET_MS)
        self.assertNotEqual(n.item()["k"], "w")

    def test_most_urgent_arrival_wins_and_each_kind_is_named(self):
        n = self.started()
        act = {"id": "x1", "preview": "Start Claude in web", "exp": 60}
        n.update(poll(DOCS, API_ASKS, WEB_DONE, actions=[act]))
        n.tick(0)
        self.assertEqual((n.track[n.index], n.message), (("action", "x1"), "A request needs you."))
        n = self.started()
        n.update(poll(DOCS, s("a", "api", "waiting_for_input", "input", "q7"), WEB_DONE))
        n.tick(0)
        self.assertEqual((n.track[n.index], n.message), (("question", "q7"), "api asks you."))
        n = self.started()
        n.update(poll(DOCS, API_ASKS, WEB))
        n.tick(0)
        self.assertEqual(n.message, "api needs you.")

    def test_never_moves_under_a_finger_or_right_after_a(self):
        n = self.started()
        n.tap("a")
        n.update(poll(DOCS, API, WEB_DONE))
        self.assertFalse(n.tick(ui.QUIET_MS - 1))
        self.assertTrue(n.tick(1))
        self.assertEqual(n.item()["k"], "w")
        n = self.started()
        n.update(poll(DOCS, API, WEB_DONE))
        self.assertFalse(n.tick(5000, held=True))
        self.assertTrue(n.tick(0))

    def test_waits_outside_home_and_comes_forward_on_return(self):
        for leave in ("tap", "hold"):
            n = self.started()
            n.tap("b")
            n.update(poll(DOCS, API, WEB_DONE))
            self.assertFalse(n.tick(10000))
            self.assertEqual((n.screen, n.item()["k"]), ("session", "d"))
            if leave == "tap":
                n.tap("a")
                n.tap("b")
            else:
                hold(n, "a")
            self.assertTrue(n.tick(0))
            self.assertEqual((n.screen, n.item()["k"], n.message), ("home", "w", "web finished."))

    def test_lets_a_notice_finish_and_drops_what_resolved(self):
        n = self.started()
        n.home("Sent to docs.", "happy")
        n.update(poll(DOCS, API, WEB_DONE))
        self.assertFalse(n.tick(2999))
        self.assertTrue(n.tick(1))
        self.assertEqual(n.message, "web finished.")
        n = self.started()
        n.tap("b")
        n.update(poll(DOCS, API, WEB_DONE))
        n.update(poll(DOCS, API, WEB))  # Dismissed elsewhere before the user came back.
        hold(n, "a")
        self.assertFalse(n.tick(0))
        self.assertIsNone(n.pending)

    def test_keeps_a_more_urgent_card_on_screen(self):
        n = nav_for(poll(DOCS, API_ASKS, WEB))
        self.assertEqual(n.item()["k"], "a")
        n.update(poll(DOCS, API_ASKS, WEB_DONE))
        self.assertFalse(n.tick(0))
        self.assertEqual(n.item()["k"], "a")
        n.update(poll(DOCS, API, WEB_DONE))  # The approval was answered in the terminal.
        self.assertTrue(n.tick(0))
        self.assertEqual(n.item()["k"], "w")

    def test_only_selects_never_opens_or_sends_and_ignores_mute(self):
        n = self.started()
        n.muted = True
        before = (n.screen, n.action, n.question, n.picks, n.remaining)
        n.update(poll(DOCS, API_ASKS, WEB))
        self.assertTrue(n.tick(0))
        self.assertEqual((n.screen, n.action, n.question, n.picks, n.remaining), before)
        self.assertIsNone(hold(n, "b"))  # Home has no hold: the card still needs B to open.

    def test_first_poll_and_reconnect_do_not_count_as_arrivals(self):
        n = nav_for(poll(DOCS, API, WEB_DONE))
        self.assertIsNone(n.pending)
        n.offline("wifi")
        n.update(poll(DOCS, API, WEB_DONE))
        self.assertIsNone(n.pending)


class PromptText(unittest.TestCase):
    def test_only_a_send_preview_is_unwrapped(self):
        self.assertEqual(ui.prompt_text('Send to Claude Code (vibeos): "say: "hi""'), 'say: "hi"')
        self.assertEqual(ui.prompt_text('Start Claude in web: "x"'), 'Start Claude in web: "x"')


class PermissionSafety(unittest.TestCase):
    """ADR-040: a Claude permission prompt is decided only by a fresh B hold on its review."""

    COMMAND = "rm -rf build && pnpm build"

    def summary(self, **extra):
        s = dict(BUSY["sessions"][1], k="claude-code:9", a="claude-code", pa="p_1", pe=120)
        s.update(extra)
        return dict(EMPTY, active=1, attention=1, sessions=[s])

    def details(self, **extra):
        nav = nav_for(self.summary(**extra))
        nav.tap("b")
        self.assertEqual(nav.screen, "session")
        return nav

    def view(self, **extra):
        v = {"id": "p_1", "project": "billing", "tool": "Bash", "detail": self.COMMAND,
             "complete": True, "expiresInS": 100}
        v.update(extra)
        return v

    def test_details_offers_allow_and_deny_only_with_a_held_prompt(self):
        nav = self.details()
        self.assertEqual(nav.detail_actions()[:2], ["Allow", "Deny"])
        self.assertNotIn("Send suggestion", self.details(nx="Run it").detail_actions())
        plain = nav_for(dict(self.summary(), sessions=[dict(BUSY["sessions"][1], pa=None)]))
        plain.show("codex:2")
        plain.tap("b")
        self.assertNotIn("Allow", plain.detail_actions())

    def test_details_tap_only_fetches_and_hold_sends_nothing(self):
        nav = self.details()
        for label in ("Allow", "Deny"):
            nav.select_detail(label)
            self.assertIsNone(hold(copy.deepcopy(nav)))  # No hold on Details decides.
            self.assertEqual(nav.hold_label(), "")
            self.assertEqual(copy.deepcopy(nav).tap("b"), ("permit", "p_1", label.lower()))

    def test_no_tap_walk_ever_decides(self):
        """Every sequence of taps (A, B, A+B) from Details, opening reviews as main.py would."""
        start = self.details()
        frontier = [start]
        for _ in range(6):
            nxt = []
            for nav in frontier:
                for key in ("a", "b", "ab"):
                    clone = copy.deepcopy(nav)
                    result = clone.tap(key)
                    if result and result[0] == "permit":
                        clone.permit(self.view(), result[2])
                    elif result:
                        self.assertIn(result[0], ("poll", "open", "record", "next"))
                    nxt.append(clone)
            frontier = nxt
        self.assertTrue(any(n.screen == "permit" and not n.more() for n in frontier))

    def test_review_pages_then_a_fresh_hold_sends_the_chosen_decision(self):
        nav = nav_for(self.summary())
        nav.permit(self.view(detail="word " * 200), "deny")
        self.assertEqual(nav.screen, "permit")
        self.assertIsNone(hold(copy.deepcopy(nav)))  # Must read every page first.
        while nav.more():
            self.assertIsNone(nav.tap("b"))
        self.assertIsNone(nav.tap("b"))  # The last page's tap only explains.
        self.assertEqual(nav.message, "Hold B to deny this call")
        self.assertEqual(hold(copy.deepcopy(nav)), ("deny", "p_1"))
        self.assertIsNone(hold(copy.deepcopy(nav), "a"))

    def test_a_goes_back_to_details_without_sending(self):
        nav = self.details()
        nav.select_detail("Deny")
        nav.permit(self.view(), "deny")
        self.assertIsNone(nav.tap("a"))
        self.assertEqual((nav.screen, nav.highlight, nav.permission), ("session", "Deny", None))

    def test_a_call_too_long_to_show_can_only_be_denied(self):
        nav = nav_for(self.summary())
        nav.permit(self.view(complete=False), "allow")
        self.assertEqual(nav.hold_label(), "")
        self.assertIsNone(hold(copy.deepcopy(nav)))
        nav.permit(self.view(complete=False), "deny")
        self.assertEqual(hold(copy.deepcopy(nav)), ("deny", "p_1"))

    def test_polls_close_the_review_when_the_prompt_goes(self):
        nav = nav_for(self.summary())
        nav.permit(self.view(), "allow")
        nav.update(self.summary(pe=30))
        self.assertEqual((nav.screen, nav.remaining), ("permit", 30000))
        nav.update(self.summary(pa="p_2"))  # A different prompt is never decided by this review.
        self.assertEqual((nav.screen, nav.message), ("home", "Request closed."))
        nav.permit(self.view(), "allow")
        nav.update(self.summary(pa=None, pe=None))  # Answered in the terminal.
        self.assertEqual(nav.screen, "home")

    def test_voice_and_talk_never_reach_a_decision(self):
        nav = nav_for(self.summary())
        nav.permit(self.view(), "allow")
        self.assertFalse(nav.can_dictate())
        self.assertFalse(nav.can_listen())
        nav = nav_for(self.summary())
        nav.listen()
        for action in ({"type": "allow", "id": "p_1"}, {"type": "permit", "permissionId": "p_1"}):
            self.assertIsNone(nav.voice_result({"speech": "allow it", "deviceAction": action}))
            self.assertNotEqual(nav.screen, "permit")
            self.assertIsNone(nav.permission)
