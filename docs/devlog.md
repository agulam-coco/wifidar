# wifidar devlog

Running notes while I build wifidar, an ESP32 that treats Wi-Fi like a robot sensor, with Foxglove as two-way mission control.

Each entry covers what I built, why, what broke, and what I learned. I update this right after each step so it stays honest.

---

## Step 1: Repo setup

Made the repo with a folder for every part of the project:

| Folder | What's in it |
|---|---|
| `firmware/` | code that runs on the ESP32 |
| `bridge/` | Python program that connects the ESP32 to Foxglove |
| `extension/` | Signal Hunter, my custom Foxglove panel |
| `foxglove/` | exported Foxglove layout |
| `recordings/` | a sample recording people can replay |
| `docs/` | this log and images |

The `.gitignore` skips anything generated or downloaded (venv, node_modules, build output) and every `.mcap` recording except one sample I'll ship on purpose.

Named it **wifidar**, Wi-Fi + lidar/radar, since the whole idea is using Wi-Fi the way a robot uses lidar.

---

## Step 2: Bridge skeleton + fake ESP32

Before touching any hardware, I built a fake ESP32 in Python.

It has the same `readline()`, `write()` and `close()` methods as a real serial port, and it sends the exact same JSON lines the real firmware will. So the bridge can't tell if it's talking to the real board or the fake one. Signals drift with a sine wave plus some random noise, so it feels like walking around a building.

The bridge just reads lines and prints a table for now.

**Learned:** building a mock first means I can build and test the whole laptop side without waiting on hardware. When the real board is ready, I swap one line.

---

## Step 3: Streaming to Foxglove

The bridge now runs a Foxglove WebSocket server and publishes:

- `/wifi/scan`: every network from the latest scan, strongest first
- `/log`: readable events for Foxglove's Log panel

Something that threw me at first: **the bridge is the server and Foxglove connects to it**, not the other way around.

**Privacy.** A Wi-Fi scan picks up everyone's networks, not just mine. Once data goes into Foxglove it ends up in recordings and demo videos, so I didn't want my neighbors' network names or hardware addresses in there. The bridge hashes every BSSID into a short ID like `net-3fa2c1` and only shows real names for networks I list as mine. Nothing identifying about anyone else leaves the bridge.

**Plotting.** Used Foxglove's message path filters to plot only my own network:

```
/wifi/scan.networks[:]{mine==true}.rssi
```

That reads as: go into `networks`, look at every item, keep the ones where `mine` is true, plot their `rssi`.

![Plot and raw messages](images/step3-plot.png)

**Bug: the Log panel was empty.** The bridge sends a hello message right when it starts, which is *before* Foxglove connects. Live viewers only get messages sent after they subscribe, so the hello was already gone.

**Fix:** a listener that notices when a Foxglove app subscribes to `/log` and resends the latest status. The SDK calls the listener on its own thread, so the listener only flips a flag (`threading.Event`) and the main loop does the actual logging.

**Learned:** live streaming and recording are different. Live viewers miss anything sent before they show up. A recording won't have that problem.

---

## Step 4: 3D radar

Each scan now turns into a 3D radar in Foxglove's 3D panel. I'm a blue sphere in the middle, and each network is a bar around me:

- **which slice** of the circle = its Wi-Fi channel (1 to 13), so I can see which channels are crowded
- **distance from me** = signal strength, strong is close
- **height and color** = signal strength again, tall and green is strong, short and red is weak

Faint rings mark -50, -70 and -90 dBm.

![3D radar](images/step4-radar.png)

All the 3D math lives in its own file, `scene.py`, so the bridge just calls `build_scene()` and publishes the result as a `SceneUpdate`. Each network's bar has the same ID every scan, so Foxglove replaces it instead of stacking a new one. Bars also have a lifetime, so if a network stops showing up, its bar disappears on its own.

Placing things on a circle is just `x = distance * cos(angle)` and `y = distance * sin(angle)`. Each network's spot inside its slice comes from a hash of its ID, so it stays in the same place between scans instead of jumping around.

