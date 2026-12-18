# Copy to config.py (gitignored) and upload it to the K10 next to main.py.
WIFI_SSID = "your-ssid"
WIFI_PASSWORD = "your-password"

# Your Mac's LAN IP. The server must run with VIBEOS_HOST=0.0.0.0 (see apps/k10/README.md).
SERVER_HOST = "192.168.1.10"
SERVER_PORT = 7420

# Must equal VIBEOS_DEVICE_TOKEN in the repo's .env.
DEVICE_TOKEN = "paste-token-here"
DEVICE_ID = "k10-desk"

POLL_SECONDS = 3

# Push-to-talk (A+B tap): record VOICE_SECONDS of audio and send it to /api/voice/audio. Needs
# VIBEOS_STT_COMMAND on the Mac. Unverified on hardware (ADR-024).
VOICE = False
VOICE_SECONDS = 4

# The stock K10 has no touch panel. Set True only with your own touch_driver.py on the device
# (read() -> (x, y) or None). Touch starts locked; hold A+B for 1 s to unlock it.
TOUCH = False
