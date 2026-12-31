# Insta360 X6 root research - what has been tried, and what is still open

Firmware under test: **1.3.59** (the current consumer release as of late 2026), on a
normal, already-activated retail camera. Every finding below is from direct testing on a
real X6 or from reading public material. The short version: **no remote/software path to
root works on 1.3.59** - every documented vector is closed. The only untested path is
physical hardware access, which is out of scope here.

This is a companion to `silverqsy/insta360-x6-research` and `OpenX6/OpenX6`: it records
the dead ends so others do not repeat them, and points at the few genuinely open threads.

SoC: Qualcomm, 4 nm, 8 cores (launch reviews). A/B slot layout confirmed from OpenX6's
`platform.json` partition labels (`abl_a/b`, `aop_a/b`, `cpucp_a/b`). The exact model
(QCS/SM/...) is **not** publicly identified; FCC ID `2AWWH-CINSABXA` (grantee Arashi Vision)
has internal photos/schematics as images, but the page text names no chipset model.

## 1. Firmware file (`.bin`) - encrypted, no offline path

- The firmware is an `MWFI` container (same family as ONE X/X2/X3/X4/X5), ASCII version
  string at offset `0x18`.
- The `.bin` from the app/CDN is **personalised per download**: two downloads of the same
  version share the first ~4 KB but differ by SHA256 further in. Content past the header is
  encrypted.
- Entropy profile: header `0x0-0x1000` is partly readable; from `~0x1500` to the end of
  real data (~186 MB of a ~1.7 GB file) entropy is ~7.997/8.0 (pure ciphertext, no gzip/
  squashfs/UBI/Ambarella signatures); the rest of the file is zero padding.
- A 25×16-byte table at `0x1000` is not a readable partition table - entries past #5 are
  randomised (per-entry HMAC/nonce, not plain values).
- **Conclusion:** no offline modification without the key, which lives only in the camera's
  secure hardware (§2).

## 2. Firmware stays encrypted end to end

There is no host-side decryption step to hook. The firmware upload sends the **same
still-encrypted `.bin`** that came from the CDN straight to the camera's `/upload_fw`
endpoint (§5); the camera decrypts internally, in secure hardware. Capturing the upload or
instrumenting any companion software yields only ciphertext - consistent with the maximal
entropy in §1. This closes the "decrypt the firmware offline, modify it, reflash" idea at
the root: the key never leaves the camera.

## 3. Factory-command protocol (UCD2) - the main remote vector, closed

### Establishing a session (known-good baseline)

Before any probing, confirm the transport works. Over Wi-Fi TCP 6666 (or the identical USB
PHONE_CTL bulk channel):

1. **ECDH capability handshake:** send opcode `0xF0` (capability query), then `0xF1` with
   body `08 01` (key-exchange stub). The camera answers both. This is enough for plain,
   unencrypted control; the encrypted path with a real P-256 key exchange is only needed by
   the official client.
2. **Identity read (the one request that returns real content):** `GET_OPTIONS` (`0x08`)
   with field mask `08 0f 08 1e 08 30` (fields 15 serial, 30 firmware, 48 model). The reply
   carries the real serial, `v1.3.59`, `Insta360 X6`. If you get this back, your framing and
   CRC are correct. See [tools/identity.py](tools/identity.py).
3. **Authorization (optional, persistent):** `CHECK_AUTHORIZATION` / `REQUEST_AUTHORIZATION`
   registers a client id; the first time the user approves on the camera screen, and the
   grant then persists across reconnects for the same id (no re-prompt). Authorization did
   not unlock any extra commands (see below), so it is not needed for factory probing, but
   it is how a real session is set up.

### The factory command set

The camera's UCD2 protocol defines a full `FACTORY_COMMAND_*` range (12288-12378): an ATE
(automated-test-equipment / factory bench) command set. Only a minority of the ~90 codes
are reachable from normal tooling; the rest exist in the protocol but are never exercised
in normal use. Full map, with a rough risk note for anyone probing live:

