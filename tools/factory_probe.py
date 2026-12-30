"""Probe the Insta360 X6 for factory-mode command support over UCD2 (Wi-Fi port 6666).

Sends ONLY read-only factory opcodes plus a control opcode that does not exist in any
known protocol. The point of the control is the key finding of this research: on fw 1.3.59
the camera answers code=200 with an EMPTY body to *every* unknown opcode, so a 200/empty
reply to a real factory opcode is indistinguishable from "method not implemented". A
200/empty response therefore proves nothing. See FINDINGS.md.

    # join your machine to the camera's Wi-Fi AP first, then:
    python3 factory_probe.py

Safe by construction: it never sends a destructive opcode (SHUTDOWN_CAMERA 12351,
RESTORE_FACTORY_SETTINGS 12361), never uploads or runs a script, and only reads.
"""

from __future__ import annotations

import ucd2

# Read-only / zero-side-effect factory opcodes from the camera's UCD2 factory command range.
FACTORY_READONLY = {
    12369: "GET_FAC_MODE",
    12370: "RESET_ACTIVE_TIME",      # name reads write-ish; app treats it read-only, kept for completeness
    12371: "GET_BACKUP_INFO",
    12374: "EXPORT_LOG",
    12375: "GET_ADC_VALUE",
    12376: "GET_TEMPERATURE",
    12377: "GET_WAKEUPSRC",
    12324: "GET_AGEINGTEST_STATUS",
}

# Opcodes that exist in no defined protocol range - the control group.
CONTROL = {15000: "undefined-15000", 19999: "undefined-19999", 50000: "undefined-50000"}

# A real, implemented opcode as a positive reference (returns true identity data).
GET_OPTIONS = 0x08
IDENTITY_MASK = b"\x08\x0f\x08\x1e\x08\x30"  # fields 15 (serial), 30 (version), 48 (model)


def _show(label: str, code, body: bytes) -> None:
    print(f"  {label:<28} code={code} body={body.hex() or '(empty)'} len={len(body)}")


def main() -> None:
    link = ucd2.Ucd2Wifi()
    try:
        link.handshake()

        print("positive reference (should return real serial/version/model):")
        _show("GET_OPTIONS identity", *link.send(GET_OPTIONS, IDENTITY_MASK))

        print("\ncontrol group (opcodes that do not exist anywhere):")
        for op, name in CONTROL.items():
            _show(name, *link.send(op))

        print("\nread-only factory opcodes:")
        for op, name in FACTORY_READONLY.items():
            _show(f"{name} ({op})", *link.send(op))

        print(
            "\nIf the factory opcodes look identical to the control group (200 / empty),\n"
            "that is the documented result: the dispatcher has a universal unknown-method\n"
            "fallback, so these replies do NOT prove the factory channel is implemented."
        )
    finally:
        link.close()


if __name__ == "__main__":
    main()
