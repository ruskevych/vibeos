# VibeOS K10 client (MicroPython, UNIHIKER K10). Polls the Mac server and displays state. Its only
# writes: dismiss attention, and answer an agent question after a hold-to-confirm (ADR-015).
# Home shows the VibeOS robot (VOS-052), drawn with screen.draw_rect.
# Hardware API from the official K10 MicroPython examples (unihiker_k10 / k10_base).
# NOT yet verified on a physical device — see docs/STATE.md.
import time

from k10_base import WiFi
from unihiker_k10 import button, rgb, screen

import config
import ui
import voice
from vibeos_client import request

LONG_PRESS_MS = 800
FONT = 16
LINE_H = 22
BODY_Y = 40  # first body row; the title sits above it
HINT_Y = 294  # key hint row at the bottom of the 240x320 screen
ROBOT_X, ROBOT_Y = 8, BODY_Y - 2  # robot band (ui.band) on Home and the offline screen
CAPTION_X = ROBOT_X + ui.ROBOT_W + 10
# Draw the robot with screen.draw_rect (official K10 examples). config.ROBOT = False, or a firmware
# without draw_rect, falls back to an ASCII face (ui.FACE_TEXT).
robot_ok = getattr(config, "ROBOT", True)

nav = ui.Nav()
pending = []  # actions queued by button callbacks, handled in the main loop
pressed_at = {"a": 0, "b": 0}


def on_press(name):
    def handler():
        pressed_at[name] = time.ticks_ms()

    return handler


def on_release(name):
    def handler():
        held = time.ticks_diff(time.ticks_ms(), pressed_at[name])
        pending.append(name + ("_long" if held >= LONG_PRESS_MS else ""))

    return handler


bt_a = button(button.a)
bt_b = button(button.b)
bt_a.event_pressed = on_press("a")
bt_a.event_released = on_release("a")
bt_b.event_pressed = on_press("b")
bt_b.event_released = on_release("b")


def asr_status():
    """Report only: no official MicroPython ASR API is documented, so nothing is called.
    Run tools/probe.py on the device to find out what the firmware actually exposes."""
    try:
        import unihiker_k10

        return "asr attr found (unverified)" if hasattr(unihiker_k10, "asr") else "no asr api"
    except ImportError:
        return "no asr api"


VOICE_STATUS = asr_status()


def draw(wifi):
    sys_lines = [
        "server %s:%d" % (config.SERVER_HOST, config.SERVER_PORT),
        "device %s" % config.DEVICE_ID,
        "wifi %s" % ("up" if wifi.status() else "down"),
        "voice: %s" % VOICE_STATUS,
    ]
    title, lines, (hint, hint_color) = ui.render(nav, sys_lines)
    screen.show_bg(color=ui.BG)
    screen.draw_text(text=title, x=8, y=6, font_size=20, color=ui.ACCENT)
    body_y = BODY_Y
    band = ui.band(nav)
    if band:
        draw_robot(*band)
        body_y += ui.BAND_ROWS * LINE_H
    for i, (text, color) in enumerate(lines):
        screen.draw_text(text=text, x=8, y=body_y + i * LINE_H, font_size=FONT, color=color)
    screen.draw_text(text=hint, x=8, y=HINT_Y, font_size=FONT, color=hint_color)
    screen.show_draw()


def draw_robot(mood, caption):
    global robot_ok
    if robot_ok:
        try:
            for x, y, w, h, color in ui.robot_rects(mood, ROBOT_X, ROBOT_Y):
                screen.draw_rect(x=x, y=y, w=w, h=h, bcolor=color, fcolor=color)
        except (AttributeError, TypeError):
            robot_ok = False  # this firmware's screen has no draw_rect like the docs show
    if not robot_ok:
        face = ui.FACE_TEXT[mood]
        screen.draw_text(text=face, x=ROBOT_X, y=ROBOT_Y + 28, font_size=20, color=ui.FACES[mood]["color"])
    for i, (text, color) in enumerate(caption):
        screen.draw_text(text=text, x=CAPTION_X, y=ROBOT_Y + 12 + i * LINE_H, font_size=FONT, color=color)


