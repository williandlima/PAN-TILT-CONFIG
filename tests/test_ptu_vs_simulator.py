"""Ponta a ponta: PAN-TILT CONFIG × PAN-TILT-SIMULATOR (headless, TCP).

O simulador é o projeto williandlima/pan-tilt-simulator. Se não estiver ao
lado deste repositório (ou em $PTU_SIMULATOR_DIR), o teste é pulado.
"""

import os
import socket
import subprocess
import sys
import re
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
    _cfg = str(tmp_path_factory.mktemp("ptc_settings"))
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, _cfg)
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, _cfg)
    # diálogos de confirmação respondem "Sim" sozinhos no teste
    import commbench.ptu.app as ptu_app
    ptu_app.ask = lambda *a, **k: QMessageBox.StandardButton.Yes
    QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
    app = QApplication.instance() or QApplication([])
    from commbench.gui import theme
    from commbench.ptu.app import MainWindow
    theme.apply(app)
    w = MainWindow()
    w._save_settings = lambda: None
    w.show()
    w.eng_unlocked = True                     # estes testes são do modo engenharia (a senha tem teste próprio)
    w.set_op_mode("Engenharia")
    w.port.setEditText(f"socket://127.0.0.1:{sim_port}")
    w.toggle_connection()
    assert w.session.is_open
    _pump(1.0, lambda: False)        # deixa passar o que o simulador manda ao conectar
    yield w
    w.session.close()
    w.dirty = False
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


def _send_and_wait(win, text, expect, seconds=5):
    n = len(win.lines)
    assert win.send_text(text)
    ok = _pump(seconds, lambda: any(expect in to_ascii(b) for _, d, b in win.lines[n:] if d == "RX"))
    assert ok, f"{text!r}: não chegou {expect!r}. Recebido: " + \
        " | ".join(to_ascii(b) for _, d, b in win.lines[n:])


from commbench.ptu.docklight import to_ascii  # noqa: E402


def test_keyboard_shows_tx_and_rx_in_docklight_format(win):
    _send_and_wait(win, "PP", "position")
    text = win.term.toPlainText()
    assert re.search(r"\d\d/\d\d/\d{4} \d\d:\d\d:\d\d\.\d{3} \[TX\] - PP<CR><LF>", text)
    assert re.search(r"\[RX\] - \* .*position.*<CR><LF>", text)


def test_view_modes_redraw_same_traffic(win):
    _send_and_wait(win, "V", "*")
    win.tabs.setCurrentIndex(1)          # HEX
    assert "[TX] - 56 0D 0A" in win.term.toPlainText()
    win.tabs.setCurrentIndex(0)
    assert "[TX] - V<CR><LF>" in win.term.toPlainText()


def test_sequence_with_parameter_moves_and_position_is_read(win, monkeypatch):
    import commbench.ptu.app as ptu_app
    answers = iter([("1500", True)])
    monkeypatch.setattr(ptu_app, "ask_text", lambda *a, **k: next(answers))
    row = next(i for i, s in enumerate(win.project.sequences) if s["sequence"] == "PP?")
    assert win.send_sequence(row)
    assert _pump(3, lambda: "[TX] - PP1500<CR><LF>" in win.term.toPlainText())
    _send_and_wait(win, "A", "*", seconds=15)      # espera o fim do movimento
    _send_and_wait(win, "PP TP", "Tilt")
    assert win.tracker.state.pan_counts == 1500
    assert "Pan 1500" in win.st_pos.text()


def test_cancelled_parameter_sends_nothing(win, monkeypatch):
    import commbench.ptu.app as ptu_app
    monkeypatch.setattr(ptu_app, "ask_text", lambda *a, **k: ("", False))
    before = win.session.tx_bytes
    row = next(i for i, s in enumerate(win.project.sequences) if s["sequence"] == "PS?")
    assert not win.send_sequence(row)
    assert win.session.tx_bytes == before


def test_speed_set_and_read_back(win):
    _send_and_wait(win, "PS1200", "*")
    _send_and_wait(win, "PS", "1200")


