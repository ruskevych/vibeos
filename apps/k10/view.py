# K10 screen layout (VOS-055, ADR-024): turns ui.Nav state into a display list for the 240x320
# portrait screen. Pure: no hardware imports, CPython-testable, and the off-device preview
# (tools/preview.py) draws exactly this output.
#
# frame(nav, ctx) -> (screen_id, regions, targets)
#   regions  [(name, x, y, w, h, bg, ops)] in paint order. main.py repaints a region only when
#            its box or ops changed (dirty rects) and flushes once with screen.show_draw().
#   ops      ("t", x, y, size, color, text)   text, top-left anchored, size 16 or 24
#            ("r", x, y, w, h, color)          filled rectangle
#   targets  [(x, y, w, h, tap_action, hold_action)] touch targets (ADR-024: >= 60x60, at most
#            3 per screen, each one maps onto a key action, so nothing is touch-only).
#
# Firmware facts this layout obeys (DFRobot K10_Micropython v0.9.8 source, see README):
#   - draw_text clears a strip from x to the right screen edge, font_size+2 px tall, before
#     drawing. So no fill may sit under text, texts on one strip go left to right, and a region
#     must not have an earlier region inside the strip of one of its texts (tests check this).
#     main.py draws a region's texts before its rects, so borders survive the strip clear.
#   - Fonts: size 16 = 12 px glyphs (line 18), size 24 = 24 px glyphs (line 26); ASCII advance
#     is proportional and not documented, so widths below are budgets (CW), not measurements.
#     Text that passes the screen edge would wrap: every string is clipped to its budget.
#   - No glyphs for the dashboard's status marks (check, cross, cursor): they are pixel icons.

import ui
from faces import COLS, FACES

W, H = 240, 320
SMALL, BIG = 16, 24
LH = SMALL + 2  # small line height = the strip draw_text clears
CW = {SMALL: 7, BIG: 13}  # assumed average ASCII advance (budget), px

# Palette: apps/dashboard/public/styles.css :root, plus the robot colours (robot.js).
BG = 0x0F0F0F
LINE = 0x2B2B2B
TEXT = 0xE4E4E4
DIM = 0x8A8A8A
FAINT = 0x5A5A5A
ACCENT = 0xD97757
SELECT = 0xB1B9F9
PRIMARY = 0x4A4F7A  # .btn.primary border
GREEN = 0x4EBA65
YELLOW = 0xF2C14E
RED = 0xFF6B80
BLUE = 0x7AA2F7
NEEDS = 0x4D4325  # .needs border
DARK_TEXT = 0x111111
SHELL, SHELL_DARK = 0xE2794A, 0xB35A35
SHELL_OFF, SHELL_DARK_OFF = 0x5A5450, 0x433E3B  # dashboard: grayscale(.85) brightness(.6)
BEZEL, SCREEN, STALK = 0x242120, 0x050505, 0x3A3533
BUBBLE = {"thinking": 0x3B4A73, "asking": YELLOW, "alert": YELLOW, "sad": 0x7A3440, "happy": 0x2F6B3C}

# Dashboard status marks (apps/dashboard/public/dom.js STATUS / ATTENTION) as 5x7 pixel icons.
ICONS = {
    "cur": ("#....", "##...", ".##..", "..##.", ".##..", "##...", "#...."),  # ❯
    "dot": (".....", ".###.", "#####", "#####", "#####", ".###.", "....."),  # ●
    "ring": (".....", ".###.", "#...#", "#...#", "#...#", ".###.", "....."),  # ○
    "dash": (".....", ".#.#.", "#...#", ".....", "#...#", ".#.#.", "....."),  # ◌
    "diamond": (".....", "..#..", ".###.", "#####", ".###.", "..#..", "....."),  # ◆
    "check": (".....", "....#", "...##", "#.##.", "###..", ".#...", "....."),  # ✓
    "cross": (".....", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "....."),  # ✗
    "square": (".....", ".....", ".###.", ".###.", ".###.", ".....", "....."),  # ■
    "q": (".###.", "#...#", "...#.", "..#..", "..#..", ".....", "..#.."),  # ?
    "mid": (".....", ".....", ".....", "..#..", ".....", ".....", "....."),  # ·
}
STATUS = {
    "starting": ("dash", BLUE, "starting"),
    "working": ("dot", BLUE, "working"),
    "waiting_for_input": ("q", YELLOW, "input"),
    "waiting_for_approval": ("diamond", YELLOW, "approval"),
    "completed": ("check", GREEN, "done"),
    "failed": ("cross", RED, "failed"),
    "interrupted": ("square", DIM, "stopped"),
    "idle": ("ring", DIM, "idle"),
    "unknown": ("mid", DIM, "unknown"),
}
ATTENTION = {
    "approval": ("diamond", YELLOW, "approval"),
    "input": ("q", YELLOW, "input"),
    "error": ("cross", RED, "error"),
    "review": ("check", GREEN, "review"),
}

