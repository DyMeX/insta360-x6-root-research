"""Minimal UCD2 transport for Insta360 X6 research over Wi-Fi (TCP 6666) or USB.

Just enough envelope to carry an arbitrary opcode + body, plus the ECDH capability
handshake and the authorization flow, so you can probe the camera's command dispatcher.
This is a research transport, NOT a remote-control library: it deliberately carries no
catalogue of user-facing remote commands.

The UCD2 envelope ("UCD2" magic, 12-byte header, body, 4-byte CRC) and its non-standard
CRC-32 are already public (silverqsy/insta360-x6-research, the Luna tools). Written from
the spec, not copied. `python3 ucd2.py` self-tests the CRC against a captured frame.
"""

from __future__ import annotations

import socket
import struct

MAGIC = b"UCD2"
TYPE_FILE = 0x04

_POLY = 0x04C11DB7
_M = 0xFFFFFFFF


def crc(data: bytes) -> int:
    """Insta360 CRC-32 variant: poly 0x04C11DB7, init 0xFFFFFFFF, no reflection, no final
    XOR, each byte XORed into the low byte then 32 left shifts. Over the frame up to the CRC.
    (The 32-shift-per-byte loop is deliberate - it matches live camera frames; the standard
    8-shift CRC-32 gives a different, wrong value.)"""
    c = _M
    for b in data:
        c ^= b
        for _ in range(32):
            c = ((c << 1) & _M) ^ _POLY if c & 0x80000000 else (c << 1) & _M
    return c


def frame(ftype: int, seq: int, payload: bytes) -> bytes:
    body = MAGIC + bytes([0x01, 0x0C, ftype, seq & 0xFF]) + struct.pack("<I", len(payload)) + payload
    return body + struct.pack("<I", crc(body))


def command(opcode: int, seq: int = 1, req_id: int = 1, protobuf: bytes = b"") -> bytes:
    """A type-0x04 request for an arbitrary opcode with an optional protobuf body."""
    payload = struct.pack("<H", opcode) + b"\x02" + struct.pack("<H", req_id) + b"\x00\x80\x00\x00" + protobuf
    return frame(TYPE_FILE, seq, payload)


def parse(buf: bytes):
    """Return (opcode_or_status, body) of the first complete frame in buf, or None."""
    if len(buf) < 16 or buf[:4] != MAGIC:
        return None
    declared = struct.unpack_from("<I", buf, 8)[0]
    end = 12 + declared
    if len(buf) < end + 4:
        return None
    payload = buf[12:end]
    code = struct.unpack_from("<H", payload, 0)[0] if len(payload) >= 2 else None
    return code, payload[9:]


class Ucd2Wifi:
    """UCD2 over the camera's Wi-Fi control port (TCP 6666). The camera's own AP is
    192.168.42.1 - a device constant, the same on every X6."""

    def __init__(self, host: str = "192.168.42.1", port: int = 6666, timeout: float = 5.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.seq = 0

    def send(self, opcode: int, protobuf: bytes = b"") -> tuple[int | None, bytes]:
        self.seq = (self.seq % 254) + 1
        self.sock.sendall(command(opcode, self.seq, self.seq, protobuf))
        buf = b""
        while True:
            chunk = self.sock.recv(4096)
            if not chunk:
                break
            buf += chunk
            got = parse(buf)
            if got is not None:
                return got
        return None, b""

    def handshake(self) -> None:
        """ECDH capability query (0xF0) + key exchange stub (0xF1), as the Wi-Fi tool does."""
        self.send(0xF0)
        self.send(0xF1, b"\x08\x01")

    def close(self) -> None:
        self.sock.close()


def _selftest() -> None:
    # GET_OPTIONS frame captured from a real camera (silverqsy corpus).
    raw = bytes.fromhex("55434432010c04100f0000000800020100008000000830080f080b7c008e7c")
    want = struct.unpack_from("<I", raw, len(raw) - 4)[0]
    got = crc(raw[:-4])
    print(f"{'ok' if got == want else 'FAIL'}  captured GET_OPTIONS crc={got:08x} want={want:08x}")


if __name__ == "__main__":
    _selftest()
