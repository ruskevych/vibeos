# Voice command layer for the K10 (pure logic, CPython-testable).
#
# STATUS: the official K10 docs document NO MicroPython speech-recognition or speech-synthesis
# API (only Arduino `asrInit/addASRCommand/isDetectCmdID` and Mind+ blocks). This module is the
# hardware-independent half: the command table and what each command does. A recognizer binding
# is added only after tools/probe.py confirms an API on the real firmware (BACKLOG VOS-022).
# Every command here also has a button equivalent (see README "Controls").

# Mind+ docs: command words should be 2-5 syllables, no single-syllable words. IDs 0-199.
COMMANDS = (
    # (id, phrase, kind, value)
    (0, "vibe status", "intent", "GET_AGENT_STATUS"),
    (1, "next session", "local", "next"),
    (2, "previous session", "local", "previous"),
    (3, "show attention", "intent", "GET_ATTENTION_QUEUE"),
    (4, "focus mode", "local", "focus"),
    (5, "mute notifications", "local", "mute"),
    (6, "repeat last message", "local", "repeat"),
)

_BY_ID = {c[0]: c for c in COMMANDS}


def handle_command(cmd_id, nav):
    """Apply a recognized offline command.

    Returns an intent name the caller should send to POST /api/voice/intent, or None when the
    command was fully handled on the device. Local commands work without the server.
    """
    cmd = _BY_ID.get(cmd_id)
    if cmd is None:
        return None
    _, _, kind, value = cmd
    if kind == "intent":
        if value == "GET_ATTENTION_QUEUE":
            nav.show_attention()
        return value
    if value == "next":
        nav.step_session(1)
    elif value == "previous":
        nav.step_session(-1)
    elif value == "focus":
        nav.set_focus(not nav.focus)
    elif value == "mute":
        nav.set_muted(not nav.muted)
    elif value == "repeat":
        nav.say(nav.last_message or "Nothing to repeat.")
    return None


def apply_response(response, nav):
    """Apply a /api/voice/converse (or /api/voice/intent) response: speak/display it and run its UI-only device action."""
    if not response:
        nav.say("No answer from server.")
        return
    action = response.get("deviceAction") or {}
    kind = action.get("type")
    if kind == "switch_session":
        nav.step_session(1 if action.get("target") == "next" else -1)
    elif kind == "select_session":
        nav.select_key(action.get("key"))
    elif kind == "show_attention":
        nav.show_attention()
    elif kind == "mute":
        nav.set_muted(bool(action.get("on")), announce=False)
    elif kind == "focus":
        nav.set_focus(bool(action.get("on")), announce=False)
    elif kind == "stop_speech":
        nav.clear_message()
    elif kind == "confirm_action":
        # Only shows a confirm screen; nothing runs until the user presses A (ADR-017).
        nav.set_pending(action.get("actionId"), action.get("preview"))
    # Never act on anything else (agent control is not a device action).
    nav.say(response.get("speech") or "")
