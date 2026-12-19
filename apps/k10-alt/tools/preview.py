"""Generate both galleries without writing to the original client or importing its hardware."""
import copy
import importlib.util
import math
import struct
import sys
import wave
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import ui
import view


def load_stock():
    # The two device folders deliberately use identical flat module names on flash.
    names = ("faces", "ui", "view")
    saved = {k: sys.modules.pop(k) for k in names}
    path = ROOT.parent / "k10" / "tools" / "preview.py"
    spec = importlib.util.spec_from_file_location("stock_preview", path)
    module = importlib.util.module_from_spec(spec)
    paths, bytecode = sys.path[:], sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path[:] = paths
        sys.dont_write_bytecode = bytecode
        sys.modules.update(saved)


stock = load_stock()
BUSY, WORKING, EMPTY, ACTION, QUESTION = stock.BUSY, stock.WORKING, stock.EMPTY, stock.ACTION, stock.QUESTION


def nav_for(summary):
    nav = ui.Nav(voice=True)
    nav.update(summary)
    return nav


def scenarios():
    result = []
    def add(name, nav, **ctx):
        result.append((name, nav, ctx))

    add("home-needs-you", nav_for(BUSY))
    add("home-action", nav_for(ACTION))
    add("home-working", nav_for(WORKING), down="a")
    add("home-empty", nav_for(EMPTY))
    n = ui.Nav()
    n.offline("net error ETIMEDOUT")
    add("home-offline", n)
    n = nav_for(BUSY)
    n.ask(QUESTION)
    n.tap("a")
    add("question", n)
    n = nav_for(BUSY)
    n.ask(QUESTION)
    n.tap("b")
    add("question-send", n, down="b", progress=6)
    n = nav_for(ACTION)
    n.tap("b")
    add("confirm", n, down="b", progress=3)
    for name, summary, key in (("session", BUSY, "codex:2"), ("session-working", WORKING, "codex:5")):
        n = nav_for(summary)
        n.index = n.track.index(("session", key))
        n.tap("b")
        add(name, n)
    n = nav_for(WORKING)
    n.index = len(n.track) - 1
    add("home-system", n)
    n = nav_for(BUSY)
    n.index = len(n.track) - 1
    n.tap("b")
    add("system", n, sys=stock.SYS[:4])
    for name, stage in (("voice-listening", "rec"), ("voice", "sending"), ("voice-reply", "reply")):
        n = nav_for(BUSY)
        n.listen()
        n.stage = stage
        n.clip_ms = 2400
        if stage == "reply":
            n.reply = "vibeos asks which library. billing needs approval to run the migration."
        add(name, n, **({"max_s": 30} if stage == "rec" else {}))
    return result


