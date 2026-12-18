# VibeOS K10 client (MicroPython, UNIHIKER K10). Read-only: polls the Mac server and displays state.
# Hardware API from the official K10 MicroPython examples (unihiker_k10 / k10_base).
# NOT yet verified on a physical device — see docs/STATE.md.
import time

from k10_base import WiFi
from unihiker_k10 import button, rgb, screen

import config
import ui
from vibeos_client import request

LONG_PRESS_MS = 800
FONT = 16
LINE_H = 22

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


def draw(wifi):
    sys_lines = [
        "server %s:%d" % (config.SERVER_HOST, config.SERVER_PORT),
        "device %s" % config.DEVICE_ID,
        "wifi %s" % ("up" if wifi.status() else "down"),
    ]
    title, lines = ui.render(nav, sys_lines)
    screen.show_bg(color=0x07090D)
    screen.draw_text(text=title, x=8, y=6, font_size=20, color=ui.ACCENT)
    for i, (text, color) in enumerate(lines):
        screen.draw_text(text=text, x=8, y=40 + i * LINE_H, font_size=FONT, color=color)
    screen.show_draw()


def set_led():
    color = ui.led_color(nav.summary, nav.online)
    if color is None:
        rgb.clear()
    else:
        rgb.write(color=color)


def api(method, path):
    return request(config.SERVER_HOST, config.SERVER_PORT, method, path, config.DEVICE_TOKEN, config.DEVICE_ID)


def poll():
    try:
        status, body = api("GET", "/api/device/summary")
        if status == 200 and body:
            nav.set_summary(body)
        else:
            nav.set_offline("HTTP %d" % status)
    except OSError as e:
        nav.set_offline("net error %s" % e)


def handle(action):
    if action == "a" or action == "a_long":
        nav.press_a()
    elif action == "b":
        nav.press_b()
    elif action == "b_long":
        key = nav.long_b()
        if key:
            try:
                api("POST", "/api/sessions/%s/dismiss" % key.replace(":", "%3A"))
            except OSError:
                pass
            poll()


def main():
    screen.init(dir=2)
    wifi = WiFi()
    screen.show_bg(color=0x07090D)
    screen.draw_text(text="VibeOS: joining Wi-Fi", x=8, y=6, font_size=FONT, color=ui.ACCENT)
    screen.show_draw()
    wifi.connect(ssid=config.WIFI_SSID, psd=config.WIFI_PASSWORD, timeout=20000)

    last_poll = time.ticks_add(time.ticks_ms(), -config.POLL_SECONDS * 1000)
    while True:
        dirty = False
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
