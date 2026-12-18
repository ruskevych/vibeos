# VibeOS K10 client (MicroPython, UNIHIKER K10): a pocket controller for the agents (ADR-024).
# Hardware only: Wi-Fi, buttons, optional touch and voice, screen painting, LEDs, the poll loop.
# State lives in ui.py, layout in view.py. API from the official firmware (DFRobot
# K10_Micropython v0.9.8, unihiker_k10 / k10_base); see README "API assumptions".
# NOT yet verified on a physical device.
import time

from k10_base import WiFi
from unihiker_k10 import button, rgb, screen

import config
import ui
import view
import voice
from vibeos_client import request, request_file

POLL_MS = config.POLL_SECONDS * 1000
LOOP_MS = 20
VOICE_FILE = "vibeos.wav"  # recorded to the device's flash, overwritten each turn

nav = ui.Nav()
keys = ui.Keys(diff=time.ticks_diff)
touch = ui.Touch(diff=time.ticks_diff)
events = []  # (name, down, ticks) from the button callbacks; handled in the main loop


# --- input ----------------------------------------------------------------------------------------
# DFRobot FAQ: never draw from callbacks (memory, reboots). Callbacks only record the edge.


def on_edge(name, down):
    def handler():
        events.append((name, down, time.ticks_ms()))

    return handler


bt_a = button(button.a)
bt_b = button(button.b)
bt_a.event_pressed = on_edge("a", True)
bt_a.event_released = on_edge("a", False)
bt_b.event_pressed = on_edge("b", True)
bt_b.event_released = on_edge("b", False)


def load_touch():
    """The stock K10 has no touch panel (README). config.TOUCH = True loads `touch_driver.py`, a
    small module you add for a retrofitted panel, exposing read() -> (x, y) in screen pixels
    (portrait, 240x320) or None. Returns its read function, or None."""
    if not getattr(config, "TOUCH", False):
        return None
    try:
        import touch_driver

        return touch_driver.read
    except ImportError:
        return None


read_touch = load_touch()
nav.has_touch = read_touch is not None
nav.has_voice = bool(getattr(config, "VOICE", False))


# --- painting: dirty regions, one flush per frame -----------------------------------------------

painter = view.Painter(screen)


def set_led():
    color = ui.led_color(nav.summary, nav.online, nav.focus)
    if color is None:
        rgb.clear()
    else:
        rgb.write(color=color)


# --- network ----------------------------------------------------------------------------------------


def api(method, path, body=None):
    return request(config.SERVER_HOST, config.SERVER_PORT, method, path, config.DEVICE_TOKEN, config.DEVICE_ID, body=body)


def poll():
    try:
        status, body = api("GET", "/api/device/summary")
        if status == 200 and body:
            nav.set_summary(body)
        else:
            nav.set_offline("HTTP %d" % status)
    except OSError as e:
        nav.set_offline("net error %s" % e)


def decide(decision, action_id):
    """Send a confirm/cancel for a pending action: only after the deliberate gesture in ui.py."""
    try:
        status, body = api("POST", "/api/actions/%s/%s" % (action_id, decision))
        if status == 200 and body:
            ok = body.get("status") == "succeeded"
            nav.say("Done." if ok else "Cancelled." if decision == "cancel" else body.get("status", ""))
            if decision == "confirm":
                nav.react("happy" if ok else "sad")
        else:
            nav.say((body or {}).get("error") or "HTTP %d" % status)
    except OSError:
        nav.say("Server offline.")
    poll()


def question_action(act):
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
            nav.answered(status, body)
        elif kind == "release":
            status, _ = api("POST", "/api/questions/%s/release" % qid)
            nav.close_question("Answer in terminal." if status == 200 else "Question closed.")
    except OSError:
        nav.close_question("Network error: check terminal.")
    poll()


def talk():
    """Push-to-talk (A+B tap): record a few seconds, send the WAV to the Mac for speech-to-text,
    show the reply. The server only ever proposes actions; confirming stays hold B (ADR-017)."""
    draw()
    try:
        from unihiker_k10 import mic

        mic.recode_sys(name=VOICE_FILE, time=getattr(config, "VOICE_SECONDS", 4))  # blocks
    except Exception as e:  # noqa: BLE001 - any firmware error ends the turn
        nav.voice = None
        nav.say("Mic failed: %s" % e)
        return
    nav.voice_heard("")
    draw()
    try:
        status, body = request_file(
            config.SERVER_HOST, config.SERVER_PORT, "/api/voice/audio", config.DEVICE_TOKEN, config.DEVICE_ID,
            "/" + VOICE_FILE, "audio/wav",
        )
    except OSError:
        nav.voice = None
        nav.say("Server offline.")
        return
    if status == 200 and body:
        nav.voice_heard(body.get("transcript") or "")
        voice.apply_response(body, nav)
    else:
        nav.say((body or {}).get("error") or "HTTP %d" % status)