Had to learn coordinate frames for this. Every shape says which frame it lives in. Mine are `world` (the room) and `base` (me), plus a transform saying where `base` sits in `world`. Right now it's fixed at the center, but later the transform could actually rotate when I turn the board.

![Full layout with radar, log, plot, and raw messages](images/step4-layout.png)

---

## Step 5: Recording + replay

The bridge now records every session to an MCAP file in `recordings/`, named with the date and time so nothing gets overwritten. Once the file is open, every `foxglove.log()` call goes live to Foxglove *and* into the file, so I didn't have to change any of my logging code.

Opening the file in Foxglove gives me a timeline. Dragging the scrubber moves the radar, the plot, and the raw messages to the same moment together. That's the part that makes the webcam idea work.

**Bug: logs from 1969.** The Log panel was showing every message at Dec 31, 1969, 6:00 PM. Foxglove's Log message has its own timestamp field and I never set it, so it defaulted to 0. Time 0 is the Unix epoch, midnight Jan 1, 1970 UTC, which is 6 PM Dec 31 in Central time. Fixed it by setting `timestamp=Timestamp.now()`.

**Bug: the bridge closed right away.** When I rewrote `main()`, the last two lines of the file got cut off:

```python
if __name__ == "__main__":
    main()
```

So Python defined `main()` but never called it, and the program just ended. Easy fix, but it taught me what that block actually does.

**Learned:** the MCAP index gets written when the file closes. If the program gets killed without closing it, the file can come out broken. That's why the close is in `finally`, and why I always stop with Ctrl+C.

![Replaying the demo recording, timeline at the bottom](images/step5-replay.png)

