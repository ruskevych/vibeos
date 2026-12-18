# Run once on the K10 (Thonny: open and Run, do not save as main.py). Read-only: it imports
# modules and lists attributes but calls no hardware functions. Paste the output into
# docs/integrations/voice.md (BACKLOG VOS-022) to settle which speech APIs the firmware exposes.
import sys

print("implementation:", sys.implementation)
try:
    import os

    print("uname:", os.uname())
except Exception as e:  # noqa: BLE001 - diagnostic script
    print("uname: n/a", e)

print("\n--- help('modules') ---")
try:
    help("modules")
except Exception as e:  # noqa: BLE001
    print("help unavailable:", e)

KEYWORDS = ("asr", "tts", "speech", "voice", "wake", "mic", "speaker", "audio", "record", "recode")

for name in ("unihiker_k10", "k10_base"):
    print("\n--- dir(%s) ---" % name)
    try:
        mod = __import__(name)
    except ImportError as e:
        print("not importable:", e)
        continue
    attrs = dir(mod)
    print(attrs)
    for attr in attrs:
        if any(k in attr.lower() for k in KEYWORDS):
            try:
                print("  %s ->" % attr, dir(getattr(mod, attr)))
            except Exception as e:  # noqa: BLE001
                print("  %s -> error %s" % (attr, e))

print("\n--- standalone candidates ---")
for name in ("asr", "tts", "speech", "voice", "audio", "i2s_audio"):
    try:
        mod = __import__(name)
        print(name, "->", dir(mod))
    except ImportError:
        print(name, "-> not present")

try:
    from machine import I2S

    print("\nmachine.I2S available:", dir(I2S))
except ImportError:
    print("\nmachine.I2S not available")
