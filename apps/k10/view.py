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
#     is proportional and not documented. Clipping uses budgets (CW); placement uses est_w(), an
#     estimate from Arial advances (what the preview draws). Text that passes the screen edge
#     would wrap: every string is clipped to its budget.
#   - No glyphs for the dashboard's status marks (check, cross, cursor): they are pixel icons.

import ui
from faces import COLS, FACES

W, H = 240, 320
SMALL, BIG = 16, 24
LH = SMALL + 2  # small line height = the strip draw_text clears
CW = {SMALL: 7, BIG: 13}  # assumed average ASCII advance (budget), px

# Palette: apps/dashboard/public/styles.css :root, plus the robot colours (robot.js). Roles for
# text (VOS-065): TEXT primary, DIM secondary, HINT small explanatory lines (>= 4.5:1 on BG, a
# TFT seen off-axis loses contrast), FAINT only for lines and inactive marks, never for text.
# Accent colours only where the dashboard gives them a meaning (status, attention, selection).
BG = 0x0F0F0F
LINE = 0x2B2B2B
TEXT = 0xE4E4E4
DIM = 0x8A8A8A
HINT = 0x767676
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

# Layout grid (px, VOS-058). Every screen: top bar, content, two soft keys at the bottom, and
# every left edge comes from these columns (tests/test_view.py checks it):
#   M        screen margin: boxes, rules, keys and the big robot start here
#   RIGHT    the one right edge: box edges and right-aligned text (ages, counters, status) end here
#   PAD      inner padding of every box; labels inside chips and keys start at box x + PAD
#   X_ICON   icon column: cursors, status icons, the mini robot (= M + PAD)
#   X_TEXT   text column: every left-aligned content line, in a box or not (icon 10 px + 4)
#   X_TITLE  big title after a big icon, and the top-bar title (big icon 15 px + 5)
# Vertical: list rows are ROW_H apart and wrapped lines LH; a box's first text sits BOX_TOP below
# its top edge, its bottom edge BOX_BOT below its last text strip (box_h); icons, chips and the
# mini robot are centred on their text line with on_line().
# Spacing scale (VOS-065): GAP_S 4 between stacked blocks (a card and the rows under it, text and
# the box under it, the footer hint and the keys), PAD 8 inside boxes and between sections.
# Type scale: two steps, the only two the chip font has. BIG (24) for the one title of a screen
# or card and the key labels; SMALL (16) for everything else, ranked by colour (TEXT/DIM/HINT).
# Chrome shared by every screen: top_region (header), keys_regions (footer: the two soft keys)
# and footer_hint (how-to and safety lines, bottom-aligned right above the keys).
M = 8
RIGHT = W - M
PAD = 8
X_ICON = M + PAD
X_TEXT = X_ICON + 14
X_TITLE = X_TEXT + 20
GAP = 6  # between two texts on one line
GAP_S = 4  # between stacked blocks
RADIUS, CHIP_R = 3, 2  # corner radius of every box / of chips (question header, key letter)
BOX_TOP, BOX_BOT = 6, 2
LH_BIG = BIG + 2
BOX_TEXT_W = RIGHT - PAD - X_TEXT  # text width inside a full-width box
TEXT_W = RIGHT - X_TEXT  # text width outside boxes
BODY_Y = 36  # first box or row under the top bar
TOP_H = 30
MINI_Y = 2  # mini robot in the top bar (24 x 24; its shell's middle is MINI_Y + 14)
KEY_Y, KEY_H, KEY_W = 252, 60, 108
KEY_A_X, KEY_B_X = M, RIGHT - 108
KEY_CHIP_W, KEY_CHIP_H, KEY_CHIP_Y = 16, 18, 6  # the "A"/"B" chip, y below KEY_Y
ROW_H = 20
ROBOT_X, ROBOT_Y = M, 34  # big robot head on Home and the voice screen (96 x 80)
BUBBLE_X, BUBBLE_Y = ROBOT_X + 96 + 6, ROBOT_Y  # 6 px for the tail
BUBBLE_W, BUBBLE_H = RIGHT - BUBBLE_X, 80  # as tall as the head
BUBBLE_TEXT_W = BUBBLE_W - 2 * PAD
# Visual middle of a text line below its y. Measured on the preview font (caps 0-10 px and x-height
# 3-10 px under y for size 16; caps 0-17 px for size 24); the chip font is assumed to match.
MID = {SMALL: 6, BIG: 9}