(That screenshot is from the end of the project, replaying the demo from
Step 12. The tab says `demo_walk.mcap` and Signal Hunter says "replay,
tracking off.")

---

## Step 6: Camera

Added a camera topic, `/camera/webcam`, so recordings show what the camera saw at every moment next to the radar. Same pattern as the ESP32: a fake source and a real one with the same `read()` and `close()` methods, so the rest of the code can't tell them apart.

**Fake webcam.** This was the idea I wanted to test: a fixed standard image where only a few things change each frame. The grid, color bars, and circle get drawn once. Every frame just copies that and adds a dot moving around the circle, a frame counter, and a time label.

Everything is based on the frame number, not the clock, so frame 120 always looks exactly the same. When I step through a replay, the counter should go up by about 6 each time (30 camera frames per second, 5 published). If it jumps more than that, frames got dropped.

![Fake webcam next to the radar](images/step6-fake-cam.png)

**Real camera.** Swapping to my Logitech C920 is one flag: `--camera webcam`. macOS asked for camera permission the first time. I pointed it at my laptop while Foxglove was open, so the feed shows Foxglove showing the feed, over and over.

![C920 feed next to the radar](images/step6-webcam.png)

![Logitech C920](images/webcam-c920-lit.jpg)

**Threads.** The main loop spends most of its time waiting on the ESP32, so the camera runs on its own thread. It reads every frame from the camera but only publishes 5 per second. Reading frames I throw away sounds wasteful, but webcams buffer frames, and if you read slower than the camera produces, you get old frames and the video lags behind.

Also learned not to name a thread attribute `_stop`, because `threading.Thread` already has an internal method with that name. Overwriting it breaks `join()`.

**JPEG.** A raw 640x480 frame is about 920 KB. As a JPEG it's around 20 to 60 KB. At 5 frames a second, that keeps recordings small enough to actually share.

**Shutdown order.** The camera thread stops *before* the recording closes. Otherwise it could try to write a frame into a file that's already closed.

**Bug: missing startup logs.** Only one startup line showed up in the Log panel. My Step 3 fix only remembered the *latest* status, so "Camera started" got replaced by "ESP32 connected" before Foxglove connected. Some startup lines were also plain `print()` calls that never went to Foxglove at all.

Fixed it with a `deque` that keeps the last 20 events. When a viewer subscribes to `/log`, the bridge resends all of them with their original timestamps. Resent copies are labeled `wifidar (resent)` because they also end up in the recording. I tested whether the SDK could send a message to just one viewer and skip the recording, and it couldn't, so labeling them was the honest option.

![Resent startup logs](images/step6-resent-logs.png)

Also switched to logging just the recording's file name instead of the full path, so my home folder doesn't end up in recordings I share.

---

## Step 7: ESP32 screen twin

Added `/esp32/screen`, an image of what the ESP32's screen is showing at
each moment. My first idea was to send the real display buffer, but at
115200 baud that's about 10 seconds per frame. Everything the screen
shows (mode, network count, dBm, label) is data the bridge already has,
so the bridge redraws the screen itself in Python. That's a digital twin:
a software copy kept in sync with the real thing, with zero extra serial
traffic. It works with the fake ESP32 too.

![Fake cam, screen twin, and radar side by side](images/step7-screen-twin.png)

`screen.py` mirrors the firmware's two screens:

| Scan mode | Track mode |
|---|---|
| ![Scan screen](images/step7-scan-preview.png) | ![Finder screen](images/step7-finder-preview.png) |

The scan screen shows radar rings and how many networks are around. The
finder screen has a ring that fills up and goes from red to green as I
get closer to the network I'm hunting. The rule for a digital twin is that
it has to change whenever the real thing changes, so the file says that
right at the top.

**Smooth edges.** Pillow draws jagged circles, so I draw everything at
3x size and shrink it down. Shrinking blends the jagged pixels into
smooth edges. This is called supersampling.

**Angles.** The firmware's arc angles start at the bottom of the circle,
but Pillow's start on the right. Both go clockwise, so converting is just
adding 90 degrees.

**PNG, not JPEG.** JPEG is great for camera photos, but it makes sharp
text and flat colors blotchy. The screen is all text and flat colors, so
PNG keeps it crisp, and each frame is only about 17 to 21 KB.

**Labels.** Tracking messages from the ESP32 only carry a BSSID, not a
name. The bridge already sees names during scans, so it keeps a lookup
table from ID to label. That's how the finder screen knows to say
"YourWifiName" instead of a hash. `/wifi/tracked` now includes the label
too, for the Signal Hunter panel.

**Testing it alone.** Running `python screen.py` by itself saves sample
images of both screens, so I can tweak the look without starting the
whole bridge. The finder screen can't show up live until the Track
button exists, so that's where the preview above came from.

Now a replay shows the radar, the camera, the plots, and what the ESP32's
screen was showing, all on the same timeline.

**Correction (found in Step 11).** My "10 seconds per frame" math assumed
115200 baud, but the C3's built-in USB ignores the baud rate and runs much
faster. The twin still wins, for better reasons: LVGL only keeps 24 rows of
the screen in memory at a time (`buffer_size` in `display.c`), so there's
no full frame to send, and streaming pixels would compete with scan
messages on the same USB link. The twin also works with the fake ESP32,
which pixel streaming never could.

---

## Step 8: Signal Hunter panel

Built my own Foxglove panel, Signal Hunter, as an extension in TypeScript
and React. For now it reads `/wifi/scan` and shows every network as a
row, strongest first, with a strength bar. My own network is in bold.
Next step, each row gets a Track button.

![Signal Hunter panel](images/step8-signal-hunter.png)

**How a panel gets data.** The panel subscribes to a topic, Foxglove
calls its `onRender()` function whenever new messages arrive, the panel
saves the newest scan in React state, and React redraws. Then the panel
calls `done()` to tell Foxglove it's ready for more. If you forget
`done()`, the panel freezes after the first update.

**Types as a contract.** The panel declares exactly what a scan message
looks like (`id`, `label`, `rssi`, `ch`, `open`, `mine`). That's the
contract between the Python bridge and the TypeScript panel. If I rename
a field in the bridge and update the type here, TypeScript points at
every line that needs to change. Python alone would never warn me.

**Consistent colors.** The panel uses the same strength math and the
same red, yellow, green colors as the 3D radar and the ESP32 screen
twin, so all three agree on what "strong" looks like.

![Signal Hunter next to the radar](images/step8-panel-with-radar.png)

Because the panel just subscribes to a topic like Foxglove's built-in
panels do, it works on recordings too. Opening an old MCAP file replays
the list along with everything else.

**Small gotcha:** Foxglove only loads extensions when it starts, so
after every `npm run local-install` I have to fully quit (Cmd+Q) and
reopen it.

---

## Step 9: Two-way commands

This is the part that makes wifidar more than a dashboard. Data flows
*into* Foxglove, and now commands flow back *out* to the hardware.

Every network in Signal Hunter has a Track button. Clicking it sends a
command from Foxglove, through the bridge, down to the ESP32, which
switches into finder mode for that network. The screen twin switches to
the finder ring, and the panel turns into a live readout.

![Tracking card with live plot](images/step9-tracking-card.png)

**The path of one click:**

1. Signal Hunter publishes `{"action": "track", "id": "net-067b9c"}`
   on `/esp32/cmd`
2. It goes over the WebSocket to the bridge
3. The SDK hands it to my listener on its own thread, which drops it
   in a queue
4. The main loop picks it up, looks up the real BSSID and channel, and
   writes `TRACK <bssid> <channel> <label>` to the ESP32

**Advertise, then publish.** Before a panel can send anything, it has
to advertise the topic. The bridge gets a numeric channel ID for it,
and every message after that only carries the ID. So the bridge keeps
a small table from channel ID to topic, and ignores anything that isn't
a command, so a stray message can't move the hardware.

**Privacy still holds.** The panel only ever knows private IDs like
`net-067b9c`. The real BSSID never leaves the bridge. It translates the
ID at the very last moment, right before writing to the serial port.

**Commands as a type.** In TypeScript, a command is either
`{action: "track", id}` or `{action: "stop"}`. That's a union type, so
the compiler won't let me send a track command without an ID or
misspell "stop."

**Replays can't send commands.** When I open a recording, Foxglove
doesn't give the panel an `advertise` function at all, since there's
nothing live to talk to. The panel checks for that, grays out the Track
buttons, and says "replay, tracking off." Every command also gets
logged to `/esp32/cmd_log`, so a replay shows exactly when I clicked.

**Raw vs. smoothed.** Plotting `/wifi/tracked.raw_rssi` next to
`/wifi/tracked.rssi` shows what the smoothing does. Raw Wi-Fi readings
jump a few dBm every reading. The smoothed line follows the trend
without the noise, just a little behind.

![Raw vs smoothed signal](images/step9-raw-vs-smoothed.png)

**Plot gotcha.** When there's a gap with no tracking data (like when I
stopped and started tracking again), the Plot panel draws a straight
line across it. That line isn't real data, it's just connecting the
dots, so I have to watch for it when reading plots.

