"""Share codes (BACKLOG B-1407): game data as a short string,
no server and no account.

A JSON value (a versus setup, a custom-stage recipe, a small
save) is packed into a human-transcribable code:

  byte 0     version + storage flag (0x10 = raw JSON,
             0x11 = zlib-compressed JSON)
  bytes 1..  the payload (UTF-8 JSON, optionally compressed)
  last 4     CRC-32 of everything before it, big-endian

The byte string is base32 (RFC 4648, uppercase, padding
stripped) and grouped in 4s with hyphens for reading aloud.
Decoding verifies the CRC before anything is parsed, so a
mistyped or tampered character is a structured error, never
silently different data.

Caps (structured errors when exceeded): the JSON is at most
4096 bytes and the finished code at most 1024 characters.
Small payloads stay small -- a handful of short fields lands
around 40-80 characters; the ~16-character guide in the
backlog is only reachable for ~8-byte payloads, and the
encode result reports the real length rather than pretending.

Pairs with UZUOnline's offline side: the game keeps the data
locally and the code is how a player carries it to a friend.

Format tag: uzu-share-code/1. Standard library only.
"""

import base64
import binascii
import json
import zlib

FORMAT = "uzu-share-code/1"

VERSION_RAW = 0x10
VERSION_ZLIB = 0x11
MAX_JSON_BYTES = 4096
MAX_CODE_CHARS = 1024


class ShareCodeError(ValueError):
    """Raised for oversize data or an invalid / tampered code."""


def encode_data(data):
    """JSON value -> share code string (with hyphens)."""
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    if len(raw) > MAX_JSON_BYTES:
        raise ShareCodeError(
            "data too large: JSON is %d bytes, the cap is %d "
            "(share codes are for small setups, not saves)"
            % (len(raw), MAX_JSON_BYTES))
    packed = zlib.compress(raw, 9)
    if len(packed) < len(raw):
        body = bytes([VERSION_ZLIB]) + packed
    else:
        body = bytes([VERSION_RAW]) + raw
    crc = binascii.crc32(body) & 0xFFFFFFFF
    blob = body + crc.to_bytes(4, "big")
    code = base64.b32encode(blob).decode("ascii").rstrip("=")
    if len(code) > MAX_CODE_CHARS:
        raise ShareCodeError(
            "code too long: %d characters, the cap is %d"
            % (len(code), MAX_CODE_CHARS))
    grouped = "-".join(code[i:i + 4] for i in range(0, len(code), 4))
    return {"ok": True, "format": FORMAT, "code": grouped,
            "characters": len(code), "json_bytes": len(raw),
            "compressed": body[0] == VERSION_ZLIB}


def decode_code(code):
    """Share code string -> the original JSON value."""
    if not isinstance(code, str):
        raise ShareCodeError("code must be a string")
    cleaned = "".join(code.split()).replace("-", "").upper()
    if not cleaned:
        raise ShareCodeError("code is empty")
    for ch in cleaned:
        if ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567":
            raise ShareCodeError(
                "invalid character %r in code (base32 is A-Z, 2-7)"
                % ch)
    padding = "=" * ((8 - len(cleaned) % 8) % 8)
    try:
        blob = base64.b32decode(cleaned + padding)
    except (binascii.Error, ValueError) as error:
        raise ShareCodeError("code does not decode: %s" % error)
    if len(blob) < 6:
        raise ShareCodeError("code is too short to be valid")
    body, crc_bytes = blob[:-4], blob[-4:]
    expected = int.from_bytes(crc_bytes, "big")
    if binascii.crc32(body) & 0xFFFFFFFF != expected:
        raise ShareCodeError(
            "checksum mismatch: the code was mistyped or changed")
    version, payload = body[0], body[1:]
    try:
        if version == VERSION_ZLIB:
            raw = zlib.decompress(payload)
        elif version == VERSION_RAW:
            raw = payload
        else:
            raise ShareCodeError(
                "unknown share-code version 0x%02x" % version)
        data = json.loads(raw.decode("utf-8"))
    except ShareCodeError:
        raise
    except (zlib.error, UnicodeDecodeError, ValueError) as error:
        raise ShareCodeError("payload does not parse: %s" % error)
    return {"ok": True, "format": FORMAT, "data": data,
            "characters": len(cleaned)}
