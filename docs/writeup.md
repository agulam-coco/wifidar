---
title: "wifidar: Wi-Fi as a robot sensor"
status: v1 done, demo video coming
---

# wifidar

**Wi-Fi as a robot sensor, with Foxglove as two-way mission control.**

An ESP32 with a round screen scans the Wi-Fi around it. A Python bridge streams every scan into Foxglove as a live 3D radar, plots, a camera feed, and a copy of the device's screen. A custom Foxglove panel I wrote, Signal Hunter, sends commands back down to the board, which turns its screen into a hot/cold finder for one network. Everything gets recorded, so you can replay a session and scrub through it later.

![Covering my phone with a tin: the board, the screen twin, the panel, and the plot all drop together](images/step12-tin-drop.png)

This write-up covers how each idea actually came about, including the parts that broke. The step-by-step notes are in the [devlog](devlog.md).

---

## Where it started

I'd been looking into Foxglove, a tool robotics teams use to look at their robot's data. Camera feeds, lidar, GPS, motor readings, all lined up on one timeline so you can replay what happened and figure out why the robot did what it did.

I wanted to build something real on top of it. Not a tutorial, something that showed I actually understood how it works.

My first idea was pretty basic: an ESP32 sends its temperature to Foxglove and a custom panel shows it. Then I realized Foxglove's built-in Plot panel already does that. A custom panel that shows one number isn't really saying anything.

Next I looked at Foxglove's AI agent features, since I'd already built a physical approve/deny button for AI agents at a hackathon. But that needed a paid or academic plan, and I wanted something anyone could clone and run for free.

So the constraint was: free tools, hardware I already had, and something that actually uses Foxglove the way it's meant to be used.

## The idea

Robots see the world with sensors. One of the big ones is **lidar**, a spinning laser that measures how far away things are in every direction. Foxglove draws that in 3D so engineers can see what the robot saw.

I don't have a lidar. But I do have an ESP32 with a screen, and every ESP32 has a Wi-Fi radio that can hear every network nearby and measure how strong each one is.

So: **what if Wi-Fi was the sensor?**

Scan the networks, and Foxglove draws a live 3D radar of the Wi-Fi around you, the same way it would draw a robot's lidar.

Then the part I was most excited about: making it **two-way**. Most hobby projects only send data into a dashboard. Real robot tools also send commands back out. Click a network in Foxglove, and the ESP32's screen turns into a finder that fills up as you get closer to it.

I called it **wifidar**, Wi-Fi + lidar/radar.

## How it fits together

```
ESP32 (C, ESP-IDF)  --USB-->  bridge (Python)  --WebSocket-->  Foxglove
   scans, finder ring          privacy, radar,                  3D radar, plots,
   round screen                screen twin, MCAP                camera, Signal Hunter
        ^                                                            |
        +----------------- TRACK / STOP commands --------------------+
```

Three pieces, and each one only does its own job. The firmware scans and draws its screen. The bridge cleans up the data, hides other people's networks, and publishes everything. Foxglove shows it, and Signal Hunter sends commands back.

## Building without hardware first

The first thing I built wasn't for the ESP32 at all. It was a **fake ESP32** in Python.

The real ESP32 just sends lines of text over USB. So I wrote a fake one that sends the exact same lines, with signals that drift up and down like you're walking around. The bridge can't tell the difference.

That meant I could build and test the whole laptop side before touching hardware. When the real board was ready, none of the laptop side had to change. The real serial port has the same three methods as the fake (`readline`, `write`, `close`), so swapping them was one line. Anyone can still run the whole thing with `--fake` and no hardware.

## Thinking about privacy early

When I got data flowing into Foxglove, I realized something. A Wi-Fi scan picks up **everyone's** networks: my neighbors', random hotspots, all of it. And anything in Foxglove ends up in recordings and demo videos.

So the bridge hashes every network's hardware address into a short anonymous ID like `net-3fa2c1`, and only shows real names for networks I list as mine. Each network still gets a consistent ID so the radar works, but nothing identifying about anyone else leaves my laptop. Even the Track button only ever knows the hashed ID. The bridge translates it back to the real address at the last second, right before writing to the USB port.