![Gap in tracking data](images/step9-tracking-gap.png)

---

## Step 10A: Real firmware, real scans

Moved from the fake to the real ESP32. I went with ESP-IDF (Espressif's
own framework) instead of Arduino. It's what Watch My Tokens used, so I
already knew it works on this board (ESP32-2424S012C: ESP32-C3 with a
round GC9A01 screen), and it gives real control over FreeRTOS tasks and
the Wi-Fi driver.

Started from IDF's Wi-Fi scan example and split it into modules with
one job each, same as the bridge:

| File | Job |
|---|---|
| `usb_link.c` | the only file that touches the USB driver |
| `scanner.c` | starts Wi-Fi and runs scans |
| `protocol.c` | builds the JSON messages |
| `main.c` | ties it together |

The output matches the fake ESP32's format exactly, so the bridge
shouldn't be able to tell the difference:

![Real scan messages from the ESP32, names hidden](images/step10a-scan-json.png)

**One message, one write.** IDF's own log lines go out the same USB
port. If a scan message went out in pieces, a log line could land in
the middle and break the JSON. So each message gets built completely
in a buffer first and sent in a single write.

**Not overflowing the buffer.** In C, writing past the end of an array
silently corrupts memory. Every write into the message buffer checks
how much space is left. If a crowded building has so many networks
that the message would overflow, the firmware undoes the last network
and leaves the rest out, so the JSON always stays valid.

