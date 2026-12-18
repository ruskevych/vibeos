# Pure UI logic for the K10 client: navigation state, rendering to text lines, LED colors.
# No hardware imports here, so it runs (and is unit-tested) under CPython too.

SCREENS = ("overview", "sessions", "attention", "system")

LED_COLORS = {
    "error": 0xFF0000,  # red: a session failed
    "attention": 0xFFB000,  # yellow: approval / input / review needed
    "working": 0x0040FF,  # blue: agents actively working
    "ok": 0x00FF40,  # green: sessions alive, nothing to do
    "idle": None,  # off
}

WHITE = 0xFFFFFF
DIM = 0x8899AA
ACCENT = 0x36E2FF
YELLOW = 0xFFCC4D
RED = 0xFF5C6C
GREEN = 0x3DDC84

ATT_COLOR = {"approval": YELLOW, "input": YELLOW, "error": RED, "review": GREEN}
MAX_CHARS = 26  # ~240px wide at font_size 16 (unverified on hardware; tune in one place)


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
QUESTION_ROWS = 5  # entry rows visible on the question screen (2 more lines hold the question)


def answer_message(status, body):
    """Toast after POST /api/questions/<id>/answer (ADR-015)."""
    if status == 200:
        return "Already sent." if body and body.get("duplicate") else "Answer sent."
    if status == 409:
        return "Already answered or closed."
    if status == 404:
        return "Question closed."
    return "Send failed (HTTP %d)" % status


class Nav:
    """Two-button navigation. A = next, B = select/back, long B = dismiss.
    Agent questions (ADR-015): B on a session with a question returns ("open", id); on the
    question screen A moves, B picks, and a final hold of B returns ("answer", id, answers)."""

    def __init__(self):
        self.screen = "overview"
        self.cursor = 0
        self.detail_from = "sessions"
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
        self.q_from = "attention"
        self.qi = 0  # question index within the set
        self.qcur = 0  # cursor over question_entries()
        self.picks = []  # chosen option index per answered question
        self.confirming = False

    def set_pending(self, action_id, preview):
        if action_id:
            self.pending = {"id": action_id, "preview": preview or "Confirm action?"}

    def _decide(self, decision):
        """While an action is pending, A confirms and B cancels. Returns (decision, id)."""
        action_id = self.pending["id"]
        self.pending = None
        return (decision, action_id)

    def items(self):
        if not self.summary:
            return []
        sessions = self.summary.get("sessions", [])
        if self.screen == "attention" or (self.screen == "detail" and self.detail_from == "attention"):
            return [s for s in sessions if s.get("att")]
        return sessions

    def selected(self):
        items = self.items()
        if not items:
            return None
        return items[min(self.cursor, len(items) - 1)]

    def set_summary(self, summary):
        self.summary = summary
        self.online = True
        self.error = ""
        n = len(self.items())
        if self.cursor >= n:
            self.cursor = max(0, n - 1)
        if self.question is not None and self.screen != "question":
            self.question = None  # left the screen another way (e.g. a voice action)
        if self.question is not None:
            qid = self.question.get("id")
            if not any(s.get("q") == qid for s in summary.get("sessions", [])):
                self.close_question("Question closed.")

    # --- agent questions (ADR-015) ---------------------------------------------------------

    def open_question(self, view):
        self.q_from = self.screen if self.screen in ("sessions", "attention") else "attention"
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

    def _question_a(self):
        if self.confirming:
            self._restart_question()
            return
        self.qcur = (self.qcur + 1) % len(self.question_entries())

    def _restart_question(self):
        self.confirming = False
        self.qi = 0
        self.qcur = 0
        self.picks = []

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

    def set_offline(self, error):
        self.online = False
        self.error = error

    def press_a(self):
        # A pending action (modal confirm screen) wins over everything, incl. the question screen.
        if self.pending:
            return self._decide("confirm")
        if self.screen == "question":
            self._question_a()
            return
        if self.screen in ("sessions", "attention", "detail") and len(self.items()) > 1:
            self.cursor = (self.cursor + 1) % len(self.items())
            if self.screen != "detail" and self.cursor == 0:
                self._next_screen()
            return
        if self.screen == "detail":
            return
        self._next_screen()

    def _next_screen(self):
        i = SCREENS.index(self.screen) if self.screen in SCREENS else 0
        self.screen = SCREENS[(i + 1) % len(SCREENS)]
        self.cursor = 0

    def say(self, text):
        """Output a short response. Shown on screen; spoken once a TTS API is verified."""
        if text:
            self.message = text
            self.last_message = text

    def clear_message(self):
        self.message = ""

    def set_muted(self, on, announce=True):
        self.muted = on
        if announce:
            self.say("Notifications muted." if on else "Notifications on.")

    def set_focus(self, on, announce=True):
        self.focus = on
        if announce:
            self.say("Focus mode on." if on else "Focus mode off.")

    def show_attention(self):
        self.screen = "attention"
        self.cursor = 0

    def step_session(self, delta):
        """Next/previous session; opens the session list if not already browsing one."""
        if self.screen not in ("sessions", "attention", "detail"):
            self.screen = "sessions"
            self.cursor = 0 if delta > 0 else max(0, len(self.items()) - 1)
            return
        n = len(self.items())
        if n:
            self.cursor = (self.cursor + delta) % n

    def select_key(self, key):
        self.screen = "sessions"
        for i, s in enumerate(self.items()):
            if s.get("k") == key:
                self.cursor = i
                self.detail_from = "sessions"
                self.screen = "detail"
                return

    def long_a(self):
        """Button equivalent of "previous session"."""
        if self.screen == "question":
            return
        self.step_session(-1)

    def press_b(self):
        """Returns an action tuple for the caller (network), or None. While an action is pending,
        that is ("cancel", action_id); otherwise a question action ("open"/"answer"/"release")."""
        if self.pending:
            return self._decide("cancel")
        if self.screen == "question":
            return self._question_b()
        if self.screen in ("sessions", "attention"):
            s = self.selected()
            if s and s.get("q"):
                return ("open", s.get("q"))
        if self.screen == "overview":
            self.screen = "attention" if self.summary and self.summary.get("attention") else "sessions"
            self.cursor = 0
        elif self.screen in ("sessions", "attention"):
            if self.selected():
                self.detail_from = self.screen
                self.screen = "detail"
        elif self.screen == "detail":
            self.screen = self.detail_from
        else:
            self.screen = "overview"

    def long_b(self):
        """Hold B. Overview: toggle mute. System: toggle focus. Attention/Detail: returns the
        session key whose attention should be dismissed (the caller does the network call).
        Question confirm screen: returns ("answer", id, answers). Ignored while an action is
        pending, so a hold can never answer a question hidden behind the confirm screen."""
        if self.pending:
            return None
        if self.screen == "question":
            return self._question_long_b()
        if self.screen == "overview":
            self.set_muted(not self.muted)
        elif self.screen == "system":
            self.set_focus(not self.focus)
        elif self.screen in ("attention", "detail"):
            s = self.selected()
            if s and s.get("att"):
                return s.get("k")
        return None


