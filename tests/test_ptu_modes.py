"""Janela × PTU falso: modo produção (ensaio automático) e modo engenharia
(leitura inicial ao conectar), folhas de resultados e PDF."""

import os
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
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path / "ini"))
    import commbench.ptu.app as ptu_app
    monkeypatch.setattr(ptu_app, "ask", lambda *a, **k: QMessageBox.StandardButton.Yes)

    def _no_dialog(*a, **k):                       # diálogo modal num teste trava a suíte
        raise AssertionError("diálogo de senha não esperado")
    monkeypatch.setattr(ptu_app, "ask_new_password", _no_dialog)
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
        if mode == ptu_app.ENG:
            w.eng_unlocked = True                 # a senha tem teste próprio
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
    assert pump(15, lambda: not w.running), [s.status for s in w.seq.steps]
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
    assert rx[0] == "V" and rx.index("RTS") < rx.index("DF")
    assert rx[rx.index("DF"):] == ["DF", "DS", "RPS500", "RTS500", "DS", "R", "A",
                                   "PP1689", "A", "PP", "PP-1689", "A", "PP", "TP1689", "A", "TP", "TP-1689", "A", "TP",
                                   "R", "A",
                                   "PR", "TR", "PN", "PX", "TN", "TX", "RPS", "RTS"]
    assert fake.saved == {"RTS": 500, "RPS": 500}
    assert w.report_dlg is not None and w.report_dlg.isVisible()
    html = w.report_dlg.html
    assert "APROVADO" in html and "Nenhuma falha detectada" in html
    assert "SN 1234" in html and "3.5.0" in html and "42.631579" in html
    assert not w.pending_ds                       # DS aceito
    # barra de status: posição da última leitura (-20°); o fim do reset não desalinha
    st = w.tracker.state
    assert (st.pan_counts, st.tilt_counts) == (-1689, -1689)
    # o reset chega aos pedaços ('!T' ... '!P' ... '*'): na tela é uma linha só
    rx = [bytes(d) for _, k, d in w.lines if k == "RX"]
    assert b"!T!T!P!P*\r\n" in rx
    assert not any(d in (b"!T", b"!P") for d in rx)


@pytest.mark.parametrize("kw, expect", [
    ({"limits": {"TN": -7600}}, "esperado -7599"),
    ({"res": 46.285714}, "esperado 42.631579"),
    ({"pos_error": 3}, "esperado 1689"),
])
def test_production_failure_shows_on_sheet(make_win, kw, expect):
    from commbench.ptu.app import PROD
    fake = FakePtu(**kw)
    w = make_win(fake, PROD)
    run_production(w, fake)
    assert w.prod_seq.verdict == "REPROVADO"
    html = w.report_dlg.html
    assert "REPROVADO" in html and expect in html
    assert "Nenhuma falha detectada" not in html
    assert "REPROVADO" in w.prod_verdict.text()


def test_production_refused_command_stops_before_ds(make_win):
    from commbench.ptu.app import PROD
    fake = FakePtu(refuse={"RPS500"})
    w = make_win(fake, PROD)
    run_production(w, fake)
    assert w.prod_seq.verdict == "REPROVADO"
    assert fake.received.count("DS") == 1 and "R" not in fake.received   # parou antes do reset
    assert "NÃO EXECUTADO" in w.report_dlg.html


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
    assert not w.input.isEnabled()                # teclado continua fora no modo produção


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
    fake = FakePtu(reset_s=30)
    w = make_win(fake, PROD)
    w.serie.setText("1")
    w.start_production()
    assert pump(10, lambda: w.seq.current is not None and w.seq.current.comando == "R")  # reset: espera longa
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


def test_production_has_no_keyboard_no_fkeys_no_ds_button(make_win):
    from commbench.ptu.app import PROD
    fake = FakePtu()
    w = make_win(fake, PROD)
    w.toggle_connection()
    assert w.session.is_open and not w.running
    assert not w.input.isEnabled() and not w.send_btn.isEnabled() and not w.ds_btn.isEnabled()
    assert "desabilitado" in w.input.placeholderText()
    w.input.setText("DS")
    w._send_input()                               # nem por Enter
    assert w.send_sequence(0) is False            # nem por F1
    assert w.halt_btn.isEnabled()                 # PARAR continua valendo
    pump(0.3, lambda: False)
    assert fake.received == []


