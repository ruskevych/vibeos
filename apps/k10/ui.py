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


class Nav:
    """Two-button navigation. A = next, B = select/back, long B = dismiss."""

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
        # Execute action awaiting a physical button press (ADR-016): {"id", "preview"} or None.
        self.pending = None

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

    def set_offline(self, error):
        self.online = False
        self.error = error

    def press_a(self):
        if self.pending:
            return self._decide("confirm")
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
        self.step_session(-1)

    def press_b(self):
        if self.pending:
            return self._decide("cancel")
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
        session key whose attention should be dismissed (the caller does the network call)."""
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
            lines.append((clip("%s%s %s" % (mark, it.get("p") or "?", it.get("att") or it.get("s"))), color))
        return ("%s %d/%d" % (title, nav.cursor + 1, len(items)), lines)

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