| Opcode(s) | Name(s) | Risk | Note |
|---|---|---|---|
| 12288 | FACTORY_COMMAND_BEGIN | - | range marker |
| 12289-12295 | OLED_TEST, LED_TEST, SPEAKER_TEST, OLED_ROW/LINE_EVEN/UNEVEN | low | hardware self-tests, paired with `*_STOP` |
| 12296-12297 | WIFI_STATUS_TEST, BLUETOOTH_STATUS_TEST | low | radio diagnostics |
| 12298 | MOTOR_TEST | medium | has MOTOR_TEST_STOP (12302) |
| 12299-12300 | WHITE_BALANCE_TEST, GYROSCOPE_TEST | low | |
| 12301-12302 | LED_TEST_STOP, MOTOR_TEST_STOP | - | stops |
| 12303-12313 | WHITE_BALANCE_STATUS_TEST, FW_AGEING_TEST, BUTTON_STATUS_TEST, TP_JIUGONGGE_TEST, LCD_COLOR_TEST, USB_SPEED_TEST, USB_LCD_TP_CLOSE_TEST, VIGNETTE/BLC/BPC_DATA_SAVE, PLAY_AUDIO | medium | `FW_AGEING_TEST` and the `*_DATA_SAVE` writes have unknown effects |
| 12320-12331 | STOP_AUDIO, RECORD_AUDIO_START/STOP, DEVLINK_TEST, GET_AGEINGTEST_STATUS, LCD_COLOR_TEST_STOP/COLOR_SET, BUTTON_HANDLER_REFRESH, OLED_CORRECTION_* | low-medium | `GET_AGEINGTEST_STATUS` is a safe read |
| 12332-12334 | CHARGINGBOX, CHARGINGBOX_BUTTON/HALL_TEST | low | charging dock, not the camera |
| **12335-12338** | **SCRIPT_JSON_UPLOAD, SCRIPT_CMD_UPLOAD, SCRIPT_REFRESH, SCRIPT_CMD_RUN** | **high, unknown** | uploads and **runs** an arbitrary file - the ATE script engine. Format unknown (no public sample). The most valuable code if real, but pure hypothesis without the format and a live test; wrong input risks a hang or brick |
| 12339-12340 | SET/GET_AAA_FACTORYMODE, SET_AAA_NORMALMODE | low | AAA = auto exposure/WB/focus, not a wider mode |
| 12341-12350 | GET_WHITEBLANCE_STATUS, BACKUP_DATA_SAVE, GET_SFR_RESULT, GET_BPC_STATUS, SET/GET_PTZ_CTRL_OPTION, SET_MULTI_CAM_INDEX, BUZZER_TEST(_STOP), GET_SFR_STATUS | low | reads and minor tests |
| **12351** | **SHUTDOWN_CAMERA** | high | powers the camera off - not tested |
| 12352-12357 | IQCALI_EVENT, AUDIO_TEST_OK/NG, BT_TEST_START/RESULT, DAILY_TEST_OTA_MODE | medium-high | `DAILY_TEST_OTA_MODE` might relax OTA verification on a bench - untested beyond the empty reply |
| 12358, 12378 | **BT_HCI_CMD, WIFI_HCI_CMD** | high, unknown | raw HCI straight to the radio chip - powerful but needs the exact chip's command set |
| 12359 | **CONNECT_PC** | unknown | name suggests a PC service mode |
| 12360-12361 | START_TEST, **RESTORE_FACTORY_SETTINGS** | high | factory reset - destructive, not tested |
| **12368-12369** | **SET_FAC_MODE, GET_FAC_MODE** | SET unknown | `FactoryModeInfo{mode: NULL/NORMAL/FACTEST}`. The likely "front door": SET should switch the camera into FACTEST so the rest of the factory set activates. Tested - see below. |
| 12370-12377 | RESET_ACTIVE_TIME, GET_BACKUP_INFO, GET_VIG_EXPOSURE_BACKUP, GET_BPC_DATA_BACKUP, **EXPORT_LOG**, GET_ADC_VALUE, GET_TEMPERATURE, GET_WAKEUPSRC | low | reads; `EXPORT_LOG` could yield system logs |

Codes from 20000 up are the `FC_*` drone flight-controller protocol (a different Insta360
product) - unrelated to the X6.

**The decisive negative result.** Over Wi-Fi (6666) and USB, with and without full
authorization, ~20 combinations were tested. The dispatcher returns **code=200 with an
empty body to every unknown opcode** - including opcodes (15000, 19999, 50000) that exist
in no protocol range at all. So:

