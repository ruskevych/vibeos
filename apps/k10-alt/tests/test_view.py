import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

import faces
import ui
import view
from tools import preview


def overlaps(a, b):
    x, y, w, h = a
    u, v, p, q = b
    return x < u + p and u < x + w and y < v + q and v < y + h


def layouts():
    for name, nav, ctx in preview.scenarios() + list(preview.extras()):
        for tick in (0, 2, 4, 6, 12):
            yield name, view.frame(nav, dict(ctx, tick=tick))
    nav = preview.nav_for(preview.ACTION)
    nav.focus = nav.muted = True
    for i in range(len(nav.track)):
        nav.index = i
        yield "track", view.frame(nav, {})
    nav.review({"id": "test", "preview": "W" * 100})
    yield "wide", view.frame(nav, {})
    q = dict(preview.QUESTION["questions"][0], question="W" * 300,
             options=[{"label": "W" * 60, "description": "M" * 120}])
    nav.ask(dict(preview.QUESTION, questions=[q] * 10))
    while nav.screen == "question" or nav.more():
        yield "long question", view.frame(nav, {})
        nav.tap("b")
    yield "last page", view.frame(nav, {})
    nav.ask(dict(preview.QUESTION, questions=preview.QUESTION["questions"] * 6))
    for _ in range(7):
        nav.tap("b")
    yield "three picks above hint", view.frame(nav, {})