def run(act):
    if not act:
        return
    if act[0] in ("confirm", "cancel"):
        decide(act[0], act[1])
    elif act[0] == "dismiss":
        try:
            api("POST", "/api/sessions/%s/dismiss" % act[1].replace(":", "%3A"))
        except OSError:
            nav.say("Server offline.")
        poll()
    elif act[0] == "poll":
        poll()
    elif act[0] == "talk":
        talk()
    else:
        question_action(act)


def on_voice_command(cmd_id):
    """Entry point for an on-device keyword recognizer. The firmware's `asr` module is
    Chinese-only and undocumented (README), so nothing binds this yet (VOS-022)."""
    intent = voice.handle_command(cmd_id, nav)
    if intent:
        try:
            status, body = api("POST", "/api/voice/converse", {"intent": {"intent": intent}})
            voice.apply_response(body if status == 200 else None, nav)
        except OSError:
            nav.say("Server offline.")


# --- main loop --------------------------------------------------------------------------------------

wifi = WiFi()


def sys_lines():
    return [
        "server %s:%d" % (config.SERVER_HOST, config.SERVER_PORT),
        "device %s" % config.DEVICE_ID,
        "wifi %s" % ("up" if wifi.status() else "down"),
        "voice %s" % ("push-to-talk (A+B)" if nav.has_voice else "off"),
        "touch %s" % (("on" if nav.touch_on else "locked (hold A+B)") if nav.has_touch else "none"),
    ]


def draw(ctx=None):
    ctx = ctx or {}
    ctx["t"] = time.ticks_ms()
    if nav.screen == "system":
        ctx["sys"] = sys_lines()
    painter.paint(view.frame(nav, ctx))


def main():
    screen.init(dir=2)
    screen.show_bg(color=view.BG)  # behind the canvas: what draw_text's strip clear reveals
    painter.fill(0, 0, view.W, view.H, view.BG)
    screen.draw_text(text="VibeOS: joining Wi-Fi", x=8, y=8, font_size=16, color=view.ACCENT)
    screen.show_draw()
    wifi.connect(ssid=config.WIFI_SSID, psd=config.WIFI_PASSWORD, timeout=20000)

    last_poll = time.ticks_add(time.ticks_ms(), -POLL_MS)
    last_tick = time.ticks_ms()
    last_sig = None
    while True:
        now = time.ticks_ms()
        dirty = nav.tick(time.ticks_diff(now, last_tick))
        last_tick = now

        while events:
            name, down, t = events.pop(0)
            if down:
                keys.press(name, t)
            else:
                act = keys.release(name, t)
                if act:
                    run(nav.handle(act))
            dirty = True
        act = keys.poll(now)
        if act:
            run(nav.handle(act))
            dirty = True

        if read_touch is not None and nav.touch_on:
            try:
                point = read_touch()
            except Exception:  # noqa: BLE001 - a flaky driver must not stop the loop
                point = None
            if point is not None:
                nav.touched()
            act = touch.update(point, now, painter.targets)
            if act:
                run(nav.handle(act))
                dirty = True

        if time.ticks_diff(now, last_poll) >= POLL_MS:
            if not wifi.status():
                wifi.connect(ssid=config.WIFI_SSID, psd=config.WIFI_PASSWORD, timeout=10000)
            poll()
            set_led()
            last_poll = time.ticks_ms()
            dirty = True

        # Redraw on change, robot animation frames (<= 4/s) and hold progress (10 steps).
        down, progress = keys.held(now)
        if down is None and nav.touch_on:
            down, progress = touch.held(now)
        sig = (ui.anim(ui.mood_of(nav), now), down, int(progress * 10))
        if dirty or sig != last_sig:
            draw({"down": down, "hold": progress})
            last_sig = sig
        time.sleep_ms(LOOP_MS)


main()
