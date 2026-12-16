import time

import pytest

from commbench.ptu.dpcl import LineAssembler, ResponseTracker, last_number, split_commands, to_text


def test_split_commands():
    assert split_commands("PP1000 TP-500 ") == ["PP1000", "TP-500"]
    assert split_commands("PR\r\nTR") == ["PR", "TR"]


def test_line_assembler_crlf_and_cr():
    la = LineAssembler()
    assert [l for _, l in la.feed(b"* 100\r\n* 2", 1.0)] == [b"* 100"]
    assert [l for _, l in la.feed(b"00\r", 2.0)] == [b"* 200"]
    assert la.feed(b"\n", 3.0) == []           # LF depois de CR não gera linha vazia


def test_line_assembler_flushes_partial_line():
    la = LineAssembler(idle_s=0.05)
    la.feed(b"PP1000", 1.0)
    assert la.flush_idle() == []
    time.sleep(0.08)
    assert la.flush_idle() == [(1.0, b"PP1000")]


def test_to_text_shows_control_bytes():
    assert to_text(b"A\x07B") == "A<07>B"


def test_terse_and_verbose_responses():
    tr = ResponseTracker()
    tr.sent("PP TP")
    assert tr.received("* 1000") == "PP"
    assert tr.received("* Current Tilt position is -500") == "TP"
    assert (tr.state.pan_counts, tr.state.tilt_counts) == (1000, -500)


def test_echo_is_not_a_response():
    tr = ResponseTracker()
    tr.sent("PP")
    assert tr.received("PP") is None             # eco (EE)
    assert tr.received("* 42") == "PP"
    assert tr.state.pan_counts == 42


def test_degrees_need_resolution_from_device():
    tr = ResponseTracker()
    tr.sent("PP")
    tr.received("* 1000")
    assert tr.state.pan_deg() is None            # nenhuma resolução fixa no código
    with pytest.raises(ValueError):
        tr.state.deg_to_counts("P", 10)
    tr.sent("PR TR")
    tr.received("* Pan resolution per position is 43.2")
    tr.received("* 43.2")
    assert tr.state.pan_deg() == pytest.approx(12.0)   # 1000 × 43,2"/3600
    assert tr.state.deg_to_counts("T", -12.0) == -1000


def test_error_recorded_and_set_command_consumed():
    tr = ResponseTracker()
    tr.sent("PP99999 PP")
    assert tr.received("! Maximum allowable Pan position is 14000") == "PP99999"
    assert "Maximum" in tr.state.last_error
    assert tr.received("* 10") == "PP"


def test_reset_response_is_not_error():
    tr = ResponseTracker()
    tr.sent("R")
    tr.received("!T!T!P!P*")
    assert tr.state.last_error == ""


def test_stale_pending_expires():
    tr = ResponseTracker(stale_s=0.05)
    tr.sent("PP")
    time.sleep(0.08)
    assert tr.received("* 5") is None
    assert last_number("* Current Pan position is -12.5") == -12.5


def test_reset_progress_answers_only_r_and_keeps_pairing():
    # bug: o fim do reset era descartado antes do tracker; o R ficava pendente
    # e cada resposta seguinte casava com o comando anterior
    tr = ResponseTracker()
    tr.sent("R")
    assert tr.received("!T!T") is None                  # andamento: não responde nada
    assert tr.received("!P!P*") == "R"                  # linha final responde ao R
    tr.sent("PP TP")
    assert tr.received("* Current Pan position is -1689") == "PP"
    assert tr.received("* Current Tilt position is 1689") == "TP"
    assert tr.state.pan_counts == -1689 and tr.state.tilt_counts == 1689


def test_stray_reset_end_without_r_is_ignored():
    tr = ResponseTracker()
    tr.sent("PP")
    assert tr.received("!T!T!P!P*") is None             # reset de ligar o PTU, sem R pendente
    assert tr.received("* 12") == "PP"


def test_reset_in_pieces_with_star_alone_answers_r():
    tr = ResponseTracker()
    tr.sent("R")
    for piece in ("!T", "!T", "!P", "!P"):
        assert tr.received(piece) is None
    assert tr.received("*") == "R"
    tr.sent("PP")
    assert tr.received("* Current Pan position is 5") == "PP"


def test_reset_waits_longer_than_a_common_command():
    # bug (modo engenharia, PTU real): o R vencia em 5 s como um comando comum e
    # a folha mostrava "R: sem resposta", embora o reset terminasse com '!T!T!P!P*'
    tr = ResponseTracker(stale_s=0.05, reset_stale_s=5.0)
    tr.sent("R")
    time.sleep(0.08)
    tr.expire()
    assert tr.log == []                                  # o R continua esperando
    assert tr.received("!T!T!P!P*") == "R"
    assert not tr.log[-1].is_error


def test_reset_still_expires_after_its_own_limit():
    tr = ResponseTracker(stale_s=0.01, reset_stale_s=0.05)
    tr.sent("R")
    time.sleep(0.08)
    tr.expire()
    assert [(x.command, x.response) for x in tr.log] == [("R", None)]


def test_several_responses_on_one_line():
    # "PP0 TP0" numa linha: se o PTU responder "* *", o TP0 não pode ficar sem resposta
    tr = ResponseTracker()
    tr.sent("PP0 TP0")
    assert tr.received("* *") == "TP0"
    assert [(x.command, x.response) for x in tr.log] == [("PP0", "*"), ("TP0", "*")]
    tr.sent("PP TP")
    tr.received("* Current Pan position is 10 * Current Tilt position is -20")
    assert tr.state.pan_counts == 10 and tr.state.tilt_counts == -20


def test_error_inside_a_line_of_responses():
    tr = ResponseTracker()
    tr.sent("PP0 TP99999")
    tr.received("* ! Maximum allowable Tilt position is 2533")
    assert [x.is_error for x in tr.log] == [False, True]