def render(nav, system_lines=()):
    """Returns (title, [(text, color), ...]) for the current screen, plus the toast line."""
    title, lines = _render(nav, system_lines)
    if nav.message:
        lines = lines[:7] + [(clip(nav.message), ACCENT)]
    return title, lines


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


def _render(nav, system_lines):
    s = nav.summary or {}
    if nav.pending:
        body = [(l, WHITE) for l in _wrap(nav.pending["preview"])]
        return ("CONFIRM", body + [("", DIM), ("A confirm  B cancel", YELLOW)])
    if not nav.online and nav.screen != "system":
        return ("OFFLINE", [("Server unreachable", RED), (clip(nav.error), DIM), ("", DIM), ("A: system screen", DIM)])

    if nav.screen == "overview":
        return (
            "VIBEOS",
            [
                ("%d active sessions" % s.get("active", 0), WHITE),
                ("%d need attention" % s.get("attention", 0), YELLOW if s.get("attention") else DIM),
                ("status: %s" % s.get("indicator", "?"), ACCENT),
                (("muted " if nav.muted else "") + ("focus" if nav.focus else ""), DIM),
                ("A next  B open", DIM),
            ],
        )

    if nav.screen in ("sessions", "attention"):
        items = nav.items()
        title = "ATTENTION" if nav.screen == "attention" else "SESSIONS"
        if not items:
            return (title, [("Nothing here.", DIM)])
        lines = []
        for i, it in enumerate(items[:7]):
            mark = ">" if i == nav.cursor else " "
            color = ATT_COLOR.get(it.get("att"), WHITE)
            state = "ask" if it.get("q") else (it.get("att") or it.get("s"))
            lines.append((clip("%s%s %s" % (mark, it.get("p") or "?", state)), color))
        return ("%s %d/%d" % (title, nav.cursor + 1, len(items)), lines)

    if nav.screen == "question":
        return _render_question(nav)

    if nav.screen == "detail":
        it = nav.selected()
        if not it:
            return ("DETAIL", [("Session gone.", DIM)])
        lines = [
            (clip(it.get("a")), ACCENT),
            (clip(it.get("p")), WHITE),
            (clip("status " + it.get("s", "?")), WHITE),
            (clip(it.get("t")), DIM),
            (clip(it.get("t", "")[MAX_CHARS - 1 :]), DIM),
            ("%s ago" % fmt_ago(it.get("ago", 0)), DIM),
        ]
        if it.get("att"):
            lines.append((clip("! %s: %s" % (it["att"], it.get("why", ""))), ATT_COLOR.get(it["att"], YELLOW)))
            lines.append(("hold B: dismiss", DIM))
        return ("DETAIL", lines)

    # system
    lines = [
        ("online" if nav.online else "OFFLINE", GREEN if nav.online else RED),
        ("focus %s  mute %s" % ("on" if nav.focus else "off", "on" if nav.muted else "off"), DIM),
    ]
    if nav.error:
        lines.append((clip(nav.error), RED))
    for line in system_lines:
        lines.append((clip(line), DIM))
    return ("SYSTEM", lines)


def _render_question(nav):
    view = nav.question or {}
    qs = view.get("questions") or []
    if nav.confirming:
        lines = [(clip("Send to %s:" % (view.get("project") or "?")), WHITE)]
        for i, pick in enumerate(nav.picks[:4]):
            opts = qs[i].get("options") or [] if i < len(qs) else []
            label = opts[pick].get("label", "?") if pick < len(opts) else "?"
            lines.append((clip("> " + label), ACCENT))
        lines.append(("hold B: send", YELLOW))
        lines.append(("B or A: start over", DIM))
        return ("CONFIRM", lines)
    q = nav.current_question() or {}
    text = q.get("question", "")
    lines = [(clip(text), WHITE), (clip(text[MAX_CHARS - 1 :]), WHITE)]
    entries = nav.question_entries()
    start = max(0, nav.qcur - QUESTION_ROWS + 1)
    for i, (kind, _, label) in enumerate(entries[start : start + QUESTION_ROWS]):
        mark = ">" if start + i == nav.qcur else " "
        lines.append((clip(mark + label), ACCENT if kind == "opt" else DIM))
    title = "Q%d/%d %s" % (nav.qi + 1, len(qs), q.get("header", ""))
    if q.get("multiSelect"):
        title += " (1)"
    return (clip(title, 20), lines)