**Escaping names.** Network names come from strangers' routers and can
contain anything, including quotes that would break JSON. The firmware
escapes quotes and backslashes, and writes anything unusual as
`\u00XX` codes.

**MINIMAL_BUILD.** The IDF template trims the build to only the
components `main` lists. So every component I use (Wi-Fi, NVS, the
USB driver, the timer) has to be listed in `CMakeLists.txt`.

**Settings in menuconfig.** The max number of networks per scan is a
Kconfig setting, so it shows up in `idf.py menuconfig` under a
"wifidar" menu instead of being hardcoded.

First real data: every network around my desk was on channel 6, so
they'll all land in the same slice of the radar.

---

## Step 10B: Commands and finder mode

The firmware now listens for `TRACK` and `STOP` from the laptop, the
other half of the Track button from Step 9.

It's the same design as the bridge, just in C:

| Bridge (Python) | Firmware (C) |
|---|---|
| SDK thread receives commands | a FreeRTOS task reads bytes from USB |
| `queue.Queue` between threads | a FreeRTOS queue between tasks |
| main loop picks up commands | `app_main`'s loop picks up commands |

The main loop spends seconds inside blocking scans, so it can't also
be listening. A separate task is always reading, and it hands finished
commands to the main loop through a queue.

**Parsing untrusted input.** Anything coming over a wire can be
garbled. The parser checks every hex digit, colon, and channel number,
and rejects anything malformed instead of trusting it. I wrote the
BSSID parser by hand instead of using `sscanf`, since what `sscanf`
supports depends on which C library IDF builds with.

**Finder mode is fast.** A full scan of all 13 channels takes a couple
of seconds. In finder mode, the firmware already knows the BSSID and
channel, so it tells the Wi-Fi driver to only listen on that channel
and only report that one access point. That turns one update every 2
seconds into several per second.

Smoothing works the same as in the fake: `0.7 * old + 0.3 * new`. Using
`float` instead of `double` matters here, since the C3 has no hardware
for `double` math.

---

## Step 10C: The round screen

The real screen now shows the same two screens as the twin: radar rings
with the network count, and the finder ring. I reused the display setup
from Watch My Tokens (GC9A01 over SPI, drawn with LVGL 9), since I
already knew those pins and settings work on this board.

![Real screen next to the screen twin](images/step10c-screen-vs-twin.jpg)

![The board scanning on its own next to Foxglove](images/step10c-board-and-foxglove.jpg)

(In that photo the laptop is running the fake ESP32, so the two counts
matching is a coincidence. The board was just powered over USB, scanning
my home network on its own. Same screens, two different sources of data.)

**The LVGL lock.** LVGL redraws the screen on its own FreeRTOS task. If
my code changed a label while LVGL was halfway through drawing it, I'd
get glitches. So every change is wrapped in `lvgl_port_lock()` and
`lvgl_port_unlock()`. Same idea as the queue: two tasks, one shared
thing, so they take turns.

**Build once, then show or hide.** Both screens get built at startup as
two containers, and switching modes just hides one and shows the other.
Creating and deleting objects over and over wastes memory on a chip
this small.

**Angles lined up for free.** LVGL measures angles from 3 o'clock going
clockwise, same as Pillow in the screen twin. So the twin's arc maps
straight across: rotate to 120 degrees, sweep 300, and the gap lands at
the bottom on both.

The screen and the laptop get the same data at the same moment: right
after each scan, the message goes out over USB and the display updates.
That's why the bridge can redraw the screen without the ESP32 ever
sending pixels.

---

---

## Step 11: Talking to the real ESP32

Swapped the fake ESP32 for the real one. The bridge finds the board on
its own, opens the USB port, and reads the same JSON lines the fake was
sending. Track and Stop in Signal Hunter go all the way down to the
device, and the finder ring shows up on the round screen.

![The real board scanning](images/step11-esp32-scan.jpg)

**Finding the board.** `esp32_serial.py` looks for a USB device with
Espressif's vendor ID (`0x303A`), so I never type `/dev/cu.usbmodem...`.
If it finds nothing, it lists every port it does see.

