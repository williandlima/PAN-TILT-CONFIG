"""Exibição e sequências no jeito do Docklight — sem Qt, testável.

O procedimento de referência (PTC "Configuração da velocidade de reset
RPS/RTS do PTU-D300E", rev 01) opera o PTU pelo Docklight e documenta a
tela dele. Este módulo reproduz o que o operador vê lá:

    03/11/2026 10:19:41.551 [TX] - PP<CR><LF>
    03/11/2026 10:19:41.580 [RX] - * Current Pan position is 0<CR><LF>

- caracteres de controle aparecem pelo nome ASCII entre < > (<CR>, <LF>,
  <NUL>, <SOH>...), como no lixo que o PTU manda ao ligar;
- as mesmas linhas podem ser vistas em ASCII, HEX, decimal ou binário;
- o teclado envia o texto seguido de <CR><LF> (Enter), como o Keyboard
  Console do Docklight no procedimento;
- numa sequência de envio, cada '?' é um valor digitado na hora do envio,
  a mesma convenção de parâmetro do Docklight.
"""

import re
import time
from datetime import datetime

CRLF = "\r\n"

_CTRL = ["NUL", "SOH", "STX", "ETX", "EOT", "ENQ", "ACK", "BEL", "BS", "HT", "LF", "VT",
         "FF", "CR", "SO", "SI", "DLE", "DC1", "DC2", "DC3", "DC4", "NAK", "SYN", "ETB",
         "CAN", "EM", "SUB", "ESC", "FS", "GS", "RS", "US"]

MODES = ("ASCII", "HEX", "Decimal", "Binário")


def to_ascii(data: bytes) -> str:
    out = []
    for b in data:
        if b < 0x20:
            out.append(f"<{_CTRL[b]}>")
        elif b == 0x7F:
            out.append("<DEL>")
        elif b > 0x7F:
            out.append(f"<{b:02X}h>")      # fora do ASCII: código em hexa
        else:
            out.append(chr(b))
    return "".join(out)


def render(data: bytes, mode: str) -> str:
    if mode == "HEX":
        return " ".join(f"{b:02X}" for b in data)
    if mode == "Decimal":
        return " ".join(f"{b:03d}" for b in data)
    if mode == "Binário":
        return " ".join(f"{b:08b}" for b in data)
    return to_ascii(data)


def timestamp(ts: float) -> str:
    """'dd/mm/aaaa hh:mm:ss.mmm' — o formato das telas do procedimento."""
    d = datetime.fromtimestamp(ts)
    return d.strftime("%d/%m/%Y %H:%M:%S.") + f"{d.microsecond // 1000:03d}"


def line(ts: float, direction: str, data: bytes | str, mode: str = "ASCII") -> str:
    """Uma linha da tela. `data` em str é mensagem do programa (ERRO): sai como está,
    com acentos — só o que passou no barramento é renderizado byte a byte."""
    body = data if isinstance(data, str) else render(data, mode)
    return f"{timestamp(ts)} [{direction}] - {body}"


_RESET_PROGRESS = re.compile(rb"^\s*(?:![TP])+\*?\s*$")


# buffer que TERMINA num andamento de reset ainda aberto ('...!T', '...!T!P'):
# o PTU manda um '!T'/'!P' a cada eixo que chega ao fim de curso, segundos
# entre um e outro, e só fecha com '*'. Não quebra a linha por silêncio aí.
_RESET_OPEN = re.compile(rb"(?:![TP])+$")
RESET_HOLD_S = 150.0          # escolha do programa: maior que a espera do R (120 s)


def is_reset_progress(data: bytes) -> bool:
    """'!T', '!T!P', '!T!T!P!P*'... — o PTU marcando o fim de curso de cada eixo
    durante o reset. Começa com '!' mas NÃO é erro. Como o reset leva segundos,
    os pedaços podem chegar separados e sair cada um numa linha."""
    return bool(_RESET_PROGRESS.match(data))