- A 200/empty reply **never proves** an opcode is implemented; it is indistinguishable from
  "method unknown". All `FACTORY_COMMAND_*` reads (13+ opcodes tried, including the whole
  safe read-only set) returned 200/empty, exactly like the control group → the whole factory
  set is most likely **compiled out** of the consumer build, not merely gated.
- `SET_FAC_MODE` sent for real (`08 02` FACTEST, then `08 01` NORMAL): 200/empty, and
  `GET_OPTIONS` field 94 (`FactoryMode`) read identical (`12 00`, empty) before, during and
  after - zero state change. Camera undisturbed.
- Authorization does **not** unlock anything: the full `CHECK_AUTHORIZATION`/
  `REQUEST_AUTHORIZATION` flow was completed (consent on the camera screen; the grant then
  persists across reconnects for the same client id), and the whole set re-ran identically
  empty.
- `GET_FILE_CONTENT` (real and bogus paths), `SCRIPT_JSON_UPLOAD` with `{}` - all 200/empty.
  The parser is fully tolerant of malformed input too (truncated tags, illegal field
  numbers → still 200), so "malformed request" is not a useful contrast either.
- The positive control that *does* work: `GET_OPTIONS` with a field mask returns genuine
  data (serial, `v1.3.59`, `Insta360 X6`), so the transport and field-mask mechanism are
  sound - it is specifically the factory surface that is absent.

**Cross-check (public RE of a sibling product):** `schlarpc/insta360-link-firmware-re`
(Insta360 Link, Ambarella - different SoC, shared `INSPROTO_UCD_MSG_*` codebase) documents
protobuf field **94 = Factory_Mode** identically, and that on the Link the factory set is
gated by the mere existence of a file `A:\is_factory_mode`, with `A:\factory_script.json`
parsed by plain cJSON. On the X6, creating an empty `is_factory_mode` in the root of both
exposed volumes and rebooting changed nothing (file untouched, factory opcodes still empty)
- the file-gate mechanism does not carry over.

**Script upload wire format (for anyone who obtains a sample).** The `SCRIPT_JSON_UPLOAD`
(12335) / `SCRIPT_CMD_UPLOAD` (12336) request body is **the raw file bytes, no header**
(content type octet-stream); success/failure is only the frame's error code (200 = ok). Over
TCP it is a single UCD2 frame (no fragmentation), bounded only by the declared length
(≤ ~1 MiB). Firmware OTA is a separate two-step mechanism (ask for a write path, then
upload), not this. The JSON/cmd format itself is unknown and no public sample exists.

**The OTA/file command range is absent too (live-confirmed, authorized session).** The same
200/empty fallback was seen for `GET_FIRMWARE_VERSIONS` (242), `PREPARE_OTA_UPLOAD_PATH`
(235, which returned no `OTA_PREPARE_UPLOAD_PATH_DONE` notification) and
`PHONE_COMMAND_UPLOAD_FILE` (80), each indistinguishable from a nonexistent control opcode.
An authorized session (`CHECK_AUTHORIZATION` status 0, persistent across reconnects) made no
difference. So the OTA/file opcode range is as absent from this build as the factory set.

## 4. USB

`idVendor 0x2E1A` (Insta360). Two modes, both carrying nothing new toward root:

- **Default (`idProduct 0x100A`): USB Mass Storage only** - one interface, class 0x08 /
  subclass 0x06 / protocol 0x50 (Bulk-Only), bulk IN 0x81 / OUT 0x01. Exposes internal
  storage and the SD card as exFAT volumes (the same DCF photo/video layer the official app
  already sees). Volume sizes ≈ full raw capacity → **no hidden system partition reachable
  over MSC**; the real Linux rootfs is on separate internal flash not exposed here.
- **"Android control" (PHONE_CTL) mode (`idProduct 0x0002`):** one vendor-specific interface
  (`class 0xFF / sub 0xFF / proto 0x00`), bulk IN 0x81 / OUT 0x01, interrupt IN 0x82. Config
  string literally `PHONE_CTL`. `adb` sees nothing (wrong subclass/protocol). Sending the
  UCD2 ECDH handshake on the bulk OUT returns byte-identical to Wi-Fi - this is **the same
  UCD2 channel over a cable**, not ADB/debug. Same empty factory results as Wi-Fi.