**Same interface, again.** `SerialESP32` has the same `readline()`,
`write()` and `close()` as `FakeESP32`, so nothing else in the bridge
changed. This is the payoff of building the fake first in Step 2.

**DTR and RTS.** On the C3's built-in USB, those two serial signals
control reset and boot mode. Leaving them on can reset the chip the
moment the port opens, so they're set off before opening.

**Half lines.** A serial read can return half a message, so the bridge
buffers bytes until it sees a newline, with a size cap so garbage can't
grow forever.

**What went wrong**
- The Mac couldn't see the board through my USB hub at first. The
  scan count was on the screen, so it had power, but no
  `/dev/cu.usbmodem` showed up. Power isn't data.
- Review caught that `open_device()` ran before the `try` block. If the
  board was unplugged, the bridge quit without closing the MCAP and left
  a broken recording. Everything that can fail now lives inside `try`, so
  `finally` always cleans up. When I actually hit that case, cleanup
  crashed on `device.close()` with `device` still `None`, so that's
  guarded too.
- Leftovers from the original Arduino plan: README said Arduino, and the
  template's `scan.c` was still in `main/`. Cleaned out.

Steps 3 through 10 were all tested against fakes. This is the first time
the whole loop is real: radio → firmware → USB → bridge → Foxglove →
panel → bridge → USB → firmware → screen.

![Real device tracking, next to the twin](images/step11-tracking-live.png)

---

## Step 12: Recording the demo (and the bug it found)

I'm in a dorm, so there's no home router to track. I used my phone's
hotspot as the beacon instead, which turned out better: I control it,
and I can move it. Overhead webcam on the ESP32, phone face down next to
it, and a metal Uno tin to block the signal. Covering the phone drops it
from about -25 dBm to about -65, and the finder ring, the twin, and the
Plot all follow it down and back up.

![Demo setup](images/step12-demo-setup.jpg)

**2.4 GHz only.** The C3's radio can't hear 5 GHz at all, so half the
campus access points don't exist to it. On the iPhone I had to turn on
Maximize Compatibility to put the hotspot on 2.4 GHz.

**Tracked the wrong network, twice.** Campus APs at -66 dBm looked fine
until I realized a phone a few centimeters away should read around -25.
The giveaway was it showing a hash instead of my name.

**The real bug.** After I put the phone in the tin, the finder said
"searching..." forever, even after I took it out. In the scan list
afterward, the phone was there on **channel 1**, but I'd started tracking
it on **channel 6**. Phone hotspots switch channels, and finder mode
only listened on the original one.

Fix: on every 3rd miss in a row, sweep all channels (channel 0 in
`wifi_scan_config_t`) for the same BSSID and follow it to its new
channel. Every 3rd miss, not every miss, because a full sweep takes
about 1.5 s, and the quick one-channel scans in between keep the ring
updating while the phone is covered. Everything worked against the fake;
this only shows up with real radios.

![Signal dropping and recovering](images/step12-tin-drop.png)

![Both covers, both recoveries](images/step12-drop-and-recover.png)

**Two tools for recordings**, in `tools/`:
- `privacy_check.py` reads every message in an MCAP file and flags raw
  MAC addresses or any text I tell it to look for. Its first run flagged
  my name in `/camera/webcam`, which was a false positive: compressed
  JPEG bytes are basically random, so a three-letter string shows up by
  chance. It skips image topics now, and I check frames by eye instead.
- `trim_recording.py` cuts a recording down to the part where something
  happens. It finds my Track and Stop clicks in `/esp32/cmd_log` and keeps
  a few seconds on either side. The command log I added in Step 9 for
  replays ended up being the bookmark the trimmer needed.

**Plot gaps, the honest way.** When the ESP32 misses the network for one
scan, the raw reading used to drop to -100 and looked like a fake cliff.
Now the bridge leaves `raw_rssi` out on a miss, so the Plot only shows
real readings.

**Small stuff.** `.env` files aren't Python, so a list in brackets
silently doesn't load. And iPhone names use a curly apostrophe (`’`), not
the straight one I typed, so the names never matched.

