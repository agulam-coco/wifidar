# wifidar

**Wi-Fi as a robot sensor, with Foxglove as two-way mission control.**

An ESP32 with a round screen scans the Wi-Fi around it. A Python bridge streams every scan into [Foxglove](https://foxglove.dev) as a live 3D radar, plots, a camera feed, and a digital twin of the device's screen. A custom Foxglove panel, **Signal Hunter**, sends commands back down to the board, which turns its screen into a hot/cold finder for one network. Every session is recorded to MCAP so you can replay it later.

![Covering a phone hotspot with a metal tin: the board, the screen twin, the panel, and the plot all drop together](docs/images/tin-drop.gif)

[Watch the 45 second demo](https://youtu.be/UcQN6eCAio8)

*Tracking my phone's hotspot. Covering it with a metal tin drops the signal from about -25 dBm to -65, and the real screen (seen by the webcam, left), its twin (middle), Signal Hunter, and the plot all follow it down and back up.*

## What it does

- **3D radar** of every nearby network: the slice is the Wi-Fi channel, distance and height are signal strength
- **Two-way control:** click Track in Signal Hunter and the ESP32 switches to finder mode for that network
- **Screen twin:** the bridge redraws the ESP32's screen in Python, so Foxglove shows what the device shows without sending pixels
- **Camera feed** lined up on the same timeline, from a real webcam or a built-in fake test pattern
- **Recording and replay:** every session saves to MCAP, and Signal Hunter knows when it's in a replay
- **Privacy by default:** other people's networks are hashed to IDs like `net-3fa2c1`, and only networks you list show real names

## Try it without hardware (about 30 seconds)

You need Python 3.10+ and the [Foxglove desktop app](https://foxglove.dev/download). The bridge includes a fake ESP32, so no board is needed.

```bash
git clone https://github.com/agulam-coco/wifidar.git
cd wifidar
python3 -m venv .venv
source .venv/bin/activate
pip install -r bridge/requirements.txt
python bridge/bridge.py --fake --camera fake
```

Then in Foxglove: **Open connection → Foxglove WebSocket → `ws://localhost:8765`**.

Then import the layout: layout menu in the top bar → **Import from file** → `foxglove/wifidar-overview.json`. You'll get the radar, Signal Hunter, the Log, and a plot that fills in when you track a network.

![The overview layout running on the fake ESP32](docs/images/overview-fake.png)

Each run saves a recording to `recordings/`. Add `--no-record` to stream live only.

## Replay the demo (no setup at all)

`recordings/demo_walk.mcap` is a real session with the board: tracking my phone, covering it twice, and watching it recover.

1. Open it in Foxglove (drag the file into the app).
2. Import `foxglove/wifidar-demo.json` for the same view I used: the webcam, the screen twin, Signal Hunter, and the plot.
3. Drag the timeline. The camera, the screen twin, and the plot all move together.

## Add Signal Hunter (the custom panel)

The Track button lives in a Foxglove extension. You need Node 18+.

```bash
cd extension/signal-hunter
npm install
npm run local-install
```

Then **fully quit Foxglove (Cmd+Q) and reopen it**. Extensions only load at startup. Add the **Signal Hunter** panel, and with the fake ESP32 running, click **Track** on any network.

## Run it with the real board

**Hardware:** an ESP32-2424S012C (ESP32-C3 with a 1.28" round GC9A01 screen) and a USB-C cable that carries data. A webcam is optional.

**Flash the firmware** with [ESP-IDF](https://docs.espressif.com/projects/esp-idf/en/latest/esp32c3/get-started/) v6:

```bash
cd firmware/wifidar
idf.py set-target esp32c3
idf.py build flash
```

**Run the bridge.** It finds the board on its own by Espressif's USB vendor ID:

```bash
python bridge/bridge.py --camera webcam
```

Close `idf.py monitor` first if it's open (only one program can hold the port). If the wrong camera opens, try `--camera-index 1`.

**Show your own network's name:** copy `.env.example` to `.env` and set `WIFIDAR_MY_NETWORKS`. `.env` is gitignored, so your network name never ends up in the repo.

The C3 only hears 2.4 GHz. If you track a phone hotspot, put it on 2.4 GHz (on iPhone: **Personal Hotspot → Maximize Compatibility**).

## How it works

```
ESP32 (C, ESP-IDF)  --USB-->  bridge (Python)  --WebSocket-->  Foxglove
   scans, finder ring          privacy, radar,                  3D radar, plots,
   round screen                screen twin, MCAP                camera, Signal Hunter
        ^                                                            |
        +----------------- TRACK / STOP commands --------------------+
```

The ESP32 sends one line of JSON per scan over USB. The bridge hashes the hardware addresses, builds the radar, redraws the screen, and publishes everything with the Foxglove SDK. When you click Track, Signal Hunter publishes a command over the same WebSocket, and the bridge translates the private ID back into a real address right before writing `TRACK <bssid> <channel> <label>` to the board.

| Topic | Type | What it is |
|---|---|---|
| `/wifi/scan` | JSON | every network from the latest scan, strongest first |
| `/wifi/radar` | SceneUpdate | the 3D radar |
| `/tf` | FrameTransform | places "base" (you) in "world" |
| `/wifi/tracked` | JSON | live strength of the network being hunted |
| `/camera/webcam` | CompressedImage | webcam frames, real or fake |
| `/esp32/screen` | CompressedImage | digital twin of the ESP32's screen |
| `/esp32/cmd` | JSON | commands from Signal Hunter (received by the bridge) |
| `/esp32/cmd_log` | JSON | every command sent to the board, for replays |
| `/log` | Log | readable events for the Log panel |

## Project layout

| Folder | Contents |
|---|---|
| `firmware/` | ESP32 firmware (ESP-IDF, C) |
| `bridge/` | Python bridge between the ESP32 and Foxglove, plus the fake ESP32 |
| `extension/` | Signal Hunter, a custom Foxglove panel (TypeScript, React) |
| `foxglove/` | Foxglove layouts: `wifidar-overview.json` for live, `wifidar-demo.json` for the replay |
| `recordings/` | `demo_walk.mcap`, a sample recording |
| `tools/` | `privacy_check.py` (scan a recording for leaked addresses) and `trim_recording.py` (cut a recording to the interesting part) |
| `docs/` | devlog, write-up, and images |

## Read more

- **[Write-up](docs/writeup.md):** how the idea came about and what I learned
- **[Devlog](docs/devlog.md):** step-by-step notes, including everything that broke
- **[Friction log](docs/friction-log.md):** rough edges I hit building on Foxglove, with workarounds and suggestions

## License

MIT
