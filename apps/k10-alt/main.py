"""Beacon on K10 firmware 0.9.8. The only module that touches board hardware."""
import time

from k10_base import WiFi
from unihiker_k10 import acce, button, rgb, screen

import config
import ui
import view
from vibeos_client import post_pcm, request

POLL_MS = 3000
# The microphone format (ADR-043): mic.reinit() is opened with exactly these, and the WAV header
# the upload adds is built from the same numbers, so header and samples cannot disagree.
RATE = 16000
BYTES_PER_S = RATE * 2  # 16-bit mono.
CHUNK = 1024  # One I2S read: 32 ms.
clip = [None, 0]  # The RAM buffer for the longest clip, and how many bytes the last one used.
nav = ui.Nav(getattr(config, "VOICE", False))
keys = ui.Keys()
painter = view.Painter()
shown = [None]  # The LED colours last written.
wifi = WiFi()
events = []


def edge(key, pressed):
    def record():
        events.append((key, pressed))
    return record


a, b = button(button.a), button(button.b)
a.event_pressed, a.event_released = edge("a", True), edge("a", False)
b.event_pressed, b.event_released = edge("b", True), edge("b", False)


def system_info():
    return [
        "server %s:%d" % (config.SERVER_HOST, config.SERVER_PORT),
        "device " + config.DEVICE_ID,
        "wifi " + ("up" if wifi.status() else "down"),
        "voice " + ("push-to-talk (A+B)" if nav.has_voice else "off"),
    ]


def fill(x, y, w, h, color):
    screen.draw_rect(x=x, y=y, w=w, h=h, bcolor=color, fcolor=color)


def leds(colors):
    if colors != shown[0]:
        for i, color in enumerate(colors):
            rgb.write(num=i, color=color)
        shown[0] = colors


def max_seconds():
    return getattr(config, "RECORD_MAX_SECONDS", 30)


def draw(tick, progress=0):
    down = keys.down[0] if len(keys.down) == 1 and not keys.chord else None
    ctx = {"tick": tick, "down": down, "progress": progress}
    if nav.screen == "system":
        ctx["sys"] = system_info()
    elif nav.stage == "rec":
        ctx["max_s"] = max_seconds()  # The recording screen counts up to the cap.
    dirty = painter.changed(view.frame(nav, ctx, painter))
    for _, x, y, w, h, bg, ops in dirty:
        fill(x, y, w, h, bg)
        for kind, x, y, first, second, value in ops:
            if kind == "t":
                for left, top, run in view.chip_runs(x, y, value, first):
                    screen.draw_text(text=run, x=left, y=top, font_size=first, color=second)
            else:
                fill(x, y, first, second, value)
    if dirty:
        screen.show_draw()


def api(method, path, body=None):
    return request(config.SERVER_HOST, config.SERVER_PORT, method, path,
                   config.DEVICE_TOKEN, config.DEVICE_ID, body=body)


def poll():
    try:
        if not wifi.status():
            wifi.connect(ssid=config.WIFI_SSID, psd=config.WIFI_PASSWORD, timeout=10000)
        status, data = api("GET", "/api/device/summary")
        if status != 200 or not isinstance(data, dict) or not isinstance(data.get("sessions"), list):
            nav.offline("Summary HTTP %d" % status)
            return
        cue = nav.update(data)
    except (OSError, ValueError, KeyError, TypeError):
        nav.offline("Check Wi-Fi and server.")
        return
    if cue and getattr(config, "CHIME", False) and nav.screen != "voice":
        try:
            from unihiker_k10 import speaker
            speaker.play_sys_music("/beacon.wav")
        except Exception:
            pass  # Optional speaker or sound file unavailable.


def allocate():
    # About 960 KB for 30 s; zero-filling it takes ~0.2 s on the K10, so main() does it at boot.
    clip[0] = bytearray(BYTES_PER_S * max_seconds())


