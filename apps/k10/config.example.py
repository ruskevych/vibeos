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

# Draw the robot face with rectangles (False = ASCII face only).
ROBOT = True
