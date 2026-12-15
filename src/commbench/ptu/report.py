"""Folhas de resultado (produção e engenharia) em HTML.

Sem Qt: o HTML é o mesmo que a janela mostra e que vira PDF (QTextDocument +
QPdfWriter). Por isso só usa o que o QTextDocument entende: tabelas, bgcolor,
cores e negrito — nada de CSS moderno.
"""

import html
from datetime import datetime

from commbench.ptu.dpcl import Exchange
from commbench.ptu.runner import (AVISO, FALHA, INITIAL_QUERIES, NAO_EXEC, OK, TARGET_RESET_SPEED,
                                  Sequencer)

COR = {OK: "#1E7B34", FALHA: "#C62828", AVISO: "#B26A00", NAO_EXEC: "#666666"}
FUNDO = {OK: "#E3F2E6", FALHA: "#FDE3E3", AVISO: "#FFF1D6", NAO_EXEC: "#EEEEEE"}
VEREDITO = {"APROVADO": OK, "REPROVADO": FALHA, "INTERROMPIDO": FALHA,
            "CONCLUÍDO": OK, "COM FALHAS": FALHA}
NOMES = dict(INITIAL_QUERIES)

_HEAD = """<html><head><meta charset="utf-8"></head>
<body style="font-family:Arial,Helvetica,sans-serif; font-size:10pt; color:#111">"""


def _e(x) -> str:
    return html.escape(str(x))


def _when(ts: float | None) -> str:
    return datetime.fromtimestamp(ts).strftime("%d/%m/%Y %H:%M:%S") if ts else "—"


def _status(status: str) -> str:
    return (f'<td bgcolor="{FUNDO.get(status, "#FFFFFF")}" align="center">'
            f'<b style="color:{COR.get(status, "#111")}">{_e(status)}</b></td>')


def _table(head: list[str], rows: list[str], widths: list[int] | None = None) -> str:
    th = "".join(f'<th bgcolor="#0B1A30" style="color:#FFFFFF" align="left"'
                 f'{f" width={chr(34)}{widths[i]}%{chr(34)}" if widths else ""}>{_e(h)}</th>'
                 for i, h in enumerate(head))
    return (f'<table width="100%" border="1" cellspacing="0" cellpadding="4" '
            f'style="border-collapse:collapse; border-color:#999">'
            f"<tr>{th}</tr>{''.join(rows)}</table>")


def _title(kind: str, app: str, version: str) -> str:
    return (f'<table width="100%" cellpadding="6" cellspacing="0"><tr>'
            f'<td bgcolor="#0B1A30"><b style="color:#FF8C1A; font-size:15pt">{_e(app)}</b>'
            f'<br><span style="color:#FFFFFF">{_e(kind)} — FLIR PTU-D300E · software {_e(version)}</span></td>'
            f"</tr></table><br>")


def _verdict(text: str, sub: str) -> str:
    st = VEREDITO.get(text, FALHA)
    return (f'<table width="100%" cellpadding="10" cellspacing="0"><tr>'
            f'<td bgcolor="{FUNDO[st]}" align="center"><b style="color:{COR[st]}; font-size:20pt">'
            f"{_e(text)}</b><br>{_e(sub)}</td></tr></table><br>")


def _kv(pairs: list[tuple[str, str]]) -> str:
    rows = "".join(f'<tr><td width="32%" bgcolor="#F2F4F8"><b>{_e(k)}</b></td><td>{v}</td></tr>'
                   for k, v in pairs)
    return (f'<table width="100%" border="1" cellspacing="0" cellpadding="4" '
            f'style="border-collapse:collapse; border-color:#999">{rows}</table><br>')


def _failures(items: list[str]) -> str:
    if not items:
        return ('<p><b style="color:#1E7B34">Nenhuma falha detectada.</b></p>')
    lis = "".join(f"<li>{i}</li>" for i in items)
    return (f'<table width="100%" cellpadding="8" cellspacing="0"><tr><td bgcolor="#FDE3E3">'
            f'<b style="color:#C62828">FALHAS E AVISOS DETECTADOS ({len(items)})</b><ul>{lis}</ul>'
            f"</td></tr></table><br>")


