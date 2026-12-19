"""Pure display list. Fixed bands keep K10 text clears away from the moving parts."""
import ui
from ui import width
from faces import FACES

W, H = 240, 320
BG, GLASS, LINE = 0x101524, 0x080E18, 0x324059
PAPER, MUTED, MINT, PEACH = 0xFFF9E9, 0xA9BCD3, 0x65E2CD, 0xFFA46C
GOLD, ROSE, SKY = 0xFFD269, 0xFF8090, 0x88BCFF
ORANGE, SHADE, LIGHT = 0xF47D45, 0xAD4529, 0xFFB36C
M = (W - ui.TEXT_WIDTH) // 2
RIGHT = W - M


def clip(value, room, size=16):
    """`value` cut to `room` pixels with "...", or "" when even that does not fit."""
    if width(value, size) <= room:
        return value
    remaining = room - width("...", size)
    if remaining < 0:
        return ""
    for i, c in enumerate(value):
        remaining -= ui.advance(c, size)
        if remaining < 0:
            return value[:i].rstrip(" .") + "..."
    return value


def text(ops, x, y, value, color=PAPER, size=16, end=RIGHT, center=False, suffix=""):
    full = " ".join(str(value).split())
    room = end - x - width(suffix, size)
    value = clip(full, room, size)
    if value != full and value:
        # Keep the source until frame() resolves the window. The board sees normal text ops.
        ops.append(("t", x, y, size, color, (full, room, suffix), value + suffix))
        return
    value += suffix
    if center:
        x += (end - x - width(value, size)) // 2
    if value:
        ops.append(("t", x, y, size, color, value))


def chip_runs(x, y, value, size):
    """Align the K10 font's raised descenders. The SVG font already has a baseline."""
    offset = 1 if size == 16 else 2
    start = 0
    low = value[0] in "gjpqy"
    for i, c in enumerate(value):
        if (c in "gjpqy") != low:
            run = value[start:i]
            yield x, y + (offset if low else -offset), run
            x += width(run, size)
            start, low = i, not low
    yield x, y + (offset if low else -offset), value[start:]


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


TITLE_END = 146  # The top bar title stops before the M/F marks and the link state.


def top(nav, regions, title, suffix=""):
    ops = []
    text(ops, M, 9, title, PEACH, end=TITLE_END, suffix=suffix)
    color = MINT if nav.online else ROSE
    if nav.muted or nav.focus:
        text(ops, 146, 9, ("M" if nav.muted else "") + ("F" if nav.focus else ""), GOLD, end=168)
    if nav.online is None:
        text(ops, 169, 9, "WAIT", MUTED)
    else:
        text(ops, 169, 9, "LIVE" if nav.online else "OFFLINE", color)
    if nav.online:
        for i in range(3):
            rect(ops, 208 + 6 * i, 16 - i * 3, 4, 5 + i * 3, color)
    band(regions, "top", 0, 28, ops)


GAUGE_Y, GAUGE_H = 52, 68


def limit_color(pct):
    return ROSE if pct >= 90 else GOLD if pct >= 70 else MINT


def gauges(regions, lim):
    """Claude usage bars either side of vibo (ADR-028): 5h left, 7d right, filling upward.
    Rects only: a text strip here would clear the robot. Without a reading, the old cross."""
    known = {label: pct for label, pct, _ in lim}
    for name, x, cross_y, label in (("gauge-5h", 12, 60, "5h"), ("gauge-7d", 208, 111, "7d")):
        ops = []
        if label in known:
            pct = known[label]
            fill = GAUGE_H * pct // 100
            rect(ops, x + 6, GAUGE_Y, 8, GAUGE_H - fill, LINE)
            if fill:
                rect(ops, x + 6, GAUGE_Y + GAUGE_H - fill, 8, fill, limit_color(pct))
        else:
            rect(ops, x + 6, cross_y, 10, 2, LINE)
            rect(ops, x + 10, cross_y - 4, 2, 10, LINE)
        regions.append((name, x, 50, 20, 72, BG, ops))


def portrait(regions, mood, tick, lim=()):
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
    band(regions, "shell", 28, 114, ops)
    gauges(regions, lim)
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


def task_text(session):
    # Older summaries may end mid-block, before the original task is available.
    task = (session.get("t") or "").strip()
    if task.startswith("<task-notification>"):
        return "Background task update"
    if task.startswith("<system-reminder>"):
        return ""
    return task


