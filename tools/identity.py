"""Read the camera identity over UCD2 (Wi-Fi) - a known-good "hello camera" baseline.

This is the one request that returns real content on fw 1.3.59, so it is the sanity check
to run before any probing: if GET_OPTIONS with the identity field mask comes back with your
serial, firmware and model, the transport and CRC are correct and the camera is listening.

    # join your machine to the camera's Wi-Fi AP (192.168.42.1), then:
    python3 identity.py

Read-only. Does not authorize, change options, or send any factory/destructive opcode.
"""

from __future__ import annotations

import re

import ucd2

GET_OPTIONS = 0x08
# Field mask: request option fields 15 (serial), 30 (firmware version), 48 (model).
IDENTITY_MASK = b"\x08\x0f\x08\x1e\x08\x30"


def printable_runs(body: bytes, minimum: int = 4) -> list[str]:
    """Pull human-readable ASCII runs (firmware string, model name) out of the protobuf."""
    return [m.group().decode() for m in re.finditer(rb"[\x20-\x7e]{%d,}" % minimum, body)]


def main() -> None:
    link = ucd2.Ucd2Wifi()
    try:
        link.handshake()
        code, body = link.send(GET_OPTIONS, IDENTITY_MASK)
        print(f"code={code}  body={body.hex() or '(empty)'}")
        runs = printable_runs(body)
        if runs:
            print("readable fields:", ", ".join(runs))
        else:
            print("no readable identity - transport ok but mask returned nothing")
    finally:
        link.close()


if __name__ == "__main__":
    main()
