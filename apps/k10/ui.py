# Pure UI logic for the K10 client: navigation state, rendering to text lines, LED colors.
# No hardware imports here, so it runs (and is unit-tested) under CPython too.
#
# One rule on every screen: a list with a ">" cursor. A moves down (hold A: up), B picks the
# highlighted row, and only a HOLD of B sends something (an answer, a dismiss). Screens:
#   home      status line, then sessions (questions first, then attention, then the rest), "system"
#   detail    one session: info lines, then "Answer question" / "Dismiss" / "Back"
#   question  agent question (ADR-015): options, "Answer in terminal", "Back"; then a confirm
#             screen where hold B sends
#   system    connection info, "Mute" / "Focus" toggles, "Back"
# A pending action (ADR-017) is modal over everything: A confirms, B cancels.
#
# The robot (VOS-052, ADR-022): Home (and the offline screen) start with a band showing the
# robot's face and a short caption; its mood comes from the summary, like the dashboard's. The
# drawing is a list of rectangles computed here (robot_rects) and drawn by main.py; FACE_TEXT is
# the text-only fallback.

SCREENS = ("home", "detail", "question", "system")

LED_COLORS = {
    "error": 0xFF0000,  # red: a session failed
    "attention": 0xFFB000,  # yellow: approval / input / review needed
    "working": 0x0040FF,  # blue: agents actively working
    "ok": 0x00FF40,  # green: sessions alive, nothing to do
    "idle": None,  # off
}

# Terminal palette (same as the dashboard).
BG = 0x0F0F0F
WHITE = 0xE4E4E4
DIM = 0x8A8A8A
ACCENT = 0xD97757
SELECT = 0xB1B9F9
YELLOW = 0xF2C14E
RED = 0xFF6B80
GREEN = 0x4EBA65
BLUE = 0x7AA2F7

ATT_COLOR = {"approval": YELLOW, "input": YELLOW, "error": RED, "review": GREEN}
MAX_CHARS = 26  # ~240px wide at font_size 16 (unverified on hardware; tune in one place)
TITLE_CHARS = 20  # title row uses font_size 20
BODY_ROWS = 10  # body lines between the title and the hint row (the last one may be the toast)

# ASCII only: whether the firmware font has glyphs like "❯" or "●" is unverified.
STATUS_GLYPH = {
    "starting": ("*", BLUE, "starting"),
    "working": ("*", BLUE, "working"),
    "waiting_for_input": ("?", YELLOW, "input"),
    "waiting_for_approval": ("!", YELLOW, "approval"),
    "completed": ("+", GREEN, "done"),
    "failed": ("x", RED, "failed"),
    "interrupted": ("-", DIM, "stopped"),
    "idle": ("-", DIM, "idle"),
    "unknown": (".", DIM, "?"),
}
ATT_GLYPH = {"approval": "!", "input": "?", "error": "x", "review": "+"}
SYSTEM_KEY = "~system"  # cursor_key of the "System" row (session keys contain ":")


def clip(text, n=MAX_CHARS):
    text = text or ""
    return text if len(text) <= n else text[: n - 1] + "~"