def home(nav, regions, tick):
    mood = ui.mood(nav)
    top(nav, regions, "vibo  /  " + mood)
    lim = ui.limits(nav.summary) if nav.online else []
    portrait(regions, mood, tick, lim)
    ops = []
    if lim:
        # Each bar's label and percent under it, vibo's line between: drawn left to right.
        used = {label: pct for label, pct, _ in lim}
        side = width("7d 100%")
        if "5h" in used:
            text(ops, M, 146, "5h %d%%" % used["5h"], limit_color(used["5h"]))
        text(ops, M + side, 146, ui.speech(nav), PAPER, end=RIGHT - side, center=True)
        if "7d" in used:
            value = "7d %d%%" % used["7d"]
            text(ops, RIGHT - width(value), 146, value, limit_color(used["7d"]))
    else:
        text(ops, M, 146, ui.speech(nav), PAPER, center=True)
    band(regions, "speech", 142, 24, ops)
    card(nav, regions)


# Home card rows. No key legends (ADR-031): the card runs to the hold strip.
CARD_TITLE, CARD_TAG, CARD_ROWS, CARD_META = 179, 208, (230, 248, 266), 289


def status_label(status, attention=None):
    if status == "waiting_for_approval":
        return "NEEDS APPROVAL"
    if status == "waiting_for_input":
        return "NEEDS INPUT"
    return (attention or status).upper()


def status_color(s):
    if s.get("att") == "error" or s["s"] == "failed":
        return ROSE
    if s.get("att") or s.get("q"):
        return GOLD
    return SKY if ui.working(s) else MINT


def badge(ops, y, label, color, end=RIGHT):
    # A pixel exclamation, activity bars or a solid square beside the status word.
    if color in (GOLD, ROSE):
        rect(ops, M + 3, y + 1, 4, 8, color)
        rect(ops, M + 3, y + 11, 4, 3, color)
    elif color == SKY:
        for i in range(3):
            rect(ops, M + 4 * i, y + 9 - 3 * i, 3, 5 + 3 * i, color)
    else:
        rect(ops, M, y + 3, 10, 10, color)
    text(ops, M + 17, y, label.replace("_", " "), color, end=end)


def session_copy(s):
    """Prefer a question or attention reason. Don't repeat a tool used as the prompt."""
    task, last = task_text(s), s.get("la") or ""
    detail = (s.get("why") if s.get("att") or s.get("q") else "") or last
    if task and task[:40] in (last[:40], detail[:40]):
        task = ""
    return task, detail


def meta_line(item):
    """Agent, last activity, run time, events: as many as fit, dropped from the right."""
    parts = [item.get("a") or "", "%s ago" % ui.span(item.get("ago", 0))]
    if "run" in item:
        parts.append("ran " + ui.span(item["run"]))
    if item.get("n"):
        parts.append("%d events" % item["n"])
    line = ""
    for part in parts:
        if not part:
            continue
        candidate = line + " / " + part if line else part
        if width(candidate) > RIGHT - M:
            break
        line = candidate
    return line


