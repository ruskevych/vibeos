# Pure state for the K10 client (VOS-055, ADR-024): navigation, robot mood and animation timing,
# button and touch gestures, LED colour. No hardware imports, so it runs (and is unit-tested)
# under CPython too. Layout is in view.py, the robot's faces in faces.py, hardware in main.py.
#
# Two keys on every screen (ADR-024). The screen always shows two soft buttons: A on the left,
# B on the right. A moves (hold A: back up) or leaves; B picks; only a HOLD of B sends
# something (an answer, a confirmed action, a dismiss). Touch, when the device has it, hits the
# same two soft buttons and the highlighted card (= B), so nothing is touch-only.
#
# Screens:
#   home      robot + speech bubble, "needs you" first: pending actions, questions, attention,
#             then the other sessions and a System row. A next, hold A previous, B open.
#   session   one session. A back; B answer (question) / next session; hold B dismiss.
#   question  agent question (ADR-015): options, "Answer in terminal", "Back". A next, B pick;
#             after the last question a send screen where hold B sends and A/B start over.
#   confirm   an execute action awaiting a person (ADR-017): A cancel, hold B confirm.
#   system    connection info, Mute / Focus toggles, Back.
#   voice     listening / thinking / speaking (shown while a voice turn runs).

from faces import FACES

SYSTEM_KEY = "~system"  # row key of the System row (session keys contain ":")
HOLD_MS = 800  # button hold that sends (ADR-015)
CHORD_HOLD_MS = 1000  # A+B held together: touch lock on/off (pocket safety, ADR-024)
TOUCH_IDLE_MS = 20000  # unlocked touch locks itself again after this long without a touch
TOUCH_HOLD_MS = 1200  # touch hold that sends: longer, a resting finger must not confirm
TOUCH_DEBOUNCE_MS = 250  # ignore a new touch this soon after the last one ended
TOUCH_TAP_MIN_MS = 40  # shorter contacts are noise
TOUCH_SLOP = 10  # px a finger may drift outside its target before the touch is dropped
REACT_MS = 3000  # robot reaction (e.g. happy after an answer)
SPEAK_MS = 6000  # how long the voice screen shows a reply

LED_COLORS = {
    "error": 0xFF0000,  # red: a session failed
    "attention": 0xFFB000,  # yellow: approval / input / review needed
    "working": 0x0040FF,  # blue: agents actively working
    "ok": 0x00FF40,  # green: sessions alive, nothing to do
    "idle": None,  # off
}
URGENT = ("approval", "input", "error")
TERMINAL = "Answer in terminal"
BACK = "Back"


def _sub(a, b):
    return a - b


def led_color(summary, online, focus=False):
    if not online or summary is None:
        return None
    level = summary.get("indicator")
    if summary.get("actions") and level not in ("error",):
        level = "attention"
    if focus and level == "attention":
        # Focus mode: completed-awaiting-review does not light yellow.
        urgent = any(s.get("att") in URGENT for s in summary.get("sessions", []))
        if not urgent and not summary.get("actions"):
            level = "ok"
    return LED_COLORS.get(level, None)


def answer_message(status, body):
    """Toast after POST /api/questions/<id>/answer (ADR-015)."""
    if status == 200:
        return "Already sent." if body and body.get("duplicate") else "Answer sent."
    if status == 409:
        return "Already answered or closed."
    if status == 404:
        return "Question closed."
    return "Send failed (HTTP %d)" % status


