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


def led_color(summary, online):
    if not online or summary is None:
        return None
    return LED_COLORS.get(summary.get("indicator"), None)


class Nav:
    """Two-button navigation. A = next, B = select/back, long B = dismiss."""

    def __init__(self):
        self.screen = "overview"
        self.cursor = 0
        self.detail_from = "sessions"
        self.summary = None
        self.online = False
        self.error = ""
        self.last_ok_ms = None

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

    def press_b(self):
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
        """Returns the session key to dismiss, if the current selection has attention."""
        if self.screen in ("attention", "detail"):
            s = self.selected()
            if s and s.get("att"):
                return s.get("k")
        return None


def render(nav, system_lines=()):
    """Returns (title, [(text, color), ...]) for the current screen."""
    s = nav.summary or {}
    if not nav.online and nav.screen != "system":
        return ("OFFLINE", [("Server unreachable", RED), (clip(nav.error), DIM), ("", DIM), ("A: system screen", DIM)])

    if nav.screen == "overview":
        return (
            "VIBEOS",
            [
                ("%d active sessions" % s.get("active", 0), WHITE),
                ("%d need attention" % s.get("attention", 0), YELLOW if s.get("attention") else DIM),
                ("status: %s" % s.get("indicator", "?"), ACCENT),
                ("", DIM),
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
    lines = [("online" if nav.online else "OFFLINE", GREEN if nav.online else RED)]
    if nav.error:
        lines.append((clip(nav.error), RED))
    for line in system_lines:
        lines.append((clip(line), DIM))
    return ("SYSTEM", lines)