class Display(unittest.TestCase):
    def test_truncated_legacy_task_markup_on_home_and_details(self):
        for task, home, details in (
            ("<task-notification>\\n<task-id>demo...", "Background task update", "Background task update"),
            (" <system-reminder>Linked...", "Nothing yet.", "No prompt recorded."),
            ("Review <button> labels", "Review <button> labels", "Review <button> labels"),
        ):
            session = preview.stock.sess("demo", "web", "completed", t=task)
            nav = preview.nav_for(dict(preview.EMPTY, sessions=[session]))
            for y, expected in ((228, home), (150, details)):
                rows = [op[-1] for r in view.frame(nav, {})[1] for op in r[-1]
                        if op[0] == "t" and op[2] == y]
                self.assertEqual(rows, [expected])
                nav.tap("b")

    def test_details_show_task_latest_activity_and_run_time(self):
        def rows(**fields):
            session = dict(preview.stock.sess("demo", "web", "completed", ago=1330), **fields)
            nav = preview.nav_for(dict(preview.EMPTY, sessions=[session]))
            nav.tap("b")
            name, regions = view.frame(nav, {})
            self.assertEqual(name, "session")
            return {op[2]: op[-1] for r in regions for op in r[-1] if op[0] == "t" and op[2] >= 71}

        shown = rows(t="Fix the layout", la="Bash: pnpm test", run=840, n=132)
        self.assertEqual(shown[71], "claude-code / 22m ago / ran 14m")  # Home's meta line.
        self.assertEqual((shown[132], shown[150]), ("TASK", "Fix the layout"))
        self.assertEqual((shown[172], shown[190]), ("LATEST", "Bash: pnpm test"))
        self.assertEqual(shown[290], "A or B goes back to vibo")  # No legends (ADR-032).
        # The server falls back to the last action when no prompt is known: show it once.
        shown = rows(t="Bash: pnpm test", la="Bash: pnpm test", att="review", why="All green.")
        self.assertEqual((shown[150], shown[172], shown[190]), ("No prompt recorded.", "REPLY", "All green."))
        self.assertEqual(shown[71], "claude-code / 22m ago")  # Older servers send no run time.
        self.assertEqual(shown[290], "Hold B to dismiss / A goes back")

    def test_home_card_shows_task_activity_and_meta_without_key_legends(self):
        def card(session, **summary):
            nav = preview.nav_for(dict(preview.EMPTY, sessions=[session], **summary))
            regions = {r[0]: r for r in view.frame(nav, {})[1]}
            self.assertNotIn("keys", regions)  # ADR-031: no A/B legends on Home.
            self.assertIn("progress", regions)  # A hold still shows its bar.
            return {op[2]: (op[-1], op[4]) for op in regions["item"][-1] if op[0] == "t" and op[1] == 14}

        working = dict(preview.stock.sess("demo", "k10-test", "working", t="Polish the home card", ago=5),
                       la="Bash: pnpm test", run=840, n=132)
        shown = card(working)
        self.assertEqual(shown[180], ("WORKING", view.MINT))
        self.assertEqual(shown[198][0], "k10-test")
        self.assertEqual(shown[228], ("Polish the home card", view.PAPER))
        self.assertEqual(shown[246], ("Bash: pnpm test", view.MUTED))
        self.assertEqual(shown[288][0], "claude-code / 5s ago / ran 14m")  # Events do not fit.
        self.assertEqual(card(dict(working, a="codex"))[288][0], "codex / 5s ago / ran 14m / 132 events")
        # The photo case: no prompt known, the server fell back to the tool. Shown once.
        shown = card(dict(working, t="AskUserQuestion", la="AskUserQuestion"))
        self.assertEqual(shown[228], ("AskUserQuestion", view.MUTED))
        self.assertNotIn(246, shown)
        # Attention: the reason takes the rows under a one-line task, in the tag colour.
        why = "Run: pnpm db:migrate on the production replica before the release window closes"
        shown = card(dict(working, s="waiting_for_approval", att="approval", why=why))
        self.assertEqual(shown[180], ("APPROVAL", view.GOLD))
        self.assertEqual([shown[y][1] for y in (228, 246, 264)], [view.PAPER, view.GOLD, view.GOLD])
        shown_why = " ".join(shown[y][0] for y in (246, 264))
        self.assertTrue(shown_why.endswith("...") and why.startswith(shown_why[:-3]))  # Details has it all.
        # Too much meta for one line: drop from the right, never clip mid-word.
        shown = card(dict(working, a="claude-code-subagent", ago=90000, run=900000, n=12345))
        self.assertEqual(shown[288][0], "claude-code-subagent / 1d ago")
        # Offline: no legends, so the card says what the keys do.
        nav = ui.Nav()
        nav.offline("timeout")
        texts = [op[-1] for r in view.frame(nav, {})[1] for op in r[-1] if op[0] == "t"]
        self.assertIn("A retries / B opens System", texts)
        # Since ADR-032 no other screen has legends either.
        nav = preview.nav_for(dict(preview.EMPTY, sessions=[working]))
        nav.tap("b")
        self.assertNotIn("keys", [r[0] for r in view.frame(nav, {})[1]])

    def test_home_card_changes_instantly_between_sessions(self):
        nav = preview.nav_for(preview.WORKING)
        painter = view.Painter()
        painter.changed(view.frame(nav, {}))
        nav.tap("a")
        self.assertEqual([r[0] for r in painter.changed(view.frame(nav, {}))], ["item"])
        self.assertFalse(nav.tick(500))  # No transition frames follow.
        title = next(op for r in view.frame(nav, {})[1] if r[0] == "item" for op in r[-1]
                     if op[0] == "t" and op[3] == 24)
        self.assertEqual((title[1], title[4], title[-1]), (view.M, view.PAPER, "api"))

    def test_home_shows_claude_limits_beside_vibo(self):
        def home(lim, online=True):
            nav = preview.nav_for(dict(preview.BUSY, lim=lim))
            if not online:
                nav.offline("timeout")
            regions = {r[0]: r for r in view.frame(nav, {})[1]}
            speech = [(op[1], op[-1], op[4]) for op in regions["speech"][-1] if op[0] == "t"]
            return regions, speech

        regions, speech = home({"h5": 48, "h5r": 4320, "d7": 93, "d7r": 260000})
        self.assertEqual([s[1] for s in speech], ["5h 48%", "Check the terminal.", "7d 93%"])
        self.assertEqual([s[2] for s in speech[::2]], [view.MINT, view.ROSE])
        self.assertLess(speech[0][0], speech[1][0])
        self.assertLess(speech[1][0], speech[2][0])  # Left to right: strips never clear a label.
        bars = [op for op in regions["gauge-5h"][-1] if op[5] != view.LINE]
        self.assertEqual([(op[2], op[4], op[5]) for op in bars], [(88, 32, view.MINT)])
        self.assertTrue(all(op[0] == "r" for n in ("gauge-5h", "gauge-7d") for op in regions[n][-1]))
        # Only one window known: its label and bar; the other side keeps the cross.
        regions, speech = home({"d7": 74, "d7r": 100})
        self.assertEqual(speech[-1][1:], ("7d 74%", view.GOLD))
        self.assertEqual(len(speech), 2)
        self.assertEqual([op[3] for op in regions["gauge-5h"][-1]], [10, 2])  # The cross.
        # No reading, or offline: the plain speech line.
        for lim, online in ((None, True), ({"h5": 50, "h5r": 9}, False)):
            regions, speech = home(lim, online)
            self.assertEqual(len(speech), 1)
            self.assertNotIn("%", speech[0][1])
            self.assertTrue(all(op[0] == "r" and op[5] == view.LINE for op in regions["gauge-7d"][-1]))

    def test_system_lists_claude_limits_with_time_to_reset(self):
        nav = preview.nav_for(dict(preview.EMPTY, lim={"h5": 74, "h5r": 900, "d7": 31, "d7r": 259200}))
        nav.tap("b")
        self.assertEqual(nav.screen, "system")
        rows = [op[-1] for r in view.frame(nav, {"sys": ["server x", "device y"]})[1]
                for op in r[-1] if op[0] == "t" and 60 < op[2] < 158]
        self.assertEqual(rows, ["5h 74% (15m) / 7d 31% (3d)", "server x", "device y"])
        self.assertEqual(ui.limits({"lim": {"d7": 5}}), [("7d", 5, 0)])
        self.assertEqual(ui.limits({"lim": None}), [])

    def test_details_share_six_rows_between_task_and_reply_but_keep_hints(self):
        def rows(**fields):
            session = dict(preview.stock.sess("demo", "web", "completed"), run=60, n=9, **fields)
            nav = preview.nav_for(dict(preview.EMPTY, sessions=[session]))
            nav.tap("b")
            return [(op[2], op[-1]) for r in view.frame(nav, {})[1] for op in r[-1]
                    if op[0] == "t" and 150 <= op[2] < 290 and op[-1] not in ("REPLY", "APPROVAL")]

        reply = ("It works: your dictated prompt showed up live in this window. I have not pushed yet. "
                 "Should I fast-forward main and push it to origin now?")
        task = "Ok, can you push everything? " * 3
        shown = rows(t=task, att="review", why=reply)
        self.assertEqual([y for y, _ in shown], [150, 168, 208, 226, 244, 262])
        self.assertTrue(shown[1][1].endswith("..."))  # A four-row reply leaves the task two.
        self.assertTrue(shown[-1][1].endswith("origin now?"))  # The whole reply fits.
        shown = rows(t=task, att="review", why=reply * 2)
        self.assertEqual([y for y, _ in shown], [150, 190, 208, 226, 244, 262])  # Task: 1 row.
        self.assertTrue(shown[0][1].endswith("...") and shown[-1][1].endswith("..."))
        shown = rows(att="approval", why=reply)
        self.assertEqual(shown[-1], (272, "Approve only in terminal"))
        self.assertEqual([y for y, _ in shown[1:-1]], [190, 208, 226, 244])
        self.assertEqual([ui.span(v) for v in (5, 60, 3599, 7200, 90000)], ["5s", "1m", "59m", "2h", "1d"])

    def test_details_show_the_suggested_next_prompt_above_the_key_line(self):
        """ADR-036: two rows above the key line; the reply keeps four."""
        def shown(**fields):
            session = dict(preview.stock.sess("demo", "web", "completed", "review"), run=60, n=9,
                           why="word " * 80, **fields)
            nav = preview.nav_for(dict(preview.EMPTY, sessions=[session]))
            nav.show(session["k"])  # Past a question card, if any.
            nav.tap("b")
            return [(op[2], op[-1]) for r in view.frame(nav, {})[1] for op in r[-1] if op[0] == "t"]

        rows = shown(nx="Commit this and push it to origin, then open a pull request for review")
        nxt = [t for y, t in rows if y == 254]
        self.assertEqual(len(nxt), 1)
        self.assertTrue(nxt[0].startswith("Next: Commit this") and nxt[0].endswith("..."))
        self.assertIn((272, "Tap B to read and send it"), rows)
        self.assertIn((290, "Hold B to dismiss / A goes back"), rows)
        self.assertLessEqual(max(y for y, t in rows if 150 <= y < 254), 226)  # Clear of Next.
        self.assertIn((254, "Next: Run it"), shown(nx="Run it"))
        tap = "Tap B to read and send it"
        self.assertNotIn(tap, [t for _, t in shown()])
        # A hint (approval, answer in terminal) or an open question keeps its row.
        q = shown(nx="x", q="q1")
        self.assertNotIn(tap, [t for _, t in q])
        self.assertIn((290, "B answers here / A goes back"), q)
        idle = shown(nx="Run it", att=None, s="idle")
        self.assertIn((290, "A goes back to vibo"), idle)

    def test_no_legends_and_every_send_hold_is_spelled_out(self):
        """ADR-032: without legends, a screen whose B hold sends says so, and says what it sends."""
        def texts(nav):
            name, regions = view.frame(nav, {"sys": ["server x"]})
            self.assertNotIn("keys", [r[0] for r in regions])
            self.assertIn("progress", [r[0] for r in regions])
            return [op[-1] for r in regions for op in r[-1] if op[0] == "t"]

        expected = {"Confirm": "Hold B to run this action", "Cancel": "Hold B to cancel the request",
                    "Send": "Hold B to send these answers", "Release": "Hold B to hand it back",
                    "Dismiss": "Hold B to dismiss / A goes back", "Upload": "Hold B to upload the clip"}
        seen = set()
        for name, nav, _ in preview.scenarios() + list(preview.extras()):
            hold, shown = nav.hold_label(), texts(nav)
            holds = [t for t in shown if t.startswith("Hold B")]
            if not hold:
                self.assertEqual(holds, [], name)  # Never claim a send that is not there.
                continue
            want = expected[hold]
            if nav.target_key:
                want = {"Confirm": "Hold B to send the prompt", "Cancel": "Hold B to discard the prompt"}[hold]
            self.assertEqual(holds, [want], name)
            seen.add(want)
        self.assertEqual(len(seen), 7)  # Every kind of send has a preview scenario.
        # A long request is read first: B pages, so the line says so instead of a hold.
        nav = preview.nav_for(preview.ACTION)
        nav.review({"id": "a", "preview": "word " * 200})
        self.assertTrue(nav.more())
        shown = texts(nav)
        self.assertIn("B reads on before choosing", shown)
        self.assertIn("A switches to cancel", shown)  # A's meaning on Confirm, always shown.
        self.assertFalse([t for t in shown if t.startswith("Hold B")])

    def test_question_time_left_and_terminal_hint_after_the_window(self):
        def labels(nav):
            return [op[-1] for r in view.frame(nav, {})[1] for op in r[-1] if op[0] == "t"]

        asked = dict(preview.stock.sess("demo", "web", "waiting_for_input", "input",
                                        why="Question: which option?"), q="q_1", qe=200)
        nav = preview.nav_for(dict(preview.EMPTY, questions=1, sessions=[asked]))
        self.assertIn("QUESTION 3m left", labels(nav))
        # The window closed: the session still waits for input, but only the terminal can answer.
        closed = dict(asked, q=None, qe=None)
        nav = preview.nav_for(dict(preview.EMPTY, sessions=[closed]))
        self.assertIn("INPUT", labels(nav))
        nav.tap("b")
        self.assertIn("Answer in terminal", labels(nav))
        self.assertEqual(nav.hold_label(), "Dismiss")

    def test_question_lists_every_option_like_claude_code(self):
        def shown(nav):
            name, regions = view.frame(nav, {})
            return name, [op for r in regions if r[0] == "ask" for op in r[-1]]

        nav = preview.nav_for(preview.BUSY)
        nav.ask(dict(preview.QUESTION, expiresInS=200))
        name, ops = shown(nav)
        texts = [op[-1] for op in ops if op[0] == "t"]
        self.assertEqual(name, "question")
        self.assertEqual(texts[:2], ["Library", "Submit"])
        self.assertEqual([t for t in texts if t[:2] in ("1.", "2.", "3.", "4.")],
                         ["1. uPlot", "2. Chart.js", "3. Hand-rolled SVG", "4. Answer in terminal"])
        self.assertIn("Tiny, fast canvas charts.", texts)
        cursor = min(op[2] for op in ops if op[0] == "r" and op[3] == 4)
        first = next(op for op in ops if op[0] == "t" and op[-1] == "1. uPlot")
        self.assertEqual(first[4], view.MINT)
        self.assertTrue(first[2] <= cursor < first[2] + 18)
        top = [op[-1] for r in view.frame(nav, {})[1] if r[0] == "top" for op in r[-1] if op[0] == "t"]
        self.assertIn("vibeos / 3m left", top)  # Who asks, and the time left.
        nav.tap("a")
        self.assertEqual(next(op for op in shown(nav)[1] if op[-1] == "2. Chart.js")[4], view.MINT)
        for _ in range(4):
            nav.tap("a")
        self.assertEqual(nav.choice, 1)  # Four entries: the cursor wraps around.
        nav.tap("b")
        name, ops = shown(nav)
        texts = [op[-1] for op in ops if op[0] == "t"]
        self.assertEqual(name, "answer")
        self.assertEqual(texts[:3], ["Library", "Submit", "Review your answers"])
        self.assertEqual(texts[3:5], ["Library", "Chart.js"])
        self.assertEqual(texts[-2:], ["A edits the last answer", "Hold B to send these answers"])

    def test_question_text_is_plain_and_names_the_asking_project(self):
        q = dict(preview.QUESTION["questions"][0], header="**Lib**",
                 question="Use `uPlot` or **Chart.js**?",
                 options=[{"label": "`uPlot`", "description": "Run `pnpm add uplot`."}])
        nav = preview.nav_for(preview.BUSY)
        nav.ask(dict(preview.QUESTION, project="landing-page-c94987", expiresInS=200, questions=[q]))
        name, regions = view.frame(nav, {})
        texts = [op[-1] for r in regions for op in r[-1] if op[0] == "t"]
        self.assertIn("Use uPlot or Chart.js?", texts)
        self.assertIn("1. uPlot", texts)
        self.assertIn("Run pnpm add uplot.", texts)
        self.assertIn("Lib", texts)
        self.assertFalse([t for t in texts if "`" in t or "**" in t])
        title = next(op[-1] for r in regions if r[0] == "top" for op in r[-1] if op[0] == "t")
        self.assertTrue(title.endswith("... / 3m left"), title)  # A long name is cut, never the time.
        self.assertLessEqual(view.width(title), view.TITLE_END - view.M)
        self.assertEqual(preview.QUESTION["questions"][0]["question"],
                         preview.QUESTION["questions"][0]["question"].replace("`", ""))
        self.assertIsNot(nav.question, preview.QUESTION)  # The fixture is not modified.

    def test_last_reading_page_previews_the_options(self):
        photo = ("VibeOS can't see Claude Code's Tab suggestion in your open sessions. Hooks, the status "
                 "line and the transcript don't carry it; it lives only in Claude Code's memory. Only "
                 "`claude -p --prompt-suggestions` (the SDK stream) sends it. Which fallback should VibeOS "
                 "build for the K10 suggested answer?")
        q = dict(preview.QUESTION["questions"][0], question=photo)  # 9 rows + 4 options: too many.
        nav = preview.nav_for(preview.BUSY)
        nav.ask(dict(preview.QUESTION, questions=[q]))
        self.assertEqual((len(nav.rows), nav.body_pages()), (9, 1))
        texts = [op[-1] for r in view.frame(nav, {})[1] if r[0] == "ask" for op in r[-1] if op[0] == "t"]
        self.assertEqual(texts[-2:], ["Options: uPlot, Chart.js, Hand-roll...", "B shows the options"])  # One row.
        q = dict(q, options=q["options"] * 2, question="word " * 28)  # 5 rows + 6 options.
        nav.ask(dict(preview.QUESTION, questions=[q]))
        self.assertEqual(nav.body_pages(), 1)
        texts = [op[-1] for r in view.frame(nav, {})[1] if r[0] == "ask" for op in r[-1] if op[0] == "t"]
        self.assertEqual(texts[-6:], ["1. uPlot", "2. Chart.js", "3. Hand-rolled SVG", "4. uPlot",
                                      "+2 more", "B shows the options"])  # Several rows: a list.

    def test_long_question_text_is_read_before_the_list(self):
        q = dict(preview.QUESTION["questions"][0], question="word " * 80)
        nav = preview.nav_for(preview.BUSY)
        nav.ask(dict(preview.QUESTION, questions=[q]))
        pages = nav.body_pages()
        self.assertGreater(pages, 1)
        read = []
        for page in range(pages):
            self.assertTrue(nav.more())
            hint = "B shows the options" if page + 1 == pages else "B reads on"
            texts = [op[-1] for r in view.frame(nav, {})[1] if r[0] == "ask" for op in r[-1] if op[0] == "t"]
            self.assertIn("Page %d of %d / %s" % (page + 1, pages, hint), texts)
            read += [r for _, r in nav.rows[page * nav.BODY_ROWS:(page + 1) * nav.BODY_ROWS]]
            nav.tap("b")
        self.assertEqual(" ".join(read).split(), q["question"].split())
        self.assertFalse(nav.more())
        texts = [op[-1] for r in view.frame(nav, {})[1] if r[0] == "ask" for op in r[-1] if op[0] == "t"]
        self.assertIn("1. uPlot", texts)
        nav.tap("a")
        self.assertFalse(nav.more())  # Moving the cursor never sends you back to the text.

    def test_question_that_fits_shows_its_options_at_once(self):
        # Six rows of text and the options fit one screen: no reading page in front of them.
        text = ("K10 session list: how long should a finished or quiet session (done and reviewed, "
                "idle, interrupted, waiting with no question) stay on the K10 after its last "
                "activity? Sessions that need you are always shown.")
        q = dict(preview.QUESTION["questions"][0], question=text)
        nav = preview.nav_for(preview.BUSY)
        nav.ask(dict(preview.QUESTION, questions=[q]))
        self.assertGreater(len(nav.rows), 3)
        self.assertEqual(nav.body_pages(), 0)
        self.assertFalse(nav.more())
        texts = [op[-1] for r in view.frame(nav, {})[1] if r[0] == "ask" for op in r[-1] if op[0] == "t"]
        self.assertIn("1. uPlot", texts)
        self.assertNotIn("B shows the options", texts)

    def test_startup_is_not_a_lost_connection(self):
        nav = ui.Nav()

        def labels():
            return [op[-1] for r in view.frame(nav, {})[1] for op in r[-1] if op[0] == "t"]

        first = labels()
        self.assertIn("Connecting", first)
        self.assertFalse({"OFFLINE", "Lost the server.", "NO SIGNAL", "Reconnecting"}.intersection(first))
        nav.offline("Check Wi-Fi and server.")
        self.assertIn("Reconnecting", labels())
        nav.update(preview.WORKING)
        self.assertIn("LIVE", labels())

    def test_chip_descenders_share_the_lowercase_top_and_preserve_width(self):
        for size, normal_top, raised_top, dot_top in ((16, 9, 7, 5), (24, 10, 6, 2)):
            for value in ("Reconnecting", "Connecting", "gypqj", "landing-page-c9..."):
                runs = list(view.chip_runs(14, 39, value, size))
                self.assertEqual("".join(run for _, _, run in runs), value)
                left = 14
                for x, y, run in runs:
                    self.assertEqual(x, left)
                    for c in run:
                        if c == "j":
                            self.assertEqual(y + dot_top, 45 if size == 16 else 43)
                        elif c in "gnpqy":
                            self.assertEqual(y + (normal_top if c == "n" else raised_top), 47)
                    left += view.width(run, size)
                self.assertEqual(left, 14 + view.width(value, size))

    def test_measured_titles_clip_before_the_firmware_wraps(self):
        # Full string advances measured independently with lv.text_get_width on 0.9.8.
        for title, pixels, clipped in (
            ("landing-page-c94987", 237, "landing-page-c9..."),
            ("k10-ui-Polish-3db4f2", 235, "k10-ui-Polish-3d..."),
            ("k10-allinone-enclos...", 244, "k10-allinone-enc..."),
        ):
            self.assertEqual(view.width(title, 24), pixels)
            session = preview.stock.sess("demo", title, "working", ago=50)
            nav = preview.nav_for(dict(preview.EMPTY, sessions=[session]))
            for screen, y in (("home", 198), ("session", 39)):
                if screen == "session":
                    nav.tap("b")
                name, regions = view.frame(nav, {})
                self.assertEqual(name, screen)
                titles = [op[-1] for region in regions for op in region[-1]
                          if op[:4] == ("t", 14, y, 24)]
                self.assertEqual(titles, [clipped])
                self.assertLessEqual(view.width(clipped, 24), 212)

    def test_counts_and_paragraphs_use_measured_small_font(self):
        sessions = [preview.stock.sess(str(i), "demo", "failed", "error") for i in range(12)]
        nav = preview.nav_for(dict(preview.EMPTY, sessions=sessions))
        item = next(r for r in view.frame(nav, {})[1] if r[0] == "item")
        tag, count = [op for op in item[-1] if op[0] == "t" and op[2] == 180]
        self.assertEqual((count[1], count[-1]), (226 - 68, "12 need you"))
        self.assertLess(tag[1] + view.width(tag[-1]), count[1])
        self.assertEqual(ui.lines("W" * 17 + " ii"), ["W" * 17, "ii"])
        ops = []
        view.paragraph(ops, 0, "W" * 36, 2)
        self.assertEqual([op[-1] for op in ops], ["W" * 17, "W" * 16 + "..."])

    def test_long_ascii_review_tokens_wrap_without_losing_content(self):
        for code in range(33, 127):
            token = chr(code) * 100
            wrapped = ui.lines(token)
            self.assertEqual("".join(wrapped), token)
            self.assertTrue(all(view.width(row) <= view.RIGHT - view.M for row in wrapped), token)

    def test_regions_fit_and_text_strips_never_erase_drawing(self):
        for scenario, (_, regions) in layouts():
            previous = []
            for name, x, y, w, h, bg, ops in regions:
                context = (scenario, name)
                self.assertTrue(0 <= x < x + w <= 240 and 0 <= y < y + h <= 320, context)
                for kind, u, v, a, b, value in ops:
                    if kind == "t":
                        self.assertIn(a, (16, 24))
                        self.assertEqual(bg, view.BG)
                        strip = (u, v, 240 - u, a + 2)
                        self.assertFalse(any(overlaps(strip, r) for r in previous), (context, value))
                        p, q = view.width(value, a), a + 2
                        for left, top, run in view.chip_runs(u, v, value, a):
                            self.assertTrue(y <= top and top + q <= y + h, (context, run))
                            self.assertLessEqual(left + view.width(run, a), view.RIGHT)
                        self.assertLessEqual(u + p, view.RIGHT, (context, value))
                        if v in (view.NOTE_Y, view.KEYS_Y):  # Key lines and notes are never clipped.
                            self.assertFalse(value.endswith("..."), (context, value))
                        self.assertFalse(set(value).intersection("✓✗❯"))
                        if name == "reader" and scenario in ("wide", "long question", "last page"):
                            self.assertNotIn("...", value)
                    else:
                        p, q = a, b
                    self.assertTrue(x <= u < u + p <= x + w and y <= v < v + q <= y + h,
                                    (context, u, v, p, q, value))
                    previous.append((u, v, p, q))

    def test_recording_is_a_panel_over_the_screen_you_were_on(self):
        """VOS-087: no bars; a panel replaces the lower part of Home or Details while recording."""
        def texts(regions, name=None):
            return [op[-1] for r in regions if name in (None, r[0]) for op in r[-1] if op[0] == "t"]

        nav = preview.nav_for(preview.BUSY)
        painter = view.Painter()
        painter.changed(view.frame(nav, {}))
        nav.listen()
        name, regions = view.frame(nav, {"max_s": 30})
        self.assertEqual(name, "home")  # Same screen: vibo stays, only what changed is drawn.
        names = [r[0] for r in regions]
        self.assertIn("panel", names)
        self.assertNotIn("item", names)
        self.assertEqual(texts(regions, "panel"), ["Recording", "Command for vibo", "Speak while you hold A+B.",
                                                   "Up to 30 s.", "Let go of A or B to stop"])
        self.assertFalse([op for r in regions for op in r[-1] if op[0] == "r" and op[5] == view.PEACH])
        panel = next(r for r in regions if r[0] == "panel")
        self.assertEqual((panel[2], panel[4]), (166, 144))
        self.assertTrue(all(op[5] == view.ROSE for op in panel[-1] if op[0] == "r"))
        dirty = [r[0] for r in painter.changed((name, regions))]
        self.assertIn("panel", dirty)
        self.assertNotIn("shell", dirty)
        # Too short: the card comes back, and the next recording draws its panel again.
        nav.recorded(100)
        self.assertIn("item", [r[0] for r in painter.changed(view.frame(nav, {}))])
        nav.listen()
        self.assertIn("panel", [r[0] for r in painter.changed(view.frame(nav, {"max_s": 30}))])
        nav.stage = "waiting"
        self.assertEqual(texts(view.frame(nav, {})[1], "panel")[:2], ["Thinking", "Command for vibo"])

        # A dictated prompt: Details keeps its head, the panel names the session.
        session = dict(preview.stock.sess("demo:3", "web", "completed", t="Ship it."), run=60, n=9)
        nav = preview.nav_for(dict(preview.EMPTY, active=1, sessions=[session]))
        nav.tap("b")
        nav.dictate()
        name, regions = view.frame(nav, {"max_s": 30})
        self.assertEqual(name, "session")
        self.assertEqual(texts(regions, "top")[0], "TALK / web")
        head = next(r for r in regions if r[0] == "session")
        self.assertEqual(head[2] + head[4], 170)
        self.assertEqual(texts([head])[:1] + texts([head])[-2:], ["web", "TASK", "Ship it."])
        self.assertEqual(texts(regions, "panel")[:2], ["Recording", "Prompt for web"])
        nav.stage = "waiting"
        regions = view.frame(nav, {})[1]
        self.assertEqual(texts(regions, "panel"), ["Transcribing", "Prompt for web",
                                                   "Your server writes it down.", "You read it before it is sent"])
        self.assertTrue(all(op[5] == view.SKY for r in regions if r[0] == "panel" for op in r[-1] if op[0] == "r"))
        # The selection moved away from that session: the panel covers Home instead.
        nav.index = len(nav.track) - 1
        self.assertEqual(view.frame(nav, {})[0], "home")

    def test_dirty_regions(self):
        nav = preview.nav_for(preview.WORKING)
        painter = view.Painter()
        first = view.frame(nav, {})
        self.assertEqual(painter.changed(first), first[1])
        self.assertFalse(painter.changed(first))
        self.assertEqual([r[0] for r in painter.changed(view.frame(nav, {"tick": 2}))], ["lamp", "face"])
        self.assertEqual([r[0] for r in painter.changed(view.frame(nav, {"tick": 2, "progress": 5}))], ["progress"])

    def test_asset_parity(self):
        source = json.loads((preview.ROOT.parents[1] / "assets/robot/faces.json").read_text())
        self.assertEqual(set(source["moods"]), set(faces.FACES))
        for name, art in source["moods"].items():
            f = faces.FACES[name]
            self.assertEqual(tuple(art["pixels"]), f["pixels"])
            self.assertEqual(art["say"], f["say"])
            for c in ("color", "accent"):
                self.assertEqual(int(art[c][1:], 16), f[c])

    def test_paired_gallery(self):
        with tempfile.TemporaryDirectory() as folder:
            preview.main(folder)
            out = Path(folder)
            page = (out / "compare.html").read_text()
            for name, *_ in preview.stock.scenarios():
                for path in (name, "current/" + name):
                    self.assertIn('src="%s.svg"' % path, page)
                    ElementTree.parse(out / (path + ".svg"))
            for name, *_ in preview.extras():
                ElementTree.parse(out / (name + ".svg"))
                self.assertIn(name, (out / "index.html").read_text())