def box_h(lines, big=0):
    """Height of a box holding `big` size-24 lines and `lines` size-16 lines."""
    return BOX_TOP + big * LH_BIG + lines * LH + BOX_BOT


CARD_H = box_h(2, 1)  # 70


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


# Arial advance widths in 1/100 em for " " .. "~", and the em in 1/10 px per font size (the
# preview draws Arial at 12.5 and 22 px). The chip font's widths are not published, so on the
# device a right edge may be a few px off; RIGHT leaves M px before the screen edge for that.
ADV = bytes((
    28, 28, 36, 56, 56, 89, 67, 19, 33, 33, 39, 58, 28, 33, 28, 28,  # space ! " # $ % & ' ( ) * + , - . /
    56, 56, 56, 56, 56, 56, 56, 56, 56, 56,  # 0-9
    28, 28, 58, 58, 58, 56, 101,  # : ; < = > ? @
    67, 67, 72, 72, 67, 61, 78, 72, 28, 50, 67, 56, 83, 72, 78, 67, 78, 72, 67, 61, 72, 67, 94, 67, 67, 61,
    28, 28, 28, 47, 56, 33,  # [ \ ] ^ _ `
    56, 56, 50, 56, 56, 28, 56, 56, 22, 22, 50, 22, 83, 56, 56, 56, 56, 33, 50, 28, 56, 50, 72, 50, 50, 50,
    33, 26, 33, 58,  # { | } ~
))
EM = {SMALL: 125, BIG: 220}


def est_w(text, size=SMALL):
    """Estimated drawn width (px, rounded up) of text: for right-aligning and placing a text
    after another. Clipping still uses the CW budgets."""
    n = 0
    for ch in text:
        o = ord(ch) - 32
        n += ADV[o] if 0 <= o < len(ADV) else 56
    return (n * EM[size] + 999) // 1000


# --- primitives ---------------------------------------------------------------------------------


def t(ops, x, y, text, color, size=SMALL):
    if text:
        ops.append(("t", x, y, size, color, text))


def rt(ops, y, text, color, size=SMALL, right=RIGHT):
    """Right-aligned text: ends at `right` (by estimate). The one helper for right edges."""
    t(ops, right - est_w(text, size), y, text, color, size)


def r(ops, x, y, w, h, color):
    if w > 0 and h > 0:
        ops.append(("r", x, y, w, h, color))


def on_line(ty, h, size=SMALL):
    """Top y that centres something h px tall on the text line drawn at ty."""
    return ty + MID[size] - h // 2


def box(ops, y, h, color, x=M, w=RIGHT - M, radius=RADIUS):
    """A content box: full width (M .. RIGHT) unless told otherwise, the shared corner radius."""
    border(ops, x, y, w, h, color, BG, radius)


ROUND = {1: (1,), 2: (2, 1), 3: (3, 1, 1), 4: (4, 2, 1, 1)}


def corners(ops, x, y, w, h, bg, radius):
    """Cut rounded corners out of a drawn rect by painting them in the parent colour."""
    for i, cut in enumerate(ROUND.get(radius, ())):
        r(ops, x, y + i, cut, 1, bg)
        r(ops, x + w - cut, y + i, cut, 1, bg)
        r(ops, x, y + h - 1 - i, cut, 1, bg)
        r(ops, x + w - cut, y + h - 1 - i, cut, 1, bg)


# Corner pixels of a 1 px rounded outline, (dx, dy) from the box corner: the edges stop `radius`
# px short of the corner and these join them with a diagonal step (VOS-065: cutting the corner
# out left a 2 px notch that read as a broken line at 1x).
ARC = {2: ((1, 1),), 3: ((2, 1), (1, 2))}


def border(ops, x, y, w, h, color, bg=BG, radius=2, width=1):
    """An outline box (no fill: draw_text would punch holes in a fill), rounded with corner
    pixels. A 2 px outline is two rings, the inner one a radius smaller. `bg` is unused (kept so
    callers read the same as box())."""
    for i in range(width):
        rad = max(0, radius - i)
        bx, by, bw, bh = x + i, y + i, w - 2 * i, h - 2 * i
        r(ops, bx + rad, by, bw - 2 * rad, 1, color)
        r(ops, bx + rad, by + bh - 1, bw - 2 * rad, 1, color)
        r(ops, bx, by + rad, 1, bh - 2 * rad, color)
        r(ops, bx + bw - 1, by + rad, 1, bh - 2 * rad, color)
        for dx, dy in ARC.get(rad, ()):
            for px, py in ((bx + dx, by + dy), (bx + bw - 1 - dx, by + dy), (bx + dx, by + bh - 1 - dy), (bx + bw - 1 - dx, by + bh - 1 - dy)):
                r(ops, px, py, 1, 1, color)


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


