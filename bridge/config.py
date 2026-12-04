"""Settings for the wifidar bridge.

Every tunable number lives here, so behavior can be changed without
touching the logic in the other files.
"""

import os
from dotenv import load_dotenv

load_dotenv()  # reads .env into os.environ

# --- Serial connection to the ESP32 ---
# The ESP32-C3's built-in USB ignores the baud rate, but pyserial still
# needs a value. 115200 is the standard default.
SERIAL_BAUD = 115200
# USB vendor ID for Espressif chips. Used to find the ESP32's port automatically.
ESPRESSIF_USB_VID = 0x303A

# --- Foxglove connection ---
# Foxglove's default WebSocket port. The app connects to ws://localhost:<WS_PORT>
WS_PORT = 8765

# --- Privacy ---
# Your own networks, comma-separated. These show their real name; every
# other network gets a hashed ID. Set it in .env (copy .env.example) or
# in your shell, so your network name never ends up in git:
#     WIFIDAR_MY_NETWORKS=Home Wifi,wifidar-beacon
# iPhone names use a curly apostrophe (’), so copy the name exactly.
# Falls back to the fake ESP32's network name when it isn't set.
MY_NETWORKS = {
    name.strip()
    for name in os.environ.get("WIFIDAR_MY_NETWORKS", "YourWifiName").split(",")
    if name.strip()
}

# --- 3D radar ---
# RSSI range mapped to 0..1 strength. Stronger than STRONG or weaker
# than WEAK gets clamped to the ends.
RSSI_WEAK = -90
RSSI_STRONG = -35

# Radar geometry, in meters inside Foxglove's 3D panel
RADAR_MIN_DIST = 1.0   # where the strongest networks sit
RADAR_MAX_DIST = 6.0   # where the weakest networks sit
BAR_MAX_HEIGHT = 2.5   # height of a full-strength bar
BAR_WIDTH = 0.35

# 2.4 GHz Wi-Fi has channels 1 to 13; each gets one slice of the circle
CHANNELS = 13

# Seconds a bar survives without a fresh scan before Foxglove removes it.
# Should be a few times longer than one scan.
BAR_LIFETIME_SEC = 6

# --- Camera ---
CAMERA_TOPIC = "/camera/webcam"
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
# Frames per second actually published to Foxglove (the camera itself runs faster)
CAMERA_PUBLISH_FPS = 5
# JPEG quality from 1 (tiny, blocky) to 95 (big, sharp). 70 is a good balance.
CAMERA_JPEG_QUALITY = 70

# --- ESP32 screen twin ---
SCREEN_TOPIC = "/esp32/screen"

# --- Commands from Foxglove ---
# Topic the Signal Hunter panel publishes commands on
COMMAND_TOPIC = "/esp32/cmd"
