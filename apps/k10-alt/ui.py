"""Beacon state and physical gestures. Only Keys.tick can turn a hold into a POST intent."""
from faces import FACES

HOLD_MS = 800
DICTATE_MS = 1500  # Both keys held this long on Details records a prompt for that session (ADR-030).
QUIET_MS = 8000  # Home does not move by itself this soon after the user's last A on Home (ADR-035).
MIN_CLIP_MS = 600  # Recording stops when a key is let go (ADR-033); a shorter clip is never uploaded.
# A resumed run must not race a turn or a dialog in the user's own window.
BUSY = ("starting", "working", "waiting_for_approval", "waiting_for_input")
SYSTEM = ("system", "")
BLUE, GOLD, AMBER, RED, VIOLET = 0x528DFF, 0xFFDC48, 0xFF780C, 0xFF2440, 0x903EFF


def working(s):
    return s.get("s") in ("working", "starting")


def mood(nav):
    if nav.online is None:
        return "thinking"
    if not nav.online:
        return "offline"
    if nav.screen in ("confirm", "permit"):
        return "alert"
    if nav.screen == "voice":
        return "thinking" if nav.stage == "waiting" else "idle"
    if nav.flash:
        return nav.flash
    attention = [s.get("att") for s in nav.sessions]
    if nav.actions or "approval" in attention:
        return "alert"
    if nav.summary.get("questions") or "input" in attention or any(s.get("q") for s in nav.sessions):
        return "asking"
    if "error" in attention:
        return "sad"
    if any(working(s) for s in nav.sessions):
        return "thinking"
    if not nav.sessions:
        return "sleepy"
    if "review" in attention or all(s.get("s") == "completed" for s in nav.sessions):
        return "happy"
    return "idle"


def speech(nav):
    if nav.online is None:
        return "Just a moment."
    if nav.message:
        return nav.message
    face = mood(nav)
    if face == "thinking":
        n = sum(1 for s in nav.sessions if working(s))
        return "%d agent%s at work." % (n, "" if n == 1 else "s")
    if face == "alert" and not nav.actions:
        return "Check the terminal."
    if face == "happy" and any(s.get("att") for s in nav.sessions):
        return "Ready for review."
    return FACES[face]["say"]


LIMIT_WINDOWS = (("h5", "5h"), ("d7", "7d"))


def limits(summary):
    """Claude usage windows the server knows (ADR-028): (label, percent used, seconds to reset)."""
    lim = (summary or {}).get("lim") or {}
    return [(label, lim[key], lim.get(key + "r", 0)) for key, label in LIMIT_WINDOWS if key in lim]