def icon_on(ops, name, x, ty, color, size=SMALL, cell=2):
    """An icon centred on the text line drawn at ty (size 16 or 24)."""
    icon(ops, name, x, on_line(ty, 7 * cell, size), color, cell)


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
    """Top bar: mini robot, title (or the toast), right-hand status, rule below (like .top).
    The texts are centred on the robot's shell."""
    ops = []
    if nav.message:
        title, title_color, right = nav.message, ACCENT, ""
    ty = MINI_Y + 14 - MID[SMALL]
    budget = RIGHT - X_TITLE - (est_w(right) + GAP if right else 0)
    t(ops, X_TITLE, ty, fit(title, budget), title_color)
    if right:
        rt(ops, ty, right, right_color)
    mini_robot(ops, mood, X_ICON, MINI_Y)
    r(ops, 0, TOP_H - 1, W, 1, LINE)
    return ("top", 0, 0, W, TOP_H, BG, ops)


def status_right(nav):
    if not nav.online:
        return "offline", RED
    flags = ("touch " if nav.touch_on else "") + ("M" if nav.muted else "") + ("F" if nav.focus else "")
    return (flags.strip() or "live"), (SELECT if nav.touch_on else GREEN)


def rule(ops, y, label, count="", right="", count_color=YELLOW):
    """'── label count ────── right' (the dashboard's .rule), the lines through the text middle."""
    ty = y + 1
    ly = ty + MID[SMALL]
    r(ops, M, ly, X_TEXT - GAP - M, 1, FAINT)
    t(ops, X_TEXT, ty, label, DIM)
    x = X_TEXT + est_w(label) + GAP
    if count:
        t(ops, x, ty, count, count_color)
        x += est_w(count) + GAP
    end = RIGHT - (est_w(right) + GAP if right else 0)
    if right:
        rt(ops, ty, right, DIM)
    r(ops, x, ly, end - x, 1, LINE)


