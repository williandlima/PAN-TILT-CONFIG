"""Checksums e CRCs parametrizáveis.

CRCs seguem o modelo Rocksoft (width, poly, init, refin, refout, xorout), o
mesmo do catálogo "reveng". Qualquer CRC de 8 a 64 bits pode ser cadastrado
com `register_crc`, sem escrever código.
"""

from collections.abc import Callable
from dataclasses import dataclass


def _reflect(value: int, width: int) -> int:
    out = 0
    for _ in range(width):
        out = (out << 1) | (value & 1)
        value >>= 1
    return out


@dataclass(frozen=True)
class CrcSpec:
    width: int
    poly: int
    init: int
    refin: bool
    refout: bool
    xorout: int
    byteorder: str = "big"          # ordem em que o CRC é anexado ao pacote
    check: int | None = None        # CRC de b"123456789" (autoteste)


class Crc:
    """CRC por tabela de 256 entradas (rápido o bastante para tempo real)."""

    def __init__(self, spec: CrcSpec) -> None:
        if not 8 <= spec.width <= 64:
            raise ValueError("Largura do CRC deve estar entre 8 e 64 bits")
        self.spec = spec
        w = spec.width
        self._mask = (1 << w) - 1
        self._table = self._build_table()

    def _build_table(self) -> list[int]:
        s, w = self.spec, self.spec.width
        table = []
        if s.refin:
            rpoly = _reflect(s.poly, w)
            for b in range(256):
                crc = b
                for _ in range(8):
                    crc = (crc >> 1) ^ rpoly if crc & 1 else crc >> 1
                table.append(crc & self._mask)
        else:
            top = 1 << (w - 1)
            for b in range(256):
                crc = b << (w - 8)
                for _ in range(8):
                    crc = ((crc << 1) ^ s.poly) if crc & top else (crc << 1)
                table.append(crc & self._mask)
        return table

    def compute(self, data: bytes) -> int:
        s, w, t = self.spec, self.spec.width, self._table
        if s.refin:
            crc = _reflect(s.init, w)
            for byte in data:
                crc = (crc >> 8) ^ t[(crc ^ byte) & 0xFF]
            if not s.refout:
                crc = _reflect(crc, w)
        else:
            crc = s.init
            for byte in data:
                crc = ((crc << 8) & self._mask) ^ t[((crc >> (w - 8)) ^ byte) & 0xFF]
            if s.refout:
                crc = _reflect(crc, w)
        return (crc ^ s.xorout) & self._mask

    def to_bytes(self, value: int) -> bytes:
        n = (self.spec.width + 7) // 8
        return value.to_bytes(n, self.spec.byteorder)  # type: ignore[arg-type]


@dataclass(frozen=True)
class Algorithm:
    name: str
    label: str
    size: int                              # bytes anexados
    func: Callable[[bytes], bytes]


_REGISTRY: dict[str, Algorithm] = {}


def register(name: str, label: str, size: int, func: Callable[[bytes], bytes]) -> None:
    _REGISTRY[name.lower()] = Algorithm(name.lower(), label, size, func)


def register_crc(name: str, label: str, spec: CrcSpec) -> None:
    crc = Crc(spec)
    if spec.check is not None and crc.compute(b"123456789") != spec.check:
        raise ValueError(f"CRC {name}: autoteste falhou")
    register(name, label, (spec.width + 7) // 8, lambda d, c=crc: c.to_bytes(c.compute(d)))


def get(name: str) -> Algorithm:
    try:
        return _REGISTRY[name.lower()]
    except KeyError:
        raise KeyError(f"Checksum desconhecido: {name}. Disponíveis: {', '.join(names())}") from None


def names() -> list[str]:
    return sorted(_REGISTRY)


def compute(name: str, data: bytes) -> bytes:
    return get(name).func(data)


# ---- catálogo padrão ---------------------------------------------------
register_crc("crc16_modbus", "CRC-16/MODBUS",
             CrcSpec(16, 0x8005, 0xFFFF, True, True, 0x0000, "little", 0x4B37))
register_crc("crc16_ccitt", "CRC-16/CCITT-FALSE",
             CrcSpec(16, 0x1021, 0xFFFF, False, False, 0x0000, "big", 0x29B1))
register_crc("crc16_xmodem", "CRC-16/XMODEM",
             CrcSpec(16, 0x1021, 0x0000, False, False, 0x0000, "big", 0x31C3))
register_crc("crc16_kermit", "CRC-16/KERMIT",
             CrcSpec(16, 0x1021, 0x0000, True, True, 0x0000, "little", 0x2189))
register_crc("crc32", "CRC-32 (ISO-HDLC)",
             CrcSpec(32, 0x04C11DB7, 0xFFFFFFFF, True, True, 0xFFFFFFFF, "little", 0xCBF43926))
register_crc("crc8", "CRC-8 (SMBus)",
             CrcSpec(8, 0x07, 0x00, False, False, 0x00, "big", 0xF4))
register_crc("crc8_maxim", "CRC-8/MAXIM (1-Wire)",
             CrcSpec(8, 0x31, 0x00, True, True, 0x00, "big", 0xA1))

register("sum8", "Soma 8 bits", 1, lambda d: bytes([sum(d) & 0xFF]))
register("sum8_2c", "Soma 8 bits, complemento de 2 (LRC)", 1, lambda d: bytes([(-sum(d)) & 0xFF]))
register("sum16", "Soma 16 bits (big-endian)", 2, lambda d: (sum(d) & 0xFFFF).to_bytes(2, "big"))


def _xor8(d: bytes) -> bytes:
    x = 0
    for b in d:
        x ^= b
    return bytes([x])


register("xor8", "XOR de todos os bytes", 1, _xor8)
