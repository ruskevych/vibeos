"""Pure display list. Fixed bands keep K10 text clears away from the moving parts."""
import ui
from faces import FACES

W, H = 240, 320
BG, GLASS, LINE = 0x101524, 0x080E18, 0x324059
PAPER, MUTED, MINT, PEACH = 0xFFF9E9, 0xA9BCD3, 0x65E2CD, 0xFFA46C
GOLD, ROSE, SKY = 0xFFD269, 0xFF8090, 0x88BCFF
ORANGE, SHADE, LIGHT = 0xF47D45, 0xAD4529, 0xFFB36C
M = 14
RIGHT = W - M

# Same Arial preview advances as the stock gallery. Actual chip widths need a board.
ADV = bytes((
    28, 28, 36, 56, 56, 89, 67, 19, 33, 33, 39, 58, 28, 33, 28, 28,  # space ! " # $ % & ' ( ) * + , - . /
    56, 56, 56, 56, 56, 56, 56, 56, 56, 56,  # 0-9
    28, 28, 58, 58, 58, 56, 101,  # : ; < = > ? @
    67, 67, 72, 72, 67, 61, 78, 72, 28, 50, 67, 56, 83, 72, 78, 67, 78, 72, 67, 61, 72, 67, 94, 67, 67, 61,
    28, 28, 28, 47, 56, 33,  # [ \ ] ^ _ `
    56, 56, 50, 56, 56, 28, 56, 56, 22, 22, 50, 22, 83, 56, 56, 56, 56, 33, 50, 28, 56, 50, 72, 50, 50, 50,
    33, 26, 33, 58,  # { | } ~
))


def width(value, size=16):
    total = 0
    for ch in value:
        i = ord(ch) - 32
        total += ADV[i] if 0 <= i < len(ADV) else 134
    return (total * (125 if size == 16 else 220) + 999) // 1000


def text(ops, x, y, value, color=PAPER, size=16, end=RIGHT, center=False):
    value = " ".join(str(value).split())
    if width(value, size) > end - x:
        while value and width(value + "...", size) > end - x:
            value = value[:-1]
        value += "..."
    if center:
        x += (end - x - width(value, size)) // 2
    if value:
        ops.append(("t", x, y, size, color, value))


def rect(ops, x, y, w, h, color):
    ops.append(("r", x, y, w, h, color))


def bevel(ops, x, y, w, h, c, step=3):
    for i in range(2):
        cut = step * (2 - i)
        rect(ops, x + cut, y + i * step, w - 2 * cut, step, c)
        rect(ops, x + cut, y + h - (i + 1) * step, w - 2 * cut, step, c)
    rect(ops, x, y + step * 2, w, h - step * 4, c)


def band(regions, name, y, height, ops):
    regions.append((name, 0, y, W, height, BG, ops))


def top(nav, regions, title):
    ops = []
    text(ops, M, 9, title, PEACH, end=146)
    color = MINT if nav.online else ROSE
    if nav.muted or nav.focus:
        text(ops, 146, 9, ("M" if nav.muted else "") + ("F" if nav.focus else ""), GOLD, end=168)
    text(ops, 169, 9, "LIVE" if nav.online else "OFFLINE", color)
    if nav.online:
        for i in range(3):
            rect(ops, 208 + 6 * i, 16 - i * 3, 4, 5 + i * 3, color)
    band(regions, "top", 0, 28, ops)


def portrait(regions, mood, tick):
    blink, look, lit, zzz = ui.animation(mood, tick)
    face = FACES[mood]
    ops = []
    # Stepped shell with inset glass, side vents and two small feet.
    rect(ops, 63, 135, 114, 4, LINE)
    for x in (70, 148):
        rect(ops, x, 127, 22, 8, SHADE)
    for x in (36, 184):
        bevel(ops, x, 75, 20, 35, SHADE)
        rect(ops, x + 3, 82, 14, 20, ORANGE)
        for i in range(3):
            rect(ops, x + 6, 85 + 6 * i, 8, 2, SHADE)
    rect(ops, 151, 38, 5, 15, MUTED)
    bevel(ops, 49, 47, 142, 85, SHADE, 5)
    bevel(ops, 49, 45, 142, 82, ORANGE, 5)
    rect(ops, 59, 45, 122, 3, LIGHT)
    rect(ops, 54, 51, 13, 3, LIGHT)
    bevel(ops, 58, 54, 124, 68, 0x713625, 4)
    bevel(ops, 60, 56, 120, 64, GLASS, 4)
    for x, y in ((22, 60), (215, 111)):
        rect(ops, x - 4, y, 10, 2, LINE)
        rect(ops, x, y - 4, 2, 10, LINE)
    band(regions, "shell", 28, 114, ops)
    # These subregions replace plain areas of the static shell. No other band overlaps.
    ops = []
    bevel(ops, 146, 28, 15, 13, face["accent"] if lit else LINE, 2)
    if lit:
        rect(ops, 150, 30, 5, 3, PAPER)
    regions.append(("lamp", 146, 28, 15, 13, BG, ops))
    ops = []
    for row, pattern in enumerate(FACES["blink" if blink else mood]["pixels"]):
        for col, cell in enumerate(pattern):
            if cell == "." or (cell == "o" and not zzz):
                continue
            x = 72 + col * 6 + (look * 4 if row < 6 else 0)
            rect(ops, x, 59 + row * 6, 5, 5, face["accent" if cell == "o" else "color"])
    regions.append(("face", 68, 59, 104, 60, GLASS, ops))