def keys_regions(nav, ctx):
    """The two soft keys. ctx["down"] / ctx["hold"]: pressed state and hold progress. Inside a
    key: the letter chip and the hint share one line (centred on the chip), the label below;
    the chip and the label start at the key's PAD."""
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
            box(ops, KEY_Y, KEY_H, LINE, x, KEY_W)
            out.append((name, x, KEY_Y, KEY_W, KEY_H, BG, ops))
            continue
        execute = is_hold and nav.pending is not None
        edge = SELECT if pressed else (YELLOW if execute else PRIMARY if key == "b" else LINE)
        color = SELECT if pressed else (YELLOW if execute else SELECT if key == "b" else TEXT)
        # line 1: key chip + hint ("hold", "hold: prev"); line 2: the label, big
        cx, cy = x + PAD, KEY_Y + KEY_CHIP_Y
        ty = cy + KEY_CHIP_H // 2 - MID[SMALL]
        letter = key.upper()
        t(ops, cx + (KEY_CHIP_W - est_w(letter)) // 2, ty, letter, DIM)
        hx = cx + KEY_CHIP_W + GAP
        t(ops, hx, ty, fit(sub, x + KEY_W - PAD - hx), YELLOW if is_hold else HINT)
        t(ops, x + PAD, cy + KEY_CHIP_H + 3, fit(label, KEY_W - 2 * PAD, BIG), color, BIG)
        border(ops, cx, cy, KEY_CHIP_W, KEY_CHIP_H, LINE, BG, CHIP_R)  # the .key chip
        border(ops, x, KEY_Y, KEY_W, KEY_H, edge, BG, RADIUS, 2 if pressed else 1)
        if is_hold:
            track = KEY_W - 2 * PAD
            r(ops, x + PAD, KEY_Y + KEY_H - 7, track, 3, LINE)
            if pressed and down == key:
                r(ops, x + PAD, KEY_Y + KEY_H - 7, int(track * hold), 3, YELLOW if execute else SELECT)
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
    return ui.wrap(ui.mood_line(nav, mood), chars(BUBBLE_TEXT_W), 7 if speaking else 3)


def bubble_region(nav, mood, label=None):
    """The robot's speech bubble: 'vibo · mood' and what it says (robot.js robotCard)."""
    x, y, w, h = BUBBLE_X, BUBBLE_Y, BUBBLE_W, BUBBLE_H
    tx, ty = x + PAD, y + BOX_TOP
    ops = []
    t(ops, tx, ty, "vibo", TEXT)
    mx = tx + est_w("vibo") + GAP
    t(ops, mx, ty, fit(label or mood, x + w - PAD - mx), DIM)
    for i, line in enumerate(bubble_lines(nav, mood)[:3]):
        t(ops, tx, ty + (i + 1) * LH, line, TEXT)
    edge = BUBBLE.get(mood, LINE)
    box(ops, y, h, edge, x, w)
    # the tail pointing at the robot (the CSS rotated square): a gap in the border and a "<"
    mid = y + h // 2
    r(ops, x, mid - 4, 1, 9, BG)
    for i in range(5):
        r(ops, x - i, mid - 4 + i, 1, 1, edge)
        r(ops, x - i, mid + 4 - i, 1, 1, edge)
    return ("bubble", x - 6, y, w + 6, h, BG, ops)  # 6 px on the left for the tail


# --- cards and rows -----------------------------------------------------------------------------


def card(ops, y, lines, edge=PRIMARY):
    """The highlighted item: a big title line and two small lines in a select-coloured outline
    (the dashboard's .line.sel, as an outline). lines: (icon, icon_color, title, title_color),
    then up to two (text, color). Cursor in the icon column, the big icon on the text column,
    the title after it (on the text column when there is no icon)."""
    (ic, ic_color, title, title_color) = lines[0]
    ty = y + BOX_TOP
    tx = X_TITLE if ic else X_TEXT
    t(ops, tx, ty, fit(title, RIGHT - PAD - tx, BIG), title_color, BIG)
    for i, (text, color) in enumerate(lines[1:3]):
        t(ops, X_TEXT, ty + LH_BIG + i * LH, fit(text, BOX_TEXT_W), color)
    icon_on(ops, "cur", X_ICON, ty, SELECT, BIG)
    if ic:
        icon_on(ops, ic, X_TEXT, ty, ic_color, BIG, 3)
    box(ops, y, CARD_H, edge)


def compact(ops, y, ic, ic_color, text, color, right="", right_color=DIM):
    """A plain list row (ROW_H): icon in the icon column, text on the text column, an optional
    right-aligned value (not a touch target)."""
    ty = y + 1
    budget = TEXT_W - (est_w(right) + GAP if right else 0)
    t(ops, X_TEXT, ty, fit(text, budget), color)
    if right:
        rt(ops, ty, right, right_color)
    if ic:
        icon_on(ops, ic, X_ICON, ty, ic_color)


def home_card_lines(nav, kind, it):
    if kind == "system":
        return [
            (None, None, "system", TEXT),
            ("mute %s  focus %s" % ("on" if nav.muted else "off", "on" if nav.focus else "off"), DIM),
            ("touch %s" % (("on" if nav.touch_on else "locked") if nav.has_touch else "none"), DIM),
        ]
    if kind == "action":
        lines = ui.wrap(it.get("preview") or "Confirm action?", chars(BOX_TEXT_W), 2)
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


def notes(ops, y, lines):
    """Lines of text on the text column, LH apart."""
    for i, (text, color) in enumerate(lines):
        t(ops, X_TEXT, y + i * LH, fit(text, TEXT_W), color)


def footer_hint(ops, lines):
    """How-to and safety lines in one place on every screen: bottom-aligned, GAP_S above the
    soft keys. The caller's region must reach down to KEY_Y - 2."""
    notes(ops, KEY_Y - GAP_S - len(lines) * LH, lines)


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


def _body(ops):
    return ("body", 0, TOP_H + 2, W, KEY_Y - TOP_H - 4, BG, ops)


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
            ("retries every few seconds", HINT),
        ], NEEDS)
        targets.append((M, y0 + 21, RIGHT - M, CARD_H, "b", None))
    else:
        rows = nav.home_rows()
        cur = min(nav.cursor, len(rows) - 1)
        kind, it = rows[cur]
        needs = nav.needs_count()
        pos = "%d/%d" % (cur + 1, len(rows))
        if len(rows) == 1:  # nothing but the System row
            rule(rule_ops, y0, "sessions", "0", pos, DIM)
        elif kind == "system":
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
        targets.append((M, y, RIGHT - M, CARD_H, "b", None))
        y += CARD_H + GAP_S
        for kind2, it2 in rows[cur + 1 : cur + 3]:
            if y + ROW_H > KEY_Y:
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
    regions.append(("list", 0, y0 + 21, W, KEY_Y - y0 - 21, BG, list_ops))
    return "home", regions, targets


