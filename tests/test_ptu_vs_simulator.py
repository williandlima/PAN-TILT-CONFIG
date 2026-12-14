"""Ponta a ponta: janela CommBench PTU × PAN-TILT-SIMULATOR (headless, TCP).

O simulador é o projeto williandlima/pan-tilt-simulator, fiel ao protocolo do
PTU-D300E. Se não estiver ao lado deste repositório (ou em
$PTU_SIMULATOR_DIR), o teste é pulado.
"""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SIM_DIR = Path(os.environ.get("PTU_SIMULATOR_DIR",
                              Path(__file__).resolve().parents[2] / "pan-tilt-simulator"))
pytestmark = pytest.mark.skipif(not (SIM_DIR / "pantiltsim").is_dir(),
                                reason="pan-tilt-simulator não encontrado")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def sim_port():
    port = _free_port()
    proc = subprocess.Popen([sys.executable, "-m", "pantiltsim.main", "--headless",
                             "--tcp-port", str(port), "--tcp-host", "127.0.0.1"],
                            cwd=SIM_DIR, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    else:
        proc.kill()
        pytest.fail("simulador não abriu a porta TCP")
    time.sleep(0.3)
    yield port
    proc.terminate()
    proc.wait(5)


@pytest.fixture(scope="module")
def win(sim_port, tmp_path_factory):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                      str(tmp_path_factory.mktemp("ptu_settings")))
    app = QApplication.instance() or QApplication([])
    from commbench.gui import theme
    from commbench.ptu.app import PtuWindow
    theme.apply(app)
    w = PtuWindow()
    w._save_settings = lambda: None
    w.show()
    w.port.setEditText(f"socket://127.0.0.1:{sim_port}")
    w.toggle_connection()
    assert w.session.is_open
    yield w
    w.session.close()
    w.close()


def _pump(win, seconds, until=None):
    from PySide6.QtWidgets import QApplication
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        if until and until():
            return True
        time.sleep(0.02)
    return bool(until and until())


def test_reads_resolution_from_device(win):
    win.send("PR TR")
    assert _pump(win, 5, lambda: win.tracker.state.tilt_res_arcsec is not None)
    assert win.tracker.state.pan_res_arcsec > 0
    assert "Resolução lida do PTU" in win.res_lbl.text()


def test_move_in_degrees_and_read_back(win):
    win.unit.setCurrentText("graus")
    win.pan_in.setValue(12.0)
    win.tilt_in.setValue(-6.0)
    win._go()
    win.send("A")                                    # aguarda o fim do movimento
    _pump(win, 30, lambda: "A" not in [c for _, c in win.tracker._pending])
    win.tracker.state.pan_counts = None
    win.send("PP TP")
    assert _pump(win, 5, lambda: win.tracker.state.tilt_counts is not None
                 and win.tracker.state.pan_counts is not None)
    assert win.tracker.state.pan_deg() == pytest.approx(12.0, abs=0.02)
    assert win.tracker.state.tilt_deg() == pytest.approx(-6.0, abs=0.02)
    assert "+12.0" in win.pan_lbl.text()


def test_bus_shows_tx_and_rx(win):
    text = win.term.toPlainText().replace(" ", " ")
    assert "TX  PP" in text and "RX  *" in text


def test_out_of_range_is_shown_as_error(win):
    win.unit.setCurrentText("contagens")
    win.send("PP99999999")
    assert _pump(win, 5, lambda: "PP99999999" in win.tracker.state.last_error)
