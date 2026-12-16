"""Exibição no formato do Docklight, sequências com '?' e arquivo de projeto."""

import json
from datetime import datetime

import pytest

from commbench.ptu.docklight import (RxChunker, count_params, fill_params, line, needs_confirmation,
                                     render, timestamp, to_ascii, valid_value)
from commbench.ptu.project import DEFAULT_SEQUENCES, Project


def test_control_chars_by_ascii_name():
    # o lixo de ligar o PTU, como aparece no procedimento: <NUL>, ?, <SOH>, <STX>
    assert to_ascii(b"\x00?\x01\x02") == "<NUL>?<SOH><STX>"
    assert to_ascii(b"RPS500\r\n") == "RPS500<CR><LF>"
    assert to_ascii(b"\t\x1b\x7f\xff") == "<HT><ESC><DEL><FFh>"


def test_views_hex_dec_bin():
    assert render(b"r\r\n", "HEX") == "72 0D 0A"
    assert render(b"r\r\n", "Decimal") == "114 013 010"
    assert render(b"r", "Binário") == "01110010"


def test_docklight_line_format():
    ts = datetime(2026, 3, 11, 10, 19, 41, 551000).timestamp()
    assert timestamp(ts) == "11/03/2026 10:19:41.551"
    assert line(ts, "TX", b"r\r\n") == "11/03/2026 10:19:41.551 [TX] - r<CR><LF>"


def test_rx_breaks_after_lf_keeping_bytes():
    c = RxChunker()
    out = c.feed(b"RPS\r\n* Pan reset speed is 500\r\n* ", 1.0)
    assert [b for _, b in out] == [b"RPS\r\n", b"* Pan reset speed is 500\r\n"]
    assert c.flush_idle(force=True) == [(1.0, b"* ")]


def test_rx_partial_waits_for_idle_then_flushes():
    c = RxChunker(idle_s=0.05)
    assert c.feed(b"\x00?\x01", 2.0) == []
    assert c.flush_idle() == []                 # ainda dentro do tempo
    import time
    time.sleep(0.07)
    assert c.flush_idle() == [(2.0, b"\x00?\x01")]


def test_rx_reset_pieces_stay_on_one_line_until_star():
    # PTU real: '!T' ... '!T' ... '!P' ... '!P' ... '*', segundos entre os pedaços
    import time
    c = RxChunker(idle_s=0.02)
    assert c.feed(b"R\r\n", 1.0) == [(1.0, b"R\r\n")]
    for piece in (b"!T", b"!T", b"!P", b"!P"):
        assert c.feed(piece, 2.0) == []
        time.sleep(0.04)
        assert c.flush_idle() == []              # silêncio não quebra o reset
    assert c.feed(b"*\r\n", 3.0) == [(2.0, b"!T!T!P!P*\r\n")]


def test_rx_reset_without_crlf_closes_after_star_and_idle():
    import time
    c = RxChunker(idle_s=0.02)
    c.feed(b"Initializing...!T!T!P!P", 1.0)
    time.sleep(0.04)
    assert c.flush_idle() == []
    c.feed(b"*", 1.5)
    time.sleep(0.04)
    assert c.flush_idle() == [(1.0, b"Initializing...!T!T!P!P*")]


def test_rx_reset_without_star_is_shown_after_hold():
    import time
    c = RxChunker(idle_s=0.01, hold_s=0.05)
    c.feed(b"!T!T", 1.0)
    time.sleep(0.07)
    assert c.flush_idle() == [(1.0, b"!T!T")]   # nada fica escondido


def test_rx_chunk_keeps_timestamp_of_first_byte():
    c = RxChunker()
    c.feed(b"* Tilt", 5.0)
    assert c.feed(b" reset speed is 500\r\n", 5.2) == [(5.0, b"* Tilt reset speed is 500\r\n")]


def test_fill_params_in_order():
    assert count_params("PNU? PXU?") == 2
    assert fill_params("PNU? PXU?", ["-1000", "1000"]) == "PNU-1000 PXU1000"
    assert fill_params("RPS?", ["500"]) == "RPS500"
    with pytest.raises(ValueError):
        fill_params("PS?", [])


@pytest.mark.parametrize("val,ok", [("500", True), ("-1000", True), ("", False),
                                    ("5 0", False), ("ç", False), ("?", False)])
def test_valid_value(val, ok):
    assert valid_value(val) is ok


def test_confirmation_only_for_lasting_commands():
    assert "TODOS" in needs_confirmation("DS")
    assert needs_confirmation("rps500 ds")          # minúsculas valem: o PTU não diferencia
    assert needs_confirmation("R")
    assert needs_confirmation("DF")
    for safe in ("RPS", "RPS500", "PP TP", "PS?", "H", "DSX"):
        assert needs_confirmation(safe) == "", safe


def test_defaults_start_with_reference_procedure():
    seqs = [s["sequence"] for s in DEFAULT_SEQUENCES]
    # F1… na ordem da configuração de produção; o dia a dia vem depois
    assert seqs[:8] == ["DF", "DS", "RPS500", "RTS500", "DS", "R", "PP1689 TP1689", "PP-1689 TP-1689"]
    # pedido do usuário: o nome mostra só o que o comando faz, sem "PTC" na frente
    assert not any(s["name"].startswith("PTC") for s in DEFAULT_SEQUENCES)
    for needed in ("RPS?", "RTS?", "PP TP", "H"):
        assert needed in seqs


