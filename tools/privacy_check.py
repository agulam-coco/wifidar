"""Scan an MCAP recording for anything that shouldn't be public.

Flags raw MAC addresses (real BSSIDs) and any text passed with --forbid,
such as your real network name. Run this before committing a recording.

Usage:
    python tools/privacy_check.py recordings/demo_walk.mcap --forbid "Agu"
"""

import argparse
import re
import sys

from mcap.reader import make_reader

# Matches aa:bb:cc:dd:ee:ff or aa-bb-cc-dd-ee-ff, any case.
# Hashed IDs (net-xxxxxx) don't match, which is the point.
MAC_PATTERN = re.compile(rb"(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}")

# Image payloads are compressed binary, so short text matches there are
# random coincidences. Text in a picture is pixels, not bytes, so these
# need a visual check instead (watch the replay).
IMAGE_SCHEMAS = {"foxglove.CompressedImage", "foxglove.RawImage"}


def main():
    parser = argparse.ArgumentParser(description="Check an MCAP file for private data.")
    parser.add_argument("path", help="MCAP file to scan")
    parser.add_argument(
        "--forbid",
        action="append",
        default=[],
        help="text that must not appear (repeat for more than one)",
    )
    args = parser.parse_args()

    forbidden = [text.encode() for text in args.forbid]
    problems = {}  # topic -> set of offending strings

    with open(args.path, "rb") as f:
        # iter_messages handles decompression, so this sees the real bytes
        for schema, channel, message in make_reader(f).iter_messages():
            if schema is not None and schema.name in IMAGE_SCHEMAS:
                continue
            hits = set(MAC_PATTERN.findall(message.data))
            hits.update(text for text in forbidden if text in message.data)
            if hits:
                problems.setdefault(channel.topic, set()).update(hits)

    if not problems:
        print("Clean: no MAC addresses or forbidden text found.")
        return

    for topic, hits in problems.items():
        # Show only the first few characters so the check doesn't leak them itself
        shown = ", ".join(sorted(hit.decode(errors="replace")[:8] + "..." for hit in hits))
        print(f"{topic}: {shown}")
    sys.exit(1)  # nonzero exit, so this could run in CI later


if __name__ == "__main__":
    main()