- **USB vendor control transfers (CS1-CS6) - do not work on X6.** On the Link,
  `bmRequestType 0x41/0xC1`, `bRequest 0x01/0x81/0x85`, selectors CS1-CS6 give
  unauthenticated arbitrary file read/write (CS4 write, CS5 read). On the X6's identical-
  looking PHONE_CTL interface, 10 read-only combinations (recipients Interface/Device/
  Endpoint, wValue variants) **all STALL**, while a standard `GET_STATUS` works - so EP0
  is fine, the device just implements no vendor control requests. The interface is
  bulk-only (UCD2). Full `bRequest` fuzzing was deliberately not done (too aggressive, no
  basis to expect a result given the STALLs).

## 5. Wi-Fi ports

The camera's own AP is `192.168.42.1`. Open ports: **80** (OSC HTTP), **6666** (UCD2), and
**61234**.

- **Port 80 - OSC** (`/osc/info`, `/osc/state`, `/osc/commands/execute`, ...): standard
  spherical-camera API, works when the phone app is not connected. Useful for control, not
  for root. Command fuzzing has a real oracle here (an unknown command returns
  `{"error":{"code":"unknownCommand"}}`, an implemented one a different error): only the
  stock commands exist (e.g. `camera.getOptions`, `camera.listFiles` return
  `missingParameter`); every guessed Insta360 vendor command (`camera._getFileUrl`,
  `camera._exportLog`, `camera._getLog`, `camera._getFactoryMode`, `camera._getCameraInfo`,
  ~30 more) returns `unknownCommand`. No hidden vendor command surface.
- **`/upload_camera_file`** is referenced in the app code but the X6's web server returns
  **404** for it (same as any nonexistent path) - not served on this model/firmware.
- **UDP:** no response on mDNS (5353), SSDP (1900), 6666/udp, DNS or NTP - no extra
  service-discovery surface (TCP-only: 80, 6666, 61234).
- **Port 61234 - nginx 1.24.0 over TLS**, self-signed cert `CN=192.168.43.1, O=Insta360,
  C=CN` (no SAN extension). ALPN http/1.x only. `/` returns **204 to every method**
  (a health-check); ~50 guessed paths (`/api`, `/factory`, `/debug`, `/ota`, `/recovery`,
  `/engineer`, ...) → nginx default 404. WebSocket upgrade on `/` ignored (still 204). **Dead
  end** - zero surface beyond the 204 on `/`.
- **`/upload_fw` on port 80** is the firmware-upload endpoint (clients POST the still-
  encrypted `.bin` as `multipart/form-data`). It returns **401 Unauthorized to GET, HEAD and
  POST alike** (a tiny bogus POST body is rejected at the auth stage, before any upload
  handling - so it is safe to probe). There is **no `WWW-Authenticate` header**, so it is not
  Basic auth - most likely an nginx `auth_request` subrequest to an internal handler that
  decides. No header, method or path trick passes it: tested (all 401) `Authorization: Basic`,
  `Bearer`, `X-Forwarded-For: 127.0.0.1`, `X-Real-IP`, `Cookie`, `Referer`, `User-Agent`,
  `?token=`, trailing slash, double slash, `%75pload_fw`, `/./upload_fw`, case change, PUT,
  OPTIONS, HEAD. The decision is made camera-side by code we cannot see; passing it would
  require capturing what the official app actually sends during a real upload.
- **The "privileged window":** right after a fresh Wi-Fi association `/upload_fw` is 401; it
  flips to **404 the instant the first real control command hits any channel** - one OSC
  `POST /osc/commands/execute`, or even just the UCD2 ECDH handshake on 6666, closes it
  (reproduced repeatedly, including hitting `/upload_fw` as the literal first packet: 401 on a
  fresh association, 404 once any control command has run). Plain waiting, port scans and
  repeated `/upload_fw` requests do not close it. This is the paradox: a control command both
  "arms" nothing useful and removes the endpoint, so even the official app does not reach
  `/upload_fw` by issuing an ordinary command first - it must send something the internal auth
  handler accepts, which is not observable without real-app traffic. Even inside the open
  window `/upload_fw` stays 401 without that, so the window alone is no entry.

## 6. SD-card boot hook - ineffective on X6