def extras():
    yield "home-startup", ui.Nav(), {}
    long_name = stock.sess("demo:2", "landing-page-c94987", "working",
                           t="Check that the project title stays above this summary.", ago=50)
    for name in ("home-long-title", "session-long-title"):
        n = nav_for(dict(EMPTY, active=1, sessions=[long_name]))
        if name == "session-long-title":
            n.tap("b")
        yield name, n, {}
        yield name + "-end", n, {"scroll": 7}
    details = dict(stock.sess("demo:3", "landing-page-c94987", "completed", ago=1330,
                              t="Make the hero section data-driven."),
                   la="Bash: pnpm test", run=840, n=132)
    n = nav_for(dict(EMPTY, active=1, sessions=[details]))
    n.tap("b")
    yield "session-details", n, {}
    question = dict(BUSY["sessions"][0], qe=47)
    yield "home-question", nav_for(dict(BUSY, sessions=[question])), {}
    reviews = [stock.sess("review:%d" % i, "web", "completed", "review") for i in range(11)]
    for name, first in (("home-question-280s", dict(question, qe=280)),
                        ("home-approval-long-status", BUSY["sessions"][1])):
        yield name, nav_for(dict(BUSY, active=12, attention=12, questions=int(bool(first.get("q"))),
                                 sessions=[first] + reviews)), {}
    error = stock.sess("demo:4", "checkout", "failed", "error", "Tests failed: invalid tax rate.",
                       "Check the invoice totals.")
    yield "home-error", nav_for(dict(EMPTY, sessions=[error], attention=1, indicator="error")), {}
    for name, item, voice in (
        ("question", question, True),
        ("input", dict(question, q=None, qe=None), True),
        ("error", error, True),
        ("review", BUSY["sessions"][-1], True),
        ("voice-off", dict(details, nx="Check the heading on mobile."), False),
        ("back", details, False),
        ("busy", dict(details, s="working", nx="Check the heading on mobile."), True),
        ("all-actions", dict(question, nx="Use the smaller library and check the bundle size."), True),
    ):
        n = ui.Nav(voice)
        n.update(dict(EMPTY, active=1, sessions=[item], attention=int(bool(item.get("att"))),
                      questions=int(bool(item.get("q")))))
        n.show(item["k"])
        n.tap("b")
        yield "session-" + name, n, {}
    # Home card with everything the summary knows (VOS-080).
    photo = dict(stock.sess("demo:7", "k10-test", "working", t="AskUserQuestion", ago=4),
                 la="AskUserQuestion", run=1260, n=88)
    n = nav_for(dict(WORKING, sessions=WORKING["sessions"] + [photo, details]))
    n.show("demo:7")
    yield "home-card", copy.deepcopy(n), {}
    n.show("demo:3")
    yield "home-card-details", n, {}
    limits = {"h5": 48, "h5r": 4320, "d7": 93, "d7r": 260000}
    yield "home-limits", nav_for(dict(BUSY, lim=limits)), {}
    n = nav_for(dict(EMPTY, lim={"h5": 74, "h5r": 900}))
    n.tap("b")
    yield "system-limits", n, {"sys": ["server 10.0.0.75:7420", "device k10-desk", "wifi up",
                                       "voice push-to-talk (A+B)"]}
    # Talk (ADR-043): hold B on Talk, speak while it stays down, read and send.
    n = nav_for(dict(EMPTY, active=1, sessions=[details]))
    n.tap("b")
    yield "talk-hold", copy.deepcopy(n), {"down": "b", "progress": 6}
    n.talk()
    n.clip_ms = 4200
    yield "talk-speak", copy.deepcopy(n), {"max_s": 30}
    n.stopped(6300)
    yield "talk-transcribing", copy.deepcopy(n), {}
    failed = copy.deepcopy(n)
    failed.voice_result({"error": "No speech heard."})
    yield "talk-failed", failed, {}
    short = copy.deepcopy(n)
    short.stage = "rec"
    short.stopped(300)
    yield "talk-too-short", short, {}
    n.voice_result({"deviceAction": {"type": "confirm_action", "actionId": "act9", "preview":
                   'Send to Claude Code (landing-page-c94987): "Make the hero copy shorter and '
                   'add a second call to action under the pricing table."'}})
    n.remaining = 104000
    yield "talk-send", n, {}
    # Claude's suggested next prompt (ADR-036): tap B on Details, then hold B on the confirm.
    nxt = dict(stock.sess("demo:8", "vibeos", "completed", "review", ago=40,
                          t="Show the suggested next prompt on the K10."),
               why="Added the NEXT row to Details and the next-prompt endpoint. All tests pass.",
               la="Bash: pnpm check", run=1500, n=210,
               nx="Commit this as VOS-085 and update the handoff notes")
    n = nav_for(dict(EMPTY, active=1, attention=1, sessions=[nxt]))
    n.tap("b")
    yield "session-next", copy.deepcopy(n), {}
    long_reply = dict(nxt, why=(
        "The invoice totals now include the regional tax rate. I checked the rounding rules "
        "against the sample orders and added coverage for refunds. The local suite passed. "
        "The staging database was offline, so the migration still needs a dry run."),
        nx="Run the migration in staging and compare the totals with the sample orders.")
    detail = nav_for(dict(EMPTY, active=1, attention=1, sessions=[long_reply]))
    detail.tap("b")
    yield "session-next-long", detail, {}
    dismiss = copy.deepcopy(n)
    dismiss.tap("a")
    yield "session-dismiss", copy.deepcopy(dismiss), {"down": "b", "progress": 5}
    dismiss.tap("b")
    yield "session-dismiss-tap", copy.deepcopy(dismiss), {}
    dismiss.tap("a")
    dismiss.tap("b")
    yield "session-talk-tap", dismiss, {}
    n.tap("b")
    n.voice_result({"deviceAction": {"type": "confirm_action", "actionId": "act8", "preview":
                   'Send to Claude Code (vibeos): "' + nxt["nx"] + '"'}})
    n.remaining = 118000
    yield "session-next-send", n, {}
    # Claude permission prompts held for vibo (ADR-040): Allow/Deny, review, hold B.
    command = ("sed -n 96,130p src/migrations/app.service.ts; grep -rn \"maskSecrets\" src/logger "
               "--include=*.ts -l | head; ls docs/runbooks; sed -n 1,40p docs/runbooks/README.md "
               "2>/dev/null; pnpm --filter @demo/migrations test -- --run app.service; git status --short")
    approval = dict(stock.sess("claude-code:9", "vibeos", "waiting_for_approval", "approval",
                               "Bash: " + command, "Find where secrets are masked.", ago=6),
                    la="Read: src/logger/index.ts", run=2400, n=310, pa="p_7a1c", pe=274)
    summary = dict(EMPTY, active=1, attention=1, sessions=[approval])
    n = nav_for(summary)
    n.tap("b")
    yield "session-approval", copy.deepcopy(n), {}
    n.tap("a")
    yield "session-approval-deny", copy.deepcopy(n), {}
    view_ = {"id": "p_7a1c", "project": "vibeos", "tool": "Bash", "detail": command,
             "complete": True, "expiresInS": 268}
    n = nav_for(summary)
    n.permit(view_, "allow")
    yield "permit-allow", copy.deepcopy(n), {}
    n.tap("b")
    yield "permit-allow-hold", copy.deepcopy(n), {"down": "b", "progress": 6}
    n.tap("b")
    yield "permit-allow-tap", n, {}
    n = nav_for(summary)
    n.permit(dict(view_, tool="Write", detail="/Users/dev/demo/.env.example\nAPI_TOKEN=***\nPORT=7420"),
             "deny")
    yield "permit-deny", n, {"down": "b", "progress": 3}
    n = nav_for(summary)
    n.permit(dict(view_, detail="echo " + "a" * 60 + "...", complete=False), "allow")
    yield "permit-too-long", n, {}
    n = nav_for(ACTION)
    n.tap("b")
    n.tap("a")
    yield "cancel", n, {}
    n = nav_for(BUSY)
    n.ask(QUESTION)
    n.choice = len(n.current()["options"])
    n.tap("b")
    yield "terminal", n, {}
    # A long question (photographed on the K10): its reading page previews the options.
    long_q = dict(QUESTION["questions"][0], header="Suggestion", question=(
        "VibeOS can't see Claude Code's Tab suggestion in your open sessions. Hooks, the status line "
        "and the transcript don't carry it; it lives only in Claude Code's memory. Only `claude -p "
        "--prompt-suggestions` (the SDK stream) sends it. Which fallback should VibeOS build for the "
        "K10 suggested answer?"))
    n = nav_for(BUSY)
    n.ask(dict(QUESTION, expiresInS=200, questions=[long_q]))
    yield "question-long", copy.deepcopy(n), {}
    n.tap("b")
    yield "question-long-options", n, {}
    n = nav_for(BUSY)
    n.listen()
    n.stopped(2400)
    yield "voice-upload", n, {}
    for name, words in (("voice-unmatched", "Can you hear me?"), ("voice-empty", "")):
        n = nav_for(BUSY)
        n.listen()
        n.voice_result({"kind": "unknown", "transcript": words, "understood": False})
        yield name, n, {}
    # A failed Home command stays on screen with its reason until a key.
    n = nav_for(BUSY)
    n.listen()
    n.stopped(300)
    yield "voice-too-short", n, {}
    n = nav_for(BUSY)
    n.listen()
    n.stopped(2400)
    n.fail("Server error (HTTP 502). Nothing was sent.")
    yield "voice-failed", n, {}
    for mood, status, att in (("asking", "waiting_for_input", "input"), ("sad", "failed", "error"),
                              ("idle", "idle", None), ("happy", "completed", "review")):
        s = stock.sess("demo:1", "web", status, att)
        yield "mood-" + mood, nav_for(dict(EMPTY, active=1, sessions=[s])), {}