def _step_fail(s) -> str:
    what = f"<b>{_e(s.titulo)}</b> (<code>{_e(s.comando or 'operador')}</code>): {_e(s.status)}"
    detail = ", ".join(x for x in (f"obtido: {s.obtido}" if s.obtido else "", s.detalhe) if x)
    return what + (f" — {_e(detail)}" if detail else "")


def _firmware(seq: Sequencer | None) -> str:
    if seq is None:
        return "não lida"
    d = seq.data
    parts = []
    if d.get("firmware_v"):
        parts.append(f"V: {_e(d['firmware_v'])}")
    if d.get("firmware_partida"):
        parts.append(f"mensagem de partida: v{_e(d['firmware_partida'])}")
    if d.get("firmware_aviso"):
        parts.append(f'<b style="color:#B26A00">{_e(d["firmware_aviso"])}</b>')
    return " · ".join(parts) or "não lida"


def _ident(meta: dict, start_key: str, end_key: str | None) -> list[tuple[str, str]]:
    """Dados do pan-tilt e do responsável; data e hora vêm do relógio do PC."""
    t0, t1 = meta.get(start_key), meta.get(end_key) if end_key else None
    hora = _clock(t0) + (f" às {_clock(t1)}" if t1 else "")
    return [("Modelo / PN", _e(meta.get("modelo") or "—")),
            ("Nº de série do PTU", _e(meta.get("serie") or "—")),
            ("Operador", _e(meta.get("operador") or "—")),
            ("ID", _e(meta.get("id") or "—")),
            ("Data", _day(t0)),
            ("Hora", hora if t0 else "—")]


def _day(ts: float | None) -> str:
    return datetime.fromtimestamp(ts).strftime("%d/%m/%Y") if ts else "—"


def _clock(ts: float | None) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S") if ts else "—"


def _signatures() -> str:
    return ('<br><table width="100%" cellpadding="14" cellspacing="0" border="1" '
            'style="border-collapse:collapse; border-color:#999"><tr>'
            "<td width=\"50%\">Executado por:<br><br>Data:</td>"
            "<td width=\"50%\">Aprovado por:<br><br>Data:</td></tr></table>")


# =================================================================== produção
def production_sheet(seq: Sequencer, meta: dict) -> str:
    """Folha do modo produção: o procedimento de configuração e teste passou ou não, e onde falhou."""
    ensaio = [s for s in seq.steps if s.grupo != "inicial"]
    rows = []
    for i, s in enumerate(ensaio, 1):
        rows.append(f"<tr><td align=\"center\">{i}</td><td>{_e(s.titulo)}</td>"
                    f"<td><code>{_e(s.comando or '(operador)')}</code></td>"
                    f"<td>{_e(s.esperado)}</td><td>{_e(s.obtido or s.detalhe)}</td>{_status(s.status)}</tr>")
    initial = [s for s in seq.steps if s.grupo == "inicial" and s.comando != "V"]
    irows = [f"<tr><td>{_e(NOMES.get(s.comando, s.titulo))}</td><td><code>{_e(s.comando)}</code></td>"
             f"<td>{_e(s.obtido or s.detalhe)}</td>{_status(s.status)}</tr>" for s in initial]
    ok = sum(1 for s in ensaio if s.status == OK)
    sub = (f"{ok} de {len(ensaio)} etapas aprovadas — velocidade de reset RTS/RPS = "
           f"{meta.get('alvo', TARGET_RESET_SPEED)}, gravada com DS")
    return (_HEAD + _title("Folha de resultados — CONFIGURAÇÃO E TESTE", meta.get("app", ""), meta.get("version", ""))
            + _verdict(seq.verdict, sub)
            + _kv(_ident(meta, "inicio", "fim") + [
                   ("Porta", _e(meta.get("porta", "—"))),
                   ("Firmware", _firmware(seq))])
            + _failures([_step_fail(s) for s in seq.failures()])
            + "<h3>Etapas do procedimento de configuração e teste (PTC)</h3>"
            + _table(["#", "Etapa", "Comando", "Esperado", "Obtido", "Resultado"], rows, [4, 26, 14, 16, 26, 14])
            + "<h3>Configuração encontrada no início</h3>"
            + _table(["Parâmetro", "Comando", "Valor lido", "Leitura"], irows, [38, 14, 32, 16])
            + _signatures() + "</body></html>")


