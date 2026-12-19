"""Beacon on K10 firmware 0.9.8. The only module that touches board hardware."""
import os
import time

from k10_base import WiFi
from unihiker_k10 import acce, button, rgb, screen

import config
import ui
import view
from vibeos_client import request, request_file

WAV = "/beacon-voice.wav"
POLL_MS = 3000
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


def draw(tick, progress=0):
    down = keys.down[0] if len(keys.down) == 1 and not keys.chord else None
    ctx = {"tick": tick, "down": down, "progress": progress, "talk": keys.talking(nav)}
    if nav.screen == "system":
        ctx["sys"] = system_info()
    elif nav.stage == "listening":
        ctx["max_s"] = getattr(config, "RECORD_MAX_SECONDS", 30)  # The recording panel says the cap.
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


def remove_clip():
    try:
        os.remove(WAV)
    except OSError:
        pass


def record(prompt, held):
    """Record while the keys that started it stay down (A+B, ADR-033; B on Talk, ADR-041) and
    return the clip length in ms.

    DFRobot's mic.recode_sys(name, time) is a Python loop over these same public parts (k10_base
    Mic.recode_to_wav at the commit the README links): reinit() opens I2S, i2s.readinto() fills
    1 KB (32 ms at 16 kHz, 16-bit mono) and write_wav_header() fixes the sizes at the end. Running
    it here lets the loop stop on the first chunk after a key is let go, or at the length cap.
    """
    from unihiker_k10 import mic
    if not hasattr(mic, "write_wav_header") or not hasattr(mic, "reinit"):
        # Not the firmware the README checked: fall back to the fixed length.
        seconds = getattr(config, "PROMPT_SECONDS", 8) if prompt else getattr(config, "VOICE_SECONDS", 4)
        mic.recode_sys(name=WAV, time=seconds)
        return seconds * 1000
    limit = getattr(config, "RECORD_MAX_SECONDS", 30) * 1000  # A stuck key cannot record forever.
    buf = bytearray(1024)
    mv = memoryview(buf)  # Writes only the bytes read.
    width = mic.bits // 8 * mic.channels
    size = 0
    mic.reinit(bits=mic.bits, sample_rate=mic.sample_rate, channels=mic.channels)
    start = time.ticks_ms()
    try:
        with open(WAV, "wb") as f:
            mic.write_wav_header(f, 0)
            while all(k.status() for k in held) and time.ticks_diff(time.ticks_ms(), start) < limit:
                n = mic.i2s.readinto(buf)
                f.write(mv[:n])
                size += n
            f.seek(0)
            mic.write_wav_header(f, size // width)
    finally:
        mic.i2s.deinit()
    return size // width * 1000 // mic.sample_rate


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


def upload(path):
    status, data = request_file(config.SERVER_HOST, config.SERVER_PORT, path,
                                config.DEVICE_TOKEN, config.DEVICE_ID, WAV, "audio/wav")
    if status == 200 and data:
        nav.voice_result(data)
    elif isinstance(data, dict) and data.get("error"):
        nav.home(str(data["error"])[:60], "sad")
    else:
        nav.home("Voice failed (%d)." % status, "sad")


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
        elif kind in ("record", "rerecord"):
            if kind == "rerecord":
                # The A+B hold discards the older prompt; a failed cancel just lets it expire.
                try:
                    api("POST", "/api/actions/%s/cancel" % segment(intent[1]))
                except (OSError, ValueError):
                    pass
                intent = ("record", intent[2])
            draw(tick)
            leds(ui.lights(nav))  # Red while the microphone is on; the loop restores them.
            remove_clip()
            # A dictated prompt (ADR-026) names its session. Record while the keys that started
            # it stay down: A+B, or B alone on Details' Talk button (ADR-041).
            held = [k for k, name in ((a, "a"), (b, "b")) if name in keys.down] or [a, b]
            try:
                nav.recorded(record(len(intent) > 1, held))  # Too short: back Home, the clip is removed.
            except Exception:
                nav.home("Recording failed.", "sad")
            if len(intent) > 1 and nav.stage == "recorded":
                nav.stage = "waiting"  # The A+B hold was the consent to upload; sending needs another.
                draw(tick)
                upload("/api/voice/prompt/" + segment(intent[1]))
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
            draw(tick)
            query = "?sessionKey=" + segment(nav.command_key) if nav.command_key else ""
            upload("/api/voice/audio" + query)
        else:
            send(intent)
            poll()
    except (OSError, ValueError, KeyError, TypeError):
        nav.home("Check server. No retry.", "sad")


def main():
    screen.init(dir=2)
    screen.show_bg(color=view.BG)
    remove_clip()
    tick = 0
    draw(tick)
    last = animated = time.ticks_ms()
    polled = time.ticks_add(last, -POLL_MS)
    shaking = False
    while True:
        now = time.ticks_ms()
        elapsed = time.ticks_diff(now, last)
        last = now
        clip = nav.stage == "recorded"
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
            if intent and intent[0] not in ("poll", "record", "rerecord", "open", "next"):
                draw(tick, 10)
            run(intent or ("poll",), tick)
            # Ignore button edges collected while a network call or the microphone blocked.
            events.clear()
            keys.down.clear()
            polled = time.ticks_ms()
            dirty = True
        if (clip or (intent and intent[0] in ("record", "rerecord"))) and nav.stage != "recorded":
            remove_clip()
        if dirty:
            leds(ui.lights(nav, keys.talking(nav)))
        if time.ticks_diff(now, animated) >= 250:
            animated = now
            tick = (tick + 1) % 296
            if not keys.down and not events and nav.stage not in ("listening", "waiting"):
                dirty |= painter.advance()
            if nav.screen in ("home", "voice"):
                face = ui.mood(nav)
                dirty |= ui.animation(face, tick) != ui.animation(face, tick - 1)
        if dirty:
            draw(tick, keys.progress(nav))
        time.sleep_ms(20)


if __name__ == "__main__":
    main()
