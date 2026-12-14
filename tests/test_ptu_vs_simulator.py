"""Ponta a ponta: PAN-TILT CONFIG × PAN-TILT-SIMULATOR (headless, TCP).

O simulador é o projeto williandlima/pan-tilt-simulator. Se não estiver ao
lado deste repositório (ou em $PTU_SIMULATOR_DIR), o teste é pulado.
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
    from PySide6.QtWidgets import QApplication, QMessageBox
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                      str(tmp_path_factory.mktemp("ptc_settings")))
    # diálogos de confirmação respondem "Sim" sozinhos no teste
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
    QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
    app = QApplication.instance() or QApplication([])
    from commbench.gui import theme
    from commbench.ptu.app import MainWindow
    theme.apply(app)
    w = MainWindow()
    w._save_settings = lambda: None
    w.show()
    w.port.setEditText(f"socket://127.0.0.1:{sim_port}")
    w.toggle_connection()
    assert w.session.is_open
    yield w
    w.session.close()
    w.dirty = False
    w.ptu_pending_ds = False
    w.close()


def _pump(seconds, until):
    from PySide6.QtWidgets import QApplication
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        if until():
            return True
        time.sleep(0.02)
    return until()


def _wait_job(win, seconds=60):
    assert _pump(seconds, lambda: win.job is None), "operação não terminou"


def test_read_all_parameters(win):
    win.read_from_ptu()
    _wait_job(win)
    rv = win.read_values
    assert isinstance(rv["PS"][0], int) and rv["PS"][0] > 0
    assert rv["L"][0] in ("E", "U", "D")
    assert rv["PR"][0] and win.tracker.state.pan_res_arcsec == rv["PR"][0]


def test_use_read_values_then_edit_and_send(win, tmp_path):
    win.use_read_values()
    assert win.dirty
    original_ps = win.profile.values["PS"]
    new_ps = max(100, original_ps // 2)
    win._editors["PS"].setValue(new_ps)
    assert win.profile.values["PS"] == new_ps
    win.send_to_ptu()
    _wait_job(win)                                   # envio
    _pump(1, lambda: win.job is not None)
    _wait_job(win)                                   # releitura de conferência
    assert win.read_values["PS"][0] == new_ps        # o PTU aceitou o novo valor
    assert win.ptu_pending_ds
    assert "não foi gravada" in win.banner.text()


def test_ds_saves_on_ptu(win):
    win.save_on_ptu()
    _wait_job(win)
    assert not win.ptu_pending_ds
    assert "Gravado no PTU" in win.banner.text()


def test_save_open_edit_save_again(win, tmp_path):
    f = tmp_path / "bancada.ptcfg"
    assert win._write(f)
    assert not win.dirty and f.exists()
    win.new_profile()
    assert win.profile.values == {}
    win.open_profile(str(f))
    assert win.profile.values["PS"] == win.read_values["PS"][0]
    win._editors["TS"].setValue(321)
    assert win.dirty
    assert win.save_profile()
    from commbench.ptu.profile import Profile
    assert Profile.load(f).values["TS"] == 321


def test_command_and_position(win):
    win.unit.setCurrentText("graus")
    win.pan_in.setValue(30.0)
    win.tilt_in.setValue(-15.0)
    win.move_to()
    win.send("A")
    time.sleep(0.1)
    win.tracker.state.pan_counts = None
    _pump(30, lambda: False or not any(c == "A" for _, c in win.tracker._pending))
    win.send("PP TP")
    assert _pump(5, lambda: win.tracker.state.pan_counts is not None)
    assert win.tracker.state.pan_deg() == pytest.approx(30.0, abs=0.02)
    assert "+30.0" in win.pan_lbl.text()


def test_sequence_add_and_send(win):
    from commbench.ptu.app import SequenceDialog
    n = len(win.profile.sequences)
    win.profile.sequences.append({"name": "Versão", "command": "V"})
    win._fill_sequences()
    win.send_sequence(n)
    assert _pump(5, lambda: "Version" in win.term.toPlainText())
    assert SequenceDialog("a", "PP1").values() == {"name": "a", "command": "PP1"}
