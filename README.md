# Insta360 X6 root research

Notes and small tools from an attempt to get root / a shell on an **Insta360 X6**
(firmware **1.3.59**, a normal activated retail unit). Published so others can
continue testing without re-walking the dead ends.

**Short version: every remote/software vector is closed on 1.3.59.** The factory
command protocol, the firmware-upload endpoint, the USB vendor channel, the SD-card
boot hook, the old downgrade exploit, the OpenX6 install path - all tested, all
closed. The only path left is physical (UART/EDL on the Qualcomm SoC), which is out
of scope here. The full account, with the exact negative results, is in
**[FINDINGS.md](FINDINGS.md)**.

## Why publish dead ends

Three mature X6 projects already exist - `silverqsy/insta360-x6-research` (the
0.8.825 debug-port exploit), `OpenX6/OpenX6` (the pre-activation SD install), and
`schlarpc/insta360-link-firmware-re` (the sibling Link camera). None of them
documents what does **not** work on a current, activated 1.3.59 camera. This repo
fills that gap, so the next person starts from the frontier instead of from zero.

The single most useful finding: **the camera's UCD2 dispatcher returns `200` with an
empty body to every unknown opcode**, so a `200`/empty reply to a factory command
proves nothing. Any opcode-probing work has to account for that (see
[tools/factory_probe.py](tools/factory_probe.py)).

## Tools

- **[tools/ucd2.py](tools/ucd2.py)** - minimal UCD2 transport (framing, the
  non-standard CRC-32, ECDH handshake) over Wi-Fi/USB. `python3 ucd2.py` self-tests
  the CRC against a captured frame. Deliberately carries no remote-control command
  catalogue - this is a research transport, not a remote.
- **[tools/identity.py](tools/identity.py)** - the "hello camera" baseline: handshake and
  read the real serial / firmware / model via GET_OPTIONS. If this works, your transport and
  CRC are correct. Read-only.
- **[tools/factory_probe.py](tools/factory_probe.py)** - sends only read-only factory
  opcodes plus a control group of nonexistent opcodes, so you can see the 200/empty
  fallback for yourself. Never sends a destructive opcode, never uploads or runs a
  script.

```bash
python3 tools/ucd2.py                     # CRC self-test, no camera
# join your machine to the camera's Wi-Fi AP (192.168.42.1), then:
python3 tools/identity.py                 # confirm the transport works
python3 tools/factory_probe.py            # see the 200/empty fallback
```

## Scope and ethics

This is security research on the author's **own** camera. All findings are negative
(closed vectors); there is no working exploit here, and nothing that targets anyone
else's device. The tools only read and refuse destructive opcodes. If you reproduce
this, do it on hardware you own.

Not affiliated with Insta360 / Arashi Vision. MIT licensed. No warranty - firmware
work can brick a camera; you accept that risk.