# ================================================================= engenharia
def engineering_sheet(meta: dict, initial: Sequencer | None, final: Sequencer | None,
                      log: list[Exchange], comm_errors: list[str], pending_ds: bool) -> str:
    """Folha de engenharia: configuração antes/depois, cada comando com a resposta
    e o tempo, e tudo o que deu errado."""
    ini = initial.config("inicial") if initial else {}
    fin = final.config("final") if final else {}
    crows = []
    for cmd, name in INITIAL_QUERIES:
        a, b = ini.get(cmd, "—"), fin.get(cmd, "—")
        changed = a != "—" and b != "—" and a != b
        bg = ' bgcolor="#FFF1D6"' if changed else ""
        crows.append(f"<tr{bg}><td>{_e(name)}</td><td><code>{_e(cmd)}</code></td>"
                     f"<td>{_e(a)}</td><td>{_e(b)}</td><td align=\"center\">{'alterado' if changed else ''}</td></tr>")
    xrows = []
    for x in log:
        st = OK if not x.is_error else FALHA
        lat = f"{x.latency_ms:.0f}" if x.latency_ms is not None else "—"
        xrows.append(f"<tr><td>{datetime.fromtimestamp(x.ts).strftime('%H:%M:%S.%f')[:-3]}</td>"
                     f"<td><code>{_e(x.command)}</code></td>"
                     f"<td><code>{_e(x.response if x.response is not None else '(sem resposta)')}</code></td>"
                     f"<td align=\"right\">{lat}</td>{_status(st)}</tr>")
    lats = [x.latency_ms for x in log if x.latency_ms is not None]
    stats = (f"{len(log)} comandos · {sum(1 for x in log if x.is_error)} com erro ou sem resposta"
             + (f" · resposta mín/méd/máx {min(lats):.0f}/{sum(lats) / len(lats):.0f}/{max(lats):.0f} ms" if lats else ""))
    fails = []
    for seq in (initial, final):
        if seq:
            fails += [_step_fail(s) for s in seq.failures()]
    fails += [f"<b>{_e(x.command)}</b>: {_e(x.response or 'sem resposta')}" for x in log if x.is_error]
    fails += [f"Comunicação: {_e(m)}" for m in comm_errors]
    if pending_ds:
        fails.append("<b>Parâmetros alterados e NÃO gravados com DS</b> — voltam ao valor antigo ao desligar o PTU")
    verdict = "COM FALHAS" if fails else "CONCLUÍDO"
    return (_HEAD + _title("Folha de resultados — ENGENHARIA", meta.get("app", ""), meta.get("version", ""))
            + _verdict(verdict, stats)
            + _kv(_ident(meta, "gerado", None) + [
                   ("Porta", _e(meta.get("porta", "—"))),
                   ("Tráfego", _e(meta.get("trafego", "—"))),
                   ("Firmware", _firmware(initial)),
                   ("Gravação (DS)", '<b style="color:#C62828">pendente</b>' if pending_ds else "nada pendente")])
            + _failures(fails)
            + "<h3>Configuração: início da sessão × final</h3>"
            + _table(["Parâmetro", "Comando", "Início", "Final", ""], crows, [30, 12, 22, 22, 14])
            + "<h3>Comandos e respostas</h3>"
            + _table(["Hora", "Comando", "Resposta", "ms", "Resultado"], xrows, [14, 16, 44, 8, 18])
            + "</body></html>")