def card(nav, regions):
    ops = []
    kind = nav.track[nav.index][0]
    item = nav.item()
    color = GOLD if nav.index < nav.needed else MINT
    detail, meta = "", ""
    if nav.online is None:
        tag, title, task = "STARTUP", "Connecting", "Wi-Fi and server"
    elif not nav.online:
        color = ROSE
        tag, title, task = "NO SIGNAL", "Reconnecting", nav.error
        meta = "A retries / B opens System"  # No key legends on Home: say it here.
    elif kind == "system":
        tag = "SETTINGS" if nav.sessions or nav.actions else "ALL CLEAR"
        title, task = ("System", "Sound, focus and connection") if nav.sessions or nav.actions else (
            "No sessions", "I'll watch for new work."
        )
    elif kind == "action":
        tag, title, task = "ACTION", "Your decision", item["preview"]
    else:
        color = status_color(item)
        tag = "QUESTION" if kind == "question" else status_label(item["s"], item.get("att"))
        if kind == "question" and item.get("qe") is not None:
            tag += " " + ui.question_left(item["qe"])
        title = item["p"]
        task, detail = session_copy(item)
        if not task and not detail:
            detail = "Nothing yet."
        meta = meta_line(item)
    selected = GOLD if nav.online and nav.index < nav.needed else color
    track(ops, 169, nav.index, len(nav.track), selected, nav.needed)
    text(ops, M, CARD_TITLE, title, PAPER, 24)
    tag_end = RIGHT
    if nav.online:
        count = "%d session%s" % (len(nav.sessions), "" if len(nav.sessions) == 1 else "s")
        if nav.needed:
            count = "%d need%s you" % (nav.needed, "s" if nav.needed == 1 else "")
        count_x = RIGHT - width(count)
        tag_end = count_x - 6
    badge(ops, CARD_TAG, tag, color, tag_end)
    if nav.online:
        text(ops, count_x, CARD_TAG, count, MUTED)
    used = paragraph(ops, CARD_ROWS[0], detail, 2 if task else 3)
    if task:
        paragraph(ops, CARD_ROWS[used], task, 3 - used, MUTED if used else PAPER)
    if meta:
        rect(ops, M, 285, RIGHT - M, 1, LINE)
        text(ops, M, CARD_META, meta, MUTED)
    band(regions, "item", 166, 144, ops)


# No key legends on any screen (ADR-032): content runs from the top bar down to the hold strip
# and says what the keys do in its last rows. A B hold that sends is always spelled out there.
BODY_Y, BODY_H = 28, 282
NOTE_Y, KEYS_Y = 272, 290


def keyline(ops, value, color=MUTED):
    text(ops, M, KEYS_Y, value, color)


def paragraph(ops, y, value, count, color=PAPER):
    rows = ui.lines(value)
    if len(rows) > count:
        # Scroll the whole remainder on the last row, including the rest of a split token.
        rest = " ".join(value.split())
        for row in rows[:count - 1]:
            rest = rest[len(row):].lstrip()
        rows[count - 1] = rest
    for i, row in enumerate(rows[:count]):
        text(ops, M, y + i * 18, row, color)
    return min(len(rows), count)


def pointer(ops, y, color):
    # The K10 font has no arrow glyphs: draw the list cursor.
    for j in range(5):
        rect(ops, M + 2 * min(j, 4 - j), y + 2 + 2 * j, 4, 2, color)


def tabs(nav, ops):
    """Claude Code's header row: one tab per question, then Submit; the current one underlined."""
    count = len(nav.question["questions"])
    names = [q.get("header") or "Question %d" % (i + 1) for i, q in enumerate(nav.question["questions"])]
    names.append("Submit")
    current = len(nav.picks) if nav.screen == "question" else count
    gap = width("   ")
    shown, step = range(len(names)), ""
    if sum(width(n) for n in names) + gap * (len(names) - 1) > RIGHT - M:
        shown = [current]  # Too many tabs: the current one and where it is.
        step = "%d of %d" % (current + 1, count) if current < count else ""
    x, under = M, None
    for i in shown:
        text(ops, x, 34, names[i], MINT if i == current else PAPER if i < current else MUTED)
        if i == current:
            under = (x, min(width(names[i]), RIGHT - x))
        x += width(names[i]) + gap
    if step and x + width(step) <= RIGHT:
        text(ops, x, 34, step, MUTED)  # Left to right: a text clears everything to its right.
    if under:
        rect(ops, under[0], 55, under[1], 2, MINT)