class RxChunker:
    """Quebra a recepção em linhas da tela, guardando os bytes exatos.

    A quebra é DEPOIS do <LF> (o <CR><LF> fica visível no fim da linha,
    como no Docklight), ou depois de um <CR> sozinho — <CR> seguido de outro
    byte que não <LF> também fecha a linha, para duas respostas terminadas só
    em <CR> não virarem uma. O que chega sem <LF> — o lixo de ligar o PTU, um
    prompt, uma resposta cortada — sai sozinho após `idle_s` sem bytes,
    para nada ficar escondido. Exceção: o andamento de um reset ('!T', '!T!T',
    '!T!T!P'...) chega aos pedaços, segundos entre eles, e só termina no '*';
    a linha fica aberta até o '*' (como no Docklight: '!T!T!P!P*' numa linha só),
    ou até `hold_s`, para nada ficar escondido se o '*' nunca vier.
    """

    def __init__(self, idle_s: float = 0.15, hold_s: float = RESET_HOLD_S) -> None:
        self.idle_s = idle_s
        self.hold_s = hold_s
        self._buf = bytearray()
        self._ts = 0.0
        self._last = 0.0
        self._start = 0.0

    def feed(self, data: bytes, ts: float) -> list[tuple[float, bytes]]:
        out: list[tuple[float, bytes]] = []
        for b in data:
            # <CR> no fim do buffer: espera o próximo byte para saber se é <CR><LF>
            if self._buf and self._buf[-1] == 0x0D and b != 0x0A:
                out.append((self._ts, bytes(self._buf)))
                self._buf.clear()
            if not self._buf:
                self._ts = ts
                self._start = time.monotonic()
            self._buf.append(b)
            if b == 0x0A:
                out.append((self._ts, bytes(self._buf)))
                self._buf.clear()
        self._last = time.monotonic()
        return out

    def flush_idle(self, force: bool = False) -> list[tuple[float, bytes]]:
        now = time.monotonic()
        if (not force and _RESET_OPEN.search(self._buf)
                and now - self._start < self.hold_s):
            return []                                # reset em andamento: espera o '*'
        if self._buf and (force or now - self._last >= self.idle_s):
            chunk = (self._ts, bytes(self._buf))
            self._buf.clear()
            return [chunk]
        return []


# ------------------------------------------------------------ sequências
def count_params(sequence: str) -> int:
    return sequence.count("?")


def fill_params(sequence: str, values: list[str]) -> str:
    """'PNU? PXU?' + ['-1000', '1000'] -> 'PNU-1000 PXU1000'."""
    if len(values) != count_params(sequence):
        raise ValueError("número de valores diferente do número de '?'")
    parts = sequence.split("?")
    out = parts[0]
    for val, rest in zip(values, parts[1:]):
        out += val + rest
    return out


def valid_value(text: str) -> bool:
    """Valor de parâmetro: ASCII imprimível, sem espaço (o espaço termina o comando)."""
    return bool(text) and all(0x21 <= ord(c) < 0x7F for c in text) and "?" not in text


def tokens(sequence: str) -> list[str]:
    return [t.upper() for t in re.split(r"[ \r\n]+", sequence) if t]


# Comandos que mudam um parâmetro que o DS grava. Movimento (PP/TP/PO/TO),
# parada, espera e consultas não contam: não há o que "perder" sem DS.
_NOT_SETTINGS = ("PP", "TP", "PO", "TO")
_MODE_SETTINGS = {"LU", "LE", "LD", "CI", "CV", "FT", "FV", "EE", "ED", "DF"}


def changes_setting(cmd: str) -> bool:
    """True se `cmd` (um token já aceito pelo PTU com '*') altera configuração."""
    c = cmd.strip().upper()
    if c in _MODE_SETTINGS:
        return True
    if not any(ch.isdigit() for ch in c) or c.startswith(_NOT_SETTINGS):
        return False
    return c[0].isalpha()


def needs_confirmation(sequence: str) -> str:
    """Comandos com efeito duradouro ou que movem o PTU sozinho pedem confirmação.

    Devolve o texto do aviso, ou "" se pode enviar direto.
    """
    tk = tokens(sequence)
    if "DS" in tk:
        return ("DS grava no PTU TODOS os parâmetros em vigor agora — não só os que "
                "você mudou.\n\nDepois do '*', espere alguns segundos antes de desligar.")
    if "DF" in tk:
        return "DF restaura os padrões de FÁBRICA no PTU."
    if "R" in tk:
        return "R faz o reset: os dois eixos se movem para recalibrar."
    return ""
