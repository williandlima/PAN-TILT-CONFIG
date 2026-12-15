"""Janela × PTU falso: modo produção (ensaio automático) e modo engenharia
(leitura inicial ao conectar), folhas de resultados e PDF."""

import os
import threading
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fake_ptu import FakePtu  # noqa: E402


@pytest.fixture
def make_win(tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication, QMessageBox
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "ini"))
    import commbench.ptu.app as ptu_app
    monkeypatch.setattr(ptu_app, "ask", lambda *a, **k: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(ptu_app.MainWindow, "_docs_dir", lambda self: tmp_path)
    app = QApplication.instance() or QApplication([])
    from commbench.gui import theme
    theme.apply(app)
    made = []

    def make(fake: FakePtu, mode: str):
        w = ptu_app.MainWindow()
        w._save_settings = lambda: None
        w.show()
        w.set_op_mode(mode)
        w.port.setEditText(fake.url)
        made.append((w, fake))
        return w
    yield make
    for w, fake in made:
        w.cancel_run()
        w.session.close()
        w.dirty = False
        w.pending_ds = False
        if w.report_dlg is not None:
            w.report_dlg.close()
        w.close()
        fake.close()


def pump(seconds, until):
    from PySide6.QtWidgets import QApplication
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        if until():
            return True
        time.sleep(0.01)
    return until()


def run_production(w, fake):
    from commbench.ptu.app import PROD
    w.serie.setText("SN 1234")
    w.operador.setText("Teste")
    w.start_production()
    assert w.running and w.seq_kind == "producao"
    # o ensaio para no passo de religar e pede ao operador
    if pump(10, lambda: w.seq.state == "operador" or not w.running) and w.running:
        assert w.prod_prompt.isVisible() and "DESLIGUE" in w.prod_prompt.text()
        threading.Thread(target=fake.power_cycle, daemon=True).start()
    assert pump(10, lambda: not w.running), [s.status for s in w.seq.steps]
    assert w.op_mode == PROD
    pump(0.2, lambda: False)                      # a folha abre no próximo ciclo


def test_production_runs_procedure_in_order_and_passes(make_win):
    from commbench.ptu.app import PROD
    fake = FakePtu()
    w = make_win(fake, PROD)
    run_production(w, fake)
    assert w.prod_seq.verdict == "APROVADO"
    # ordem do documento: firmware e configuração atual ANTES de programar
    rx = fake.received
    assert rx[0] == "V" and rx.index("RTS") < rx.index("RTS500")
    assert rx[rx.index("RTS500"):] == ["RTS500", "RPS500", "RTS", "RPS", "DS", "RTS", "RPS"]
    assert fake.saved == {"RTS": 500, "RPS": 500}
    assert w.report_dlg is not None and w.report_dlg.isVisible()
    assert "APROVADO" in w.report_dlg.html and "Nenhuma falha detectada" in w.report_dlg.html
    assert "SN 1234" in w.report_dlg.html and "3.5.0" in w.report_dlg.html
    assert not w.pending_ds                       # DS aceito


def test_production_failure_shows_on_sheet(make_win):
    from commbench.ptu.app import PROD
    fake = FakePtu(ds_saves=False)                # DS responde '*' mas não grava
    w = make_win(fake, PROD)
    run_production(w, fake)
    assert w.prod_seq.verdict == "REPROVADO"
    html = w.report_dlg.html
    assert "REPROVADO" in html and "esperado 500" in html
    assert "Nenhuma falha detectada" not in html
    assert "REPROVADO" in w.prod_verdict.text()


def test_production_refused_command_stops_before_ds(make_win):
    from commbench.ptu.app import PROD
    fake = FakePtu(refuse={"RPS500"})
    w = make_win(fake, PROD)
    run_production(w, fake)
    assert w.prod_seq.verdict == "REPROVADO"
    assert "DS" not in fake.received
    assert "NÃO EXECUTADO" in w.report_dlg.html
    assert w.pending_ds                           # RTS500 foi aceito e não gravado: avisa ao fechar


def test_production_requires_serial_but_not_operator(make_win):
    from commbench.ptu.app import PROD
    fake = FakePtu()
    w = make_win(fake, PROD)
    w.operador.setText("Fulano")
    w.start_production()                          # sem nº de série: não começa
    assert not w.running and not w.session.is_open and fake.received == []
    w.operador.clear()
    w.op_id.clear()
    w.serie.setText("SN9")                        # operador e IF são opcionais
    w.start_production()
    assert w.running


def test_sheet_has_pan_tilt_data_and_automatic_date(make_win):
    import re
    from commbench.ptu.app import PROD
    fake = FakePtu()
    w = make_win(fake, PROD)
    w.op_id.setText("IF-778")
    run_production(w, fake)
    html = w.report_dlg.html
    assert "CONFIGURAÇÃO E TESTE" in html and "PRODUÇÃO" not in html
    assert "PTU-D300E" in html and "IF-778" in html and "<b>IF</b>" in html and "<b>ID</b>" not in html and "SN 1234" in html
    assert time.strftime("%d/%m/%Y") in html
    assert re.search(r"\d\d:\d\d:\d\d às \d\d:\d\d:\d\d", html)


def test_manual_commands_blocked_and_halt_cancels_run(make_win):
    from commbench.ptu.app import PROD
    fake = FakePtu(silent={"V"})                  # fica parado no 1º passo
    w = make_win(fake, PROD)
    w.serie.setText("1")
    w.operador.setText("x")
    w.start_production()
    assert w.running
    assert not w.input.isEnabled() and not w.connect_btn.isEnabled()
    assert w.send_text("PP", quiet=True) is False  # a resposta seria tomada como a do ensaio
    w.halt(quiet=True)
    assert not w.running and w.seq.verdict == "INTERROMPIDO"
    assert pump(3, lambda: "H" in fake.received)
    assert w.input.isEnabled()


def test_engineering_reads_firmware_and_config_on_connect(make_win):
    from commbench.ptu.app import ENG
    fake = FakePtu()
    w = make_win(fake, ENG)
    w.toggle_connection()
    assert pump(10, lambda: w.eng_initial is not None)
    assert fake.received[:3] == ["V", "RTS", "RPS"]
    assert w.eng_initial.verdict == "CONCLUÍDO"
    assert "Firmware v3.5.0" in w.st_pos.text()
    assert w.input.isEnabled()


def test_engineering_sheet_compares_and_shows_pending_ds(make_win):
    from commbench.ptu.app import ENG
    fake = FakePtu()
    w = make_win(fake, ENG)
    w.toggle_connection()
    assert pump(10, lambda: w.eng_initial is not None)
    assert w.send_text("RTS500", quiet=True)
    assert pump(3, lambda: w.pending_ds)
    w.show_sheet()                                # lê a configuração final e abre a folha
    assert pump(10, lambda: w.report_dlg is not None)
    html = w.report_dlg.html
    assert "ENGENHARIA" in html and "alterado" in html
    assert "DS" in html and "NÃO gravados" in html
    assert "RTS500" in html


def test_sheet_saves_valid_pdf(make_win, tmp_path):
    from commbench.ptu.app import PROD
    fake = FakePtu()
    w = make_win(fake, PROD)
    run_production(w, fake)
    out = tmp_path / "folha"
    assert w.report_dlg.save_pdf(out)
    pdf = out.with_suffix(".pdf")
    assert pdf.read_bytes()[:5] == b"%PDF-" and pdf.stat().st_size > 2000
    assert w.report_dlg.default.name.startswith("PTU-D300E_SN_1234_")
    assert w.report_dlg.default.name.endswith("_configuracao-teste.pdf")


def test_pdf_not_reported_saved_when_writer_fails(make_win, tmp_path, monkeypatch):
    """No Windows o QPdfWriter falha calado com o PDF aberto no leitor: não pode dizer 'salvo'."""
    import commbench.ptu.app as ptu_app
    from commbench.ptu.app import PROD
    fake = FakePtu()
    w = make_win(fake, PROD)
    run_production(w, fake)
    old = tmp_path / "folha.pdf"
    old.write_bytes(b"ANTIGO")
    monkeypatch.setattr(ptu_app, "_render_pdf", lambda html, path: path.write_bytes(b""))
    assert w.report_dlg.save_pdf(old) is False
    assert old.read_bytes() == b"ANTIGO"
    assert not list(tmp_path.glob("*.tmp"))


def test_pdf_name_uses_serial_of_the_run_not_the_field(make_win):
    from commbench.ptu.app import PROD
    fake = FakePtu()
    w = make_win(fake, PROD)
    run_production(w, fake)
    w.serie.setText("PROXIMO-PTU")               # operador já digitou o próximo
    w.show_sheet()
    assert "SN_1234" in w.report_dlg.default.name and "PROXIMO" not in w.report_dlg.default.name


def test_close_cancelled_keeps_procedure_running(make_win):
    from commbench.ptu.app import PROD
    fake = FakePtu(silent={"V"})
    w = make_win(fake, PROD)
    w.serie.setText("1")
    w.start_production()
    w._confirm_discard = lambda: False            # operador clica Cancelar em "Salvar projeto?"
    w.close()
    assert w.running and w.isVisible()


def test_lost_connection_ends_procedure_at_once(make_win):
    from commbench.ptu.app import PROD
    fake = FakePtu()
    w = make_win(fake, PROD)
    w.serie.setText("1")
    w.start_production()
    assert pump(10, lambda: w.seq.state == "operador")   # passo de religar: espera até 180 s
    w.session.close()                                     # cabo USB arrancado
    assert pump(1, lambda: not w.running)
    assert w.prod_seq.verdict == "INTERROMPIDO"
    assert any("comunicação perdida" in s.detalhe for s in w.prod_seq.steps)


def test_tracker_waits_as_long_as_the_procedure(make_win):
    from commbench.ptu.app import ENG
    from commbench.ptu.runner import RESPONSE_TIMEOUT_S
    w = make_win(FakePtu(), ENG)
    assert w.tracker.stale_s == RESPONSE_TIMEOUT_S


def test_delayed_initial_reading_respects_mode_and_fkeys_blocked(make_win, monkeypatch):
    import commbench.ptu.app as ptu_app
    from commbench.ptu.app import PROD
    fake = FakePtu(silent={"V"})
    w = make_win(fake, PROD)
    w.toggle_connection()
    w.start_initial_reading()                      # disparo atrasado já no modo produção
    assert not w.running
    w.serie.setText("1")
    w.start_production()
    def boom(*a, **k):
        raise AssertionError("não devia pedir valor durante o procedimento")
    monkeypatch.setattr(ptu_app, "ask_text", boom)
    rows = [i for i, s in enumerate(w.project.sequences) if "?" in s["sequence"]]
    assert rows and w.send_sequence(rows[0]) is False