def ask(nav, regions):
    """Question and review screens laid out like Claude Code's AskUserQuestion dialog."""
    # Who asks, then the time left: the project is cut first so the time always shows.
    left = " / %s left" % ui.span((nav.remaining + 999) // 1000) if nav.remaining is not None else ""
    asker = nav.question.get("project") or "QUESTION"
    top(nav, regions, asker, left)
    ops = []
    tabs(nav, ops)
    y = 64
    if nav.screen == "answer":
        text(ops, M, y, "Review your answers", PAPER)
        y = 90
        for role, value in nav.rows[nav.page * 7:nav.page * 7 + 7]:
            if role == "dim":
                rect(ops, M + 2, y + 7, 4, 4, MUTED)
            text(ops, M + 12, y, value, MUTED if role == "dim" else MINT)
            y += 18
        text(ops, M, NOTE_Y, "A edits the last answer", MUTED)
        if nav.more():
            keyline(ops, "B reads on before sending")
        elif nav.hold_label() == "Send":
            keyline(ops, "Hold B to send these answers", GOLD)
        band(regions, "ask", BODY_Y, BODY_H, ops)
        return
    q = nav.current()
    reading = nav.body_pages()
    if nav.page < reading:
        size = nav.BODY_ROWS
        shown = nav.rows[nav.page * size:nav.page * size + size]
        for i, (_, row) in enumerate(shown):
            text(ops, M, y + 18 * i, row)
        if nav.page + 1 == reading:
            # The last page's spare rows preview the choices B opens, so it is never half empty.
            labels = ["%d. %s" % (i + 1, o["label"]) for i, o in enumerate(q["options"])]
            room = size - len(shown) - 1  # One row of space under the text.
            if room == 1 and len(labels) > 1:
                labels = ["Options: " + ", ".join(o["label"] for o in q["options"])]  # Clipped to fit.
            elif room >= 1 and len(labels) > room:
                labels = labels[:room - 1] + ["+%d more" % (len(labels) - room + 1)]
            if room >= 1:
                for i, label in enumerate(labels):
                    text(ops, M + 16, y + 18 * (len(shown) + 1) + 2 + 18 * i, label, MUTED)
        hint = "B shows the options" if nav.page + 1 == reading else "B reads on"
        keyline(ops, hint if reading == 1 else "Page %d of %d / %s" % (nav.page + 1, reading, hint))
        band(regions, "ask", BODY_Y, BODY_H, ops)
        return
    if reading:
        text(ops, M, y, q["question"], MUTED)  # Already read: one line as a reminder.
        y += 18
    else:
        for _, row in nav.rows:
            text(ops, M, y, row)
            y += 18
    y += 8
    items = [(o["label"], o.get("description", "")) for o in q["options"]]
    items.append(("Answer in terminal", "Claude asks in its own dialog."))
    every = y + 36 * len(items) <= KEYS_Y - 4  # Every description beats the key line; else the cursor's.
    for i, (label, desc) in enumerate(items):
        chosen = i == nav.choice
        if chosen:
            pointer(ops, y, MINT)
        text(ops, M + 16, y, "%d. %s" % (i + 1, label), MINT if chosen else PAPER)
        y += 18
        if desc and (every or chosen):
            text(ops, M + 16 + width("%d. " % (i + 1)), y, desc, MUTED)
            y += 18
    if y <= KEYS_Y - 4:
        if nav.choice == len(items) - 1:
            keyline(ops, "A next / B answers in terminal")
        else:
            keyline(ops, "Pick one here / B picks" if q.get("multiSelect") else "A next / B picks / hold A leaves")
    band(regions, "ask", BODY_Y, BODY_H, ops)


def reader(nav, regions):
    ops = []
    if nav.screen == "terminal":
        tag, title, note = "QUESTION", "Use terminal?", "No answer will be sent."
        total, color = 1, PEACH
        paragraph(ops, 122, "Hand this question back to the agent in your terminal.", 5)
    else:
        tag = "SEND PROMPT" if nav.target_key else "EXECUTE ACTION"
        if nav.target_key:
            title = "Discard it?" if nav.choice else "Send prompt?"
        else:
            title = "Cancel request?" if nav.choice else "Run action?"
        note = "Check the request" if nav.remaining is None else "%ds left" % ((nav.remaining + 999) // 1000)
        if nav.target_key:
            note = "For %s  /  %s" % (nav.target, note)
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
        # A large pick costs 20 extra pixels. Reserve space for all rows above the hint.
        room = y + 18 * (len(rows) - i) + 20 <= 250
        if (role == "pick" and len(rows) < 6 and room and width(value, 24) <= RIGHT - M
                and (not i or rows[i - 1][0] != "pick")):
            y += 9
            text(ops, M, y, value, color, 24)
            y += 29
        else:
            text(ops, M, y, value, {"pick": color, "body": PAPER, "dim": MUTED}[role])
            y += 18
    hold = nav.hold_label()
    if nav.screen == "terminal":
        text(ops, M, NOTE_Y, "A leaves, nothing is sent", MUTED)
        if hold == "Release":
            keyline(ops, "Hold B to hand it back", GOLD)
    else:
        if nav.target_key:
            text(ops, M, NOTE_Y - 18, "Hold A+B to record again", MUTED)
        other = ("send" if nav.choice else "discard") if nav.target_key else (
            "confirm" if nav.choice else "cancel")
        text(ops, M, NOTE_Y, "A switches to " + other, color)
        if nav.more():
            keyline(ops, "B reads on before choosing")
        elif hold:
            keyline(ops, CONFIRM_KEYS[bool(nav.target_key)][hold], color)
    band(regions, "reader", BODY_Y, BODY_H, ops)


def permit(nav, regions):
    """Review a held Claude permission prompt (ADR-040): the server's full text of the call in
    pages of 7 rows. Only a B hold after the last page sends the chosen decision."""
    view = nav.permission
    allow = nav.choice == "allow"
    color = MINT if allow else ROSE
    top(nav, regions, "PERMISSION  /  " + (view.get("project") or "claude"))
    ops = []
    tool = view.get("tool") or "tool"
    text(ops, M, 39, ("Allow this %s command?" if allow else "Deny %s?") % tool, PAPER, 24)
    note = "Check the call" if nav.remaining is None else "%ds left" % ((nav.remaining + 999) // 1000)
    pages = (len(nav.rows) + 6) // 7
    if pages > 1:
        note += "   /   Page %d of %d" % (nav.page + 1, pages)
    text(ops, M, 71, note, color)
    track(ops, 94, 0, 1, color)
    y = 110
    for _, row in nav.rows[nav.page * 7:nav.page * 7 + 7]:
        text(ops, M, y, row, PAPER)
        y += 18
    if allow and not nav.can_allow():
        text(ops, M, NOTE_Y - 18, "Too long to allow here", GOLD)
    text(ops, M, NOTE_Y, "A goes back, nothing is sent", MUTED)
    hold = nav.hold_label()
    if nav.message:
        keyline(ops, nav.message, PAPER)
    elif nav.more():
        keyline(ops, "B reads on before choosing")
    elif hold:
        keyline(ops, "Hold B to %s this call" % hold.lower(), color)
    else:
        keyline(ops, "Allow it in the terminal")
    band(regions, "permit", BODY_Y, BODY_H, ops)


CONFIRM_KEYS = ({"Confirm": "Hold B to run this action", "Cancel": "Hold B to cancel the request"},
                {"Confirm": "Hold B to send the prompt", "Cancel": "Hold B to discard the prompt"})


LATEST = {"review": "REPLY", "approval": "APPROVAL", "input": "QUESTION", "error": "ERROR"}


def button_row(ops, y, actions, selected, busy):
    # Share spare width equally. Even Answer + Send suggestion (busy) fit together.
    labels = [a + " (busy)" if busy and a == "Send suggestion" else a for a in actions]
    spare = RIGHT - M - 6 * (len(actions) - 1) - sum(width(label) for label in labels)
    x = M
    for i, action in enumerate(actions):
        active = action == selected
        label = labels[i]
        w = width(label) + spare // len(actions) + (i < spare % len(actions))
        color = GOLD if action == "Dismiss" else ROSE if action == "Deny" else MINT
        edge = color if active else LINE
        ink = MUTED if action != label else color if active else PAPER
        text(ops, x + 3, y + 5, label, ink, end=x + w - 3, center=True)
        # Thicker edges mark focus even without colour. No fill behind chip text.
        stroke = 2 if active else 1
        rect(ops, x, y, w, stroke, edge)
        rect(ops, x, y + 24 - stroke, w, stroke, edge)
        rect(ops, x, y, stroke, 24, edge)
        rect(ops, x + w - stroke, y, stroke, 24, edge)
        x += w + 6


def action_bar(nav, regions, s, y):
    ops = []
    actions, selected = nav.detail_actions(), nav.highlight
    busy = s["s"] in ui.BUSY
    first = "Deny" if "Deny" in actions else "Send suggestion" if "Send suggestion" in actions else ""
    if first:
        split = actions.index(first) + 1
        button_row(ops, y, actions[:split], selected, busy)
        actions = actions[split:]
    button_row(ops, 262, actions, selected, busy)
    if nav.message:
        text(ops, M, KEYS_Y, nav.message, PAPER, center=True)
    elif selected == "Dismiss":
        keyline(ops, "Hold B to dismiss", GOLD)
    elif selected == "Talk":
        keyline(ops, "Hold B to talk" if not busy else "Session busy / A next")
    elif selected == "Send suggestion":
        keyline(ops, "Session busy / A next" if busy else "Tap B to read and send it")
    elif selected == "Answer":
        keyline(ops, "Tap B to see the options")
    elif selected in ("Allow", "Deny"):
        keyline(ops, "Tap B to read the call first")
    else:
        keyline(ops, "B goes back to vibo")
    band(regions, "actions", y, 310 - y, ops)


def session(nav, regions):
    top(nav, regions, "HOLD A+B TO TALK" if nav.has_voice else "SESSION")
    s = nav.item()
    att, nxt = s.get("att"), s.get("nx")
    color = status_color(s)
    ops = []
    text(ops, M, 32, s["p"], PAPER, 24)
    text(ops, M, 60, meta_line(s), MUTED)
    badge(ops, 80, status_label(s["s"]), color)
    label = "QUESTION" if s.get("q") else LATEST.get(att, "LATEST")
    text(ops, M, 100, label, color)
    hint = ""
    if s.get("q"):
        if s.get("qe") is not None:
            hint = ui.question_left(s["qe"])
    elif s.get("pa"):
        hint = ui.question_left(s.get("pe") or 0)  # Held for vibo; the terminal works too.
    elif att == "approval":
        hint = "Approve only in terminal"
    elif att == "input":
        hint = "Answer in terminal"
    if hint:
        text(ops, RIGHT - width(hint), 100, hint, GOLD)
    task, reply = session_copy(s)
    task, reply = task or "No prompt recorded.", reply or "Nothing yet."
    if s.get("pa"):
        # The tool call waiting (the reason line); Allow and Deny get their own row below.
        paragraph(ops, 118, reply, 6)
        bottom = 234
    elif nxt:
        paragraph(ops, 118, reply, 4)
        rect(ops, M - 7, 192, 3, 36, MINT)
        text(ops, M, 192, "CLAUDE SUGGESTS", MINT)
        text(ops, M, 210, "Next: " + nxt)
        bottom = 234
    else:
        # Keep six rows between reply and task, reserving at least one for the task.
        task_rows = min(2, len(ui.lines(task)), max(1, 6 - len(ui.lines(reply))))
        used = paragraph(ops, 118, reply, 6 - task_rows)
        y = 128 + 18 * used
        text(ops, M, y, "TASK", MUTED)
        paragraph(ops, y + 18, task, task_rows, MUTED)
        bottom = 262
    band(regions, "session", BODY_Y, bottom - BODY_Y, ops)
    action_bar(nav, regions, s, bottom)


def system(nav, regions, info):
    top(nav, regions, "SYSTEM")
    ops = []
    text(ops, M, 35, "Desk settings", PAPER, 24)
    lim = ui.limits(nav.summary) if nav.online else []
    rows = info[:4]
    if lim:
        # Claude usage with time to reset (ADR-028), e.g. "5h 48% (1h) / 7d 31% (3d)".
        rows = [" / ".join("%s %d%% (%s)" % (label, pct, ui.span(left)) for label, pct, left in lim)]
        rows += info[:4]
    top_y = 64 if lim else 70
    for i, row in enumerate(rows):
        text(ops, M, top_y + 18 * i, row, PAPER if lim and i == 0 else MUTED)
    rect(ops, M, 158 if lim else 153, RIGHT - M, 2, LINE)
    for i, label in enumerate(("Mute", "Focus", "Back to vibo")):
        y = 172 + i * 36
        active = nav.choice == i
        text(ops, 34, y, label, MINT if active else PAPER)
        if i < 2:
            text(ops, 193, y, "ON" if (nav.muted, nav.focus)[i] else "OFF", MUTED)
        if active:
            for j in range(5):
                rect(ops, M + 2 * min(j, 4 - j), y + 2 + 2 * j, 4, 2, MINT)
    keyline(ops, "A next / " + ("B goes back" if nav.choice == 2 else "B toggles"))
    band(regions, "system", BODY_Y, BODY_H, ops)


def voice(nav, regions, tick):
    """The local command's upload review and the server's reply. Recording and transcribing are
    a panel over the screen the user was on (`recording()`)."""
    top(nav, regions, "TALK  /  " + nav.target if nav.target else "VOICE   /   vibo")
    portrait(regions, ui.mood(nav), tick)
    ops = []
    if nav.stage == "recorded":
        text(ops, M, 152, "Send audio?", MINT, 24)
        tenths = (nav.clip_ms + 50) // 100
        text(ops, M, 186, "Recorded %d.%d s on this device." % (tenths // 10, tenths % 10))
        text(ops, M, 204, "Nothing sent yet.", MUTED)
        text(ops, M, NOTE_Y, "A deletes the clip", MUTED)
        if nav.hold_label() == "Upload":
            keyline(ops, "Hold B to upload the clip", GOLD)
    else:
        if nav.unmatched is None:
            text(ops, M, 152, "Reply", MINT, 24)
            paragraph(ops, 186, nav.reply, 5)
        else:
            text(ops, M, 152, "I heard" if nav.unmatched else "No words", GOLD, 24)
            paragraph(ops, 186, nav.unmatched or "Speak while holding A+B.", 3)
            text(ops, M, 246, 'Try "What are my agents doing?"', MINT)
            text(ops, M, 266, "For a prompt, open Details.", MUTED)
        keyline(ops, "A or B goes back to vibo")
    band(regions, "voice", 142, 168, ops)


def cover(regions, cut):
    """Keep only what lies above y `cut`: bands are shortened, texts whose strip (plus the chip
    font's descender shift) would reach the cut and bands that start below it are dropped."""
    kept = []
    for name, x, y, w, h, bg, ops in regions:
        if y >= cut:
            continue
        if y + h > cut:
            h = cut - y
            ops = [op for op in ops if (op[2] + op[3] + 4 if op[0] == "t" else op[2] + op[4]) <= cut]
        kept.append((name, x, y, w, h, bg, ops))
    return kept


PANEL_X, PANEL_END = M + 10, RIGHT - 10  # Text inside the panel's 2 px outline and 8 px padding.


def recording(nav, regions, ctx):
    """While the microphone records or the server transcribes (VOS-087): a panel over the lower
    part of the screen the user was on, which stays in place above it. Drawn once: nothing
    moves while the firmware loop blocks (ADR-033), so the limit is shown, not a running count."""
    if nav.behind() == "session":
        session(nav, regions)
        cut = 146  # Keeps the project, meta, status and the reply's first row (ADR-038 order).
    else:
        home(nav, regions, ctx.get("tick", 0))
        cut = 166  # Keeps vibo and the speech line; the card goes.
    regions[:] = [r for r in cover(regions, cut) if r[0] != "top"]
    head = []
    top(nav, head, "TALK  /  " + nav.target if nav.target else "VOICE   /   vibo")
    regions.insert(0, head[0])
    listening = nav.stage == "listening"
    color = ROSE if listening else SKY
    whom = "Prompt for " + nav.target if nav.target else "Command for vibo"
    if listening:
        title, rows = "Recording", ["Speak while you hold A+B."]
        if "max_s" in ctx:
            rows.append("Up to %d s." % ctx["max_s"])
        last, last_color = "Let go of A or B to stop", PAPER  # Push-to-talk (ADR-033).
    elif nav.target:
        title, rows = "Transcribing", ["Your server writes it down."]
        last, last_color = "You read it before it is sent", MUTED
    else:
        title, rows = "Thinking", ["Checking with your server..."]
        last, last_color = "Any action still needs your hold", MUTED
    ops = []
    text(ops, PANEL_X + 20, cut + 16, title, PAPER, 24, end=PANEL_END)
    text(ops, PANEL_X, cut + 46, whom, MUTED, end=PANEL_END)
    for i, row in enumerate(rows):
        text(ops, PANEL_X, cut + 72 + 18 * i, row, PAPER if i == 0 else MUTED, end=PANEL_END)
    text(ops, PANEL_X, cut + 110, last, last_color, end=PANEL_END)
    # Rects after the texts: a later strip clear would punch holes in the outline.
    bevel(ops, PANEL_X, cut + 19, 12, 12, color, 2)  # The record dot, on the title's middle.
    top_y, bottom = cut + 6, 302
    for x, y, w, h in ((M, top_y, RIGHT - M, 2), (M, bottom, RIGHT - M, 2),
                       (M, top_y, 2, bottom - top_y), (RIGHT - 2, top_y, 2, bottom - top_y)):
        rect(ops, x, y, w, h, color)
    band(regions, "panel", cut, 310 - cut, ops)


def talk(nav, regions, ctx):
    """A+B, or B on Talk, held where it records a prompt: say so while the hold counts
    (ADR-030/041)."""
    top(nav, regions, "HOLD TO TALK")
    ops = []
    text(ops, M, 46, "Keep holding", MINT, 24)
    paragraph(ops, 82, "Then keep holding and say your prompt for %s." % nav.talk_target(), 3)
    band(regions, "talk", 28, 118, ops)
    ops = []
    steps = ctx.get("progress", 0)
    for i in range(10):
        rect(ops, M + 21 * i, 156, 19, 28, MINT if i < steps else LINE)
    band(regions, "talkbar", 146, 48, ops)
    ops = []
    paragraph(ops, 206, "Let go of a key to cancel. You read the text before it is sent.", 3, MUTED)
    band(regions, "talkfoot", 194, 116, ops)
    band(regions, "progress", 310, 10, [])


def hold_strip(regions, ctx):
    ops = []
    steps = ctx.get("progress", 0)
    if steps:
        for i in range(10):
            rect(ops, M + 22 * i, 310, 14, 5, (GOLD if ctx.get("down") == "b" else MINT) if i < steps else LINE)
    band(regions, "progress", 310, 10, ops)


def layout(nav, ctx):
    regions = []
    tick = ctx.get("tick", 0)
    if ctx.get("talk"):
        talk(nav, regions, ctx)
        return "talk", regions
    if nav.screen == "voice" and nav.stage in ("listening", "waiting"):
        recording(nav, regions, ctx)
        hold_strip(regions, ctx)
        # Named after the screen underneath: only the top bar and the panel are new there.
        return nav.behind(), regions
    if nav.screen == "home":
        home(nav, regions, tick)
    elif nav.screen == "voice":
        voice(nav, regions, tick)
    elif nav.screen == "session":
        session(nav, regions)
    elif nav.screen == "system":
        system(nav, regions, ctx["sys"])
    elif nav.screen in ("question", "answer"):
        ask(nav, regions)
    elif nav.screen == "permit":
        permit(nav, regions)
    else:
        reader(nav, regions)
    hold_strip(regions, ctx)  # No key legends (ADR-031/032); a hold still shows its progress.
    return nav.screen, regions


def scroll_window(value, room, size, tick):
    """Whole glyphs only: draw_text cannot mask a partial glyph at either edge."""
    last, spare = len(value), room
    while last and ui.advance(value[last - 1], size) <= spare:
        last -= 1
        spare -= ui.advance(value[last], size)
    step = 1 if size == 24 else 2
    phase = tick % (4 + (last + step - 1) // step + 5)
    if phase < 4:
        return clip(value, room, size)
    start = min(last, (phase - 4) * step)
    end = start
    while end < len(value):
        room -= ui.advance(value[end], size)
        if room < 0:
            break
        end += 1
    return value[start:end]


def frame(nav, ctx, painter=None):
    name, regions = layout(nav, ctx)
    moving = {}
    for band_name, _, _, _, _, _, ops in regions:
        for i, op in enumerate(ops):
            if len(op) == 6:
                continue
            kind, x, y, size, color, source, initial = op
            full, room, suffix = source
            tick = ctx.get("scroll", 0)
            if painter is not None:
                key = (name, nav.track[nav.index], band_name, x, y, full)
                tick = painter.moving.get(key, 0)
                moving[key] = tick
            shown = scroll_window(full, room, size, tick) + suffix if tick else initial
            ops[i] = (kind, x, y, size, color, shown)
    if painter is not None:
        painter.moving = moving
    return name, regions


class Painter:
    """Fixed bands per screen. Only the static shell has children (lamp and face)."""
    def __init__(self):
        self.screen = None
        self.last = {}
        self.moving = {}

    def advance(self):
        for key in self.moving:
            self.moving[key] += 1
        return bool(self.moving)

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
        if len(self.last) > len(regions):
            # A band that went away (the Home card under the recording panel) was painted over:
            # forget it, so it is drawn again when it returns unchanged.
            names = [r[0] for r in regions]
            for key in [k for k in self.last if k not in names]:
                del self.last[key]
        return dirty
