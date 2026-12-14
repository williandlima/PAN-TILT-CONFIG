"""Sessão completa sobre a porta de loopback do pyserial (loop://)."""

import time

from commbench.core.records import Direction
from commbench.core.session import Session
from commbench.transports.serial_t import SerialConfig, SerialTransport


def _wait_rx(session, timeout=2.0):
    end = time.time() + timeout
    got = []
    while time.time() < end:
        got += [r for r in session.drain() if r.direction == Direction.RX]
        if got:
            return got
        time.sleep(0.01)
    return got


def test_send_receive_loopback():
    s = Session()
    s.open(SerialTransport(SerialConfig(port="loop://", baud=123457, gap_ms=10)))
    try:
        s.send(b"\x01\x03\x00\x10")
        rx = _wait_rx(s)
        assert rx and rx[0].data == b"\x01\x03\x00\x10"
        assert s.tx_bytes == 4 and s.rx_bytes == 4
    finally:
        s.close()


def test_packets_split_by_gap():
    s = Session()
    s.open(SerialTransport(SerialConfig(port="loop://", gap_ms=15)))
    try:
        s.send(b"AAA")
        time.sleep(0.1)
        s.send(b"BBB")
        time.sleep(0.1)
        rx = [r.data for r in s.drain() if r.direction == Direction.RX]
        assert rx == [b"AAA", b"BBB"]
    finally:
        s.close()


def test_signals_and_comment():
    t = SerialTransport(SerialConfig(port="loop://"))
    s = Session()
    s.open(t)
    try:
        t.set_rts(False)
        assert t.get_signals().rts is False
        s.comment("teste")
        assert any(r.direction == Direction.COMMENT for r in s.buffer)
    finally:
        s.close()
