"""Trim an MCAP recording down to the part where something happens.

By default it keeps everything from a few seconds before the first command
(TRACK) to a few seconds after the last one (STOP), using /esp32/cmd_log
to find them. Pass --start/--end to pick the window yourself instead.

Usage:
    python tools/trim_recording.py bridge/wifidar_take.mcap recordings/demo_walk.mcap
    python tools/trim_recording.py in.mcap out.mcap --start 5 --end 50
"""

import argparse

from mcap.reader import make_reader
from mcap.writer import Writer

COMMAND_TOPIC = "/esp32/cmd_log"
NS_PER_SEC = 1_000_000_000


def find_window(path, pad_before, pad_after):
    """Return (start_ns, end_ns) around the first and last command, padded."""
    with open(path, "rb") as f:
        times = [
            message.log_time
            for _schema, channel, message in make_reader(f).iter_messages(topics=[COMMAND_TOPIC])
        ]
    if not times:
        raise SystemExit(f"No messages on {COMMAND_TOPIC}, so pass --start and --end yourself.")
    return times[0] - int(pad_before * NS_PER_SEC), times[-1] + int(pad_after * NS_PER_SEC)


def main():
    parser = argparse.ArgumentParser(description="Trim an MCAP recording.")
    parser.add_argument("src", help="recording to trim")
    parser.add_argument("dst", help="where to write the trimmed copy")
    parser.add_argument("--start", type=float, help="seconds from the start of the recording")
    parser.add_argument("--end", type=float, help="seconds from the start of the recording")
    parser.add_argument("--before", type=float, default=5, help="seconds kept before the first command")
    parser.add_argument("--after", type=float, default=3, help="seconds kept after the last command")
    args = parser.parse_args()

    with open(args.src, "rb") as f:
        stats = make_reader(f).get_summary().statistics
    first_ns, last_ns = stats.message_start_time, stats.message_end_time

    if args.start is None and args.end is None:
        start_ns, end_ns = find_window(args.src, args.before, args.after)
    else:
        start_ns = first_ns + int((args.start or 0) * NS_PER_SEC)
        end_ns = first_ns + int(args.end * NS_PER_SEC) if args.end is not None else last_ns

    with open(args.src, "rb") as f_in, open(args.dst, "wb") as f_out:
        reader = make_reader(f_in)
        writer = Writer(f_out)
        writer.start(profile=reader.get_header().profile, library="wifidar trim_recording")

        # IDs in the new file won't match the old one, so map old -> new
        schema_ids = {}
        channel_ids = {}
        kept = 0
        for schema, channel, message in reader.iter_messages(starting_at=start_ns, ending_at=end_ns):
            if schema is not None and schema.id not in schema_ids:
                schema_ids[schema.id] = writer.register_schema(
                    name=schema.name, encoding=schema.encoding, data=schema.data
                )
            if channel.id not in channel_ids:
                channel_ids[channel.id] = writer.register_channel(
                    topic=channel.topic,
                    message_encoding=channel.message_encoding,
                    schema_id=schema_ids.get(channel.schema_id, 0),
                    metadata=channel.metadata,
                )
            writer.add_message(
                channel_id=channel_ids[channel.id],
                log_time=message.log_time,
                publish_time=message.publish_time,
                sequence=message.sequence,
                data=message.data,
            )
            kept += 1
        writer.finish()  # writes the summary and index, like closing the bridge's recording

    print(
        f"Kept {kept} messages, {(end_ns - start_ns) / NS_PER_SEC:.1f} s "
        f"(of {(last_ns - first_ns) / NS_PER_SEC:.1f} s), from "
        f"{(start_ns - first_ns) / NS_PER_SEC:.1f} s to {(end_ns - first_ns) / NS_PER_SEC:.1f} s"
    )


if __name__ == "__main__":
    main()