def test_ds_button_asks_and_ptu_answers(win, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    import commbench.ptu.app as ptu_app
    asked = []
    monkeypatch.setattr(ptu_app, "ask", lambda *a, **k: asked.append(a) or QMessageBox.StandardButton.No)
    before = win.session.tx_bytes
    win.ds_btn.click()
    assert asked and win.session.tx_bytes == before        # "Não": nada saiu
    monkeypatch.setattr(ptu_app, "ask", lambda *a, **k: QMessageBox.StandardButton.Yes)
    n = len(win.lines)
    win.ds_btn.click()
    assert _pump(5, lambda: any(d == "RX" and b.strip() == b"*" for _, d, b in win.lines[n:]))
    assert any(d == "TX" and b == b"DS\r\n" for _, d, b in win.lines[n:])


def test_log_file_in_docklight_format(win, tmp_path):
    path = tmp_path / "PTU-D300E_12345_20261214.txt"
    assert win.start_log(str(path))
    _send_and_wait(win, "TP", "position")
    win.toggle_log()                                       # fecha
    text = path.read_text(encoding="utf-8")
    assert "[TX] - TP<CR><LF>" in text and "[RX] - " in text
    assert path.read_bytes().count(b"\r\n") >= 2           # arquivo com fim de linha do Windows
    assert win.settings.value("serial") == "12345"


def test_project_new_edit_save_open_edit_save_again(win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    f = tmp_path / "bancada.ptcfg"
    win.new_project()
    win.project.sequences.append({"name": "Reset 500", "sequence": "RPS500 RTS500"})
    win._changed(len(win.project.sequences) - 1)
    assert win.windowTitle().startswith("*")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(f)[:-6], "")))
    assert win.save_project()                               # acrescenta .ptcfg sozinho
    assert f.exists() and not win.dirty
    win.open_project(str(f))
    assert win.project.sequences[-1]["sequence"] == "RPS500 RTS500"
    win.project.sequences[-1]["sequence"] = "RPS400 RTS400"
    win._changed()
    assert win.save_project()                               # salva no mesmo arquivo, sem perguntar
    from commbench.ptu.project import Project
    assert Project.load(f).sequences[-1]["sequence"] == "RPS400 RTS400"
    assert Project.load(f).port.startswith("socket://")


def test_dialog_buttons_are_in_portuguese(win):
    # o zip portátil não leva as traduções do Qt: sem o ajuste saía "Yes/No"
    from PySide6.QtWidgets import QMessageBox
    from commbench.ptu.app import question_box
    box = question_box(win, "t", "x")
    assert box.button(QMessageBox.StandardButton.Yes).text() == "Sim"
    assert box.button(QMessageBox.StandardButton.No).text() == "Não"
    box3 = question_box(win, "t", "x", QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                        | QMessageBox.StandardButton.Cancel)
    assert [box3.button(b).text() for b in (QMessageBox.StandardButton.Save, QMessageBox.StandardButton.Discard,
                                             QMessageBox.StandardButton.Cancel)] == ["Salvar", "Descartar", "Cancelar"]


def test_pending_ds_warns_before_stop_and_close(win, monkeypatch):
    import commbench.ptu.app as ptu_app
    from PySide6.QtWidgets import QMessageBox
    _send_and_wait(win, "DS", "*")                          # parte do zero
    assert not win.pending_ds
    _send_and_wait(win, "PS1300", "*")
    assert win.pending_ds and "DS" in win.st_ds.text()
    asked = []
    monkeypatch.setattr(ptu_app, "ask", lambda *a, **k: asked.append(a) or QMessageBox.StandardButton.No)
    win.toggle_connection()                                 # "Não": continua conectado
    assert asked and win.session.is_open
    ev = type("Ev", (), {"ignored": False, "ignore": lambda self: setattr(self, "ignored", True)})()
    win.closeEvent(ev)
    assert ev.ignored and win.session.is_open
    monkeypatch.setattr(ptu_app, "ask", lambda *a, **k: QMessageBox.StandardButton.Yes)
    _send_and_wait(win, "DS", "*")
    assert not win.pending_ds and win.st_ds.text() == ""
    _send_and_wait(win, "PP TP", "Tilt")                    # consulta/movimento não pedem DS
    assert not win.pending_ds