def test_engineering_needs_password(make_win, monkeypatch):
    import commbench.ptu.app as ptu_app
    from commbench.ptu.app import ENG, PROD
    w = make_win(FakePtu(), PROD)
    answers, created = [], []
    monkeypatch.setattr(ptu_app, "ask_password", lambda *a, **k: answers.pop(0))

    def new_pw(parent, check_current=None):
        created.append(check_current)
        return created_answers.pop(0)
    created_answers = []
    monkeypatch.setattr(ptu_app, "ask_new_password", new_pw)
    answers.append(("errada", True))
    w.set_op_mode(ENG)
    assert w.op_mode == PROD and w.mode_btns[PROD].isChecked()
    answers.append(("", False))                   # Cancelar
    w.set_op_mode(ENG)
    assert w.op_mode == PROD
    # primeiro acesso com a senha inicial: abre "Criar senha"; cancelar = não entra
    answers.append((ptu_app.DEFAULT_ENG_PASSWORD, True))
    created_answers.append(None)
    w.set_op_mode(ENG)
    assert w.op_mode == PROD and created == [None]      # criar: sem campo de senha atual
    answers.append((ptu_app.DEFAULT_ENG_PASSWORD, True))
    created_answers.append("prim123")
    w.set_op_mode(ENG)
    assert w.op_mode == ENG and w.input.isEnabled() and w.has_own_password()
    # alterar: o diálogo recebe a conferência da senha atual
    created_answers.append("nova1234")
    assert w.change_eng_password()
    assert created[-1] is not None and created[-1]("nova1234") and not created[-1]("x")   # já salva
    w.set_op_mode(PROD)
    answers.append(("prim123", True))
    w.set_op_mode(ENG)                            # a antiga não vale mais
    assert w.op_mode == PROD
    answers.append(("nova1234", True))
    w.set_op_mode(ENG)
    assert w.op_mode == ENG and not answers and not created_answers
    assert "nova1234" not in str(w.settings.value("eng_senha"))   # só o hash fica guardado


def test_password_dialog_usual_rules(make_win):
    from commbench.ptu.app import DEFAULT_ENG_PASSWORD, PasswordDialog, password_problem
    assert password_problem("abc", "abc")                         # curta
    assert password_problem(DEFAULT_ENG_PASSWORD, DEFAULT_ENG_PASSWORD)
    assert password_problem("abcdef", "abcdeX")                   # confirmação
    assert password_problem(" abcdef", " abcdef")                 # espaço nas pontas
    assert password_problem("abcdef", "abcdef") == ""
    # alterar: senha atual, nova, confirmação; Salvar só com tudo certo
    d = PasswordDialog(None, check_current=lambda pw: pw == "atual1")
    assert not d.save_btn.isEnabled() and d.current.isVisibleTo(d)
    d.new.setText("novaA1"); d.confirm.setText("novaA1")
    assert not d.save_btn.isEnabled()                             # falta a atual
    d.current.setText("errada")
    assert d.save_btn.isEnabled()
    d._save()
    assert d.result() == 0 and "incorreta" in d.error.text()      # não fecha
    d.current.setText("novaA1")
    assert not d.save_btn.isEnabled() and "diferente da atual" in d.error.text()
    d.current.setText("atual1")
    d.show_pw.setChecked(True)
    from PySide6.QtWidgets import QLineEdit
    assert d.new.echoMode() == QLineEdit.EchoMode.Normal
    d._save()
    assert d.result() == 1
    # criar (primeiro acesso): sem campo de senha atual
    c = PasswordDialog(None, None)
    assert not c.current.isVisibleTo(c)
    c.new.setText("primeira"); c.confirm.setText("primeira")
    assert c.save_btn.isEnabled()


def test_program_always_opens_in_production(make_win):
    from commbench.ptu.app import ENG, PROD, MainWindow
    w = make_win(FakePtu(), ENG)
    w.settings.setValue("op_mode", ENG)
    w2 = MainWindow()
    w2._save_settings = lambda: None
    assert w2.op_mode == PROD and not w2.eng_unlocked
    w2.dirty = False
    w2.close()


def test_password_hash_is_pbkdf2():
    import hashlib
    import commbench.ptu.app as ptu_app
    assert ptu_app._pw_hash("abc", "00ff") == hashlib.pbkdf2_hmac(
        "sha256", b"abc", b"00ff", ptu_app._PW_ITER).hex()
    assert ptu_app._PW_ITER >= 100_000


def test_production_locks_sequence_and_project_menus(make_win):
    from commbench.ptu.app import ENG, PROD
    w = make_win(FakePtu(), ENG)
    assert all(a.isEnabled() for a in w.eng_actions)
    w.set_op_mode(PROD)
    assert w.eng_actions and not any(a.isEnabled() for a in w.eng_actions)
    before = [dict(q) for q in w.project.sequences]
    w.clear_sequences()                           # nem chamando direto (atalho)
    w.new_project()
    assert [dict(q) for q in w.project.sequences] == before


def test_operator_docs_do_not_carry_the_default_password():
    from pathlib import Path
    import commbench.ptu.app as ptu_app
    root = Path(__file__).resolve().parents[1]
    for f in ("build/portable_ptu/LEIA-ME.txt", "README.md"):
        text = (root / f).read_text(encoding="utf-8")
        assert f"`{ptu_app.DEFAULT_ENG_PASSWORD}`" not in text
        assert f"fabrica: {ptu_app.DEFAULT_ENG_PASSWORD}" not in text.lower()