# Layout grid (px). Every screen: top bar, content, two soft keys at the bottom.
TOP_H = 30
KEY_Y, KEY_H, KEY_W = 252, 60, 108
KEY_A_X, KEY_B_X = 8, 124
CARD_H = 70
ROW_H = 20
ROBOT_X, ROBOT_Y = 4, 34  # big robot head on Home and the voice screen (96 x 80)
BUBBLE_X, BUBBLE_Y, BUBBLE_W, BUBBLE_H = 108, 36, 126, 78


def blend(c, base, a):
    """Colour c at opacity a over base (the dashboard's dimmed lamp)."""
    out = 0
    for sh in (16, 8, 0):
        x, y = (c >> sh) & 0xFF, (base >> sh) & 0xFF
        out |= int(y + (x - y) * a) << sh
    return out


def chars(width, size=SMALL):
    return max(1, width // CW[size])


def fit(text, width, size=SMALL):
    return ui.clip(text, chars(width, size))


def est_w(text, size=SMALL):
    return len(text) * CW[size]


# --- primitives ---------------------------------------------------------------------------------


def t(ops, x, y, text, color, size=SMALL):
    if text:
        ops.append(("t", x, y, size, color, text))


def r(ops, x, y, w, h, color):
    if w > 0 and h > 0:
        ops.append(("r", x, y, w, h, color))


ROUND = {1: (1,), 2: (2, 1), 3: (3, 1, 1), 4: (4, 2, 1, 1)}


def corners(ops, x, y, w, h, bg, radius):
    """Cut rounded corners out of a drawn rect by painting them in the parent colour."""
    for i, cut in enumerate(ROUND.get(radius, ())):
        r(ops, x, y + i, cut, 1, bg)
        r(ops, x + w - cut, y + i, cut, 1, bg)
        r(ops, x, y + h - 1 - i, cut, 1, bg)
        r(ops, x + w - cut, y + h - 1 - i, cut, 1, bg)


def border(ops, x, y, w, h, color, bg=BG, radius=2, width=1):
    """An outline box (no fill: draw_text would punch holes in a fill)."""
    for i in range(width):
        r(ops, x + i, y + i, w - 2 * i, 1, color)
        r(ops, x + i, y + h - 1 - i, w - 2 * i, 1, color)
        r(ops, x + i, y + i, 1, h - 2 * i, color)
        r(ops, x + w - 1 - i, y + i, 1, h - 2 * i, color)
    if radius:
        corners(ops, x, y, w, h, bg, radius)


def icon(ops, name, x, y, color, cell=2):
    """A 5x7 pixel icon, merged into horizontal runs (few rects)."""
    for row_i, row in enumerate(ICONS[name]):
        c = 0
        while c < len(row):
            if row[c] == "#":
                start = c
                while c < len(row) and row[c] == "#":
                    c += 1
                r(ops, x + start * cell, y + row_i * cell, (c - start) * cell, cell, color)
            else:
                c += 1


def look_of(it):
    """(icon, colour, label) for a summary session row: the dashboard's glyph tables."""
    if it.get("q"):
        return ("q", YELLOW, "question")
    att = it.get("att")
    if att:
        return ATTENTION.get(att, ("diamond", YELLOW, att))
    return STATUS.get(it.get("s"), ("mid", DIM, it.get("s") or "unknown"))


def short_agent(agent):
    return {"claude-code": "claude"}.get(agent or "", agent or "?")


# --- robot --------------------------------------------------------------------------------------


def robot_head(mood, x, y):
    """Static part of the big head (96 x 80): stalk, ears, shell, vents, bezel, dark screen.
    The face and lamp are separate regions so a blink redraws only those."""
    off = mood == "offline"
    shell, dark = (SHELL_OFF, SHELL_DARK_OFF) if off else (SHELL, SHELL_DARK)
    ops = []
    r(ops, x + 73, y + 9, 3, 8, STALK)
    r(ops, x, y + 34, 8, 28, dark)
    r(ops, x + 88, y + 34, 8, 28, dark)
    corners(ops, x, y + 34, 8, 28, BG, 2)
    corners(ops, x + 88, y + 34, 8, 28, BG, 2)
    r(ops, x + 6, y + 16, 84, 62, shell)
    corners(ops, x + 6, y + 16, 84, 62, BG, 4)
    for vx in (36, 45, 54):
        r(ops, x + vx, y + 20, 6, 2, BEZEL)
    r(ops, x + 13, y + 25, 70, 46, BEZEL)
    corners(ops, x + 13, y + 25, 70, 46, shell, 2)
    return ops


def face_box(x, y):
    return (x + 15, y + 27, 66, 42)


def lamp_box(x, y):
    return (x + 71, y + 2, 7, 7)


def face_ops(mood, x, y, frame_anim):
    """Pixel face cells inside the screen, as the dashboard draws them (3 px cell, 1 px gap)."""
    face, look, _, acc = frame_anim
    f = FACES[face]
    ops = []
    for row_i, row in enumerate(f["pixels"]):
        for c, cell in enumerate(row):
            if cell == ".":
                continue
            col = c + look
            if col < 0 or col >= COLS:
                continue
            if cell == "o":
                color = f["accent"] if acc else blend(f["accent"], SCREEN, 0.15)
            else:
                color = f["color"]
            r(ops, x + 16 + col * 4, y + 28 + row_i * 4, 3, 3, color)
    return ops


def lamp_color(mood, frame_anim):
    accent = FACES[mood]["accent"]
    if mood in ("offline", "sleepy"):
        return blend(accent, BG, 0.25)
    return accent if frame_anim[2] else blend(accent, BG, 0.15)


def robot_regions(mood, x, y, frame_anim):
    fx, fy, fw, fh = face_box(x, y)
    lx, ly, lw, lh = lamp_box(x, y)
    lamp = []
    r(lamp, lx, ly, lw, lh, lamp_color(mood, frame_anim))
    corners(lamp, lx, ly, lw, lh, BG, 2)
    return [
        ("head", x, y, 96, 80, BG, robot_head(mood, x, y)),
        ("face", fx, fy, fw, fh, SCREEN, face_ops(mood, x, y, frame_anim)),
        ("lamp", lx, ly, lw, lh, BG, lamp),
    ]


def mini_robot(ops, mood, x, y):
    """24 x 24 robot icon (robot.js robotIcon at 3/4 scale) with the half-size face."""
    f = FACES[mood]
    shell, dark = (SHELL_OFF, SHELL_DARK_OFF) if mood == "offline" else (SHELL, SHELL_DARK)
    r(ops, x + 16, y, 3, 3, f["accent"])
    r(ops, x + 17, y + 3, 1, 3, STALK)
    r(ops, x, y + 10, 3, 8, dark)
    r(ops, x + 21, y + 10, 3, 8, dark)
    r(ops, x + 2, y + 6, 20, 17, shell)
    corners(ops, x + 2, y + 6, 20, 17, BG, 2)
    r(ops, x + 4, y + 8, 16, 12, SCREEN)
    for row_i, row in enumerate(halve(f["pixels"])):
        for c, cell in enumerate(row):
            if cell != ".":
                r(ops, x + 4 + c * 2, y + 9 + row_i * 2, 2, 2, f["accent"] if cell == "o" else f["color"])


def halve(rows):
    """robot.js halve(): any lit cell in a 2x2 block lights the block."""
    out = []
    for i in range(0, len(rows), 2):
        line = ""
        for c in range(0, len(rows[0]), 2):
            cells = rows[i][c : c + 2] + (rows[i + 1][c : c + 2] if i + 1 < len(rows) else "")
            line += "#" if "#" in cells else "o" if "o" in cells else "."
        out.append(line)
    return out


# --- shared pieces ------------------------------------------------------------------------------


def top_region(nav, mood, title, title_color, right="", right_color=DIM):
    """Top bar: mini robot, title (or the toast), right-hand status, rule below (like .top)."""
    ops = []
    if nav.message:
        title, title_color, right = nav.message, ACCENT, ""
    t(ops, 36, 7, fit(title, 196 - est_w(right) if right else 196), title_color)
    if right:
        t(ops, 232 - est_w(right), 7, right, right_color)
    mini_robot(ops, mood, 6, 3)
    r(ops, 0, TOP_H - 1, W, 1, LINE)
    return ("top", 0, 0, W, TOP_H, BG, ops)


def status_right(nav):
    if not nav.online:
        return "offline", RED
    flags = ("touch " if nav.touch_on else "") + ("M" if nav.muted else "") + ("F" if nav.focus else "")
    return (flags.strip() or "live"), (SELECT if nav.touch_on else GREEN)


def rule(ops, y, label, count="", right="", count_color=YELLOW):
    """'── label count ────── right' (the dashboard's .rule)."""
    r(ops, 8, y + 9, 12, 1, FAINT)
    t(ops, 26, y + 1, label, DIM)
    x = 26 + est_w(label) + 6
    if count:
        t(ops, x, y + 1, count, count_color)
        x += est_w(count) + 6
    end = 232 - (est_w(right) + 6 if right else 0)
    if right:
        t(ops, end + 6, y + 1, right, DIM)
    r(ops, x, y + 9, end - x, 1, LINE)


def keys_regions(nav, ctx):
    """The two soft keys. ctx["down"] / ctx["hold"]: pressed state and hold progress."""
    (a_label, a_sub), (b_label, b_sub, b_hold) = nav.keys()
    down = ctx.get("down")
    hold = ctx.get("hold", 0)
    out = []
    for name, x, label, sub, is_hold in (
        ("key_a", KEY_A_X, a_label, a_sub, False),
        ("key_b", KEY_B_X, b_label, b_sub, b_hold),
    ):
        key = name[-1]
        ops = []
        pressed = down in (key, "ab") and bool(label)
        if not label:
            border(ops, x, KEY_Y, KEY_W, KEY_H, LINE)
            out.append((name, x, KEY_Y, KEY_W, KEY_H, BG, ops))
            continue
        execute = is_hold and nav.pending is not None
        edge = SELECT if pressed else (YELLOW if execute else PRIMARY if key == "b" else LINE)
        color = SELECT if pressed else (YELLOW if execute else SELECT if key == "b" else TEXT)
        # line 1: key chip + hint ("hold", "hold: prev"); line 2: the label, big
        t(ops, x + 11, KEY_Y + 7, key.upper(), DIM)
        t(ops, x + 30, KEY_Y + 7, fit(sub, KEY_W - 36), YELLOW if is_hold else FAINT)
        t(ops, x + 10, KEY_Y + 26, fit(label, KEY_W - 16, BIG), color, BIG)
        border(ops, x + 6, KEY_Y + 5, 16, 18, LINE, BG, 1)  # the .key chip around the letter
        border(ops, x, KEY_Y, KEY_W, KEY_H, edge, BG, 3, 2 if pressed else 1)
        if is_hold:
            track = KEY_W - 16
            r(ops, x + 8, KEY_Y + KEY_H - 7, track, 3, LINE)
            if pressed and down == key:
                r(ops, x + 8, KEY_Y + KEY_H - 7, int(track * hold), 3, YELLOW if execute else SELECT)
        out.append((name, x, KEY_Y, KEY_W, KEY_H, BG, ops))
    return out


def key_targets(nav):
    (a_label, _), (b_label, _, b_hold) = nav.keys()
    out = []
    if a_label:
        out.append((KEY_A_X, KEY_Y, KEY_W, KEY_H, "a", "a_long"))
    if b_label:
        out.append((KEY_B_X, KEY_Y, KEY_W, KEY_H, "b", "b_long"))
    return out


def bubble_lines(nav, mood):
    """The robot's words. A spoken reply may run to 7 lines: 3 in the bubble, the rest below it
    on the voice screen (so no "~" cut in the bubble)."""
    speaking = nav.voice is not None and nav.voice["state"] == "speaking"
    return ui.wrap(ui.mood_line(nav, mood), chars(BUBBLE_W - 18), 7 if speaking else 3)


def bubble_region(nav, mood, label=None):
    """The robot's speech bubble: 'vibo · mood' and what it says (robot.js robotCard)."""
    x, y, w, h = BUBBLE_X, BUBBLE_Y, BUBBLE_W, BUBBLE_H
    ops = []
    t(ops, x + 10, y + 6, "vibo", TEXT)
    t(ops, x + 10 + est_w("vibo") + 4, y + 6, fit(label or mood, w - 52), DIM)
    for i, line in enumerate(bubble_lines(nav, mood)[:3]):
        t(ops, x + 10, y + 24 + i * LH, line, TEXT)
    edge = BUBBLE.get(mood, LINE)
    border(ops, x, y, w, h, edge, BG, 3)
    # the tail pointing at the robot (the CSS rotated square): a gap in the border and a "<"
    mid = y + h // 2
    r(ops, x, mid - 4, 1, 9, BG)
    for i in range(5):
        r(ops, x - 1 - i + 1, mid - 4 + i, 1, 1, edge)
        r(ops, x - 1 - i + 1, mid + 4 - i, 1, 1, edge)
    return ("bubble", x - 6, y, w + 6, h, BG, ops)  # 6 px on the left for the tail


# --- cards and rows -----------------------------------------------------------------------------


def card(ops, y, lines, edge=PRIMARY):
    """The highlighted item: a big title line and two small lines in a select-coloured outline
    (the dashboard's .line.sel, as an outline). lines: (icon, icon_color, title, title_color),
    then up to two (text, color)."""
    x, w = 8, 224
    (ic, ic_color, title, title_color) = lines[0]
    t(ops, x + 34, y + 5, fit(title, w - 42, BIG), title_color, BIG)
    for i, (text, color) in enumerate(lines[1:3]):
        t(ops, x + 10, y + 32 + i * LH, fit(text, w - 16), color)
    icon(ops, "cur", x + 6, y + 9, SELECT)
    if ic:
        icon(ops, ic, x + 17, y + 6, ic_color, 3)
    border(ops, x, y, w, CARD_H, edge, BG, 3)


def compact(ops, y, ic, ic_color, text, color, right=""):
    """A plain list row under the card (not a touch target)."""
    if right:
        t(ops, 26, y + 1, fit(text, 200 - 26 - est_w(right)), color)
        t(ops, 228 - est_w(right), y + 1, right, DIM)
    else:
        t(ops, 26, y + 1, fit(text, 200), color)
    if ic:
        icon(ops, ic, 12, y + 3, ic_color)


def home_card_lines(nav, kind, it):
    if kind == "system":
        return [
            (None, None, "system", TEXT),
            ("mute %s  focus %s" % ("on" if nav.muted else "off", "on" if nav.focus else "off"), DIM),
            ("touch %s" % (("on" if nav.touch_on else "locked") if nav.has_touch else "none"), DIM),
        ]
    if kind == "action":
        lines = ui.wrap(it.get("preview") or "Confirm action?", chars(208), 2)
        exp = it.get("exp")
        return [("diamond", YELLOW, "needs your OK", YELLOW)] + [(l, TEXT) for l in lines[:1]] + [
            (lines[1] if len(lines) > 1 else ("expires in %s" % fmt_left(exp) if exp else ""), TEXT if len(lines) > 1 else DIM)
        ]
    ic, color, label = look_of(it)
    meta = "%s  %s  %s" % (label, short_agent(it.get("a")), ui.fmt_ago(it.get("ago", 0)))
    sub = it.get("why") if it.get("att") and it.get("why") else it.get("t")
    return [(ic, color, it.get("p") or "?", SELECT), (meta, color), (sub or "", DIM)]


def fmt_left(seconds):
    seconds = max(0, int(seconds or 0))
    return "%d:%02d" % (seconds // 60, seconds % 60)


# --- screens ------------------------------------------------------------------------------------


def frame(nav, ctx=None):
    """(screen_id, regions, targets) for the current state. ctx: {"t": ms (animation clock),
    "down": key or None, "hold": 0..1, "sys": [system info lines]}."""
    ctx = ctx or {}
    if nav.pending:
        sid, regions, extra = _confirm(nav, ctx)
    elif nav.voice:
        sid, regions, extra = _voice(nav, ctx)
    elif nav.screen == "question" and nav.question is not None:
        sid, regions, extra = _question(nav, ctx)
    elif nav.screen == "session" and nav.online:
        sid, regions, extra = _session(nav, ctx)
    elif nav.screen == "system":
        sid, regions, extra = _system(nav, ctx)
    else:
        sid, regions, extra = _home(nav, ctx)
    targets = extra + key_targets(nav)
    return sid, regions + keys_regions(nav, ctx), targets


def _home(nav, ctx):
    mood = ui.mood_of(nav)
    fa = ui.anim(mood, ctx.get("t", 0))
    right, right_color = status_right(nav)
    regions = [top_region(nav, mood, "VibeOS", ACCENT, right, right_color)]
    regions += robot_regions(mood, ROBOT_X, ROBOT_Y, fa)
    regions.append(bubble_region(nav, mood))

    y0 = 117
    rule_ops, list_ops = [], []
    targets = []
    if not nav.online:
        rule(rule_ops, y0, "offline")
        card(list_ops, y0 + 21, [
            ("cross", RED, "unreachable", RED),
            (nav.error or "no answer from the Mac", DIM),
            ("A retry  B system", FAINT),
        ], NEEDS)
        targets.append((8, y0 + 21, 224, CARD_H, "b", None))
    else:
        rows = nav.home_rows()
        cur = min(nav.cursor, len(rows) - 1)
        kind, it = rows[cur]
        needs = nav.needs_count()
        pos = "%d/%d" % (cur + 1, len(rows))
        if kind == "system":
            rule(rule_ops, y0, "system", "", pos)
        elif kind == "action" or it.get("q") or it.get("att"):
            rule(rule_ops, y0, "needs you", str(needs), pos)
        else:
            rule(rule_ops, y0, "sessions", str(len(nav.items())), pos, DIM)
        y = y0 + 21
        if len(rows) == 1:
            compact(list_ops, y, "mid", DIM, "no active sessions", DIM)
            y += ROW_H
        card(list_ops, y, home_card_lines(nav, kind, it), YELLOW if kind == "action" else PRIMARY)
        targets.append((8, y, 224, CARD_H, "b", None))
        y += CARD_H + 2
        for kind2, it2 in rows[cur + 1 : cur + 3]:
            if y + ROW_H > KEY_Y - 2:
                break
            if kind2 == "system":
                compact(list_ops, y, "mid", FAINT, "system", DIM)
            elif kind2 == "action":
                compact(list_ops, y, "diamond", YELLOW, it2.get("preview") or "action", TEXT)
            else:
                ic, color, _ = look_of(it2)
                compact(list_ops, y, ic, color, it2.get("p") or "?", TEXT, ui.fmt_ago(it2.get("ago", 0)))
            y += ROW_H
    regions.append(("rule", 0, y0, W, 20, BG, rule_ops))
    regions.append(("list", 0, y0 + 21, W, KEY_Y - y0 - 23, BG, list_ops))
    return "home", regions, targets


def _question(nav, ctx):
    view = nav.question or {}
    qs = view.get("questions") or []
    q = nav.current_question() or {}
    proj = view.get("project") or "?"
    if nav.confirming:
        regions = [top_region(nav, "asking", "send answer?", TEXT, fit(proj, 80), DIM)]
        ops = []
        t(ops, 18, 46, fit("to %s  %s" % (proj, short_agent(view.get("agent"))), 200), DIM)
        y = 70
        for i, pick in enumerate(nav.picks[:4]):
            qq = qs[i] if i < len(qs) else {}
            opts = qq.get("options") or []
            label = opts[pick].get("label", "?") if pick < len(opts) else "?"
            head = qq.get("header") or "Q%d" % (i + 1)
            t(ops, 18, y, fit(head + ":", 70), DIM)
            t(ops, 18 + min(est_w(head + ":"), 70) + 6, y, fit(label, 200 - min(est_w(head + ":"), 70)), SELECT)
            y += LH
        t(ops, 18, y + 16, "Hold B to send.", YELLOW)
        t(ops, 18, y + 34, "A starts over.", DIM)
        border(ops, 8, 36, 224, y - 30, ACCENT, BG, 4)
        regions.append(("body", 0, TOP_H + 2, W, KEY_Y - TOP_H - 4, BG, ops))
        return "send", regions, []

    regions = [top_region(nav, "asking", "question %d/%d" % (nav.qi + 1, len(qs)), TEXT, fit(proj, 80), DIM)]
    ops = []
    header = q.get("header") or "Q%d" % (nav.qi + 1)
    chip = fit(header, 120)
    t(ops, 16, 38, chip, SELECT)
    t(ops, 16 + est_w(chip) + 18, 38, short_agent(view.get("agent")), DIM)
    for i, line in enumerate(ui.wrap(q.get("question", ""), chars(220), 3)):
        t(ops, 10, 62 + i * LH, line, TEXT)
    border(ops, 8, 35, est_w(chip) + 16, 22, SELECT, BG, 2)  # the .tab.on chip, as an outline

    entries = nav.question_entries()
    cur = nav.qcur
    kind, _, label, desc = entries[cur]
    y = 120
    num = "%d. " % (cur + 1)
    dl = ui.wrap(desc, chars(208), 2)
    lines = [(None, None, num + label, SELECT if kind == "opt" else TEXT)] + [(l, DIM) for l in dl]
    card(ops, y, lines)
    targets = [(8, y, 224, CARD_H, "b", None)]
    y += CARD_H + 2
    for n in range(cur + 1, min(len(entries), cur + 4)):
        k2, _, label2, _ = entries[n]
        compact(ops, y, None, None, "%d. %s" % (n + 1, label2), TEXT if k2 == "opt" else DIM)
        y += ROW_H - 2
    if q.get("multiSelect"):
        t(ops, 150, 38, "pick one", FAINT)
    regions.append(("body", 0, TOP_H + 2, W, KEY_Y - TOP_H - 4, BG, ops))
    return "question", regions, targets


def _confirm(nav, ctx):
    p = nav.pending
    regions = [top_region(nav, "alert", "needs your OK", YELLOW, "execute", YELLOW)]
    ops = []
    for i, line in enumerate(ui.wrap(p.get("preview"), chars(204), 7)):
        t(ops, 18, 48 + i * LH, line, TEXT)
    if p.get("exp"):
        t(ops, 18, 176, "expires in %s" % fmt_left(p["exp"]), DIM)
    t(ops, 18, 202, "Hold B to confirm.", YELLOW)
    t(ops, 18, 220, "Voice never confirms.", FAINT)
    border(ops, 8, 38, 224, 160, NEEDS, BG, 4)
    regions.append(("body", 0, TOP_H + 2, W, KEY_Y - TOP_H - 4, BG, ops))
    return "confirm", regions, []


def _session(nav, ctx):
    it = nav.detail_session() or {}
    mood = ui.session_mood(it)
    regions = [top_region(nav, mood, it.get("p") or "session", SELECT, short_agent(it.get("a")), DIM)]
    ops = []
    ic, color, label = look_of(it)
    t(ops, 34, 38, fit(label, 190, BIG), color, BIG)
    t(ops, 10, 68, "%s ago" % ui.fmt_ago(it.get("ago", 0)), DIM)
    for i, line in enumerate(ui.wrap(it.get("t") or "(no task text)", chars(220), 4)):
        t(ops, 10, 92 + i * LH, line, TEXT if it.get("t") else FAINT)
    if it.get("att"):
        acolor = ATTENTION.get(it["att"], ("", YELLOW, ""))[1]
        t(ops, 18, 172, it["att"], acolor)
        for i, line in enumerate(ui.wrap(it.get("why") or "", chars(200), 2)):
            t(ops, 18, 190 + i * LH, line, TEXT)
        border(ops, 8, 166, 224, 66, NEEDS if acolor == YELLOW else LINE, BG, 4)
    icon(ops, ic, 10, 41, color, 3)
    regions.append(("body", 0, TOP_H + 2, W, KEY_Y - TOP_H - 4, BG, ops))
    return "session", regions, []


def _system(nav, ctx):
    mood = ui.mood_of(nav)
    regions = [top_region(nav, mood, "system", TEXT)]
    ops = []
    t(ops, 26, 38, "online" if nav.online else "offline", GREEN if nav.online else RED)
    y = 38 + LH
    lines = list(ctx.get("sys") or [])
    if nav.error:
        lines = [nav.error] + lines
    for line in lines[:5]:
        t(ops, 10, y, fit(line, 220), DIM)
        y += LH
    icon(ops, "dot" if nav.online else "cross", 10, 41, GREEN if nav.online else RED)
    y = 150
    rule(ops, y, "settings")
    y += 24
    for i, (kind, label) in enumerate(nav.system_entries()):
        sel = i == nav.scur
        t(ops, 26, y + 2, label, SELECT if sel else (DIM if kind == "back" else TEXT))
        if sel:
            icon(ops, "cur", 12, y + 4, SELECT)
        y += 22
    regions.append(("body", 0, TOP_H + 2, W, KEY_Y - TOP_H - 4, BG, ops))
    return "system", regions, []


def _voice(nav, ctx):
    state = nav.voice["state"]
    mood = ui.mood_of(nav)
    fa = ui.anim(mood, ctx.get("t", 0))
    regions = [top_region(nav, mood, "voice", TEXT, state, SELECT if state == "listening" else DIM)]
    regions += robot_regions(mood, ROBOT_X, ROBOT_Y, fa)
    regions.append(bubble_region(nav, mood, state))
    ops = []
    heard = nav.voice.get("heard")
    shown = '"%s"' % heard if heard else ("speak now..." if state == "listening" else "...")
    t(ops, 30, 136, fit(shown, 190), TEXT if heard else FAINT)
    more = bubble_lines(nav, mood)[3:]
    if more:  # the rest of a long reply, under the prompt box
        for i, line in enumerate(more):
            t(ops, 10, 176 + i * LH, line, TEXT)
    else:
        t(ops, 10, 178, "Voice asks; it never confirms.", FAINT)
        t(ops, 10, 196, "Actions wait for hold B.", FAINT)
    icon(ops, "cur", 14, 139, ACCENT)
    border(ops, 8, 126, 224, 38, LINE, BG, 4)  # the dashboard's prompt box
    regions.append(("list", 0, 118, W, KEY_Y - 122, BG, ops))
    return "voice", regions, []


# --- painting -----------------------------------------------------------------------------------


class Painter:
    """Draws frames on the K10 screen object (main.py) or a fake one (tests). Repaints only
    regions whose box or ops changed, plus regions an earlier repaint damaged (a draw_text
    clears to the right screen edge). Texts go before rects inside a region, so the strip clear
    cannot eat a border. A new screen id repaints everything. One show_draw() per frame, none
    when nothing changed."""

    def __init__(self, screen):
        self.screen = screen
        self.painted = {}  # region name -> (box, ops) as last drawn
        self.sid = None
        self.targets = []  # touch targets of the frame on screen

    def fill(self, x, y, w, h, color):
        self.screen.draw_rect(x=x, y=y, w=w, h=h, bcolor=color, fcolor=color)

    def paint(self, fr):
        sid, regions, targets = fr
        self.targets = targets
        full = sid != self.sid
        if full:
            self.fill(0, 0, W, H, BG)
            self.painted.clear()
            self.sid = sid
        damage = []
        names = [reg[0] for reg in regions]
        for name in [n for n in self.painted if n not in names]:
            box = self.painted.pop(name)[0]
            self.fill(box[0], box[1], box[2], box[3], BG)
            damage.append(box)
        for name, x, y, w, h, bg, ops in regions:
            box = (x, y, w, h)
            prev = self.painted.get(name)
            if not full and prev == (box, ops) and not _hits(box, damage):
                continue
            if prev and prev[0] != box:
                self.fill(prev[0][0], prev[0][1], prev[0][2], prev[0][3], BG)
                damage.append(prev[0])
            self.fill(x, y, w, h, bg)
            for op in ops:
                if op[0] == "t":
                    self.screen.draw_text(text=op[5], x=op[1], y=op[2], font_size=op[3], color=op[4])
                    damage.append((op[1], op[2], W - op[1], op[3] + 2))
            for op in ops:
                if op[0] == "r":
                    self.fill(op[1], op[2], op[3], op[4], op[5])
            damage.append(box)
            self.painted[name] = (box, ops)
        if full or damage:
            self.screen.show_draw()
            return True
        return False


def _hits(box, damage):
    x, y, w, h = box
    for dx, dy, dw, dh in damage:
        if x < dx + dw and dx < x + w and y < dy + dh and dy < y + h:
            return True
    return False