def fmt_ago(seconds):
    if seconds < 60:
        return "%ds" % seconds
    if seconds < 3600:
        return "%dm" % (seconds // 60)
    return "%dh" % (seconds // 3600)


def wrap(text, width, max_lines):
    """Word-wrap to at most max_lines lines of width chars; the last line ends in "~" if cut."""
    lines, line = [], ""
    for word in (text or "").split():
        while len(word) > width:  # very long words (paths) are split hard
            if line:
                lines.append(line)
                line = ""
            lines.append(word[:width])
            word = word[width:]
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = (line + " " + word).strip()
    if line:
        lines.append(line)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        lines[-1] = (last if len(last) < width else last[: width - 1]) + "~"
    return lines


def clip(text, n):
    text = text or ""
    return text if len(text) <= n else text[: n - 1] + "~"


# --- robot mood ---------------------------------------------------------------------------------


def _plural(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def mood_of(nav):
    """Robot mood, most urgent first: the order of apps/dashboard/public/robot.js moodOf (ADR-022)."""
    if not nav.online:
        return "offline"
    if nav.pending:
        return "alert"
    if nav.voice:
        return "thinking" if nav.voice["state"] == "thinking" else "idle"
    if nav.flash:
        return nav.flash
    s = nav.summary or {}
    sessions = s.get("sessions", [])
    atts = [x.get("att") for x in sessions]
    if s.get("actions") or "approval" in atts:
        return "alert"
    if "input" in atts or any(x.get("q") for x in sessions):
        return "asking"
    if "error" in atts:
        return "sad"
    if any(x.get("s") in ("working", "starting") for x in sessions):
        return "thinking"
    if not sessions:
        return "sleepy"
    if "review" in atts or all(x.get("s") == "completed" for x in sessions):
        return "happy"
    return "idle"


def mood_line(nav, mood):
    """What the robot says, with counts: a short form of robot.js moodLine (fits 3 x 12 chars)."""
    if nav.message:
        return nav.message
    if nav.voice:
        state = nav.voice["state"]
        if state == "speaking":
            return nav.voice.get("text") or ""
        return "Listening..." if state == "listening" else "Let me check..."
    s = nav.summary or {}
    sessions = s.get("sessions", [])
    if mood == "offline":
        return "Lost the server. Retrying."
    if mood == "thinking":
        n = len([x for x in sessions if x.get("s") in ("working", "starting")])
        return "%s at work. I'm watching." % _plural(n, "agent")
    if mood == "alert":
        acts = len(s.get("actions") or [])
        if acts:
            return "%s need%s your OK." % (_plural(acts, "action"), "s" if acts == 1 else "")
        n = len([x for x in sessions if x.get("att") == "approval"])
        return "%s wait%s for approval." % (_plural(n, "agent"), "s" if n == 1 else "")
    if mood == "asking":
        n = len([x for x in sessions if x.get("q")])
        return ("%s for you." % _plural(n, "question")) if n else "An agent needs input."
    if mood == "sad":
        for x in sessions:
            if x.get("att") == "error":
                return "Failed: %s" % (x.get("p") or "a session")
        return "A session failed."
    if mood in FACES:
        return {"happy": "All done. Nothing needs you.", "sleepy": "No sessions. Napping."}.get(
            mood, "All quiet. Nothing needs you."
        )
    return ""


def session_mood(it):
    """Robot icon mood for one summary session row."""
    if not it:
        return "idle"
    att = it.get("att")
    if it.get("q") or att == "input" or it.get("s") == "waiting_for_input":
        return "asking"
    if att == "approval" or it.get("s") == "waiting_for_approval":
        return "alert"
    if att == "error" or it.get("s") == "failed":
        return "sad"
    if it.get("s") in ("working", "starting"):
        return "thinking"
    if att == "review" or it.get("s") == "completed":
        return "happy"
    return "idle"


# Robot animation: the dashboard's CSS animations as a few discrete frames (ADR-024 budget:
# at most ~4 robot frames per second, and only the face or lamp region is redrawn).
LAMP_HALF_MS = {"thinking": 450, "asking": 300, "alert": 250}  # dashboard: 0.9s, 0.6s, 0.35s
BLINK_EVERY_MS, BLINK_MS = 4200, 160  # idle blink (robot.js): one per 4.2 s on average
# Where in each 4.2 s window the blink falls (VOS-065): a metronome blink reads as mechanical, so
# the gap between blinks varies (2.4 to 6.8 s) while staying a pure function of t.
BLINK_AT_MS = (1800, 0, 2600, 900)
LOOK_MS = 1300  # thinking: eyes look left/right (CSS "look", 2.6 s)
# CSS "look" eases in and out: the eyes rest at each side and pass through the middle (VOS-065;
# a jump from -1 to 1 skipped two cells). (until ms in the 2.6 s cycle, look)
LOOK_STEPS = ((900, -1), (LOOK_MS, 0), (LOOK_MS + 900, 1), (2 * LOOK_MS, 0))
ZZZ_MS = 1200  # sleepy: the "zzz" blinks (CSS 2.4 s)


def anim(mood, t):
    """(face, look, lamp_on, accent_on) at time t ms: which face to draw, its horizontal shift in
    cells (-1, 0, 1), and whether the antenna lamp / accent cells are lit. Pure function of t."""
    face, look, lamp, acc = mood, 0, True, True
    if mood == "idle":
        at = BLINK_AT_MS[(t // BLINK_EVERY_MS) % len(BLINK_AT_MS)]
        if at <= t % BLINK_EVERY_MS < at + BLINK_MS:
            face = "blink"
    if mood == "thinking":
        phase = t % (2 * LOOK_MS)
        for until, step in LOOK_STEPS:
            if phase < until:
                look = step
                break
    half = LAMP_HALF_MS.get(mood)
    if half:
        lamp = (t // half) % 2 == 0
    if mood == "sleepy":
        acc = (t // ZZZ_MS) % 2 == 0
    return face, look, lamp, acc


# --- input gestures -----------------------------------------------------------------------------


class Keys:
    """The physical A/B buttons as actions. A short press fires on release ("a", "b"). A hold
    fires once, while still down, at HOLD_MS ("a_long", "b_long"): the soft button's progress
    bar fills and then it sends, and the release is swallowed. Both keys down together are a
    chord (ADR-024), and neither key then fires on its own: released before CHORD_HOLD_MS it is
    "ab" (talk), held to CHORD_HOLD_MS it is "ab_long" (touch lock on/off). `diff` is
    time.ticks_diff on the device (tick wrap-around)."""

    def __init__(self, diff=_sub):
        self.diff = diff
        self.down = {}  # name -> [t_pressed, fired]
        self.chord = None  # [t_started, fired] while both keys form a chord

    def press(self, name, t):
        other = self.down.get("b" if name == "a" else "a")
        if self.chord is None and other is not None and not other[1]:
            self.chord = [t, False]
        self.down[name] = [t, False]

    def release(self, name, t):
        st = self.down.pop(name, None)
        if self.chord is not None:
            if self.down:
                return None  # wait for the other key
            chord, self.chord = self.chord, None
            return None if chord[1] else "ab"
        if st is None or st[1]:
            return None
        return name + "_long" if self.diff(t, st[0]) >= HOLD_MS else name

    def poll(self, t):
        if self.chord is not None:
            if not self.chord[1] and self.diff(t, self.chord[0]) >= CHORD_HOLD_MS:
                self.chord[1] = True
                return "ab_long"
            return None
        for name, st in self.down.items():
            if not st[1] and self.diff(t, st[0]) >= HOLD_MS:
                st[1] = True
                return name + "_long"
        return None

    def held(self, t):
        """(key, progress 0..1) for the pressed state: "a", "b" or "ab"; (None, 0) if none."""
        if self.chord is not None:
            return "ab", (1.0 if self.chord[1] else min(1.0, self.diff(t, self.chord[0]) / CHORD_HOLD_MS))
        for name, st in self.down.items():
            return name, (1.0 if st[1] else min(1.0, self.diff(t, st[0]) / HOLD_MS))
        return None, 0


class Touch:
    """Touch samples -> the same actions as the buttons (ADR-024). `targets` come from view.frame:
    (x, y, w, h, tap_action, hold_action). A tap fires on release inside its target; a hold fires
    once after TOUCH_HOLD_MS; dragging out of the target drops the touch; a new touch within
    TOUCH_DEBOUNCE_MS of the last one is ignored until the finger lifts."""

    def __init__(self, diff=_sub):
        self.diff = diff
        self.target = None
        self.t0 = 0
        self.fired = False
        self.ignore = False
        self.last_up = None

    def update(self, point, t, targets):
        """point: (x, y) while touched, None when not. Returns an action or None."""
        if point is None:
            if self.target is None and not self.ignore:
                return None
            target, fired, t0 = self.target, self.fired, self.t0
            self.target, self.fired, self.ignore = None, False, False
            self.last_up = t
            if target is None or fired or self.diff(t, t0) < TOUCH_TAP_MIN_MS:
                return None
            return target[4]
        if self.ignore:
            return None
        x, y = point
        if self.target is None:
            if self.last_up is not None and self.diff(t, self.last_up) < TOUCH_DEBOUNCE_MS:
                self.ignore = True
                return None
            for tg in targets:
                if tg[0] <= x < tg[0] + tg[2] and tg[1] <= y < tg[1] + tg[3]:
                    self.target, self.t0, self.fired = tg, t, False
                    return None
            self.ignore = True  # touched outside every target: nothing until lift
            return None
        tg = self.target
        s = TOUCH_SLOP
        if not (tg[0] - s <= x < tg[0] + tg[2] + s and tg[1] - s <= y < tg[1] + tg[3] + s):
            self.target, self.ignore = None, True
            return None
        if tg[5] and not self.fired and self.diff(t, self.t0) >= TOUCH_HOLD_MS:
            self.fired = True
            return tg[5]
        return None

    def held(self, t):
        """(action of the touched target, hold progress 0..1), or (None, 0)."""
        if self.target is None:
            return None, 0
        if not self.target[5]:
            return self.target[4], 0
        return self.target[4], (1.0 if self.fired else min(1.0, self.diff(t, self.t0) / TOUCH_HOLD_MS))


# --- navigation ---------------------------------------------------------------------------------


class Nav:
    """Screen state. Button handlers return an action tuple for main.py to run over the network:
      ("open", qid) / ("release", qid) / ("answer", qid, answers)   agent questions (ADR-015)
      ("confirm", action_id) / ("cancel", action_id)                 pending action (ADR-017)
      ("dismiss", session_key)                                       clear attention
      ("poll",)                                                      retry the server now
      ("talk",)                                                      record + send a voice turn
    or None when the press only changed the screen."""

    def __init__(self):
        self.screen = "home"
        self.cursor = 0  # home row index
        self.cursor_key = None  # key of the row under the cursor (survives reordering)
        self.detail_key = None  # session shown on the session screen
        self.scur = 0  # system entry cursor
        self.summary = None
        self.online = False
        self.error = ""
        self.muted = False
        self.focus = False
        self.message = ""  # toast (the robot says it on Home; the top bar shows it elsewhere)
        self.last_message = ""
        self.pending = None  # {"id", "preview", "exp"}: action awaiting hold-B (modal)
        self.question = None  # GET /api/questions/<id> view while answering
        self.q_from = "home"
        self.qi = 0  # question index within the set
        self.qcur = 0  # cursor over question_entries()
        self.picks = []  # chosen option index per answered question
        self.confirming = False
        self.flash = None  # short robot reaction mood
        self.flash_ms = 0
        self.voice = None  # {"state": "listening" | "thinking" | "speaking", "heard", "text"}
        self.voice_ms = 0
        # Capabilities main.py sets from config/firmware (ADR-024): nothing is touch- or voice-only.
        self.has_touch = False  # a touch panel and its driver exist (none on the stock K10)
        self.has_voice = False  # mic upload to /api/voice/audio is set up (config.VOICE)
        self.touch_on = False  # touch unlocked by the A+B hold; locked again when idle
        self.touch_idle_ms = 0

    # --- data ------------------------------------------------------------------------------

    def actions(self):
        """Pending execute actions from the summary (server field `actions`, VOS-055)."""
        return (self.summary or {}).get("actions") or []

    def items(self):
        """Sessions in home order: those with an answerable question first, then server order
        (attention queue, then active sessions)."""
        if not self.summary:
            return []
        sessions = self.summary.get("sessions", [])
        return [s for s in sessions if s.get("q")] + [s for s in sessions if not s.get("q")]

    def home_rows(self):
        """[(kind, item)]: actions, sessions, then the System row."""
        return [("action", a) for a in self.actions()] + [("session", s) for s in self.items()] + [("system", None)]

    def needs_count(self):
        return len(self.actions()) + len([s for s in self.items() if s.get("q") or s.get("att")])

    def selected_row(self):
        rows = self.home_rows()
        return rows[min(self.cursor, len(rows) - 1)]

    def selected(self):
        """Item under the home cursor (action or session dict; None on the System row), or the
        session shown on the session screen."""
        if self.screen == "session":
            return self.detail_session()
        return self.selected_row()[1]

    def detail_session(self):
        for s in self.items():
            if s.get("k") == self.detail_key:
                return s
        return None

    @staticmethod
    def row_key(row):
        kind, it = row
        if kind == "action":
            return "act:" + str(it.get("id"))
        if kind == "session":
            return it.get("k")
        return SYSTEM_KEY

    def _set_cursor(self, i):
        rows = self.home_rows()
        self.cursor = i % len(rows)
        self.cursor_key = self.row_key(rows[self.cursor])

    def set_summary(self, summary):
        self.summary = summary
        self.online = True
        self.error = ""
        keys = [self.row_key(r) for r in self.home_rows()]
        if self.cursor_key in keys:
            self.cursor = keys.index(self.cursor_key)
        else:
            self._set_cursor(min(self.cursor, len(keys) - 1))
        if self.screen == "session" and self.detail_session() is None:
            self.screen = "home"
            self.say("Session closed.")
        if self.question is not None and self.screen != "question":
            self.question = None  # left the screen another way (e.g. a voice action)
        if self.question is not None:
            qid = self.question.get("id")
            if not any(s.get("q") == qid for s in summary.get("sessions", [])):
                self.close_question("Question closed.")
        if self.pending and "actions" in summary:
            if not any(a.get("id") == self.pending["id"] for a in summary.get("actions") or []):
                self.pending = None  # confirmed, cancelled or expired elsewhere
                self.say("Action closed.")

    def set_offline(self, error):
        self.online = False
        self.error = error

    def set_pending(self, action_id, preview, exp=None):
        if action_id:
            self.pending = {"id": action_id, "preview": preview or "Confirm action?", "exp": exp}

    # --- question flow (ADR-015) -----------------------------------------------------------

    def open_question(self, view):
        self.q_from = self.screen if self.screen in ("home", "session") else "home"
        self.question = view
        self.screen = "question"
        self.qi = 0
        self.qcur = 0
        self.picks = []
        self.confirming = False

    def close_question(self, message=None):
        self.question = None
        self.confirming = False
        if self.screen == "question":
            self.screen = self.q_from
            if self.screen == "session" and self.detail_session() is None:
                self.screen = "home"
        self.say(message)

    def current_question(self):
        qs = (self.question or {}).get("questions") or []
        return qs[self.qi] if self.qi < len(qs) else None

    def question_entries(self):
        """[(kind, value, label, description)]: the options, then terminal, back."""
        q = self.current_question()
        entries = []
        if q:
            for i, o in enumerate(q.get("options") or []):
                entries.append(("opt", i, o.get("label", "?"), o.get("description") or ""))
        entries.append(("term", None, TERMINAL, "Claude asks in the terminal."))
        entries.append(("back", None, BACK, ""))
        return entries

    def _restart_question(self):
        self.confirming = False
        self.qi = 0
        self.qcur = 0
        self.picks = []

    def _question_b(self):
        if self.confirming:
            self._restart_question()
            return None
        kind, value, _, _ = self.question_entries()[self.qcur]
        if kind == "back":
            self.close_question()
            return None
        if kind == "term":
            return ("release", self.question.get("id"))
        self.picks.append(value)
        if self.qi + 1 < len(self.question.get("questions") or []):
            self.qi += 1
            self.qcur = 0
        else:
            self.confirming = True
        return None

    # --- the two keys ----------------------------------------------------------------------

    def keys(self):
        """Soft-button labels for this screen: ((a_label, a_sub), (b_label, b_sub, b_is_hold)).
        A label of "" means the key does nothing here. view.py draws these; tests check that
        every screen offers a way back or forward."""
        if self.pending:
            return ("cancel", ""), ("confirm", "hold", True)
        if self.voice:
            return ("stop", ""), ("", "", False)
        if self.screen == "question":
            if self.confirming:
                return ("redo", ""), ("send", "hold", True)
            kind = self.question_entries()[self.qcur][0]
            return ("next", "hold: prev"), ({"opt": "pick", "term": "terminal", "back": "back"}[kind], "", False)
        if self.screen == "session":
            s = self.detail_session() or {}
            if s.get("q"):
                return ("back", ""), ("answer", "", False)
            if s.get("att"):
                return ("back", ""), ("dismiss", "hold", True)
            return ("back", ""), ("next", "", False)
        if self.screen == "system":
            kind = self.system_entries()[self.scur][0]
            return ("next", ""), ("back" if kind == "back" else "toggle", "", False)
        if not self.online:
            return ("retry", ""), ("system", "", False)
        kind, it = self.selected_row()
        b = {"action": "review", "system": "open"}.get(kind) or ("answer" if it.get("q") else "open")
        return ("next", "hold: prev"), (b, "", False)

    def system_entries(self):
        return [
            ("mute", "Mute: %s" % ("on" if self.muted else "off")),
            ("focus", "Focus: %s" % ("on" if self.focus else "off")),
            ("back", BACK),
        ]

    def press_a(self):
        """A: move to the next row/option, or leave (back / cancel / stop)."""
        if self.pending:
            action_id = self.pending["id"]
            self.pending = None
            return ("cancel", action_id)
        if self.voice:
            self.voice = None
            return None
        if self.screen == "question":
            if self.confirming:
                self._restart_question()
            else:
                self.qcur = (self.qcur + 1) % len(self.question_entries())
        elif self.screen == "session":
            self.screen = "home"
        elif self.screen == "system":
            self.scur = (self.scur + 1) % len(self.system_entries())
        elif not self.online:
            return ("poll",)
        else:
            self._set_cursor(self.cursor + 1)
        return None

    def long_a(self):
        """Hold A: move up (previous row/option); elsewhere the same as A, never a send."""
        if self.pending or self.voice:
            return None
        if self.screen == "question" and not self.confirming:
            self.qcur = (self.qcur - 1) % len(self.question_entries())
            return None
        if self.screen == "home" and self.online:
            self._set_cursor(self.cursor - 1)
            return None
        return self.press_a()

    def press_b(self):
        """B: pick. On a hold-to-send screen a short B only explains the hold."""
        if self.pending:
            self.say("Hold B to confirm.")
            return None
        if self.voice:
            return None
        if self.screen == "question":
            return self._question_b()
        if self.screen == "session":
            s = self.detail_session() or {}
            if s.get("q"):
                return ("open", s.get("q"))
            if s.get("att"):
                self.say("Hold B to dismiss.")
            else:
                self.step_session(1)
            return None
        if self.screen == "system":
            kind = self.system_entries()[self.scur][0]
            if kind == "mute":
                self.set_muted(not self.muted)
            elif kind == "focus":
                self.set_focus(not self.focus)
            else:
                self.screen = "home"
            return None
        # home
        if not self.online:
            self._open_system()
            return None
        kind, it = self.selected_row()
        if kind == "system":
            self._open_system()
        elif kind == "action":
            self.set_pending(it.get("id"), it.get("preview"), it.get("exp"))
        elif it.get("q"):
            return ("open", it.get("q"))
        else:
            self._open_detail(it.get("k"))
        return None

    def long_b(self):
        """Hold B: the only send gesture. Confirm screen: confirm the action. Question send
        screen: the answer. Session with attention: dismiss. Ignored everywhere else."""
        if self.pending:
            action_id = self.pending["id"]
            self.pending = None
            return ("confirm", action_id)
        if self.voice:
            return None
        if self.screen == "question":
            if not self.confirming:
                return None
            return ("answer", self.question.get("id"), [{"option": i} for i in self.picks])
        if self.screen == "session":
            s = self.detail_session()
            if s and s.get("att") and not s.get("q"):
                return ("dismiss", s.get("k"))
        return None

    def handle(self, action):
        """Dispatch a key/touch action name ("a", "b", "a_long", "b_long", "ab", "ab_long")."""
        self.clear_message()
        if action == "ab_long":
            self.toggle_touch()
            return None
        if action == "ab":
            return self.talk()
        if action == "a":
            return self.press_a()
        if action == "a_long":
            return self.long_a()
        if action == "b":
            return self.press_b()
        if action == "b_long":
            return self.long_b()
        return None

    def toggle_touch(self):
        """A+B hold: unlock or lock the touchscreen (it starts locked: pocket/carabiner)."""
        if not self.has_touch:
            self.say("No touchscreen here.")
            return
        self.touch_on = not self.touch_on
        self.touch_idle_ms = 0
        self.say("Touch on." if self.touch_on else "Touch locked.")

    def touched(self):
        """A touch landed: keep touch unlocked."""
        self.touch_idle_ms = 0

    def talk(self):
        """A+B tap: start a voice turn (push-to-talk). Never while a confirm screen is up."""
        if self.pending or self.voice:
            return None
        if not self.online:
            self.say("Server offline.")
            return None
        if not self.has_voice:
            self.say("Voice is not set up.")
            return None
        self.voice_listen()
        return ("talk",)

    def _open_detail(self, key):
        self.detail_key = key
        self.screen = "session"

    def _open_system(self):
        self.scur = 0
        self.screen = "system"

    # --- messages, reactions, voice --------------------------------------------------------

    def say(self, text):
        """Short response. Shown in the robot's bubble (Home, voice) or the top bar."""
        if not text:
            return
        if self.voice:
            self.voice = {"state": "speaking", "heard": self.voice.get("heard", ""), "text": text}
            self.voice_ms = SPEAK_MS
            self.last_message = text
            return
        self.message = text
        self.last_message = text

    def clear_message(self):
        self.message = ""

    def react(self, mood, ms=REACT_MS):
        self.flash = mood
        self.flash_ms = ms

    def tick(self, elapsed_ms):
        """Advance timers. True when something visible ended (reaction, voice reply)."""
        changed = False
        if self.flash:
            self.flash_ms -= elapsed_ms
            if self.flash_ms <= 0:
                self.flash = None
                changed = True
        if self.touch_on:
            self.touch_idle_ms += elapsed_ms
            if self.touch_idle_ms >= TOUCH_IDLE_MS:
                self.touch_on = False
                changed = True
        if self.voice and self.voice["state"] == "speaking":
            self.voice_ms -= elapsed_ms
            if self.voice_ms <= 0:
                self.voice = None
                changed = True
        return changed

    def answered(self, status, body):
        """After POST /api/questions/<id>/answer: close the screen, toast, and react."""
        self.close_question(answer_message(status, body))
        self.react("happy" if status == 200 else "sad")

    def voice_listen(self):
        self.voice = {"state": "listening", "heard": "", "text": ""}

    def voice_heard(self, text):
        self.voice = {"state": "thinking", "heard": text or "", "text": ""}

    def set_muted(self, on, announce=True):
        self.muted = on
        if announce:
            self.say("Notifications muted." if on else "Notifications on.")

    def set_focus(self, on, announce=True):
        self.focus = on
        if announce:
            self.say("Focus mode on." if on else "Focus mode off.")

    def show_attention(self):
        """Home with the cursor on the first row that needs you."""
        self.screen = "home"
        first = 0
        for i, (kind, it) in enumerate(self.home_rows()):
            if kind == "action" or (kind == "session" and (it.get("att") or it.get("q"))):
                first = i
                break
        self._set_cursor(first)

    def step_session(self, delta):
        """Next/previous session. Home: moves over session rows only. Session screen: shows the
        next/previous session. Elsewhere: opens Home on the first/last session."""
        items = self.items()
        n = len(items)
        if self.screen == "session" and n:
            keys = [s.get("k") for s in items]
            i = keys.index(self.detail_key) if self.detail_key in keys else 0
            self._open_detail(keys[(i + delta) % n])
            return
        offset = len(self.actions())
        if self.screen != "home":
            self.screen = "home"
            self._set_cursor(offset + (0 if delta > 0 or not n else n - 1))
            return
        if n:
            i = self.cursor - offset
            if i < 0 or i >= n:
                i = -1 if delta > 0 else 0
            self._set_cursor(offset + (i + delta) % n)

    def select_key(self, key):
        for s in self.items():
            if s.get("k") == key:
                self._open_detail(key)
                return
        self.screen = "home"