def set_led():
    color = ui.led_color(nav.summary, nav.online, nav.focus)
    if color is None:
        rgb.clear()
    else:
        rgb.write(color=color)


def api(method, path, body=None):
    return request(
        config.SERVER_HOST, config.SERVER_PORT, method, path, config.DEVICE_TOKEN, config.DEVICE_ID, body=body
    )


def on_voice_command(cmd_id):
    """Entry point for a recognizer binding (none yet — see voice.py STATUS)."""
    intent = voice.handle_command(cmd_id, nav)
    if intent:
        try:
            status, body = api("POST", "/api/voice/converse", {"intent": {"intent": intent}})
            voice.apply_response(body if status == 200 else None, nav)
        except OSError:
            nav.say("Server offline.")


def poll():
    try:
        status, body = api("GET", "/api/device/summary")
        if status == 200 and body:
            nav.set_summary(body)
        else:
            nav.set_offline("HTTP %d" % status)
    except OSError as e:
        nav.set_offline("net error %s" % e)


def decide(result):
    """Send a button decision for a pending action: the device button is a trusted surface."""
    if not result:
        return
    decision, action_id = result
    try:
        status, body = api("POST", "/api/actions/%s/%s" % (action_id, decision))
        if status == 200 and body:
            nav.say("Done." if body.get("status") == "succeeded" else "Cancelled." if decision == "cancel" else body.get("status", ""))
            if decision == "confirm":
                nav.react("happy" if body.get("status") == "succeeded" else "sad")
        else:
            nav.say((body or {}).get("error") or "HTTP %d" % status)
    except OSError:
        nav.say("Server offline.")


def run_question_action(act):
    """Network side of the question screen (ADR-015). Never retries an answer automatically."""
    kind, qid = act[0], act[1]
    try:
        if kind == "open":
            status, body = api("GET", "/api/questions/" + qid)
            if status == 200 and body:
                nav.open_question(body)
            else:
                nav.say("Question closed.")
        elif kind == "answer":
            status, body = api("POST", "/api/questions/%s/answer" % qid, {"answers": act[2], "source": "k10"})
            nav.answered(status, body)  # closes the screen, toasts, robot reacts
        elif kind == "release":
            status, _ = api("POST", "/api/questions/%s/release" % qid)
            nav.close_question("Answer in terminal." if status == 200 else "Question closed.")
    except OSError:
        nav.close_question("Network error: check terminal.")
    poll()


def handle(action):
    nav.clear_message()
    if action == "a":
        decide(nav.press_a())
    elif action == "a_long":
        nav.long_a()
    elif action == "b":
        act = nav.press_b()
        if act and act[0] in ("confirm", "cancel"):
            decide(act)
        elif act:
            run_question_action(act)
    elif action == "b_long":
        result = nav.long_b()
        if isinstance(result, tuple):
            run_question_action(result)
        elif result:
            try:
                api("POST", "/api/sessions/%s/dismiss" % result.replace(":", "%3A"))
            except OSError:
                pass
            poll()


def main():
    screen.init(dir=2)
    wifi = WiFi()
    screen.show_bg(color=ui.BG)
    screen.draw_text(text="VibeOS: joining Wi-Fi", x=8, y=6, font_size=FONT, color=ui.ACCENT)
    screen.show_draw()
    wifi.connect(ssid=config.WIFI_SSID, psd=config.WIFI_PASSWORD, timeout=20000)

    last_poll = time.ticks_add(time.ticks_ms(), -config.POLL_SECONDS * 1000)
    last_tick = time.ticks_ms()
    while True:
        dirty = False
        now = time.ticks_ms()
        if nav.tick(time.ticks_diff(now, last_tick)):
            dirty = True  # a robot reaction ended
        last_tick = now
        while pending:
            handle(pending.pop(0))
            dirty = True
        if time.ticks_diff(time.ticks_ms(), last_poll) >= config.POLL_SECONDS * 1000:
            if not wifi.status():
                wifi.connect(ssid=config.WIFI_SSID, psd=config.WIFI_PASSWORD, timeout=10000)
            poll()
            set_led()
            last_poll = time.ticks_ms()
            dirty = True
        if dirty:
            draw(wifi)
        time.sleep_ms(50)


main()