Later I wrote a small tool that reads a whole recording and flags any raw hardware address or name that slipped through, so I could check the demo file before putting it in a public repo.

## A bug that taught me how live data works

At one point Foxglove's Log panel was just empty. The bridge sends a "connected" message the second it starts, which was before Foxglove had connected. Live viewers only get messages sent *after* they start listening, so that message was gone.

The fix was a listener that notices when someone starts watching the log and resends the last 20 events. Small bug, but it made the difference between live streaming and recording click for me.

## The radar

![The 3D radar](images/step4-radar.png)

Each scan turns into a 3D radar in Foxglove. I'm the blue sphere in the middle, and each network is a bar around me:

- the **slice** of the circle it sits in is its Wi-Fi channel, so you can see which channels are crowded
- **closer** means a stronger signal
- **taller and greener** also means stronger, while short and red means weak

Getting there meant learning how robots describe space. Every shape lives in a coordinate frame, and a transform says how frames relate. Mine are just "the room" and "me" for now, but the same idea scales up to a robot with dozens of sensors.

## Recording everything

The bridge records every session to an MCAP file, Foxglove's format for robot recordings. Open the file later and you get a timeline: drag it and every panel jumps to the same moment.

![Replaying the demo recording](images/step5-replay.png)

Along the way I found my log messages all claimed to be from **December 31, 1969**. Turns out an empty timestamp counts as zero, and zero in computer time is midnight on January 1, 1970 in UTC, which is 6 PM the night before in Central time.

## Adding a camera

![My Logitech C920](images/webcam-c920-lit.jpg)

This idea came from just looking around my desk. I had a Logitech webcam sitting there, and I started thinking about how real robots are set up. They don't only log numbers. They put cameras right next to the sensors, so when something weird shows up in the data, you can see what was actually happening.

Foxglove already lines up every topic by time. So with a camera, scrubbing through a recording shows the radar, the graphs, and what the camera saw, all from the same moment.

### Faking the camera

I wanted to test the camera the same way I tested the ESP32: with a fake first. My idea was a fixed, standard test image at a set size, where only a few things change each frame: a counter, a timestamp, and a dot moving slowly in a circle.

![The fake camera next to the radar](images/step6-fake-cam.png)

Because it's predictable, frame 120 always looks the same. If frames drop or lag, I'd see it right away instead of guessing.

Then I switched to the real webcam with one flag. The first thing I did was point it at my own laptop with Foxglove open, so the camera feed showed Foxglove showing the camera feed, forever. Fun, but for the real demo I aimed it straight down at the board instead.

## A digital twin of the screen

I also wanted Foxglove to show **what the ESP32's screen was showing** at each moment. My first plan was to stream the actual pixels. I did the math assuming a 115200 baud serial link and got about 10 seconds per frame, so I dropped it.

That math turned out to be wrong. The ESP32-C3's built-in USB ignores the baud rate and runs much faster. But the decision held up for better reasons: the display library only keeps 24 rows of the screen in memory at a time, so there's no full frame to send, and streaming pixels would fight the scan data for the same USB link.

So the bridge builds a **digital twin** instead. Everything the screen shows (the mode, the signal strength, the network name) is data the bridge already has, so it redraws the same screen in Python and publishes it. No extra traffic, it works with the fake ESP32 too, and it matches the real screen.

![Real screen next to the twin](images/step10c-screen-vs-twin.jpg)

## Signal Hunter: commands going the other way

Signal Hunter is a custom Foxglove panel I wrote in TypeScript and React. It lists every network, strongest first, with a Track button on each.

Clicking Track sends a message from Foxglove, over the WebSocket, to the bridge, which looks up the real address and writes `TRACK <address> <channel> <name>` to the ESP32. The board switches into finder mode, only listening on that one channel for that one access point, so it updates several times a second instead of every couple of seconds.

![Tracking card with a live plot](images/step9-tracking-card.png)