def _question(nav, ctx):
    view = nav.question or {}
    qs = view.get("questions") or []
    q = nav.current_question() or {}
    proj = view.get("project") or "?"
    if nav.confirming:
        regions = [top_region(nav, "asking", "send answer?", TEXT, fit(proj, 80), DIM)]
        ops = []
        ty = BODY_Y + BOX_TOP
        t(ops, X_TEXT, ty, fit("to %s  %s" % (proj, short_agent(view.get("agent"))), BOX_TEXT_W), DIM)
        picks = []
        for i, pick in enumerate(nav.picks[:4]):
            qq = qs[i] if i < len(qs) else {}
            opts = qq.get("options") or []
            label = opts[pick].get("label", "?") if pick < len(opts) else "?"
            picks.append((fit((qq.get("header") or "Q%d" % (i + 1)) + ":", 70), label))
        vx = X_TEXT + max([est_w(head) for head, _ in picks] or [0]) + GAP  # one value column
        for i, (head, label) in enumerate(picks):
            y = ty + (i + 1) * LH
            t(ops, X_TEXT, y, head, DIM)
            t(ops, vx, y, fit(label, RIGHT - PAD - vx), SELECT)
        footer_hint(ops, (("Hold B to send.", YELLOW),))
        box(ops, BODY_Y, box_h(1 + len(picks)), PRIMARY)
        regions.append(_body(ops))
        return "send", regions, []

    regions = [top_region(nav, "asking", "question %d/%d" % (nav.qi + 1, len(qs)), TEXT, fit(proj, 80), DIM)]
    ops = []
    entries = nav.question_entries()
    cur = nav.qcur
    # header line, like a list row: "?" in the icon column, the header (the dashboard's .tab.on
    # chip) on the text column, then the agent; the highlighted option's position on the right
    ty = BODY_Y + 1
    pos = "%d/%d" % (cur + 1, len(entries))
    multi = q.get("multiSelect")
    header = fit(q.get("header") or "Q%d" % (nav.qi + 1), 80 if multi else 120)
    t(ops, X_TEXT, ty, header, SELECT)
    x = X_TEXT + est_w(header) + GAP
    agent = short_agent(view.get("agent"))
    t(ops, x, ty, agent, DIM)
    if multi:
        t(ops, x + est_w(agent) + GAP, ty, "pick one", HINT)
    rt(ops, ty, pos, DIM)
    icon_on(ops, "q", X_ICON, ty, YELLOW)
    qy = BODY_Y + ROW_H + 2
    for i, line in enumerate(ui.wrap(q.get("question", ""), chars(TEXT_W), 3)):
        t(ops, X_TEXT, qy + i * LH, line, TEXT)

    kind, _, label, desc = entries[cur]
    y = qy + 3 * LH + GAP_S
    num = "%d. " % (cur + 1)
    dl = ui.wrap(desc, chars(BOX_TEXT_W), 2)
    lines = [(None, None, num + label, SELECT if kind == "opt" else TEXT)] + [(l, DIM) for l in dl]
    card(ops, y, lines)
    targets = [(M, y, RIGHT - M, CARD_H, "b", None)]
    y += CARD_H + GAP_S
    for n in range(cur + 1, min(len(entries), cur + 4)):
        if y + ROW_H > KEY_Y - 2:
            break
        k2, _, label2, _ = entries[n]
        compact(ops, y, None, None, "%d. %s" % (n + 1, label2), TEXT if k2 == "opt" else DIM)
        y += ROW_H
    regions.append(_body(ops))
    return "question", regions, targets


def _confirm(nav, ctx):
    p = nav.pending
    regions = [top_region(nav, "alert", "needs your OK", YELLOW, "execute", YELLOW)]
    ops = []
    ty = BODY_Y + BOX_TOP
    lines = ui.wrap(p.get("preview"), chars(BOX_TEXT_W), 7)
    for i, line in enumerate(lines):
        t(ops, X_TEXT, ty + i * LH, line, TEXT)
    if p.get("exp"):
        t(ops, X_TEXT, ty + len(lines) * LH, "expires in %s" % fmt_left(p["exp"]), DIM)
    footer_hint(ops, (("Hold B to confirm.", YELLOW), ("Voice never confirms.", HINT)))
    box(ops, BODY_Y, box_h(len(lines) + (1 if p.get("exp") else 0)), NEEDS)
    regions.append(_body(ops))
    return "confirm", regions, []


