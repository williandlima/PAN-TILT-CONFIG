"""Teste de fumaça da IHM (roda sem tela: QT_QPA_PLATFORM=offscreen)."""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication, QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from commbench.core.records import Direction  # noqa: E402


@pytest.fixture(scope="module")
def win(tmp_path_factory):
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    _cfg = str(tmp_path_factory.mktemp("settings"))
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, _cfg)
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, _cfg)
    app = QApplication.instance() or QApplication([])
    QCoreApplication.setOrganizationName("CommBenchTest")
    from commbench.gui import theme
    from commbench.gui.main_window import MainWindow
    theme.apply(app)
    w = MainWindow()
    w.show()
    yield w
    w.close()


def _pump(ms=200):
    end = time.time() + ms / 1000
    while time.time() < end:
        QApplication.processEvents()
        time.sleep(0.01)


def test_connect_send_receive(win):
    win.side.port.port.setEditText("loop://")
    win.toggle_connection()
    assert win.session.is_open
    win.send_bar.mode.setCurrentText("MISTO")
    win.send_bar.edit.setText("01 03 00 10 00 01 ${crc16_modbus}")
    win.send_bar.do_send()
    _pump(300)
    rx = [r for r in win.session.buffer if r.direction == Direction.RX]
    assert rx and rx[-1].data == bytes.fromhex("01030010000185CF")
    assert "85 CF" in win.monitor.toPlainText()
    assert win.session.tx_bytes == 8


def test_bad_sequence_does_not_send(win):
    before = win.session.tx_bytes
    win.send_bar.edit.setText("0x123")
    win.send_bar.do_send()
    assert win.session.tx_bytes == before


def test_disconnect(win):
    win.toggle_connection()
    assert not win.session.is_open
    assert "Conectar" in win.connect_btn.text()