Two details I liked figuring out:
- When you open a recording, there's nothing live to send commands to. Foxglove doesn't even give the panel a way to publish, so the panel checks for that, grays out the buttons, and says "replay, tracking off."
- Every command also gets logged to its own topic, so a replay shows exactly when I clicked. That ended up mattering more than I expected (see the tools below).

## The real firmware

I wrote the firmware in C with ESP-IDF, Espressif's own framework, instead of Arduino. I'd used it on this exact board (an ESP32-C3 with a round GC9A01 screen) for a hackathon project, so I already knew the display pins and settings worked.

It's split into small files with one job each: one for USB, one for scanning, one for building JSON messages, one for reading commands, one for the screen. A few things I had to get right in C that Python never made me think about:
- **Never writing past the end of a buffer.** A crowded building can have so many networks that the scan message won't fit. The firmware checks space on every write and drops networks that don't fit, so the JSON always stays valid.
- **Network names are untrusted input.** They come from strangers' routers and can contain quotes or weird bytes, so they get escaped.
- **Two tasks, one shared thing.** Commands arrive on their own FreeRTOS task and get handed to the main loop through a queue, same pattern as the bridge, just in C. The screen library runs on its own task too, so every screen update takes a lock.

![The real board scanning](images/step11-esp32-scan.jpg)

## Making it real

Swapping the fake for the real board mostly just worked, which was the whole point of building the fake first. The bridge finds the board by Espressif's USB vendor ID, and keeps two serial control lines off, since on this chip they can reset it the moment the port opens.

![The real device tracking, next to its twin](images/step11-tracking-live.png)

## The demo, and the bug it found

I live in a dorm, so there's no home router to walk toward. I used my phone's hotspot as the target instead, which turned out better since I control it. For the demo, the webcam hangs over the desk looking down at the board, my phone sits face down next to it, and I cover the phone with a metal Uno tin.

![The demo setup](images/step12-demo-setup.jpg)

Covering the phone drops the signal from about -25 dBm to about -65, and the board's ring, the twin, the panel, and the plot all follow it down and back up.

The first time I tried it, the finder got stuck on "searching..." forever, even after I took the tin off. In the scan list afterward, my phone was there on **channel 1**, but I'd started tracking it on **channel 6**. Phone hotspots switch channels, and my finder only listened on the original one. It worked perfectly against the fake, because the fake never changes channels.

The fix: after every third miss in a row, the board sweeps every channel for the same network and follows it to wherever it moved. Every third miss, not every miss, because a full sweep takes about a second and a half, and the quick scans in between keep the ring updating while the phone is covered.

![Both covers and both recoveries](images/step12-drop-and-recover.png)

That's my favorite bug from the project, because it's the kind you only find by actually using the thing.

## Tools for recordings

Two small scripts came out of making the demo file:
- **A privacy checker** that reads every message in a recording and flags raw hardware addresses or names I tell it to look for. Its first run flagged my name in the camera feed, which was a false positive: compressed JPEG bytes are basically random, so a three-letter string shows up by chance. Now it skips images and I check those by eye.
- **A trimmer** that cuts a recording down to the part where something happens. It finds my Track and Stop clicks in the command log and keeps a few seconds on either side. The command log I added for replays turned out to be the bookmark the trimmer needed.

## What I learned

- **Fakes first.** The fake ESP32 and fake camera let me build almost everything before the hardware was ready, and they're still how anyone can try it without the board.
- **Live and recorded are different worlds.** Live viewers miss what happened before they connected. Recordings don't. A lot of small decisions came from that one idea.
- **Some bugs only exist on real hardware.** The channel hop never happened with the fake.
- **The data should hold the state.** When I replayed the demo, Signal Hunter showed the network list instead of the tracking card, because "I'm tracking" only lived in the panel's memory. The click is in the recording though, so the next fix is for the panel to rebuild its state from the command log during a replay.

## What's next

- Signal Hunter rebuilding its tracking state from the command log in replays
- A README that gets anyone running in 30 seconds with `--fake`, or replaying the demo with no hardware at all
- A short demo video

![Everything I used](images/step12-parts.jpg)
