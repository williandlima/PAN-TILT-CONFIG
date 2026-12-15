"""Motor do ensaio automático (sem Qt, sem porta): respostas entregues à mão."""

from commbench.ptu.runner import (AVISO, FALHA, NAO_EXEC, OK, Sequencer, find_version,
                                  production_steps, reading_steps)
from commbench.ptu.report import engineering_sheet, production_sheet


class Bench:
    """Envia para uma lista e deixa o teste responder cada comando."""

    def __init__(self, steps):
        self.sent: list[str] = []
        self.t = 0.0
        self.seq = Sequencer(steps, self._send)

    def _send(self, text: str) -> bool:
        self.sent.append(text)
        return True

    def reply(self, *lines: str) -> None:
        self.t += 0.05
        for ln in lines:
            self.seq.on_line(ln, self.t)


def _answer_all(b: Bench, rts_after="500", rps_after="500", **override) -> None:
    b.seq.start(0.0)
    while b.seq.running:
        step = b.seq.current
        if not step.comando:                                   # religar
            b.reply("### PAN-TILT CONTROLLER", "### v3.5.0, (C)2010-2017 FLIR", "Initializing...", "!T!T!P!P*")
            continue
        cmd = step.comando
        if cmd in override:
            b.reply(cmd, override[cmd])
        elif cmd == "V":
            b.reply("V", "* v3.5.0")
        elif cmd in ("RTS", "RPS"):
            after = step.grupo == "final"
            val = (rts_after if cmd == "RTS" else rps_after) if after else (
                "1000" if step.grupo == "inicial" else "500")
            b.reply(cmd, f"* {'Tilt' if cmd == 'RTS' else 'Pan'} reset speed is {val}")
        else:
            b.reply(cmd, "*" if any(c.isdigit() for c in cmd) or cmd == "DS" else "* 1000")


def test_production_follows_document_order_and_passes():
    b = Bench(production_steps())
    _answer_all(b)
    # primeiro a leitura (firmware + configuração atual), depois o procedimento PTC
    assert b.sent[0] == "V"
    assert b.sent[1:3] == ["RTS", "RPS"]
    assert b.sent[-7:] == ["RTS500", "RPS500", "RTS", "RPS", "DS", "RTS", "RPS"]
    assert b.seq.verdict == "APROVADO"
    assert b.seq.data["firmware_partida"] == "3.5.0"
    assert b.seq.data["RTS"] == "Tilt reset speed is 1000"          # valor ANTES de configurar
    html = production_sheet(b.seq, {"serie": "SN123", "operador": "Ana"})
    assert "APROVADO" in html and "SN123" in html and "Nenhuma falha detectada" in html


def test_value_not_kept_after_power_cycle_fails_and_sheet_shows_it():
    b = Bench(production_steps())
    _answer_all(b, rts_after="1000")
    assert b.seq.verdict == "REPROVADO"
    bad = [s for s in b.seq.steps if s.status == FALHA]
    assert [s.titulo for s in bad] == ["Conferir vel. reset do tilt após religar"]
    assert bad[0].obtido == "Tilt reset speed is 1000"
    # o RPS depois do RTS que falhou não roda
    assert b.seq.steps[-1].status == NAO_EXEC
    html = production_sheet(b.seq, {})
    assert "REPROVADO" in html and "FALHAS E AVISOS DETECTADOS" in html and "esperado 500" in html


def test_error_reply_on_programming_stops_the_test():
    b = Bench(production_steps())
    _answer_all(b, RPS500="! Illegal argument")
    assert b.seq.verdict == "REPROVADO"
    assert "DS" not in b.sent                                     # não grava depois de uma falha
    st = next(s for s in b.seq.steps if s.comando == "RPS500")
    assert st.status == FALHA and st.obtido == "! Illegal argument"


def test_no_answer_is_a_communication_failure():
    b = Bench(production_steps())
    b.seq.start(0.0)
    b.seq.poll(4.0)
    assert b.seq.running
    b.seq.poll(5.5)                                               # passou do tempo de resposta
    assert b.seq.verdict == "REPROVADO"
    assert b.seq.steps[0].status == FALHA and "sem resposta" in b.seq.steps[0].detalhe


def test_unknown_v_is_only_a_warning():
    b = Bench(production_steps())
    _answer_all(b, V="! Illegal command")
    assert b.seq.steps[0].status == AVISO
    assert b.seq.verdict == "APROVADO"                            # o resto passou
    assert "! Illegal command" in production_sheet(b.seq, {})     # mas a folha mostra


def test_firmware_mismatch_is_reported():
    b = Bench(production_steps())
    _answer_all(b, V="* v3.4.0")
    assert "diferente" in b.seq.data["firmware_aviso"]


def test_cancel_marks_interrupted():
    b = Bench(production_steps())
    b.seq.start(0.0)
    b.reply("V", "* v3.5.0")
    b.seq.cancel(1.0)
    assert b.seq.verdict == "INTERROMPIDO"
    assert b.seq.steps[1].status == FALHA and "cancelado" in b.seq.steps[1].detalhe


def test_engineering_sheet_compares_and_lists_errors():
    from commbench.ptu.dpcl import Exchange
    ini = Bench(reading_steps("inicial", with_version=True))
    _answer_all(ini)
    fin = Bench(reading_steps("final", with_version=False))
    _answer_all(fin, PS="* 1200")
    log = [Exchange(0.0, "PS1200", "*", 12.0), Exchange(1.0, "XX", "! Illegal command", 9.0),
           Exchange(2.0, "DS", None, None)]
    html = engineering_sheet({"porta": "COM10"}, ini.seq, fin.seq, log, ["Erro de leitura: x"], True)
    assert "alterado" in html                                     # PS 1000 -> 1200
    assert "(sem resposta)" in html and "Illegal command" in html
    assert "NÃO gravados com DS" in html and "COM FALHAS" in html


def test_find_version():
    assert find_version("### v3.5.0, (C)2010-2017 FLIR") == "3.5.0"
    assert find_version("sem versão") == ""


def test_reset_progress_is_not_taken_as_an_answer():
    """PTU ainda terminando o reset ao conectar: '!T' não pode virar a resposta do V."""
    from commbench.ptu.runner import Sequencer, reading_steps
    sent = []
    s = Sequencer(reading_steps("inicial", True), lambda c: sent.append(c) or True)
    s.start(0)
    for t, line in enumerate(["!T", "!T!P", "!P*", "* v3.5.0", "* Tilt reset speed is 500"]):
        s.on_line(line, 0.1 * (t + 1))
    st = {x.comando: x for x in s.steps}
    assert st["V"].status == "OK" and st["V"].obtido == "v3.5.0"
    assert st["RTS"].obtido == "Tilt reset speed is 500"
