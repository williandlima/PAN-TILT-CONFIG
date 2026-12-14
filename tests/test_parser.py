import pytest

from commbench.protocol.parser import (Param, SequenceError, build, compile_text,
                                       params_of, parse, unescape)


def test_hex_variants():
    assert compile_text("01 03 0x0010 0001") == bytes.fromhex("01030010 0001")
    assert compile_text("D2 B1 0D0A") == bytes.fromhex("D2B10D0A")


def test_mixed_formats():
    assert compile_text('"AT" #13 %00001010 0x00') == b"AT\r\n\x00"


def test_ascii_escapes():
    assert unescape(r"A\r\n\t\0\x1B\\") == b"A\r\n\t\x00\x1b\\"
    assert compile_text(r"OK\r\n", mode="ASCII") == b"OK\r\n"


def test_checksum_whole_frame():
    assert compile_text("01 03 00 10 00 01 ${crc16_modbus}") == bytes.fromhex("01030010000185CF")


def test_checksum_range():
    # STX + payload + soma só do payload + ETX
    data = compile_text("02 41 42 ${sum8:1..} 03")
    assert data == bytes([0x02, 0x41, 0x42, (0x41 + 0x42) & 0xFF, 0x03])


def test_params():
    segs = parse("01 03 ?{addr:u16be} ?{n:u16be} ${crc16_modbus}")
    assert params_of(segs) == [Param("addr", "u16be"), Param("n", "u16be")]
    assert build(segs, {"addr": "0x10", "n": "1"}) == bytes.fromhex("01030010000185CF")


def test_param_types():
    assert build(parse("?{v:u16le}"), {"v": "258"}) == b"\x02\x01"
    assert build(parse("?{v:i8}"), {"v": "-1"}) == b"\xff"
    assert build(parse("?{s:str}"), {"s": r"AB\r"}) == b"AB\r"
    assert build(parse("?{h:hex}"), {"h": "DE AD"}) == b"\xde\xad"


@pytest.mark.parametrize("bad", ["0x123", "#256", '"abc', "${crc99}", "?{x:u64}", "zz"])
def test_errors(bad):
    with pytest.raises((SequenceError, KeyError)):
        compile_text(bad)


def test_missing_param():
    with pytest.raises(SequenceError):
        build(parse("?{x}"), {})


def test_param_overflow():
    with pytest.raises(SequenceError):
        build(parse("?{x:u8}"), {"x": "300"})


def test_hex_mode_rejects_ascii():
    with pytest.raises(SequenceError):
        compile_text('"AT"', mode="HEX")