**The 1969 bug, again.** The 3D panel had a red error on Transforms
the whole project, and I assumed it was about my camera frames. It
said *"Failed to process transform message on topic /tf: timestamp:
Invalid input,"* and listed `base` with an age of 498987 hours (about
57 years). Same mistake as the Log messages back in Step 5: I never set
`timestamp` on the `FrameTransform`, so it defaulted to 0, which is
1970. One line, `timestamp=Timestamp.now()`, and the error was gone.
The radar had been drawing fine the whole time, which is why I never
looked closely. (I also checked the camera frames afterward: no errors
there, so they were never the problem.)

**Something replay showed me.** When I played `demo_walk.mcap` back,
Signal Hunter showed the network list the whole time instead of the
tracking card. The panel only knows it's tracking because I clicked
Track, and that click lives in React state, not in the recording. The
click *is* in the recording though, on `/esp32/cmd_log`. So the fix is
for the panel to also watch `/esp32/cmd_log` and rebuild the tracking
state from it during a replay. Haven't done it yet, but it's a good
example of the difference between "state in my UI" and "state in the
data."

![Everything I used: C920 webcam, the Uno tin, the ESP32, a USB hub](images/step12-parts.jpg)

---

## Design note: adding a camera

![Logitech C920 webcam](images/webcam-c920.jpg)

While testing Step 3, I had a Logitech C920 webcam sitting next to me and started thinking about what real robots do. They don't just log sensor numbers. They put cameras right next to the sensors, so when something weird shows up in the data, you can see what the robot actually saw at that moment.

Foxglove already lines up every topic by timestamp, so if I add a camera topic, scrubbing through a recording would show the radar, the plots, and the camera frame all from the same instant. No extra syncing on my end.

| Topic | What it is |
|---|---|
| `/camera/webcam` | frames from the C920, compressed to JPEG (built in Step 6) |
| `/esp32/screen` | an image of what the ESP32's screen was showing (Step 7) |

**Fake webcam.** Same idea as the fake ESP32: a `FakeWebcam` with the same interface as the real camera, so I can test the whole pipeline without the camera plugged in. The fake feed is a fixed standard image at a set size where only a few things change each frame. Since it's deterministic, if something's off (dropped frames, lag, wrong timing) I'll see it right away. It lets me test what a real camera setup would be like before the real camera is involved.

**The ESP32 screen.** My first idea was to send the actual display buffer from the ESP32. Then I did the math:

- 240 x 240 pixels x 2 bytes = about **115 KB per frame**
- over serial at 115200 baud, that's about 11.5 KB per second
- so roughly **10 seconds per frame**

Way too slow. And the display library draws straight to the screen without keeping a copy in memory anyway. (The baud math turned out to be wrong, see the correction in Step 7, but the twin was still the right call.)

Better plan: a **digital twin**. Everything the screen shows (mode, network count, dBm, percent, label) is data the bridge already has. So the bridge can redraw the same screen in Python and publish it. No extra serial traffic, it works with the fake ESP32, and it always matches the real screen. Streaming the real framebuffer could be a stretch goal later.

**Privacy:** if I record walks with the webcam, I'll catch other people. I'll keep the camera pointed at my hand and the ESP32, or blur faces, before anything goes in the repo.

---

## Roadmap

| # | Step | Status |
|---|---|---|
| 1 | Repo setup | done |
| 2 | Bridge skeleton + fake ESP32 | done |
| 3 | Streaming to Foxglove | done |
| 4 | 3D radar | done |
| 5 | Recording + replay (MCAP) | done |
| 6 | Camera: fake webcam, then the real C920 | done |
| 7 | ESP32 screen twin | done |
| 8 | Signal Hunter panel | done |
| 9 | Two-way commands | done |
| 10 | Firmware on the real ESP32 | done |
| 11 | Swap in real hardware | done |
| 12 | Demo recording + channel hop fix | done |
| 13 | README, demo video, write-up | next |
| | Signal Hunter rebuilds tracking state from `/esp32/cmd_log` in replays | idea |
| | Auto-tagged moments (finding interesting moments in a recording automatically) | cut for now, maybe later |