def track(ops, y, selected, total, color, needed=0):
    for i in range(total):
        x = M + i * (RIGHT - M + 3) // total
        end = M + (i + 1) * (RIGHT - M + 3) // total - 3
        c = color if i == selected else (0x946735 if i < needed else LINE)
        rect(ops, x, y, end - x, 4, c)


def home(nav, regions, tick):
    mood = ui.mood(nav)
    top(nav, regions, "vibo  /  " + mood)
    portrait(regions, mood, tick)
    ops = []
    text(ops, M, 146, ui.speech(nav), PAPER, center=True)
    band(regions, "speech", 142, 24, ops)
    ops = []
    kind = nav.track[nav.index][0]
    item = nav.item()
    color = GOLD if nav.index < nav.needed else MINT
    if not nav.online:
        color = ROSE
        tag, title, info = "NO SIGNAL", "Reconnecting", nav.error
    elif kind == "system":
        tag = "SETTINGS" if nav.sessions or nav.actions else "ALL CLEAR"
        title, info = ("System", "Sound, focus and connection") if nav.sessions or nav.actions else (
            "No sessions", "I'll watch for new work."
        )
    elif kind == "action":
        tag, title, info = "ACTION", "Your decision", item["preview"]
    else:
        tag = "QUESTION" if kind == "question" else (item.get("att") or item["s"]).upper()
        title = item["p"]
        info = item.get("why") or item.get("t") or item["a"]
    track(ops, 169, nav.index, len(nav.track), color, nav.needed)
    text(ops, M, 183, tag.replace("_", " "), color, end=127)
    if nav.online:
        count = "%d session%s" % (len(nav.sessions), "" if len(nav.sessions) == 1 else "s")
        if nav.needed:
            count = "%d need%s you" % (nav.needed, "s" if nav.needed == 1 else "")
        text(ops, RIGHT - width(count), 183, count, MUTED)
    text(ops, M, 204, title, PAPER, 24)
    paragraph(ops, 234, info, 2, MUTED)
    band(regions, "item", 166, 106, ops)


def paragraph(ops, y, value, count, color=PAPER):
    rows = ui.lines(value)
    for i, row in enumerate(rows[:count]):
        if i == count - 1 and len(rows) > count:
            row += "..."
        text(ops, M, y + i * 18, row, color)