def test_log_write_failure_stops_log_without_breaking(win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: warned.append(a)))
    assert win.start_log(str(tmp_path / "PTU-D300E_1_x.txt"))

    class Broken:
        def write(self, _): raise OSError("pen drive removido")
        def flush(self): pass
        def close(self): raise OSError("já era")
    win.log_file = Broken()
    _send_and_wait(win, "PP", "position")                   # o tráfego continua aparecendo
    assert win.log_file is None and not win.log_btn.isChecked()
    assert "log foi interrompido" in win.term.toPlainText()
    assert _pump(1, lambda: warned)


def test_stopping_log_flushes_partial_line(win, tmp_path):
    path = tmp_path / "PTU-D300E_2_x.txt"
    assert win.start_log(str(path))
    from commbench.core.clock import now
    win.rx.feed(b"Initializing...", now())                  # chegou sem <CR><LF>
    win.toggle_log()
    assert "[RX] - Initializing..." in path.read_text(encoding="utf-8")


def test_read_error_message_keeps_accents(win):
    from commbench.core.clock import now
    win._add(now(), "ERRO", "Erro de leitura: conexão perdida")
    assert "[ERRO] - Erro de leitura: conexão perdida" in win.term.toPlainText()


# ---------------------------------------------------------------- sugestões do usuário (0.4.0)
def test_fkeys_follow_the_production_configuration(win):
    from commbench.ptu.project import DEFAULT_SEQUENCES
    win.project.sequences = [dict(s) for s in DEFAULT_SEQUENCES]
    win._fill_sequences()
    # mesma ordem do procedimento: DF, DS, RPS500, RTS500, DS, R
    assert [s["sequence"] for s in win.project.sequences[:6]] == ["DF", "DS", "RPS500", "RTS500", "DS", "R"]
    assert win.seq_table.cellWidget(0, 0).text() == "▶ F1"
    win.clear_comm()
    assert win.send_sequence(2)
    assert _pump(3, lambda: "[TX] - RPS500<CR><LF>" in win.term.toPlainText())


def test_clear_all_sequences_asks_first(win, monkeypatch):
    import commbench.ptu.app as ptu_app
    from PySide6.QtWidgets import QMessageBox
    n = len(win.project.sequences)
    assert n
    monkeypatch.setattr(ptu_app, "ask", lambda *a, **k: QMessageBox.StandardButton.No)
    win.clear_sequences()
    assert len(win.project.sequences) == n and win.seq_table.rowCount() == n
    monkeypatch.setattr(ptu_app, "ask", lambda *a, **k: QMessageBox.StandardButton.Yes)
    win.clear_sequences()
    assert win.project.sequences == [] and win.seq_table.rowCount() == 0
    assert win.dirty


def test_new_sequence_into_empty_list_then_restore_default(win, monkeypatch):
    import commbench.ptu.app as ptu_app
    from commbench.ptu.project import DEFAULT_SEQUENCES
    win.project.sequences = []
    win._fill_sequences()

    class FakeDialog:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return True

        def values(self):
            return {"name": "Minha", "sequence": "PS1200"}
    monkeypatch.setattr(ptu_app, "SequenceDialog", FakeDialog)
    win.add_sequence()
    assert win.project.sequences == [{"name": "Minha", "sequence": "PS1200"}]
    win.restore_default_sequences()                 # ask = Sim na fixture
    assert win.project.sequences == DEFAULT_SEQUENCES
    win.project.sequences[0]["sequence"] = "XX"     # cópia, não a lista padrão
    assert DEFAULT_SEQUENCES[0]["sequence"] == "DF"
    win.restore_default_sequences()


def test_logo_is_bigger(win):
    from PySide6.QtWidgets import QLabel
    logo = win.findChild(QLabel, "Logo")
    assert logo is not None and logo.pixmap().height() >= 58


def test_help_command_list_fills_keyboard_field(win):
    from commbench.ptu.app import CommandsDialog
    dlg = CommandsDialog(win)
    assert dlg.table.rowCount() == len(dlg.rows) > 30
    dlg.filter.setText("reset")
    assert any(c.comando == "RPS / RTS" for c in dlg.rows)
    row = next(i for i, c in enumerate(dlg.rows) if c.comando == "RPS / RTS")
    dlg._use(row)
    assert dlg.chosen == "RPS500"