def svg(nav, ctx):
    _, regions = view.frame(nav, ctx)
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="480" height="640" viewBox="0 0 240 320">']
    for _, x, y, w, h, bg, ops in regions:
        for kind, x, y, a, b, value in [("r", x, y, w, h, bg)] + ops:
            if kind == "r":
                parts.append('<rect x="%d" y="%d" width="%d" height="%d" fill="#%06x"/>' % (x, y, a, b, value))
            else:
                parts.append('<text x="%d" y="%d" font-family="Arial,sans-serif" font-size="%s" '
                             'textLength="%d" lengthAdjust="spacingAndGlyphs" '
                             'dominant-baseline="hanging" fill="#%06x">%s</text>' %
                             (x, y + 1, 12.5 if a == 16 else 22, view.width(value, a), b, escape(value)))
    return "\n".join(parts + ["</svg>"])


def caption(nav, original=False):
    if original:
        colors = [stock.ui.led_color(nav.summary, nav.online, nav.focus) or 0] * 3
        sound, motion = "silent", "none"
    else:
        colors = ui.lights(nav)
        sound = "silent" if nav.muted else "silent · optional chirp on new urgent items"
        motion = "optional shake to first item" if nav.screen == "home" and nav.online else "ignored"
    leds = "".join('<i style="background:#%06x" title="#%06x"></i>' % (c, c) for c in colors)
    return 'LEDs %s<br>Sound · %s<br>Motion · %s' % (leds, sound, motion)