def _session(nav, ctx):
    it = nav.detail_session() or {}
    mood = ui.session_mood(it)
    regions = [top_region(nav, mood, it.get("p") or "session", SELECT, short_agent(it.get("a")), DIM)]
    ops = []
    ic, color, label = look_of(it)
    ty = BODY_Y + 1
    t(ops, X_TITLE, ty, fit(label, RIGHT - X_TITLE, BIG), color, BIG)
    y = ty + LH_BIG
    t(ops, X_TEXT, y, "%s ago" % ui.fmt_ago(it.get("ago", 0)), DIM)
    y += LH + GAP
    task = ui.wrap(it.get("t") or "(no task text)", chars(TEXT_W), 4)
    for i, line in enumerate(task):
        t(ops, X_TEXT, y + i * LH, line, TEXT if it.get("t") else HINT)
    if it.get("att"):  # why it needs you; the title above already names the kind
        by = y + len(task) * LH + PAD
        acolor = ATTENTION.get(it["att"], ("", YELLOW, ""))[1]
        why = ui.wrap(it.get("why") or label, chars(BOX_TEXT_W), 2)
        for i, line in enumerate(why):
            t(ops, X_TEXT, by + BOX_TOP + i * LH, line, TEXT)
        box(ops, by, box_h(len(why)), NEEDS if acolor == YELLOW else LINE)
        if not it.get("q"):
            footer_hint(ops, (("Hold B to dismiss.", YELLOW),))
    icon_on(ops, ic, X_TEXT, ty, color, BIG, 3)
    regions.append(_body(ops))
    return "session", regions, []


def _system(nav, ctx):
    mood = ui.mood_of(nav)
    regions = [top_region(nav, mood, "system", TEXT)]
    ops = []
    y = BODY_Y
    if nav.online:
        compact(ops, y, "dot", GREEN, "online", GREEN)
    else:
        compact(ops, y, "cross", RED, "offline", RED)
    # info as two columns: the key dim, the value bright, one value column
    pairs = [("error", nav.error)] if nav.error else []
    for line in ctx.get("sys") or []:  # main.sys_lines(): "<key> <value>"
        key, _, value = line.partition(" ")
        pairs.append((key.rstrip(":"), value))
    pairs = pairs[:5]
    vx = X_TEXT + max([est_w(key) for key, _ in pairs] or [0]) + GAP
    for i, (key, value) in enumerate(pairs):
        ly = y + 1 + (i + 1) * LH
        t(ops, X_TEXT, ly, key, DIM)
        t(ops, vx, ly, fit(value, RIGHT - vx), RED if key == "error" else TEXT)
    y = y + 1 + 6 * LH + GAP_S
    rule(ops, y, "settings")
    y += ROW_H + 2
    state = {"mute": nav.muted, "focus": nav.focus}
    for i, (kind, _) in enumerate(nav.system_entries()):
        sel = i == nav.scur
        on = state.get(kind)
        value = "" if on is None else ("on" if on else "off")
        color = SELECT if sel else (DIM if kind == "back" else TEXT)
        compact(ops, y, "cur" if sel else None, SELECT, kind, color, value, GREEN if on else DIM)
        y += ROW_H
    regions.append(_body(ops))
    return "system", regions, []


def _voice(nav, ctx):
    state = nav.voice["state"]
    mood = ui.mood_of(nav)
    fa = ui.anim(mood, ctx.get("t", 0))
    # Reading order: what you said (top bar), the robot's answer (bubble), the rest of a long
    # answer right under the bubble. The state is in the bubble's header only.
    heard = nav.voice.get("heard")
    regions = [top_region(nav, mood, '"%s"' % heard if heard else "voice", TEXT)]
    regions += robot_regions(mood, ROBOT_X, ROBOT_Y, fa)
    regions.append(bubble_region(nav, mood, state))
    ops = []
    vy = BUBBLE_Y + BUBBLE_H + GAP_S
    notes(ops, vy, [(line, TEXT) for line in bubble_lines(nav, mood)[3:]])
    footer_hint(ops, (("Voice never confirms.", HINT), ("Actions wait for hold B.", HINT)))
    regions.append(("list", 0, vy - 2, W, KEY_Y - vy, BG, ops))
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