def record(held, tick):
    """Record into RAM while every key in `held` stays down, up to RECORD_MAX_SECONDS, and return
    the clip length in ms (ADR-043). Nothing touches flash: on the K10 a littlefs write stalls
    the loop long enough to drop audio, and rewriting a WAV header copies the whole file.

    DFRobot's Mic (k10_base, README) opens machine.I2S 0 as RX in reinit() with a 20 000-byte
    ring (0.6 s); readinto() returns the bytes read. button.status() reads the expander state a
    50 ms firmware timer keeps current, so it changes while this loop runs. The clock is redrawn
    once a second; that flush is far shorter than the ring.
    """
    from unihiker_k10 import mic
    if clip[0] is None:
        allocate()
    mv = memoryview(clip[0])
    end = len(clip[0]) - len(clip[0]) % CHUNK
    pos = 0
    clip[1] = 0
    mic.reinit(bits=16, sample_rate=RATE, channels=1)
    try:
        mic.i2s.readinto(mv[:CHUNK])  # The first 32 ms hold the microphone's start-up click.
        while pos < end and all(k.status() for k in held):
            pos += mic.i2s.readinto(mv[pos:pos + CHUNK])
            if pos % BYTES_PER_S < CHUNK:  # About once a second.
                nav.clip_ms = pos * 1000 // BYTES_PER_S
                draw(tick)
    finally:
        mic.i2s.deinit()
    clip[1] = pos
    return pos * 1000 // BYTES_PER_S


def segment(key):
    # Keep agent-controlled session keys within one URL path segment.
    out = ""
    for c in key.encode():
        if 48 <= c <= 57 or 65 <= c <= 90 or 97 <= c <= 122 or c in (45, 95):
            out += chr(c)
        else:
            out += "%%%02X" % c
    return out


def send(intent):
    kind, ident = intent[0], segment(intent[1])
    body = None
    if kind in ("confirm", "cancel"):
        path = "/api/actions/%s/%s" % (ident, kind)
    elif kind == "dismiss":
        path = "/api/sessions/%s/dismiss" % ident
    elif kind in ("answer", "release"):
        path = "/api/questions/%s/%s" % (ident, kind)
        if kind == "answer":
            body = {"answers": intent[2], "source": "k10"}
    elif kind in ("allow", "deny"):
        # A held Claude permission prompt (ADR-040); only the confirm hold produces this intent.
        path = "/api/permissions/%s/decide" % ident
        body = {"behavior": kind}
    else:
        return
    sent_to = nav.target if kind == "confirm" else ""
    key = nav.target_key
    status, data = api("POST", path, body)
    expected = {"confirm": "succeeded", "cancel": "cancelled", "answer": "answered", "release": "released",
                "allow": "allowed", "deny": "denied"}
    if kind in ("allow", "deny") and status == 409:
        nav.home("Already answered. Check the terminal.", "sad")
    elif kind == "cancel" and key and status == 200 and data and data.get("status") == "cancelled":
        nav.reopen(key, "Discarded.")  # A dictated prompt: Talk is selected to record again.
    elif status != 200 or not data:
        nav.home("Request failed (%d)." % status, "sad")
    elif kind in expected and data.get("status") != expected[kind]:
        nav.home("Check the dashboard.", "sad")
    else:
        message = {"confirm": "Done.", "cancel": "Cancelled.", "answer": "Answer sent.",
                   "release": "Use the terminal.", "dismiss": "Dismissed.", "allow": "Allowed.",
                   "deny": "Denied."}
        nav.home("Sent to %s." % sent_to if sent_to else message[kind], "happy")
        if sent_to:
            nav.show(key)


def upload(path, tick):
    """Send the clip in RAM as a WAV. The reply opens review; nothing here sends a prompt."""
    nav.stage = "sending"
    draw(tick)
    try:
        status, data = post_pcm(config.SERVER_HOST, config.SERVER_PORT, path, config.DEVICE_TOKEN,
                                config.DEVICE_ID, memoryview(clip[0])[:clip[1]], RATE)
    except (OSError, ValueError):
        nav.fail("No answer from the server. Nothing was sent.")
        return
    if status == 200 and isinstance(data, dict):
        nav.voice_result(data)
    elif isinstance(data, dict) and data.get("error"):
        nav.fail(str(data["error"])[:120])
    else:
        nav.fail("Server error (HTTP %d). Nothing was sent." % status)