On the X5 (`shack-32/Insta360-X5-FW-Mod`), `/etc/init.d/S99bootdone` runs `/tmp/SD0/bootup.sh`
as root at boot. On the X6 (1.3.59), a diagnostic `bootup.sh` placed in the root of the SD
card and of internal storage, across a normal power-on, produced **nothing** (no output
file, script untouched), re-confirmed later via USB MSC. The hook is absent or removed in
the X6 production build.

## 7. Downgrade to 0.8.825 / 0.8.827 - closed on two independent grounds

The only publicly known root method (`silverqsy/insta360-x6-research`, via the GUI debug
port 23456 + control port 6666) is hardcoded to firmware **0.8.825** and rejects every other
version. Likewise `OpenX6/OpenX6` installs only on a camera already on factory 0.8.825/0.8.827
and hard-rejects 1.2.36/1.3.59.

1. **No firmware file.** 0.8.825/0.8.827 predate the public release history (trackers start
   at 1.0.20). Searched archive.org, forums, needrom, GitHub, Insta360 Studio installer
   caches - nothing. (OpenX6's `platform.json` lists the two OTA SHA256 values, so the
   project *had* the files, but does not host them.) The CDN is a content-addressed bucket
   (per-release hash directory), so the URL cannot be guessed from an old one.
2. **Activation state, not just version.** `silverqsy`'s own README says the method works
   **only on a first-boot, not-yet-activated camera**: "Do not connect the official app or
   complete official activation... Do not upgrade, downgrade or switch slots to try to restore
   access... Success with this tool alone does not establish a usable recovery path." So even
   with the file, the debug port would likely stay shut on an already-activated camera. The
   firmware also probably has anti-rollback (typical for signed/secure-boot firmware), so the
   stock updater would reject an older `.bin` from SD regardless.

## 8. Hardware path - out of scope here

What remains is physical: open the case, find UART/EDL test points on the Qualcomm SoC, and
either get a serial console or enter EDL 9008. Blockers: no public, device-matched signed
**Firehose loader** has leaked (generic `bkerler/edl` needs one), and no X6 teardown with a
board photo/test-point map is published. This carries real risk to the camera and is not
pursued in this repository.

## 9. How the X6 compares to X5 and Link

Why the X6 is harder than its siblings, and why their methods do not carry over:

| Vector | X5 | Insta360 Link | X6 (1.3.59) |
|---|---|---|---|
| SoC | older | Ambarella | Qualcomm 4nm, A/B slots, secure boot |
| SD-card boot hook (`init.d` runs `bootup.sh` as root) | works | - | removed / absent |
| USB vendor control transfers (arbitrary file R/W) | - | yes (CS4 write / CS5 read, unauthenticated) | not implemented (all STALL) |
| Factory-mode gate | - | file `is_factory_mode` enables the set | file-gate ignored; factory set appears compiled out |
| Debug / root port 23456 | - | - | only on factory 0.8.825, first-boot, pre-activation |
| Firmware | - | - | encrypted per-download, no client-side decryption |

The pattern: every shared-codebase shortcut that works on an older or lower-end Insta360
camera has been closed, removed, or compiled out on the X6's Qualcomm build. What is left is
the hardware path (section 8).

## Open threads (if you want to push further)

- Obtain a 0.8.825/0.8.827 firmware file from a reviewer/pre-production unit, or confirm
  whether a factory reset returns an activated X6 to a first-boot state that reopens port
  23456 (the exploit author advises against trying).
- Obtain a real ATE script sample (the `SCRIPT_JSON_UPLOAD`/`CMD_UPLOAD` format) to test the
  script engine on the X6 - unknown risk; §3 suggests the whole factory set may be compiled
  out of this build anyway.
- Capture a real firmware upload from the official app on a rooted phone (not an emulator,
  which stalls on the camera's hardware-specific native AI libs) to learn what satisfies the
  `/upload_fw` 401 - that internal auth is the one thing blocking the only live, protected
  endpoint, and it is not readable statically from the app.
- A leak-free teardown: a board photo identifying the exact Qualcomm SoC and the UART/EDL
  pads would unblock the hardware path for the community.
- Watch `OpenX6/OpenX6` for any downgrade-to-1.3.59 support or a community firmware source.