STYLE = """
*{box-sizing:border-box}body{margin:0 auto;padding:32px 18px;max-width:1120px;background:#0b0e16;
color:#fbf5ea;font:15px/1.5 system-ui}a{color:#71dac8}h1{font-size:30px;margin:0}p,figcaption{color:#afbdce}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,310px),1fr));gap:26px}
section{padding:18px 0 30px;border-top:1px solid #354059}h2{font-size:18px;margin:0 0 16px}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:4%}figure{margin:0;min-width:0}b{display:block;
color:#ffa46c;margin:0 0 8px}img{width:100%;height:auto;max-width:480px;display:block;border-radius:8px;
outline:1px solid #354059}i{display:inline-block;width:12px;height:12px;border-radius:50%;
box-shadow:0 0 0 1px #637080;margin:0 4px}figcaption{font-size:13px;margin:12px 0;overflow-wrap:anywhere}
nav{display:flex;flex-wrap:wrap;gap:5px 16px;margin:14px 0 24px;font-size:13px}section>a{font-size:13px}
"""


def figure(label, path, nav, original=False):
    return ('<figure><b>%s</b><img src="%s.svg" width="480" height="640" alt="%s %s">'
            '<figcaption>%s</figcaption></figure>' % (label, path, label, path, caption(nav, original)))


def page(title, link, content):
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width, initial-scale=1"><title>%s</title><style>%s</style>'
            '<h1 id="top">%s</h1>%s<p>240 × 320 · simulated chip type · LEDs in firmware order</p>%s</html>'
            % (title, STYLE, title, link, content))


def chime(path):
    # A quiet, 140 ms rising two-note cue. Generated locally with the Python standard library.
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, 16000, 0, "NONE", ""))
        for hz in (659, 988):
            out.writeframes(b"".join(struct.pack("<h", int(4200 * math.sin(math.pi * i / 1120) *
                                     math.sin(2 * math.pi * hz * i / 16000))) for i in range(1120)))


def main(folder):
    folder = Path(folder)
    (folder / "current").mkdir(parents=True, exist_ok=True)
    current = {name: (nav, ctx) for name, _, nav, ctx in stock.scenarios()}
    gallery, compare, links = [], [], []
    shared = scenarios()
    assert [s[0] for s in shared] == list(current)
    for name, nav, ctx in shared + list(extras()):
        (folder / (name + ".svg")).write_text(svg(nav, ctx))
        gallery.append(figure(name, name, nav))
        if name in current:
            old, old_ctx = current[name]
            (folder / "current" / (name + ".svg")).write_text(stock.svg(old, old_ctx, show_targets=False))
            links.append('<a href="#%s">%s</a>' % (name, name))
            compare.append('<section id="%s"><h2>%s</h2><div class="pair">%s%s</div>'
                           '<a href="#top">Back to scenarios</a></section>' %
                           (name, name, figure("Classic", "current/" + name, old, True), figure("Beacon (default)", name, nav)))
    (folder / "index.html").write_text(page("Beacon / K10", '<a href="compare.html">Compare with classic</a>',
                                            "<main>" + "".join(gallery) + "</main>"))
    (folder / "compare.html").write_text(page("K10 / Classic and Beacon", '<a href="index.html">All Beacon screens</a>',
                                              "<nav>" + "".join(links) + "</nav>" + "".join(compare)))
    chime(folder / "beacon.wav")
    print("Wrote %d screens and %d pairs to %s" % (len(gallery), len(compare), folder))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ROOT / "preview")