def animation(face, tick):
    # tick advances once per 250 ms at most, including after a blocking poll.
    blink = face in ("idle", "happy") and tick % 37 in (12, 31)
    look = (-1, 0, 1, 0)[(tick // 2) % 4] if face == "thinking" else 0
    lamp = face not in ("thinking", "asking", "alert") or tick % 4 < 2
    return blink, look, lamp, face != "sleepy" or tick % 8 < 5


def lights(nav, talking=False):
    if talking:
        return (BLUE,) * 3  # Both keys are counting towards a recording.
    if nav.screen == "voice" and nav.stage == "listening":
        return (RED,) * 3  # The microphone is on.
    if not nav.online:
        return (VIOLET,) * 3
    work = any(working(s) for s in nav.sessions)
    decision = nav.actions or nav.summary.get("questions") or any(s.get("q") for s in nav.sessions)
    reasons = [s.get("att") for s in nav.sessions if s.get("att") and not s.get("q")]
    alert = any(r != "review" or not nav.focus for r in reasons)
    error = "error" in reasons or nav.summary.get("indicator") == "error"
    return (BLUE if work else 0, GOLD if decision else 0, RED if error else AMBER if alert else 0)


def urgent(summary):
    ids = [("action", a["id"]) for a in summary.get("actions", [])]
    for s in summary["sessions"]:
        if s.get("q"):
            ids.append(("question", s["q"]))
        elif s.get("att") in ("approval", "input", "error"):
            ids.append((s["k"], s["att"]))
    return ids


def needs(summary):
    """(identity, track key) of everything that needs the user. A new identity is a new arrival:
    a finished turn after an approval is new, the same review seen on the next poll is not."""
    out = [(("action", a["id"]), ("action", a["id"])) for a in summary.get("actions", [])]
    for s in summary["sessions"]:
        if s.get("q"):
            out.append((("question", s["q"]), ("question", s["q"])))
        elif s.get("att"):
            out.append(((s["k"], s["att"]), ("session", s["k"])))
    return out


# LVGL text_get_width on DFRobot 0.9.8, font_k10_16/24, zero letter spacing.
# Integer pixel advances for printable ASCII. Reserve a full cell for other glyphs.
TEXT_WIDTH = 212
ADV16 = bytes((
    3, 3, 6, 7, 7, 9, 9, 3, 4, 4, 5, 7, 3, 4, 3, 3,  # 32-47
    7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 3, 3, 7, 7, 7, 7,  # 48-63
    12, 8, 8, 8, 8, 7, 6, 8, 8, 3, 7, 8, 7, 10, 8, 9,  # 64-79
    8, 9, 8, 8, 7, 8, 8, 12, 8, 7, 7, 4, 3, 4, 7, 7,  # 80-95
    4, 7, 7, 7, 7, 7, 4, 7, 7, 3, 3, 7, 3, 11, 7, 7,  # 96-111
    7, 7, 5, 7, 4, 7, 6, 10, 7, 6, 6, 5, 3, 5, 7,  # 112-126
))
ADV24 = bytes((
    7, 7, 11, 13, 13, 18, 17, 6, 8, 8, 9, 14, 7, 8, 7, 7,  # 32-47
    13, 13, 13, 13, 13, 13, 13, 13, 13, 13, 7, 7, 14, 14, 14, 15,  # 48-63
    23, 17, 17, 17, 17, 16, 15, 19, 17, 7, 13, 17, 15, 21, 17, 18,  # 64-79
    16, 18, 17, 16, 15, 17, 16, 23, 16, 15, 14, 8, 7, 8, 14, 13,  # 80-95
    8, 13, 15, 13, 15, 13, 8, 15, 15, 7, 7, 13, 7, 21, 15, 15,  # 96-111
    15, 15, 9, 13, 8, 15, 13, 19, 13, 13, 12, 9, 7, 9, 14,  # 112-126
))


def advance(c, size=16):
    i = ord(c) - 32
    if 0 <= i < 95:
        return (ADV16 if size == 16 else ADV24)[i]
    return size


def width(value, size=16):
    total = 0
    for c in value:
        total += advance(c, size)
    return total


def span(seconds):
    """Compact duration: 45s, 22m, 3h, 2d."""
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60)):
        if seconds >= size:
            return "%d%s" % (seconds // size, unit)
    return "%ds" % seconds


def question_left(seconds):
    return "%d:%02d left" % (seconds // 60, seconds % 60)


def lines(value):
    """Wrap at word boundaries, splitting long tokens without losing review text."""
    out, row, used = [], "", 0
    space = advance(" ")
    for word in value.split():
        if row and used + space + width(word) > TEXT_WIDTH:
            out.append(row)
            row, used = "", 0
        if row:
            row += " "
            used += space
        for c in word:
            px = advance(c)
            if used + px > TEXT_WIDTH:
                out.append(row)
                row, used = "", 0
            row += c
            used += px
    if row:
        out.append(row)
    return out


class Nav:
    BODY_ROWS = 11  # Question text rows per reading page (no key legends since ADR-032).

    def __init__(self, voice=False):
        self.has_voice = voice
        self.online = None  # The first poll has not completed yet.
        self.focus = self.muted = False
        self.screen = "home"
        self.summary = {}
        self.sessions, self.actions = [], []
        self.track = [SYSTEM]
        self.index = self.choice = self.needed = 0
        self.highlight = "Back"
        self.stage = self.reply = self.message = self.flash = ""
        self.clip_ms = 0
        self.command_key = ""
        self.unmatched = None
        self.notice_ms = self.quiet_ms = 0
        self.pending = None  # Track key that arrived needing the user and should come forward.
        self.action = self.question = None
        self.permission = None  # A held Claude permission prompt under review (ADR-040).
        self.picks = []
        self.rows, self.page = [], 0
        self.remaining = None
        self.target = ""  # Project a dictated prompt is for.
        self.target_key = ""  # ...and its session key, to record again from the confirm screen.
        self.back = "home"  # The screen a recording started from; its panel covers that screen.
        self.error = ""

    def home(self, message="", flash=""):
        self.screen = "home"
        self.choice = 0
        self.action = self.question = self.remaining = self.permission = None
        self.picks = []
        self.rows, self.page = [], 0
        self.stage = self.reply = self.target = self.target_key = ""
        self.clip_ms = 0
        self.command_key = ""
        self.unmatched = None
        self.back = "home"
        self.message, self.flash = message, flash
        self.notice_ms = 3000 if message or flash else 0

    def offline(self, reason):
        self.online = False
        self.error = reason
        self.summary, self.sessions, self.actions = {}, [], []
        self.track, self.index = [SYSTEM], 0
        self.pending = None
        if self.screen != "system":
            self.home()

    def update(self, summary):
        """Preserve the selected identity when polling reorders the track."""
        old = self.track[self.index]
        before = urgent(self.summary) if self.online else None
        seen = [ident for ident, _ in needs(self.summary)] if self.online else None
        self.summary, self.online = summary, True
        self.sessions = summary["sessions"]
        self.actions = summary.get("actions", [])
        track = [("action", a["id"]) for a in self.actions]
        for s in self.sessions:
            if s.get("q"):
                track.append(("question", s["q"]))
        # A question also has a session detail, but do not count its attention twice.
        for priority in (True, False):
            for s in self.sessions:
                if bool(s.get("att") and not s.get("q")) == priority:
                    track.append(("session", s["k"]))
        self.needed = len(self.actions) + sum(1 for s in self.sessions if s.get("att") or s.get("q"))
        preserve = old in track or (old == SYSTEM and len(self.track) > 1)
        self.track = track + [SYSTEM]
        self.index = self.track.index(old) if preserve else 0
        if seen is not None:
            now = needs(summary)
            fresh = [key for ident, key in now if ident not in seen]
            if self.pending not in [key for _, key in now]:
                self.pending = None  # Resolved elsewhere (dismissed, answered, expired).
            for key in track:  # Track order: the most urgent arrival wins.
                if key in fresh or key == self.pending:
                    self.pending = key
                    break
        if self.screen == "confirm":
            found = self.find("action", self.action["id"])
            if not found or found["preview"] != self.action["preview"]:
                self.home("Request changed.")
            else:
                self.remaining = found["exp"] * 1000
        elif self.screen == "permit":
            found = [x for x in self.sessions if x.get("pa") == self.permission["id"]]
            if not found:
                self.home("Request closed.")  # Answered in the terminal, expired or gone.
            else:
                self.remaining = (found[0].get("pe") or 0) * 1000
        elif self.question and ("question", self.question["id"]) not in track:
            self.home("Question closed.")
        elif self.screen == "session":
            if old not in track:
                self.home("Session ended.")
            elif self.highlight not in self.detail_actions():
                # Never turn a disappearing button into Send suggestion or Dismiss.
                self.select_detail("Back")
        return before is not None and not self.muted and any(k not in before for k in urgent(summary))

    def find(self, kind, key):
        field = "id" if kind == "action" else "q" if kind == "question" else "k"
        for item in self.actions if kind == "action" else self.sessions:
            if item.get(field) == key:
                return item

    def item(self):
        return self.find(*self.track[self.index])

    def select_detail(self, action):
        self.highlight = action
        self.message = self.flash = ""
        self.notice_ms = 0

    def detail_actions(self):
        s = self.item()
        actions = []
        if s.get("pa"):
            # A held permission prompt (ADR-040). Each opens a review; only its B hold sends.
            actions += ["Allow", "Deny"]
        if s.get("q"):
            actions.append("Answer")
        if s.get("nx") and not s.get("pa"):  # Claude waits on the prompt: a suggestion is refused.
            actions.append("Send suggestion")
        if s.get("att"):
            actions.append("Dismiss")
        if self.has_voice:
            actions.append("Talk")
        actions.append("Back")
        return actions

    def tick(self, elapsed, held=False):
        """held: a key is down or an edge is queued. Home never moves under a finger."""
        dirty = False
        if self.notice_ms:
            self.notice_ms = max(0, self.notice_ms - elapsed)
            if not self.notice_ms:
                self.flash = self.message = ""
                dirty = True
        self.quiet_ms = max(0, self.quiet_ms - elapsed)
        if self.pending and not held:
            dirty = self.forward() or dirty
        if self.remaining is not None:
            previous = self.remaining
            self.remaining -= elapsed
            dirty = dirty or previous // 1000 != self.remaining // 1000
            if self.remaining <= 0:
                self.home("Time expired.")
                dirty = True
        return dirty

    def forward(self):
        """Select the card that arrived needing the user (ADR-035). Only changes which Home card
        is shown: never opens, answers or sends. Waits for Home, a quiet moment after the
        user's last A, and the end of any notice; never leaves a more urgent card on screen."""
        key = self.pending
        if key not in self.track or self.track[self.index] == key:
            self.pending = None
            return False
        if self.screen != "home" or self.quiet_ms or self.notice_ms:
            return False
        target = self.track.index(key)
        if self.index < min(target, self.needed):
            return False  # The card on screen needs the user too and comes first.
        self.pending = None
        self.index = target
        s = self.item() if key[0] == "session" else None
        if key[0] == "action":
            note = "A request needs you."
        elif key[0] == "question":
            s = [x for x in self.sessions if x.get("q") == key[1]][0]
            note = "%s asks you." % s["p"]
        else:
            note = ("%s finished." if s.get("att") == "review" else "%s needs you.") % s["p"]
        self.message, self.flash, self.notice_ms = note, "", 3000
        return True

    def shake(self):
        if self.screen == "home" and self.online and self.index:
            self.index = 0
            return True
        return False

    def review(self, action):
        self.home()
        self.screen = "confirm"
        self.action = action
        self.read()
        if "exp" in action:
            self.remaining = action["exp"] * 1000

    def ask(self, question):
        self.home()
        self.question = plain_question(question)
        self.screen = "question"
        self.read()
        if "expiresInS" in question:
            self.remaining = question["expiresInS"] * 1000

    def permit(self, view, behavior):
        """Review one held permission prompt (ADR-040): the server's full text of the call.
        Opening it sends nothing; only a fresh B hold on its last page does."""
        self.home()
        self.screen = "permit"
        self.permission = view
        self.choice = behavior
        self.read()
        if "expiresInS" in view:
            self.remaining = view["expiresInS"] * 1000

    def leave_permit(self):
        """Back to the session's Details with the same button selected. Nothing is sent."""
        behavior = "Allow" if self.choice == "allow" else "Deny"
        self.screen = "session"
        self.permission = self.remaining = None
        self.rows, self.page, self.choice = [], 0, 0
        self.select_detail(behavior if behavior in self.detail_actions() else "Back")

    def can_allow(self):
        """The server refuses to allow a call too long to show in full; deny still works."""
        return self.permission is not None and self.permission.get("complete") is True

    def current(self):
        return self.question["questions"][len(self.picks)]

    def can_dictate(self):
        if not self.has_voice or not self.online:
            return False
        # From a dictated prompt's confirm screen, the same hold records it again.
        return self.screen == "session" or (self.screen == "confirm" and bool(self.target_key))

    def talk_button(self):
        """Talk selected on Details: holding B alone records, like A+B (ADR-041)."""
        return self.screen == "session" and self.highlight == "Talk" and self.can_dictate()

    def talk_target(self):
        return self.target if self.screen == "confirm" else (self.item() or {}).get("p", "")

    def dictate(self):
        """Record a prompt for the session on screen. Sending still needs the confirm hold."""
        if self.screen == "confirm":
            action, key, target = self.action["id"], self.target_key, self.target
            self.home()
            self.screen, self.stage, self.target, self.target_key = "voice", "listening", target, key
            self.back = "session"
            return ("rerecord", action, key)  # The held keys also discard the older prompt.
        s = self.item()
        if s.get("s") in BUSY:
            self.home("%s is busy. Try when done." % s["p"], "sad")
            return
        self.screen, self.stage, self.target, self.target_key = "voice", "listening", s["p"], s["k"]
        self.back = "session"
        return ("record", s["k"])

    def behind(self):
        """The screen under the recording panel (VOS-087): the Details of the session the prompt
        is for while it is still selected, else Home."""
        if self.back == "session" and (self.item() or {}).get("k") == self.target_key:
            return "session"
        return "home"

    def suggest(self):
        """Ask the server to propose the session's suggested prompt (ADR-036). It sends nothing:
        the reply opens the "Send prompt?" confirm, and only its B hold sends."""
        s = self.item()
        if s.get("s") in BUSY:
            self.home("%s is busy. Try when done." % s["p"], "sad")
            return
        self.target, self.target_key = s["p"], s["k"]
        return ("next", s["k"])

    def show(self, key):
        """Point Home at a session, e.g. the one a prompt was just sent to."""
        if ("session", key) in self.track:
            self.index = self.track.index(("session", key))

    def voice_result(self, response):
        # A voice response may propose an action. No voice branch dispatches a command.
        proposal = response.get("deviceAction") or {}
        if proposal.get("type") == "confirm_action" and proposal.get("actionId") and proposal.get("preview"):
            target, key = self.target, self.target_key
            self.review({"id": proposal["actionId"], "preview": proposal["preview"]})
            self.target, self.target_key = target, key
            self.read()
        else:
            self.stage = "reply"
            self.reply = response.get("speech") or "No reply."
            # Home commands can be transcribed correctly but fail to match an intent.
            if response.get("kind") == "unknown":
                self.unmatched = (response.get("transcript") or "").strip()[:160]

    def read(self):
        """Keep long prompts and every chosen label accessible before enabling a send."""
        rows = []
        if self.screen == "question":
            # The options are drawn as a list; only the question text needs reading pages.
            rows = [("body", s) for s in lines(self.current()["question"])]
        elif self.screen == "answer":
            for i, pick in enumerate(self.picks):
                q = self.question["questions"][i]
                rows += [("dim", s) for s in lines(q.get("header") or "Question %d" % (i + 1))]
                rows += [("pick", s) for s in lines(q["options"][pick]["label"])]
        elif self.screen == "confirm":
            rows = [("body", s) for s in lines(prompt_text(self.action["preview"]) if self.target_key
                                               else self.action["preview"])]
        elif self.screen == "permit":
            # Verbatim lines (no markdown stripping): what is shown is what runs.
            for part in self.permission.get("detail", "").split("\n"):
                rows += [("body", s) for s in (lines(part) or [""])]
        self.rows, self.page = rows, 0

    def body_pages(self):
        """Question text longer than the list screen shows is read in pages first."""
        if self.screen != "question" or len(self.rows) <= 3:
            return 0
        # Text and option labels (plus "Answer in terminal") share one screen when they fit.
        if len(self.rows) + len(self.current()["options"]) + 1 <= self.BODY_ROWS:
            return 0
        return (len(self.rows) + self.BODY_ROWS - 1) // self.BODY_ROWS

    def more(self):
        if self.screen == "question":
            return self.page < self.body_pages()
        return (self.page + 1) * 7 < len(self.rows)

    def hold_label(self):
        if not self.online or self.more():
            return ""
        if self.screen == "confirm":
            return ("Confirm", "Cancel")[self.choice]
        if self.screen == "answer":
            return "Send"
        if self.screen == "terminal":
            return "Release"
        if self.screen == "permit":
            if self.choice == "allow":
                return "Allow" if self.can_allow() else ""
            return "Deny"
        if self.screen == "session" and self.highlight == "Dismiss" and self.item().get("att"):
            return "Dismiss"
        if self.screen == "voice" and self.stage == "recorded":
            return "Upload"
        return ""

    def _send(self):
        label = self.hold_label()
        if label == "Confirm" or label == "Cancel":
            return (label.lower(), self.action["id"])
        if label == "Dismiss":
            return ("dismiss", self.item()["k"])
        if label == "Send":
            return ("answer", self.question["id"], [{"option": i} for i in self.picks])
        if label == "Release":
            return ("release", self.question["id"])
        if label in ("Allow", "Deny"):
            return (label.lower(), self.permission["id"])
        if label == "Upload":
            self.stage = "waiting"
            return ("upload",)

    def labels(self):
        if self.more():
            return {"question": "Next", "answer": "Edit", "confirm": "Switch", "permit": "Back"}[self.screen], "More"
        if self.screen == "home":
            if not self.online:
                return "Retry", "System"
            return "Next", {"action": "Review", "question": "Answer", "session": "Details", "system": "System"}[self.track[self.index][0]]
        if self.screen == "system":
            return "Next", "Back" if self.choice == 2 else "Toggle"
        if self.screen == "question":
            return "Next", "Pick" if self.choice < len(self.current()["options"]) else "Open"
        if self.screen == "confirm":
            hold = self.hold_label()
            if self.target_key:
                hold = {"Confirm": "Send", "Cancel": "Discard"}[hold]
            return "Switch", hold
        if self.screen == "answer":
            return "Edit", "Send"
        if self.screen == "permit":
            return "Back", self.hold_label() or "Terminal"
        if self.screen == "session":
            return "Next", self.highlight
        return "Back", self.hold_label() or "Home"

    def can_listen(self):
        return self.has_voice and bool(self.online) and self.screen == "home"

    def listen(self):
        """Both keys just went down on Home: record a local command while they stay down."""
        self.home()
        # A poll can reorder the cards before upload. Never retarget a spoken command.
        kind, key = self.track[self.index]
        if kind == "session":
            self.command_key = key
        self.screen, self.stage = "voice", "listening"
        return ("record",)

    def recorded(self, ms):
        """The recording stopped. Only a clip long enough to hold words goes on to review or upload."""
        if ms < MIN_CLIP_MS:
            self.home("Too short. Hold A+B while you speak.")
        else:
            self.clip_ms = ms
            self.stage = "recorded"

    def tap(self, key):
        if key == "ab":
            return  # A+B records while held (Keys.edge), never on release (ADR-033).
        a = key == "a"
        if not a and self.more():
            self.page += 1
            return
        if self.screen == "home":
            if not self.online and a:
                return ("poll",)
            if a:
                self.index = (self.index + 1) % len(self.track)
                self.message = self.flash = ""
                self.quiet_ms = QUIET_MS
                return
            kind, ident = self.track[self.index]
            if kind == "question":
                return ("open", ident)
            if kind == "action":
                self.review(self.item())
            else:
                self.screen = kind
                self.choice = 0
                if kind == "session":
                    self.select_detail(self.detail_actions()[0])
        elif self.screen == "system":
            if a:
                self.choice = (self.choice + 1) % 3
            elif self.choice == 0:
                self.muted = not self.muted
            elif self.choice == 1:
                self.focus = not self.focus
            else:
                self.home()
        elif self.screen == "confirm":
            if not a:
                return
            self.choice = 1 - self.choice
        elif self.screen == "question":
            count = len(self.current()["options"])
            if a:
                self.choice = (self.choice + 1) % (count + 1)  # Options, then "Answer in terminal".
                return
            elif self.choice == count:
                self.screen = "terminal"
            else:
                self.picks.append(self.choice)
                self.choice = 0
                if len(self.picks) == len(self.question["questions"]):
                    self.screen = "answer"
        elif self.screen == "answer":
            self.screen, self.choice = "question", self.picks.pop()
        elif self.screen == "permit":
            # A leaves; B after the last page only says how to send. No tap decides (ADR-040).
            if a:
                self.leave_permit()
                return
            if self.hold_label():
                self.message = "Hold B to %s this call" % self.choice
            else:
                self.message = "Too long here. Use the terminal."
            self.notice_ms = 3000
            return
        elif self.screen == "session":
            if a:
                actions = self.detail_actions()
                self.select_detail(actions[(actions.index(self.highlight) + 1) % len(actions)])
            elif self.highlight == "Answer":
                return ("open", self.item()["q"])
            elif self.highlight in ("Allow", "Deny"):
                # Only fetches the call for review; the decision needs the hold on that screen.
                return ("permit", self.item()["pa"], self.highlight.lower())
            elif self.highlight == "Send suggestion":
                return self.suggest()
            elif self.highlight == "Back":
                self.home()
            elif self.highlight in ("Dismiss", "Talk"):
                self.message = ("Hold B to dismiss" if self.highlight == "Dismiss"
                                else "Hold B to talk")
                self.notice_ms = 3000
            return
        elif a or not self.hold_label():
            self.home()
        self.read()


def plain(value):
    """Drop markdown marks the K10 would draw literally: `code`, **bold**, __bold__."""
    return (value or "").replace("`", "").replace("**", "").replace("__", "")


def plain_question(question):
    """A copy with plain text for display. Answers go back by option index, so nothing else changes."""
    out = dict(question)
    out["questions"] = []
    for q in question["questions"]:
        q = dict(q, question=plain(q.get("question")))
        if q.get("header"):
            q["header"] = plain(q["header"])
        q["options"] = [dict(o, label=plain(o.get("label")), description=plain(o.get("description")))
                        for o in q["options"]]
        out["questions"].append(q)
    return out


def prompt_text(preview):
    """'Send to Claude Code (vibeos): "text"' -> 'text'; the confirm title names the session."""
    start = preview.find(': "')
    if preview.startswith("Send to ") and start > 0 and preview.endswith('"'):
        return preview[start + 3:-1]
    return preview


class Keys:
    """A chord consumes both releases. A stalled loop cannot skip the progress display."""
    def __init__(self):
        self.down = []
        self.elapsed = 0
        self.consumed = False
        self.chord = False

    def edge(self, nav, key, pressed):
        if pressed:
            if key in self.down:
                return
            if not self.down:
                self.elapsed = 0
                self.chord = self.consumed = False
            else:
                self.chord = True
                self.elapsed = 0  # The talk hold counts from the moment both keys are down.
                # Holding A may already have left Details. Don't reuse that hold on Home.
                if not self.consumed and nav.can_listen():
                    self.down.append(key)
                    self.consumed = True  # Push-to-talk: the releases only stop the recording.
                    return nav.listen()
            self.down.append(key)
        elif key in self.down:
            self.down.remove(key)
            if self.down or self.consumed:
                return
            if self.chord:
                if self.elapsed < HOLD_MS:
                    return nav.tap("ab")
            elif self.elapsed < HOLD_MS:
                return nav.tap(key)

    def solo_talk(self, nav):
        """B alone held on the selected Talk button (ADR-041)."""
        return not self.chord and self.down == ["b"] and nav.talk_button()

    def talking(self, nav):
        if self.consumed:
            return False
        return (self.chord and len(self.down) == 2 and nav.can_dictate()) or self.solo_talk(nav)

    def progress(self, nav):
        if self.talking(nav):
            return min(10, self.elapsed // (DICTATE_MS // 10))
        if not self.down or self.consumed or self.chord:
            return 0
        if self.down[0] == "a" or nav.hold_label():
            return self.elapsed // (HOLD_MS // 10)
        return 0

    def tick(self, nav, elapsed):
        if self.down and not self.consumed:
            talk = (self.chord and nav.can_dictate()) or self.solo_talk(nav)
            # Real time for the talk hold; a slow redraw can skip at most one bar step.
            self.elapsed += min(200 if talk else 80, elapsed)
            if talk:
                # Releasing either key early does nothing: a pocket squeeze never records.
                # A chord needs both keys still down; on Talk, B alone (ADR-041).
                if (len(self.down) == 2 or not self.chord) and self.elapsed >= DICTATE_MS:
                    self.consumed = True
                    return nav.dictate()
                return
            if self.elapsed >= HOLD_MS:
                self.consumed = True
                if not self.chord:
                    if self.down[0] == "a":
                        nav.home()
                    else:
                        return nav._send()
