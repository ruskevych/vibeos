"""Off-device preview of the K10 screens (VOS-055). Run on the Mac with CPython, not on the K10:

    python3 apps/k10/tools/preview.py [out_dir]     # default: apps/k10/preview/ (gitignored)

It builds each screen from view.frame() (the same display list main.py paints) and writes one
SVG per screen plus index.html, a gallery at 2x with the touch targets outlined. Text uses a
proportional sans at the K10 glyph sizes (size 16 = 12 px glyphs, 24 = 24 px); the device font
is a 1-bit chip font, so expect slightly different widths on hardware.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import ui  # noqa: E402
import view  # noqa: E402

GLYPH_PX = {size: em / 10 for size, em in view.EM.items()}  # the font est_w() assumes


def sess(k, p, s="idle", att=None, why="", t="", q=None, ago=30, a="claude-code"):
    return {"k": k, "a": a, "p": p, "s": s, "t": t, "att": att, "why": why, "ago": ago, "q": q}


BUSY = {
    "v": 1,
    "active": 4,
    "attention": 3,
    "indicator": "attention",
    "questions": 1,
    "actions": [],
    "sessions": [
        sess("claude-code:1", "vibeos", "waiting_for_input", "input", "Which library?", "Pick a chart library", q="q1", ago=12),
        sess("codex:2", "billing", "waiting_for_approval", "approval", "Run: pnpm db:migrate", "Migrate invoices", ago=40, a="codex"),
        sess("claude-code:3", "web", "working", None, "", "Add pagination to /orders", ago=5),
        sess("claude-code:4", "docs", "completed", "review", "Done: 3 files changed", "Update README", ago=420),
    ],
}
WORKING = dict(BUSY, attention=0, indicator="working", questions=0, sessions=[
    sess("claude-code:3", "web", "working", None, "", "Add pagination to /orders", ago=5),
    sess("codex:5", "api", "working", None, "", "Fix flaky retry test", ago=18, a="codex"),
    sess("claude-code:6", "vibeos", "idle", None, "", "", ago=900),
])
EMPTY = {"v": 1, "active": 0, "attention": 0, "indicator": "idle", "actions": [], "sessions": []}
ACTION = dict(BUSY, actions=[{"id": "act1", "preview": 'Send to Claude (web): "run the tests"', "exp": 104}])
QUESTION = {
    "id": "q1",
    "agent": "claude-code",
    "project": "vibeos",
    "questions": [
        {
            "header": "Library",
            "question": "Which chart library should the dashboard use for the usage view?",
            "multiSelect": False,
            "options": [
                {"label": "uPlot", "description": "Tiny, fast canvas charts."},
                {"label": "Chart.js", "description": "Popular, larger bundle."},
                {"label": "Hand-rolled SVG", "description": "No dependency."},
            ],
        }
    ],
}
SYS = ["server 192.168.1.10:7420", "device k10-desk", "wifi up", "voice push-to-talk (A+B)", "touch on"]  # main.sys_lines()


def nav_for(summary):
    nav = ui.Nav()
    nav.set_summary(summary)
    return nav


def scenarios():
    """(file name, caption, nav, ctx) for every screen."""
    out = []
    n = nav_for(BUSY)
    out.append(("home-needs-you", "Home: questions first, robot asking", n, {}))

    n = nav_for(ACTION)
    out.append(("home-action", "Home: an action waits for your OK", n, {"t": 0}))

    n = nav_for(WORKING)
    n.cursor = 0
    out.append(("home-working", "Home: agents at work (thinking)", n, {"t": 0, "down": "a"}))

    out.append(("home-empty", "Home: no sessions (sleepy)", nav_for(EMPTY), {"t": 0}))

    n = ui.Nav()
    n.set_offline("net error ETIMEDOUT")
    out.append(("home-offline", "Home: server unreachable", n, {}))

    n = nav_for(BUSY)
    n.open_question(QUESTION)
    n.press_a()
    out.append(("question", "Question (ADR-015): option card + list", n, {}))

    n = nav_for(BUSY)
    n.open_question(QUESTION)
    n.press_b()
    out.append(("question-send", "Send answer: hold B (progress shown)", n, {"down": "b", "hold": 0.6}))

    n = nav_for(ACTION)
    n.set_pending("act1", ACTION["actions"][0]["preview"], 104)
    out.append(("confirm", "Confirm action (ADR-017): hold B", n, {"down": "b", "hold": 0.35}))

    n = nav_for(BUSY)
    n.press_a()
    n.press_b()
    out.append(("session", "Session: approval, hold B dismisses", n, {}))

    n = nav_for(WORKING)
    n._open_detail("codex:5")
    out.append(("session-working", "Session: working, no attention", n, {}))

    n = nav_for(WORKING)
    n._set_cursor(3)
    out.append(("home-system", "Home: the System row highlighted", n, {"t": 0}))

    n = nav_for(BUSY)
    n.has_touch, n.touch_on = True, True
    n._open_system()
    out.append(("system", "System: info + toggles (touch unlocked)", n, {"sys": SYS}))

    n = nav_for(BUSY)
    n.has_voice = True
    n.talk()
    out.append(("voice-listening", "Voice: listening after push-to-talk", n, {"t": 0}))

    n = nav_for(BUSY)
    n.has_voice = True
    n.talk()
    n.voice_heard("what needs me")
    out.append(("voice", "Voice: thinking after push-to-talk", n, {"t": 0}))

    n = nav_for(BUSY)
    n.has_voice = True
    n.talk()
    n.voice_heard("what needs me")
    n.say("vibeos asks which library. billing needs approval to run the migration.")
    out.append(("voice-reply", "Voice: the reply in the bubble", n, {"t": 0}))
    return out


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def hexc(c):
    return "#%06x" % c


def svg(nav, ctx, scale=2, show_targets=True):
    _, regions, targets = view.frame(nav, ctx)
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
        'shape-rendering="crispEdges">' % (view.W * scale, view.H * scale, view.W, view.H),
        '<rect width="%d" height="%d" fill="%s"/>' % (view.W, view.H, hexc(view.BG)),
    ]
    for _, x, y, w, h, bg, ops in regions:
        parts.append('<rect x="%d" y="%d" width="%d" height="%d" fill="%s"/>' % (x, y, w, h, hexc(bg)))
        texts = [o for o in ops if o[0] == "t"]
        rects = [o for o in ops if o[0] == "r"]
        for _, tx, ty, size, color, text in texts:  # main.py order: texts, then rects
            parts.append(
                '<text x="%d" y="%d" font-family="Arial, Helvetica, sans-serif" font-size="%s" '
                'dominant-baseline="hanging" fill="%s">%s</text>' % (tx, ty + 1, GLYPH_PX[size], hexc(color), esc(text))
            )
        for _, rx, ry, rw, rh, color in rects:
            parts.append('<rect x="%d" y="%d" width="%d" height="%d" fill="%s"/>' % (rx, ry, rw, rh, hexc(color)))
    if show_targets:
        for tx, ty, tw, th, tap, hold in targets:
            parts.append(
                '<rect x="%d" y="%d" width="%d" height="%d" fill="none" stroke="#ff00ff" stroke-opacity=".55" '
                'stroke-dasharray="3 3" stroke-width=".8"/>' % (tx + 1, ty + 1, tw - 2, th - 2)
            )
    parts.append("</svg>")
    return "\n".join(parts)


def main(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    cards = []
    for name, caption, nav, ctx in scenarios():
        with open(os.path.join(out_dir, name + ".svg"), "w") as f:
            f.write(svg(nav, ctx))
        ops = sum(len(r[6]) for r in view.frame(nav, ctx)[1])
        cards.append(
            '<figure><img src="%s.svg" width="480" height="640" alt="%s"><figcaption>%s<br><small>%s.svg · %d ops'
            "</small></figcaption></figure>" % (name, esc(caption), esc(caption), name, ops)
        )
    html = (
        "<!doctype html><meta charset=utf-8><title>VibeOS K10 preview</title>"
        "<style>body{background:#1a1a1a;color:#e4e4e4;font:13px ui-monospace,Menlo,monospace;margin:16px}"
        "main{display:flex;flex-wrap:wrap;gap:20px}figure{margin:0}img{display:block;border:1px solid #333;"
        "border-radius:10px}figcaption{margin-top:6px;max-width:480px}small{color:#8a8a8a}</style>"
        "<h1 style='font-size:15px'>VibeOS K10 screens (240x320 at 2x) — dashed magenta = touch targets</h1>"
        "<main>%s</main>" % "".join(cards)
    )
    with open(os.path.join(out_dir, "index.html"), "w") as f:
        f.write(html)
    print("wrote %d screens to %s" % (len(cards), out_dir))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "preview"))
