"""Conversão de bytes para as representações exibidas no monitor."""

from enum import Enum


class Fmt(str, Enum):
    ASCII = "ASCII"
    HEX = "HEX"
    DEC = "DEC"
    BIN = "BIN"


_ESC = {0x00: "\\0", 0x09: "\\t", 0x0A: "\\n", 0x0D: "\\r", 0x5C: "\\\\"}


def to_ascii(data: bytes) -> str:
    out = []
    for b in data:
        if b in _ESC:
            out.append(_ESC[b])
        elif 0x20 <= b < 0x7F:
            out.append(chr(b))
        else:
            out.append(f"\\x{b:02X}")
    return "".join(out)


def to_hex(data: bytes) -> str:
    return data.hex(" ").upper()


def to_dec(data: bytes) -> str:
    return " ".join(f"{b:03d}" for b in data)


def to_bin(data: bytes) -> str:
    return " ".join(f"{b:08b}" for b in data)


FORMATTERS = {Fmt.ASCII: to_ascii, Fmt.HEX: to_hex, Fmt.DEC: to_dec, Fmt.BIN: to_bin}


def render(data: bytes, fmt: Fmt) -> str:
    return FORMATTERS[fmt](data)