def fmt_ago(seconds):
    if seconds < 60:
        return "%ds" % seconds
    if seconds < 3600:
        return "%dm" % (seconds // 60)
    return "%dh" % (seconds // 3600)


URGENT = ("approval", "input", "error")


def led_color(summary, online, focus=False):
    if not online or summary is None:
        return None
    level = summary.get("indicator")
    if focus and level == "attention":
        # Focus mode: completed-awaiting-review does not light yellow.
        urgent = any(s.get("att") in URGENT for s in summary.get("sessions", []))
        if not urgent:
            level = "ok"
    return LED_COLORS.get(level, None)


TERMINAL = "Answer in terminal"
BACK = "Back"


def answer_message(status, body):
    """Toast after POST /api/questions/<id>/answer (ADR-015)."""
    if status == 200:
        return "Already sent." if body and body.get("duplicate") else "Answer sent."
    if status == 409:
        return "Already answered or closed."
    if status == 404:
        return "Question closed."
    return "Send failed (HTTP %d)" % status


def session_look(it):
    """(glyph, color, label) for a summary session row."""
    if it.get("q"):
        return ("?", YELLOW, "question")
    att = it.get("att")
    if att:
        return (ATT_GLYPH.get(att, "!"), ATT_COLOR.get(att, YELLOW), att)
    return STATUS_GLYPH.get(it.get("s"), (".", DIM, it.get("s") or "?"))


# --- robot ------------------------------------------------------------------------------------

BAND_ROWS = 4  # body rows the robot band takes on Home (4 x 22 px)
CAPTION_CHARS = 13  # caption column right of the robot
REACT_MS = 3000  # how long a reaction (e.g. happy after an answer) shows
ROBOT_W = 96
SHELL = 0xE2794A
SHELL_DARK = 0xB35A35
CHARCOAL = 0x242120
SCREEN = 0x050505
FACE_TEXT = {
    "idle": "[o_o]",
    "blink": "[-_-]",
    "thinking": "[o.o]..",
    "asking": "[o_O]?",
    "alert": "[O_O]!",
    "sad": "[;_;]",
    "happy": "[^_^]",
    "sleepy": "[-_-]z",
    "offline": "[x_x]",
}


def mood_of(nav):
    """Robot mood, most urgent first. Same order as the dashboard (apps/dashboard/public/robot.js)."""
    if not nav.online:
        return "offline"
    if nav.pending:
        return "alert"
    if nav.flash:
        return nav.flash
    sessions = (nav.summary or {}).get("sessions", [])
    atts = [x.get("att") for x in sessions]
    if "approval" in atts:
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


def band(nav):
    """(mood, caption lines) for the robot band, or None on screens without it."""
    if nav.pending or nav.screen not in ("home", "detail") or (nav.online and nav.screen != "home"):
        return None
    mood = mood_of(nav)
    face = FACES[mood]
    caption = [(mood, face["color"])] + [(l, WHITE) for l in _wrap(face["say"], CAPTION_CHARS, 2)]
    return mood, caption


def robot_rects(mood, x, y):
    """The robot head as (x, y, w, h, color) rectangles, ~96 x 80 px from (x, y)."""
    face = FACES[mood]
    rects = [
        (x + 71, y + 2, 7, 7, face["accent"]),  # antenna lamp
        (x + 73, y + 9, 3, 8, CHARCOAL),  # antenna
        (x, y + 34, 8, 28, SHELL_DARK),  # ears
        (x + 88, y + 34, 8, 28, SHELL_DARK),
        (x + 6, y + 16, 84, 62, SHELL),  # head
        (x + 6, y + 16, 3, 3, BG),  # rounded-ish corners
        (x + 87, y + 16, 3, 3, BG),
        (x + 6, y + 75, 3, 3, BG),
        (x + 87, y + 75, 3, 3, BG),
        (x + 36, y + 20, 6, 2, CHARCOAL),  # vents
        (x + 45, y + 20, 6, 2, CHARCOAL),
        (x + 54, y + 20, 6, 2, CHARCOAL),
        (x + 13, y + 25, 70, 46, CHARCOAL),  # bezel
        (x + 15, y + 27, 66, 42, SCREEN),
    ]
    for r, row in enumerate(face["pixels"]):
        for c, cell in enumerate(row):
            if cell != ".":
                color = face["accent"] if cell == "o" else face["color"]
                rects.append((x + 16 + c * 4, y + 28 + r * 4, 3, 3, color))
    return rects


class Nav:
    """Two-button navigation (see the module comment). Button handlers return an action tuple
    for the caller to run over the network, or None:
      ("open", qid) / ("release", qid) / ("answer", qid, answers)   agent questions
      ("confirm", action_id) / ("cancel", action_id)                 pending action
    long_b() in detail returns the session key to dismiss."""

    def __init__(self):
        self.screen = "home"
        self.cursor = 0  # home row index
        self.cursor_key = None  # session key under the home cursor (survives reordering)
        self.detail_key = None
        self.dcur = 0  # detail entry cursor
        self.scur = 0  # system entry cursor
        self.summary = None
        self.online = False
        self.error = ""
        self.muted = False
        self.focus = False
        self.message = ""  # current toast line (stands in for speech output: no TTS API)
        self.last_message = ""
        # Execute action awaiting a physical button press (ADR-017): {"id", "preview"} or None.
        self.pending = None
        self.question = None  # GET /api/questions/<id> view while answering
        self.q_from = "home"
        self.qi = 0  # question index within the set
        self.qcur = 0  # cursor over question_entries()
        self.picks = []  # chosen option index per answered question
        self.confirming = False
        self.flash = None  # short robot reaction mood, shown for flash_ms
        self.flash_ms = 0

    # --- data ------------------------------------------------------------------------------

    def items(self):
        """Sessions in home order: those with an answerable question first, then server order
        (attention queue, then active sessions)."""
        if not self.summary:
            return []
        sessions = self.summary.get("sessions", [])
        return [s for s in sessions if s.get("q")] + [s for s in sessions if not s.get("q")]

    def home_rows(self):
        return self.items() + [None]  # None = the "system" row

    def selected(self):
        """Session under the cursor (home) or the one shown in detail; None on the system row."""
        if self.screen == "detail":
            return self.detail_session()
        rows = self.home_rows()
        return rows[min(self.cursor, len(rows) - 1)]

    def detail_session(self):
        for s in self.items():
            if s.get("k") == self.detail_key:
                return s
        return None

    def _set_cursor(self, i):
        rows = self.home_rows()
        self.cursor = i % len(rows)
        row = rows[self.cursor]
        self.cursor_key = row.get("k") if row else SYSTEM_KEY

    def set_summary(self, summary):
        self.summary = summary
        self.online = True
        self.error = ""
        rows = self.home_rows()
        keys = [r.get("k") if r else SYSTEM_KEY for r in rows]
        if self.cursor_key in keys:
            self.cursor = keys.index(self.cursor_key)
        else:
            self._set_cursor(min(self.cursor, len(rows) - 1))
        if self.screen == "detail" and self.detail_session() is None:
            self.screen = "home"
            self.say("Session closed.")
        if self.question is not None and self.screen != "question":
            self.question = None  # left the screen another way (e.g. a voice action)
        if self.question is not None:
            qid = self.question.get("id")
            if not any(s.get("q") == qid for s in summary.get("sessions", [])):
                self.close_question("Question closed.")

    def set_offline(self, error):
        self.online = False
        self.error = error

    def set_pending(self, action_id, preview):
        if action_id:
            self.pending = {"id": action_id, "preview": preview or "Confirm action?"}

    def _decide(self, decision):
        """While an action is pending, A confirms and B cancels. Returns (decision, id)."""
        action_id = self.pending["id"]
        self.pending = None
        return (decision, action_id)

    # --- entries of the list screens -------------------------------------------------------

    def detail_entries(self):
        """[(kind, label)] below the session info."""
        s = self.detail_session() or {}
        entries = []
        if s.get("q"):
            entries.append(("answer", "Answer question"))
        if s.get("att"):
            entries.append(("dismiss", "Dismiss (hold B)"))
        entries.append(("back", BACK))
        return entries

    def system_entries(self):
        return [
            ("mute", "Mute: %s" % ("on" if self.muted else "off")),
            ("focus", "Focus: %s" % ("on" if self.focus else "off")),
            ("back", BACK),
        ]

    # --- agent questions (ADR-015) ---------------------------------------------------------

    def open_question(self, view):
        self.q_from = self.screen if self.screen in ("home", "detail") else "home"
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
            if self.screen == "detail" and self.detail_session() is None:
                self.screen = "home"
        self.say(message)

    def current_question(self):
        qs = (self.question or {}).get("questions") or []
        return qs[self.qi] if self.qi < len(qs) else None

    def question_entries(self):
        """[(kind, value, label)] for the current question: its options, then terminal, back."""
        q = self.current_question()
        entries = []
        if q:
            for i, o in enumerate(q.get("options") or []):
                entries.append(("opt", i, o.get("label", "?")))
        entries.append(("term", None, TERMINAL))
        entries.append(("back", None, BACK))
        return entries

    def _restart_question(self):
        self.confirming = False
        self.qi = 0
        self.qcur = 0
        self.picks = []

    def _question_a(self, delta):
        if self.confirming:
            self._restart_question()
            return
        self.qcur = (self.qcur + delta) % len(self.question_entries())

    def _question_b(self):
        if self.confirming:
            self._restart_question()
            return None
        kind, value, _ = self.question_entries()[self.qcur]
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

    def _question_long_b(self):
        """Hold B on the confirm screen sends the answer; nothing else is sent by a hold."""
        if not self.confirming:
            return None
        return ("answer", self.question.get("id"), [{"option": i} for i in self.picks])

    # --- buttons ---------------------------------------------------------------------------

    def _move(self, delta):
        if self.screen == "question":
            self._question_a(delta)
        elif self.screen == "detail":
            self.dcur = (self.dcur + delta) % len(self.detail_entries())
        elif self.screen == "system":
            self.scur = (self.scur + delta) % len(self.system_entries())
        else:
            self._set_cursor(self.cursor + delta)

    def press_a(self):
        """Move the cursor down. While an action is pending, A confirms it instead."""
        if self.pending:
            return self._decide("confirm")
        self._move(1)
        return None

    def long_a(self):
        """Move the cursor up (button equivalent of "previous session" on the home list)."""
        if self.pending:
            return None
        self._move(-1)
        return None

    def press_b(self):
        """Pick the highlighted row. While an action is pending, B cancels it."""
        if self.pending:
            return self._decide("cancel")
        if self.screen == "question":
            return self._question_b()
        if self.screen == "detail":
            entries = self.detail_entries()
            kind = entries[min(self.dcur, len(entries) - 1)][0]
            if kind == "answer":
                return ("open", (self.detail_session() or {}).get("q"))
            if kind == "dismiss":
                self.say("Hold B to dismiss.")
            else:
                self.screen = "home"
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
        row = self.selected()
        if row is None:
            self._open_system()
        elif row.get("q"):
            return ("open", row.get("q"))
        else:
            self._open_detail(row.get("k"))
        return None

    def long_b(self):
        """Hold B. Question confirm screen: returns ("answer", id, answers). Detail of a session
        that needs attention: returns its key to dismiss. Nothing else is sent by a hold, and a
        hold is ignored while an action is pending (it can never answer a hidden question)."""
        if self.pending:
            return None
        if self.screen == "question":
            return self._question_long_b()
        if self.screen == "detail":
            s = self.detail_session()
            if s and s.get("att"):
                return s.get("k")
        return None

    def _open_detail(self, key):
        self.detail_key = key
        self.dcur = 0
        self.screen = "detail"

    def _open_system(self):
        self.scur = 0
        self.screen = "system"

    # --- voice / device actions (see voice.py) ---------------------------------------------

    def say(self, text):
        """Output a short response. Shown on screen; spoken once a TTS API is verified."""
        if text:
            self.message = text
            self.last_message = text

    def clear_message(self):
        self.message = ""

    def react(self, mood, ms=REACT_MS):
        """Show a robot reaction (e.g. happy after an answer) for `ms` milliseconds."""
        self.flash = mood
        self.flash_ms = ms

    def tick(self, elapsed_ms):
        """Advance reaction time. True when a reaction just ended (the screen needs a redraw)."""
        if not self.flash:
            return False
        self.flash_ms -= elapsed_ms
        if self.flash_ms > 0:
            return False
        self.flash = None
        return True

    def answered(self, status, body):
        """After POST /api/questions/<id>/answer: close the screen, toast, and react."""
        self.close_question(answer_message(status, body))
        self.react("happy" if status == 200 else "sad")

    def set_muted(self, on, announce=True):
        self.muted = on
        if announce:
            self.say("Notifications muted." if on else "Notifications on.")

    def set_focus(self, on, announce=True):
        self.focus = on
        if announce:
            self.say("Focus mode on." if on else "Focus mode off.")

    def show_attention(self):
        """Home with the cursor on the first session that needs attention."""
        self.screen = "home"
        first = 0
        for i, s in enumerate(self.items()):
            if s.get("att") or s.get("q"):
                first = i
                break
        self._set_cursor(first)

    def step_session(self, delta):
        """Next/previous session. Home: moves the cursor (skips the system row). Detail: shows
        the next/previous session. Elsewhere: opens home on the first/last session."""
        items = self.items()
        n = len(items)
        if self.screen == "detail" and n:
            keys = [s.get("k") for s in items]
            i = keys.index(self.detail_key) if self.detail_key in keys else 0
            self._open_detail(keys[(i + delta) % n])
            return
        if self.screen != "home":
            self.screen = "home"
            self._set_cursor(0 if delta > 0 or not n else n - 1)
            return
        if n:
            i = self.cursor if self.cursor < n else (-1 if delta > 0 else 0)
            self._set_cursor((i + delta) % n)

    def select_key(self, key):
        for s in self.items():
            if s.get("k") == key:
                self._open_detail(key)
                return
        self.screen = "home"


# --- rendering ---------------------------------------------------------------------------------


def render(nav, system_lines=()):
    """Returns (title, [(text, color), ...], (hint, color)) for the current screen. The body has
    at most BODY_ROWS lines, BAND_ROWS fewer when the robot band is shown above it (see band());
    the toast, if any, is its last line."""
    title, lines, hint = _render(nav, system_lines)
    rows = BODY_ROWS - (BAND_ROWS if band(nav) else 0)
    lines = lines[: rows - 1 if nav.message else rows]
    if nav.message:
        lines = lines + [(clip(nav.message), ACCENT)]
    return clip(title, TITLE_CHARS), lines, (clip(hint), DIM)


def _wrap(text, width=MAX_CHARS, max_lines=4):
    lines, line = [], ""
    for word in (text or "").split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = (line + " " + word).strip()
    if line:
        lines.append(line)
    return [clip(l, width) for l in lines[:max_lines]]


def _entries(labels, cur):
    """List rows with a ">" cursor: [(text, color)]."""
    out = []
    for i, (kind, label) in enumerate(labels):
        sel = i == cur
        color = SELECT if sel else (DIM if kind in ("back", "term") else WHITE)
        out.append((clip(("> " if sel else "  ") + label), color))
    return out


def _window(rows, cur, size):
    """Slice of `rows` of length `size` that keeps index `cur` visible; returns (start, slice)."""
    start = max(0, min(cur - size + 1, len(rows) - size)) if cur >= size else 0
    return start, rows[start : start + size]


def _flags(nav):
    return ("M" if nav.muted else "") + ("F" if nav.focus else "")


def _render(nav, system_lines):
    s = nav.summary or {}
    if nav.pending:
        body = [(l, WHITE) for l in _wrap(nav.pending["preview"])]
        return ("CONFIRM ACTION", body + [("", DIM), ("A confirm  B cancel", YELLOW)], "A confirm  B cancel")
    if not nav.online and nav.screen in ("home", "detail"):
        lines = [("x server unreachable", RED), (clip(nav.error), DIM), ("", DIM), ("> System", SELECT)]
        return ("VIBEOS  offline", lines, "B open system")

    if nav.screen == "question":
        return _render_question(nav)
    if nav.screen == "detail":
        return _render_detail(nav)
    if nav.screen == "system":
        return _render_system(nav, system_lines)

    # home (below the robot band, if shown: then without the spacer row)
    att = s.get("attention", 0)
    status = "%d active  %d need you" % (s.get("active", 0), att)
    lines = [(clip(status), YELLOW if att else GREEN if s.get("active") else DIM)]
    if band(nav):
        size = BODY_ROWS - BAND_ROWS - 2  # status, toast
    else:
        lines.append(("", DIM))
        size = BODY_ROWS - 3  # status, spacer, toast
    rows = nav.home_rows()
    start, visible = _window(rows, nav.cursor, size)
    for i, it in enumerate(visible):
        sel = start + i == nav.cursor
        mark = ">" if sel else " "
        if it is None:
            lines.append(("%s = System" % mark, SELECT if sel else DIM))
            continue
        glyph, color, label = session_look(it)
        text = "%s%s %-11s %s" % (mark, glyph, clip(it.get("p") or "?", 11), label)
        lines.append((clip(text), SELECT if sel else color))
    if len(rows) == 1:
        lines.insert(len(lines) - 1, ("  no active sessions", DIM))
    title = "VIBEOS"
    if _flags(nav):
        title += "  [%s]" % _flags(nav)
    return (title, lines, "A move  B open  hold A up")


def _render_detail(nav):
    it = nav.detail_session() or {}
    glyph, color, label = session_look(it)
    lines = [
        (clip("%s  %s ago" % (it.get("a", "?"), fmt_ago(it.get("ago", 0)))), DIM),
        (clip("%s %s" % (glyph, label)), color),
    ]
    lines += [(l, WHITE) for l in _wrap(it.get("t"), max_lines=2)]
    if it.get("att"):
        why = "%s: %s" % (it["att"], it.get("why", ""))
        lines += [(l, ATT_COLOR.get(it["att"], YELLOW)) for l in _wrap(why, max_lines=2)]
    lines.append(("", DIM))
    lines += _entries(nav.detail_entries(), nav.dcur)
    hint = "B pick  hold B = dismiss" if it.get("att") else "A move  B pick"
    return (it.get("p") or "SESSION", lines, hint)


def _render_system(nav, system_lines):
    lines = [
        ("* online" if nav.online else "x offline", GREEN if nav.online else RED),
    ]
    if nav.error:
        lines.append((clip(nav.error), RED))
    for line in system_lines:
        lines.append((clip(line), DIM))
    lines.append(("", DIM))
    lines += _entries(nav.system_entries(), nav.scur)
    return ("SYSTEM", lines, "A move  B toggle")


def _render_question(nav):
    view = nav.question or {}
    qs = view.get("questions") or []
    if nav.confirming:
        lines = [(clip("to %s (%s)" % (view.get("project") or "?", view.get("agent") or "?")), DIM)]
        for i, pick in enumerate(nav.picks[:4]):
            q = qs[i] if i < len(qs) else {}
            opts = q.get("options") or []
            label = opts[pick].get("label", "?") if pick < len(opts) else "?"
            head = q.get("header") or "Q%d" % (i + 1)
            lines.append((clip("%s: %s" % (head, label)), SELECT))
        lines.append(("", DIM))
        lines.append(("hold B  send", YELLOW))
        lines.append(("A or B  start over", DIM))
        return ("SEND ANSWER?", lines, "hold B send  A/B redo")
    q = nav.current_question() or {}
    text = _wrap(q.get("question", ""), max_lines=3)
    lines = [(l, WHITE) for l in text] + [("", DIM)]
    entries = nav.question_entries()
    size = BODY_ROWS - len(lines) - 1  # keep a row for the toast
    start, visible = _window(entries, nav.qcur, size)
    for i, (kind, _, label) in enumerate(visible):
        n = start + i
        sel = n == nav.qcur
        color = SELECT if sel else (WHITE if kind == "opt" else DIM)
        lines.append((clip("%s%d. %s" % ("> " if sel else "  ", n + 1, label)), color))
    title = "? %s %d/%d" % (q.get("header", ""), nav.qi + 1, len(qs))
    hint = "A move  B pick (one)" if q.get("multiSelect") else "A move  B pick"
    return (title, lines, hint)


# Pixel faces: a copy of assets/robot/faces.json (tests/test_robot.py checks they match).
FACES = {
    "idle": {
        "color": 0xFFC79E,
        "accent": 0xD97757,
        "say": "All quiet.",
        "pixels": (
            "................",
            "................",
            "...##......##...",
            "..####....####..",
            "..####....####..",
            "..####....####..",
            "...##......##...",
            ".....#....#.....",
            "......####......",
            "................",
        ),
    },
    "blink": {
        "color": 0xFFC79E,
        "accent": 0xD97757,
        "say": "All quiet.",
        "pixels": (
            "................",
            "................",
            "................",
            "................",
            "................",
            "..####....####..",
            "................",
            ".....#....#.....",
            "......####......",
            "................",
        ),
    },
    "thinking": {
        "color": 0x7AA2F7,
        "accent": 0xB1B9F9,
        "say": "Agents at work.",
        "pixels": (
            "................",
            "....##......##..",
            "...####....####.",
            "...####....####.",
            "...####....####.",
            "....##......##..",
            "................",
            "................",
            "......###.......",
            "................",
        ),
    },
    "asking": {
        "color": 0xF2C14E,
        "accent": 0xFFC79E,
        "say": "A question for you.",
        "pixels": (
            "................",
            "..........####..",
            "...##...........",
            "..####......##..",
            "..####.....####.",
            "..####.....####.",
            "...##.......##..",
            "................",
            ".......##.......",
            ".......##.......",
        ),
    },
    "alert": {
        "color": 0xF2C14E,
        "accent": 0xFF6B80,
        "say": "Needs your OK.",
        "pixels": (
            "................",
            "..####....####..",
            "..####....####..",
            "..####....####..",
            "..####....####..",
            "..####....####..",
            "................",
            "......####......",
            "......#..#......",
            "......####......",
        ),
    },
    "sad": {
        "color": 0xFF6B80,
        "accent": 0x7AA2F7,
        "say": "A session failed.",
        "pixels": (
            "................",
            "................",
            "....##....##....",
            "..##........##..",
            "..####....####..",
            "..####....####..",
            "...o............",
            "...o............",
            "......####......",
            ".....#....#.....",
        ),
    },
    "happy": {
        "color": 0x4EBA65,
        "accent": 0xD97757,
        "say": "All done. Nice!",
        "pixels": (
            "................",
            "................",
            "...##......##...",
            "..#..#....#..#..",
            ".#....#..#....#.",
            "................",
            ".oo..........oo.",
            "....#......#....",
            ".....######.....",
            "................",
        ),
    },
    "sleepy": {
        "color": 0x8A8A8A,
        "accent": 0xB1B9F9,
        "say": "No sessions. Napping.",
        "pixels": (
            ".............ooo",
            "..............o.",
            ".............ooo",
            "................",
            "................",
            "..####....####..",
            "................",
            "................",
            ".......##.......",
            "................",
        ),
    },
    "offline": {
        "color": 0x5A5A5A,
        "accent": 0xFF6B80,
        "say": "Lost the server.",
        "pixels": (
            "................",
            "................",
            "..#..#....#..#..",
            "...##......##...",
            "...##......##...",
            "..#..#....#..#..",
            "................",
            "................",
            ".....######.....",
            "................",
        ),
    },
}
