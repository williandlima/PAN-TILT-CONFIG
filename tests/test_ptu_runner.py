"""Motor do procedimento automático (sem Qt, sem porta): respostas entregues à mão."""

from commbench.ptu.report import engineering_sheet, production_sheet
from commbench.ptu.runner import (AVISO, FALHA, LIMITS, NAO_EXEC, OK, RESET_TIMEOUT_S, Sequencer, counts_for,
                                  degrees_for, find_version, production_steps, reading_steps)

LIM = {c: v for c, _, v in LIMITS}
CONFIG = ["DF", "DS", "RPS500", "RTS500", "DS", "R", "A"]
MOVES = ["PP1689", "A", "PP", "PP-1689", "A", "PP", "TP1689", "A", "TP", "TP-1689", "A", "TP",
         "R", "A"]                       # um eixo de cada vez, depois um novo reset
CHECKS = ["PR", "TR", "PN", "PX", "TN", "TX", "RPS", "RTS"]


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


def _answer_all(b: Bench, **override) -> None:
    pos = {"PP": 0, "TP": 0}
    b.seq.start(0.0)
    while b.seq.running:
        step = b.seq.current
        cmd = step.comando
        if cmd in override:
            b.reply(cmd, override[cmd])
        elif cmd == "V":
            b.reply("V", "* v3.5.0")
        elif cmd == "R":
            b.reply("R", "!T!T", "!P!P*")
        elif cmd in ("PR", "TR"):
            b.reply(cmd, "* 42.631579 seconds arc per position")
        elif cmd in LIM:
            b.reply(cmd, f"* Limit is {LIM[cmd]}")
        elif cmd in ("PP", "TP"):
            b.reply(cmd, f"* Current position is {pos[cmd]}")
        elif cmd[:2] in ("PP", "TP") and cmd[2:].lstrip("-").isdigit():
            pos[cmd[:2]] = int(cmd[2:])
            b.reply(cmd, "*")
        elif cmd in ("RTS", "RPS"):
            val = "1000" if step.grupo == "inicial" else "500"
            b.reply(cmd, f"* {'Tilt' if cmd == 'RTS' else 'Pan'} reset speed is {val}")
        else:
            b.reply(cmd, "*" if any(c.isdigit() for c in cmd) or cmd in ("DS", "DF", "A") else "* 1000")


def test_angle_to_counts_uses_production_resolution():
    assert counts_for(20) == 1689 and counts_for(-20) == -1689
    assert abs(degrees_for(1689) - 20.0) < degrees_for(0.5)      # erro < meia contagem


def test_production_sequence_order_and_passes():
    b = Bench(production_steps())
    _answer_all(b)
    n = b.sent.index("DF")
    assert b.sent[0] == "V" and "PN" in b.sent[:n]                # leitura inicial antes do DF
    assert b.sent[n:] == CONFIG + MOVES + CHECKS
    assert b.seq.verdict == "APROVADO"
    assert b.seq.data["RTS"] == "Tilt reset speed is 1000"          # valor ANTES de configurar
    html = production_sheet(b.seq, {"serie": "SN123", "operador": "Ana"})
    assert "APROVADO" in html and "SN123" in html and "Nenhuma falha detectada" in html
    # o que decide vem primeiro na folha
    assert html.index("Verificações principais") < html.index("Posicionamento") \
        < html.index("Configuração de produção aplicada") < html.index("Configuração encontrada")
    assert "42.631579" in html and "-14186" in html and "2533" in html
    assert "+20° = 1689 contagens" in html and "+20,001°" in html


def test_resolution_is_checked_with_six_decimals_and_other_checks_still_run():
    b = Bench(production_steps())
    _answer_all(b, PR="* 42.6316 seconds arc per position")
    pr = next(s for s in b.seq.steps if s.grupo == "check" and s.comando == "PR")
    assert pr.status == FALHA and "esperado 42.631579" in pr.detalhe
    assert b.seq.steps[-1].status == OK                            # checks seguintes rodaram
    assert b.seq.verdict == "REPROVADO"


def test_wrong_limit_fails_and_sheet_shows_it():
    b = Bench(production_steps())
    _answer_all(b, TX="* Maximum Tilt position is 2500")
    bad = [s for s in b.seq.steps if s.status == FALHA]
    assert [s.comando for s in bad] == ["TX"]
    html = production_sheet(b.seq, {})
    assert "REPROVADO" in html and "FALHAS E AVISOS DETECTADOS" in html and "esperado 2533" in html