def test_project_roundtrip_edit_save_again(tmp_path):
    f = tmp_path / "bancada.ptcfg"
    p = Project(port="COM10", baud=9600)
    p.sequences = [{"name": "Reset 500", "sequence": "RPS500 RTS500"}]
    p.save(f)
    q = Project.load(f)
    assert (q.port, q.baud, q.sequences) == ("COM10", 9600, p.sequences)
    q.sequences[0]["sequence"] = "RPS400 RTS400"
    q.save(f)
    assert Project.load(f).sequences[0]["sequence"] == "RPS400 RTS400"


def test_new_project_does_not_share_default_list():
    a, b = Project(), Project()
    a.sequences[0]["sequence"] = "XX"
    assert b.sequences[0]["sequence"] != "XX"
    assert DEFAULT_SEQUENCES[0]["sequence"] != "XX"


def test_rejects_other_json(tmp_path):
    f = tmp_path / "x.ptcfg"
    f.write_text('{"format": "outra-coisa"}', encoding="utf-8")
    with pytest.raises(ValueError):
        Project.load(f)


def test_imports_v1_file_from_version_0_2(tmp_path):
    f = tmp_path / "antigo.ptcfg"
    f.write_text(json.dumps({
        "format": "pan-tilt-config", "version": 1,
        "parameters": {"L": "U", "PS": 1000, "PU": 2000, "PNU": -500},
        "send_sequences": [{"name": "Ler posição", "command": "PP TP"}],
    }), encoding="utf-8")
    p = Project.load(f)
    # limite de velocidade antes da velocidade, limite de curso antes do LU
    assert p.sequences[0] == {"name": "Configuração importada", "sequence": "PU2000 PS1000 PNU-500 LU"}
    assert p.sequences[1] == {"name": "Ler posição", "sequence": "PP TP"}


# ---------------------------------------------------------------- correções da revisão
def test_rx_cr_only_lines_are_split():
    c = RxChunker()
    out = c.feed(b"* 1000\r* -500\r", 1.0)
    assert [b for _, b in out] == [b"* 1000\r"]          # o 2º <CR> espera: pode vir <LF>
    assert c.flush_idle(force=True) == [(1.0, b"* -500\r")]
    c2 = RxChunker()
    assert [b for _, b in c2.feed(b"* 1\r", 1.0) + c2.feed(b"\n* 2\r\n", 1.1)] == [b"* 1\r\n", b"* 2\r\n"]


def test_reset_progress_is_not_error():
    from commbench.ptu.docklight import is_reset_progress
    for ok in (b"!T", b"!T\r\n", b"!T!T", b"!P!P*\r\n", b"!T!T!P!P*\r\n"):
        assert is_reset_progress(ok), ok
    for err in (b"! Illegal command\r\n", b"!", b"! Maximum allowable Pan position is 14000"):
        assert not is_reset_progress(err), err


def test_line_keeps_accents_of_program_messages():
    assert line(0.0, "ERRO", "conexão perdida").endswith("[ERRO] - conexão perdida")


@pytest.mark.parametrize("cmd,setting", [
    ("RPS500", True), ("rts500", True), ("PS1200", True), ("PNU-1000", True), ("LU", True),
    ("FT", True), ("DF", True), ("PP1500", False), ("TP-500", False), ("PO100", False),
    ("RPS", False), ("PP", False), ("DS", False), ("H", False), ("A", False), ("R", False), ("_1", False)])
def test_changes_setting(cmd, setting):
    from commbench.ptu.docklight import changes_setting
    assert changes_setting(cmd) is setting


@pytest.mark.parametrize("content", [
    '{"format": "pan-tilt-config", "version": 2, "send_sequences": ["PP TP"]}',
    '{"format": "pan-tilt-config", "version": 2, "send_sequences": {"a": 1}}',
    '{"format": "pan-tilt-config", "version": 1, "parameters": ["PS"]}',
    '{"format": "pan-tilt-config", "version": "x"}',
    '{"format": "pan-tilt-config", "version": 2, "baud": "rápido"}',
    '["pan-tilt-config"]'])
def test_damaged_project_raises_valueerror(tmp_path, content):
    f = tmp_path / "x.ptcfg"
    f.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        Project.load(f)


def test_command_list_has_only_sourced_commands_and_no_duplicates():
    from commbench.ptu.commands import COMANDOS, FONTES
    nomes = [c.comando for c in COMANDOS]
    assert len(nomes) == len(set(nomes))
    for c in COMANDOS:
        assert c.fonte in FONTES, c
        assert c.exemplo.split()[0].isascii(), c
    # pedido do operador: na Ajuda, só os oficiais — nada sem confirmação
    tokens = {t.strip() for c in COMANDOS for t in c.comando.split("/")}
    # (DF entrou com a configuração de produção, informada pela engenharia do produto)
    for sem_fonte in ("PA", "PL", "PB", "PM", "PH", "WP", "DR", "V", "HP", "RE", "RQ"):
        assert sem_fonte not in tokens, sem_fonte
    # o que o procedimento PTC usa está na lista
    for needed in ("RPS / RTS", "DS", "DF", "R", "A", "H", "PP / TP", "PR / TR", "PN / TN", "PX / TX"):
        assert needed in nomes
