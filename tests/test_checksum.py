import pytest

from commbench.protocol import checksum
from commbench.protocol.checksum import Crc, CrcSpec

CHECK = b"123456789"


@pytest.mark.parametrize("name,expected", [
    ("crc16_modbus", "374b"),   # 0x4B37, anexado low byte primeiro
    ("crc16_ccitt", "29b1"),
    ("crc16_xmodem", "31c3"),
    ("crc16_kermit", "8921"),   # 0x2189 little-endian
    ("crc32", "2639f4cb"),      # 0xCBF43926 little-endian
    ("crc8", "f4"),
    ("crc8_maxim", "a1"),
    ("sum8", "dd"),
    ("sum8_2c", "23"),
    ("sum16", "01dd"),
    ("xor8", "31"),
])
def test_reference_vectors(name, expected):
    assert checksum.compute(name, CHECK).hex() == expected


def test_modbus_real_frame():
    # Leitura holding register 0x0010, escravo 1: CRC conhecido 85 CF
    assert checksum.compute("crc16_modbus", bytes.fromhex("010300100001")) == bytes.fromhex("85CF")


def test_custom_crc_self_check():
    spec = CrcSpec(16, 0x8005, 0x0000, True, True, 0x0000, "little", 0xBB3D)  # CRC-16/ARC
    checksum.register_crc("crc16_arc_test", "ARC", spec)
    assert Crc(spec).compute(CHECK) == 0xBB3D


def test_custom_crc_wrong_check_rejected():
    with pytest.raises(ValueError):
        checksum.register_crc("bad", "bad", CrcSpec(16, 0x1021, 0, False, False, 0, "big", 0x1234))


def test_unknown_algorithm():
    with pytest.raises(KeyError):
        checksum.get("crc99")
