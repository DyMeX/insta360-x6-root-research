# Agent context - Insta360 X6 root research

Context for an AI coding assistant continuing this work. Read [FINDINGS.md](FINDINGS.md)
for the full detail; this is the orientation.

## Goal and state

Get root / a shell on an Insta360 X6 (fw 1.3.59, activated retail unit). **Every remote
and software vector is closed** (factory UCD2 opcodes, `/upload_fw`, USB vendor control
transfers, SD-card boot hook, the 0.8.825 debug-port exploit, OpenX6's pre-activation
install). The only untested path is physical hardware access (UART/EDL on the Qualcomm
SoC), which this project does not pursue.

The open threads are listed at the end of FINDINGS.md. Do not re-run closed vectors hoping
for a different answer; if you test one, say why you expect a different result.

## The one rule that invalidates most "progress"

The UCD2 dispatcher answers **code 200 with an empty body to every unknown opcode** - and
to malformed requests. A 200/empty reply is therefore worthless as evidence that an opcode
is implemented. Only a concrete, specific payload (like the real identity data from
`GET_OPTIONS` with a field mask) or an observable change in camera behaviour counts.
`tools/factory_probe.py` includes a control group of nonexistent opcodes precisely so this
stays visible in every run.

## Tools

- `tools/ucd2.py` - UCD2 framing + the non-standard CRC-32 + Wi-Fi/USB transport + ECDH
  handshake. `python3 ucd2.py` self-tests the CRC; keep it green. No remote-control command
  catalogue lives here on purpose.
- `tools/factory_probe.py` - read-only factory-opcode prober with the control group.

## Safety rules

- Own hardware only. This is research on a camera you own.
- **Never** send destructive opcodes: `SHUTDOWN_CAMERA` (12351), `RESTORE_FACTORY_SETTINGS`
  (12361), and do not flash/downgrade firmware or switch A/B slots on a live unit.
- Do not upload or run factory scripts (`SCRIPT_*`) blindly - the format is unknown and the
  engine runs arbitrary code if present; wrong input risks a hang or a brick.
- Keep the research transport research-only: do not grow it into a remote-control library.

## How to contribute a result

Pick an open thread, test it on a real camera, record the exact bytes and the outcome
(including the control-group comparison), and update FINDINGS.md with an honest negative or
positive. Negative results are the point of this repo - write them down so the next person
does not repeat them.