def reader(nav, regions):
    ops = []
    if nav.screen == "question":
        q = nav.current()
        tag = "QUESTION   %d/%d" % (len(nav.picks) + 1, len(nav.question["questions"]))
        title = q.get("header") or nav.question.get("project", "Choose")
        total = len(q["options"]) + 2
        note = "Choice %d/%d" % (nav.choice + 1, total - 2) if nav.choice < total - 2 else "Other options"
        if q.get("multiSelect") and nav.choice < total - 2:
            note += "   /   Pick one here"
        color = MINT
    elif nav.screen == "answer":
        tag, title, note = "YOUR ANSWER", "Send reply?", nav.question.get("project", "")
        total, color = 1, MINT
    elif nav.screen == "terminal":
        tag, title, note = "QUESTION", "Use terminal?", "No answer will be sent."
        total, color = 1, PEACH
        paragraph(ops, 122, "Hand this question back to the agent in your terminal.", 4)
    else:
        tag = "EXECUTE ACTION"
        title = "Cancel request?" if nav.choice else "Run action?"
        note = "Check the request" if nav.remaining is None else "%ds left" % ((nav.remaining + 999) // 1000)
        total, color = 2, ROSE if nav.choice else GOLD
    top(nav, regions, tag)
    text(ops, M, 39, title, PAPER, 24)
    pages = (len(nav.rows) + 6) // 7
    if pages > 1:
        note += "   /   Page %d of %d" % (nav.page + 1, pages)
    text(ops, M, 71, note, color)
    track(ops, 94, nav.choice if total > 1 else 0, total, color)
    rows = nav.rows[nav.page * 7:nav.page * 7 + 7]
    y = 110
    for i, (role, value) in enumerate(rows):
        if (role == "pick" and len(rows) < 6 and width(value, 24) <= RIGHT - M
                and (not i or rows[i - 1][0] != "pick")):
            y += 9
            text(ops, M, y, value, color, 24)
            y += 29
        else:
            text(ops, M, y, value, {"pick": color, "body": PAPER, "dim": MUTED}[role])
            y += 18
    hint = "Hold A to leave"
    if nav.more():
        hint = "Read on before choosing"
    elif nav.screen == "confirm":
        hint = "Hold A to leave"
        if len(rows) <= 5:
            text(ops, M, 222, "A switches to " + ("confirm" if nav.choice else "cancel"), color)
    text(ops, M, 250, hint, MUTED)
    band(regions, "reader", 28, 244, ops)


def session(nav, regions):
    top(nav, regions, "SESSION")
    s = nav.item()
    ops = []
    text(ops, M, 39, s["p"], PAPER, 24)
    text(ops, M, 71, "%s   /   %ds ago" % (s["a"], s["ago"]), MUTED)
    color = GOLD if s.get("att") else SKY
    text(ops, M, 102, s["s"].replace("_", " ").upper(), color)
    rect(ops, M, 124, RIGHT - M, 3, color)
    paragraph(ops, 140, s.get("t") or "No task reported.", 3)
    paragraph(ops, 199, s.get("why") or "No alerts.", 2, color)
    if s.get("att") == "approval":
        text(ops, M, 250, "Approve only in terminal", MUTED)
    band(regions, "session", 28, 244, ops)


def system(nav, regions, info):
    top(nav, regions, "SYSTEM")
    ops = []
    text(ops, M, 35, "Desk settings", PAPER, 24)
    for i, row in enumerate(info[:4]):
        text(ops, M, 70 + 18 * i, row, MUTED)
    rect(ops, M, 153, RIGHT - M, 2, LINE)
    for i, label in enumerate(("Mute", "Focus", "Back to vibo")):
        y = 172 + i * 32
        active = nav.choice == i
        text(ops, 34, y, label, MINT if active else PAPER)
        if i < 2:
            text(ops, 193, y, "ON" if (nav.muted, nav.focus)[i] else "OFF", MUTED)
        if active:
            for j in range(5):
                rect(ops, M + 2 * min(j, 4 - j), y + 2 + 2 * j, 4, 2, MINT)
    band(regions, "system", 28, 244, ops)


def voice(nav, regions, tick):
    top(nav, regions, "VOICE   /   vibo")
    portrait(regions, ui.mood(nav), tick)
    ops = []
    title, copy = {
        "listening": ("Listening", "Recording on this device."),
        "recorded": ("Send audio?", "Hold B to upload to your server. A deletes the clip."),
        "waiting": ("Thinking", "Checking with your server..."),
        "reply": ("Reply", nav.reply),
    }[nav.stage]
    text(ops, M, 152, title, MINT, 24)
    paragraph(ops, 186, copy, 4)
    if nav.stage in ("listening", "waiting"):
        for i, h in enumerate((5, 12, 21, 10, 15, 23, 12, 6, 12, 17, 7)):
            rect(ops, M + i * 8, 239 - h // 2, 4, h, PEACH)
    band(regions, "voice", 142, 130, ops)


def keys(nav, regions, ctx):
    ops = []
    hold = nav.hold_label()
    for i, label in enumerate(nav.labels()):
        x = M + i * 112
        down = ctx.get("down") == ("a", "b")[i]
        c = (GOLD if hold else MINT) if i else MUTED
        rect(ops, x, 276, 100, 3, c if down or i else LINE)
        text(ops, x, 290, "AB"[i], c)
        text(ops, x + 20, 290, ("Hold " if i and hold else "") + label, PAPER, end=x + 100)
    band(regions, "keys", 272, 38, ops)
    ops = []
    steps = ctx.get("progress", 0)
    if steps:
        for i in range(10):
            rect(ops, M + 22 * i, 310, 14, 5, (GOLD if ctx.get("down") == "b" else MINT) if i < steps else LINE)
    band(regions, "progress", 310, 10, ops)


def frame(nav, ctx):
    regions = []
    tick = ctx.get("tick", 0)
    if nav.screen == "home":
        home(nav, regions, tick)
    elif nav.screen == "voice":
        voice(nav, regions, tick)
    elif nav.screen == "session":
        session(nav, regions)
    elif nav.screen == "system":
        system(nav, regions, ctx["sys"])
    else:
        reader(nav, regions)
    keys(nav, regions, ctx)
    return nav.screen, regions


class Painter:
    """Fixed bands per screen. Only the static shell has children (lamp and face)."""
    def __init__(self):
        self.screen = None
        self.last = {}

    def changed(self, frame):
        name, regions = frame
        if name != self.screen:
            self.last.clear()
            self.screen = name
        dirty = []
        for region in regions:
            key = region[0]
            if self.last.get(key) != region:
                dirty.append(region)
                self.last[key] = region
        return dirty