def recorded(held, tick):
    """Record, then hand the clip on: a dictated prompt uploads at once, a Home command waits
    for its upload hold. A failure stays on screen until a key is pressed."""
    draw(tick)
    leds(ui.lights(nav))  # Red while the microphone is on.
    try:
        nav.stopped(record(held, tick))
    except Exception:
        nav.fail("The microphone failed. Nothing was sent.")
    leds(ui.lights(nav))
    if nav.stage == "sending":
        upload("/api/voice/prompt/" + segment(nav.target_key), tick)


def run(intent, tick):
    kind = intent[0]
    try:
        if kind == "poll":
            poll()
        elif kind == "open":
            status, data = api("GET", "/api/questions/" + segment(intent[1]))
            if status == 200 and data and data.get("id") == intent[1] and data.get("questions"):
                nav.ask(data)
            else:
                nav.home("Question closed.")
        elif kind == "permit":
            # Fetch the server's full text of the call to review; this sends no decision.
            status, data = api("GET", "/api/permissions/" + segment(intent[1]))
            if status == 200 and data and data.get("id") == intent[1] and data.get("tool"):
                nav.permit(data, intent[2])
            else:
                nav.home("Request closed.")
        elif kind == "talk":
            recorded([b], tick)  # B alone, held on Details' Talk button (ADR-043).
        elif kind == "listen":
            recorded([a, b], tick)  # A+B on Home; letting go of either stops it (ADR-033).
        elif kind == "next":
            # The server proposes its own copy of the suggestion (ADR-036); the device sends no text.
            status, data = api("POST", "/api/next-prompt/" + segment(intent[1]))
            if status == 200 and data and data.get("deviceAction"):
                nav.voice_result(data)
            elif isinstance(data, dict) and data.get("error"):
                nav.home(str(data["error"])[:60], "sad")
            else:
                nav.home("Request failed (%d)." % status, "sad")
        elif kind == "upload":
            query = "?sessionKey=" + segment(nav.command_key) if nav.command_key else ""
            upload("/api/voice/audio" + query, tick)
        else:
            send(intent)
            poll()
    except (OSError, ValueError, KeyError, TypeError):
        nav.home("Check server. No retry.", "sad")


def main():
    screen.init(dir=2)
    screen.show_bg(color=view.BG)
    if nav.has_voice:
        allocate()
    tick = 0
    draw(tick)
    last = animated = time.ticks_ms()
    polled = time.ticks_add(last, -POLL_MS)
    shaking = False
    while True:
        now = time.ticks_ms()
        elapsed = time.ticks_diff(now, last)
        last = now
        dirty = nav.tick(elapsed, bool(keys.down or events))
        before = keys.progress(nav)
        intent = None
        # Start timing only when the edge reaches the loop, never before a blocking call.
        if events:
            key, down = events.pop(0)
            intent = keys.edge(nav, key, down)
            dirty = True
        elif keys.down:
            if keys.down == ["b"] and (not b.status() or a.status()):
                keys.consumed = True  # Never fire through a missed release or a chord.
            was = keys.consumed
            intent = keys.tick(nav, elapsed)
            dirty |= was != keys.consumed or before != keys.progress(nav)
        elif getattr(config, "SHAKE", False):
            moved = acce.shake()
            if moved and not shaking:
                dirty |= nav.shake()
            shaking = moved

        if intent or (not keys.down and not events and time.ticks_diff(now, polled) >= POLL_MS):
            if intent and intent[0] not in ("poll", "talk", "listen", "open", "next"):
                draw(tick, 10)
            run(intent or ("poll",), tick)
            # Ignore button edges collected while a network call or the microphone blocked.
            events.clear()
            keys.down.clear()
            polled = time.ticks_ms()
            dirty = True
        if dirty:
            leds(ui.lights(nav))
        if time.ticks_diff(now, animated) >= 250:
            animated = now
            tick = (tick + 1) % 296
            if not keys.down and not events and nav.stage not in ("rec", "sending"):
                dirty |= painter.advance()
            if nav.screen in ("home", "voice"):
                face = ui.mood(nav)
                dirty |= ui.animation(face, tick) != ui.animation(face, tick - 1)
        if dirty:
            draw(tick, keys.progress(nav))
        time.sleep_ms(20)


if __name__ == "__main__":
    main()
