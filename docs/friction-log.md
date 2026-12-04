# Friction log

Notes from building wifidar on Foxglove: the places I got stuck, what I expected, what happened, and how I worked around it. Some of these might be me missing something in the docs. If so, that's useful to know too.

**Versions:** foxglove-sdk 0.31.0 (Python), Foxglove desktop v3.6.1 (macOS), @foxglove/extension 2.59.0.

---

## What worked really well

Before the rough edges, the parts that felt great:

- **One `foxglove.log()` call goes live *and* into the MCAP file.** Once I opened the recording, every message I was already logging got saved too, with zero changes to my code. That made recording basically free.
- **JSON channels with no schema.** I could publish a plain dict and plot nested fields right away with message paths like `/wifi/scan.networks[:]{mine==true}.rssi`.
- **Replays automatically disable publishing.** In a replay, `context.advertise` is just undefined, so my panel could gray out its buttons and say "replay, tracking off" with one check. That felt like a well-thought-out design.
- **The extension template.** `create-foxglove-extension` got me from nothing to a working React panel fast.

---

## 1. Unset `timestamp` fields default to 0, and it bit me twice

**What I did:** created messages without setting their `timestamp` field, first a `Log`, later a `FrameTransform`.

**What happened, the first time:** every line in the Log panel said Dec 31, 1969, 6:00 PM. The SDK's `log_time` was correct, but the Log panel shows the message's own `timestamp`, which had defaulted to 0 (the Unix epoch, shown in Central time).

**What happened, the second time:** my `FrameTransform` from `world` to `base` had the same problem. The 3D panel showed a red error on Transforms, *"Failed to process transform message on topic /tf: timestamp: Invalid input"*, but it still used the transform, and listed `base` with an **Age of 498987.0 hr** (about 57 years). The radar drew fine, so for a long time I assumed the error was about something else.

Same root cause, two different panels, two different symptoms, and neither said "timestamp wasn't set."

**Workaround:** `timestamp=Timestamp.now()` on every message I build.

**Suggestion:** default `timestamp` to the log time when it isn't set, or warn once in the SDK. In the app, an error like "timestamp is 0, did you forget to set it?" would have saved me a lot of guessing.

## 2. Live viewers miss everything sent before they subscribe

**What I did:** the bridge logs startup events ("camera started", "ESP32 connected") before the Foxglove app connects.

**What happened:** the Log panel was empty. Live viewers only get messages sent after they subscribe, which makes sense, but there's no built-in way to give a late joiner the latest state.

**Workaround:** a `ServerListener.on_subscribe` that notices a subscription to `/log` and resends the last 20 events. Since I couldn't find a way to send to just the new client, the resends go to every sink, including the MCAP file, so I label them `wifidar (resent)` to keep the recording honest.

**Suggestion:** a per-channel "latched" option (like ROS latched topics) that sends the last N messages to new subscribers only, or a way to send a message to one client without it going into recordings.

## 3. Python's `on_message_data` gives a channel ID, not the channel

**What I did:** Signal Hunter publishes commands on `/esp32/cmd`, and the bridge receives them in `ServerListener.on_message_data`.

**What happened:** in Python, the callback gets `client_channel_id: int`, not the topic. To know which topic a message belongs to, I had to keep my own `{channel_id: topic}` map, filled in `on_client_advertise` and cleaned up in `on_client_unadvertise`. The Rust SDK's version of the same callback gets the full `ClientChannel`.

**Workaround:** the map. It's about ten lines, but easy to get wrong (for example, forgetting to remove entries on unadvertise).

**Suggestion:** pass the `ClientChannel` (or at least its topic) in Python too, to match Rust.

## 4. The Plot draws a line straight across gaps in the data

**What I did:** when the ESP32 misses a network for one scan, the bridge leaves that reading out instead of sending a fake value.

**What happened:** the Plot connected the last point before the gap to the first point after it with a long diagonal line. In a demo where I cover a phone with a tin, that line looks like data that never existed.

**Workaround:** turned the line off for that series, so raw readings show as dots only. The only other line option is interpolation (Linear or Step), and neither breaks the line.

**Interesting detail:** the Plot docs say that with **Array index** expansion, missing indices already break the line instead of bridging the gap. So the behavior exists, just not for timestamp plots.

**Suggestion:** the same thing for timestamp plots: a "break line on gaps longer than N seconds" setting.

## 5. Exported layouts carry settings that don't apply to the panel

**What I noticed:** in my exported layout JSON, each **Image** panel includes 3D camera state and ROS publish topics (`/move_base_simple/goal`, `/clicked_point`, `/initialpose`), even though I never used those and the data isn't from ROS.

**Why it matters:** small, but the layout file is something I'm sharing in my repo, and it reads as noise to anyone who opens it.

**Suggestion:** only save settings the panel actually uses, or skip defaults in exports.

---

Thanks for building a tool that was this fun to build on. Most of the time I spent on wifidar went into my own project, not into fighting the tooling.
