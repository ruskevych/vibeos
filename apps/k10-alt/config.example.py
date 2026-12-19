WIFI_SSID = "your-ssid"
WIFI_PASSWORD = "your-password"
SERVER_HOST = "192.168.1.10"
SERVER_PORT = 7420
DEVICE_TOKEN = "paste-token-here"
DEVICE_ID = "k10-desk"

VOICE = False
RECORD_MAX_SECONDS = 30  # A+B records while both are held (ADR-033); this caps a stuck key.
VOICE_SECONDS = 4  # Fixed lengths, used only if the firmware lacks the mic parts ADR-033 needs.
PROMPT_SECONDS = 8
SHAKE = False
CHIME = False  # also copy the generated beacon.wav
