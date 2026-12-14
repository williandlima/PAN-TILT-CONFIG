from commbench.protocol.formatting import to_ascii, to_bin, to_dec, to_hex


def test_formats():
    d = b"A\r\n\x01"
    assert to_ascii(d) == r"A\r\n\x01"
    assert to_hex(d) == "41 0D 0A 01"
    assert to_dec(d) == "065 013 010 001"
    assert to_bin(b"\x05") == "00000101"