def test_position_not_reached_fails():
    b = Bench(production_steps())
    _answer_all(b, TP="* Current Tilt position is 1686")
    bad = [s for s in b.seq.steps if s.status == FALHA]
    assert [s.titulo for s in bad] == ["Conferir posição do tilt em +20°", "Conferir posição do tilt em -20°"]
    assert b.seq.verdict == "REPROVADO"


def test_error_reply_is_not_shown_as_a_position():
    b = Bench(production_steps())
    _answer_all(b, TP="! Illegal argument 3")
    html = production_sheet(b.seq, {})
    assert "! Illegal argument 3" in html
    assert "3 contagens" not in html


def test_error_on_configuration_stops_before_reset():
    b = Bench(production_steps())
    _answer_all(b, RPS500="! Illegal argument")
    assert b.seq.verdict == "REPROVADO"
    assert "R" not in b.sent and b.sent.count("DS") == 1           # não segue depois da falha
    st = next(s for s in b.seq.steps if s.comando == "RPS500")
    assert st.status == FALHA and st.obtido == "! Illegal argument"
    assert b.seq.steps[-1].status == NAO_EXEC


def _until(b: Bench, cmd: str) -> None:
    b.seq.start(0.0)
    while b.seq.current.comando != cmd:
        _step = b.seq.current
        b.reply(_step.comando, "* v3.5.0" if _step.comando == "V" else "* 1000" if _step.grupo == "inicial" else "*")


def test_reset_waits_for_the_final_star():
    b = Bench(production_steps())
    _until(b, "R")
    b.reply("R", "!T!T")                                           # andamento: ainda não terminou
    assert b.seq.current.comando == "R"
    b.reply("!P!P*")
    assert b.seq.current.comando == "A" and b.seq.current.espera == "movimento"
    assert "RESET" in b.seq.prompt


def test_reset_in_pieces_with_star_alone_passes():
    # PTU real (reprovava na 0.6.0): cada pedaço numa linha e o '*' sozinho no fim
    b = Bench(production_steps())
    _until(b, "R")
    b.reply("R", "!T", "!T", "!P", "!P")
    assert b.seq.current.comando == "R"
    b.reply("*")
    r = next(s for s in b.seq.steps if s.comando == "R")
    assert r.status == OK and r.obtido == "!T!T!P!P*"
    assert b.seq.current.comando == "A"


def test_reset_bare_star_is_only_the_acceptance():
    # '*' logo depois do R é só o aceite: o passo espera o fim do reset
    b = Bench(production_steps())
    _until(b, "R")
    b.reply("R", "*")
    assert b.seq.current.comando == "R" and b.seq.running
    b.reply("!T!T!P!P*")
    assert b.seq.current.comando == "A"


def test_reset_timeout_after_bare_star_explains_it():
    b = Bench(production_steps())
    _until(b, "R")
    b.reply("R", "*")
    b.seq.poll(b.t + RESET_TIMEOUT_S + 1)
    r = next(s for s in b.seq.steps if s.comando == "R")
    assert r.status == FALHA and "aceitou o R" in r.detalhe


def test_reset_timeout_is_long_but_ends():
    b = Bench(production_steps())
    _until(b, "R")
    t0 = b.t
    b.seq.poll(t0 + 100)
    assert b.seq.running                                           # reset demora: espera mais que 5 s
    b.seq.poll(t0 + 121)
    assert b.seq.verdict == "REPROVADO"
    assert "reset não terminou" in next(s for s in b.seq.steps if s.comando == "R").detalhe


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
    sent = []
    s = Sequencer(reading_steps("inicial", True), lambda c: sent.append(c) or True)
    s.start(0)
    for t, line in enumerate(["!T", "!T!P", "!P*", "* v3.5.0", "* Tilt reset speed is 500"]):
        s.on_line(line, 0.1 * (t + 1))
    st = {x.comando: x for x in s.steps}
    assert st["V"].status == "OK" and st["V"].obtido == "v3.5.0"
    assert st["RTS"].obtido == "Tilt reset speed is 500"
