"""Interpretador da sintaxe de sequências.

Formatos podem ser misturados na mesma linha, separados por espaço ou vírgula:

    "AT+RST\\r\\n"         texto ASCII entre aspas (escapes \\r \\n \\t \\0 \\\\ \\" \\xHH)
    0x1A  1A2B  FF        hexadecimal (com ou sem 0x, número par de dígitos)
    #255                  decimal, 1 byte (0..255)
    %10100101             binário, 1 byte (1 a 8 dígitos)

(# e % foram escolhidos porque "d"/"b" colidiriam com bytes HEX como D2 e B1.)
    ?{addr:u16be}         parâmetro pedido na hora do envio
    ${crc16_modbus}       checksum de todos os bytes anteriores
    ${sum8:1..-0}         checksum de uma faixa: início..fim (fim exclusivo;
                          negativos contam a partir da posição do checksum)

Tipos de parâmetro: u8, u16be, u16le, u32be, u32le, i8, i16be, i16le, i32be,
i32le, hex (sequência de bytes em hex), str (texto ASCII).
"""

import re
from dataclasses import dataclass

from commbench.protocol import checksum


class SequenceError(ValueError):
    pass


@dataclass(frozen=True)
class Literal:
    data: bytes


@dataclass(frozen=True)
class Param:
    name: str
    kind: str = "u8"


@dataclass(frozen=True)
class Check:
    algo: str
    start: int = 0
    end: int | None = None   # None = até a posição atual


Segment = Literal | Param | Check

PARAM_KINDS = {"u8", "i8", "u16be", "u16le", "i16be", "i16le",
               "u32be", "u32le", "i32be", "i32le", "hex", "str"}

_TOKEN = re.compile(r"""
    (?P<str>"(?:\\.|[^"\\])*")
  | (?P<param>\?\{(?P<pname>[A-Za-z_]\w*)(?::(?P<pkind>\w+))?\})
  | (?P<check>\$\{(?P<algo>\w+)(?::(?P<range>-?\d+\.\.-?\d*))?\})
  | (?P<dec>\#\d{1,3}(?!\d))
  | (?P<bin>%[01]{1,8}(?![01]))
  | (?P<hex>(?:0[xX])?[0-9A-Fa-f]+)
  | (?P<sep>[\s,;]+)
""", re.VERBOSE)

_ESCAPES = {"r": b"\r", "n": b"\n", "t": b"\t", "0": b"\0", "\\": b"\\",
            '"': b'"', "'": b"'", "e": b"\x1b", "a": b"\x07"}


def unescape(text: str) -> bytes:
    """Converte texto com escapes estilo C em bytes (Latin-1 para os demais)."""
    out = bytearray()
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            if nxt in "xX":
                hx = text[i + 2:i + 4]
                if len(hx) != 2 or not all(c in "0123456789abcdefABCDEF" for c in hx):
                    raise SequenceError(f"Escape \\x inválido na posição {i}")
                out.append(int(hx, 16))
                i += 4
                continue
            if nxt in _ESCAPES:
                out += _ESCAPES[nxt]
                i += 2
                continue
        try:
            out += ch.encode("latin-1")
        except UnicodeEncodeError:
            out += ch.encode("utf-8")
        i += 1
    return bytes(out)


def parse(text: str) -> list[Segment]:
    """Sintaxe mista → lista de segmentos."""
    segs: list[Segment] = []
    pos = 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m or m.end() == pos:
            raise SequenceError(f"Não entendi '{text[pos:pos + 12]}' (posição {pos + 1})")
        pos = m.end()
        kind = m.lastgroup
        if kind in ("pname", "pkind"):
            kind = "param"
        if kind in ("algo", "range"):
            kind = "check"
        if kind == "sep":
            continue
        if kind == "str":
            segs.append(Literal(unescape(m.group("str")[1:-1])))
        elif kind == "dec":
            v = int(m.group("dec")[1:])
            if v > 255:
                raise SequenceError(f"Decimal fora de 0..255: {m.group('dec')}")
            segs.append(Literal(bytes([v])))
        elif kind == "bin":
            segs.append(Literal(bytes([int(m.group("bin")[1:], 2)])))
        elif kind == "hex":
            h = m.group("hex")
            if h[:2] in ("0x", "0X"):
                h = h[2:]
            if len(h) % 2:
                raise SequenceError(f"HEX com número ímpar de dígitos: {m.group('hex')}")
            segs.append(Literal(bytes.fromhex(h)))
        elif kind == "param":
            pk = (m.group("pkind") or "u8").lower()
            if pk not in PARAM_KINDS:
                raise SequenceError(f"Tipo de parâmetro desconhecido: {pk}")
            segs.append(Param(m.group("pname"), pk))
        elif kind == "check":
            algo = m.group("algo").lower()
            checksum.get(algo)  # valida o nome já na edição
            start, end = 0, None
            if m.group("range"):
                a, b = m.group("range").split("..")
                start = int(a)
                end = int(b) if b else None
            segs.append(Check(algo, start, end))
    return _merge(segs)


def _merge(segs: list[Segment]) -> list[Segment]:
    out: list[Segment] = []
    for s in segs:
        if isinstance(s, Literal) and out and isinstance(out[-1], Literal):
            out[-1] = Literal(out[-1].data + s.data)
        else:
            out.append(s)
    return out


def params_of(segs: list[Segment]) -> list[Param]:
    seen: dict[str, Param] = {}
    for s in segs:
        if isinstance(s, Param) and s.name not in seen:
            seen[s.name] = s
    return list(seen.values())


def encode_param(p: Param, value: str) -> bytes:
    value = value.strip()
    if p.kind == "str":
        return unescape(value)
    if p.kind == "hex":
        try:
            return bytes.fromhex(value.replace("0x", "").replace(",", " "))
        except ValueError:
            raise SequenceError(f"{p.name}: HEX inválido") from None
    try:
        n = int(value, 0)
    except ValueError:
        raise SequenceError(f"{p.name}: número inválido '{value}'") from None
    signed = p.kind.startswith("i")
    size = {"8": 1, "16": 2, "32": 4}[p.kind[1:].rstrip("bel")]
    order = "little" if p.kind.endswith("le") else "big"
    try:
        return n.to_bytes(size, order, signed=signed)
    except OverflowError:
        raise SequenceError(f"{p.name}: {value} não cabe em {p.kind}") from None


def build(segs: list[Segment], values: dict[str, str] | None = None) -> bytes:
    """Monta os bytes finais, preenchendo parâmetros e calculando checksums."""
    values = values or {}
    out = bytearray()
    for s in segs:
        if isinstance(s, Literal):
            out += s.data
        elif isinstance(s, Param):
            if s.name not in values:
                raise SequenceError(f"Falta o valor do parâmetro '{s.name}'")
            out += encode_param(s, values[s.name])
        else:
            here = len(out)
            start = s.start if s.start >= 0 else here + s.start
            end = here if s.end is None else (s.end if s.end > 0 else here + s.end)
            if not 0 <= start <= end <= here:
                raise SequenceError(f"Faixa inválida para {s.algo}: {start}..{end}")
            out += checksum.compute(s.algo, bytes(out[start:end]))
    return bytes(out)


def compile_text(text: str, mode: str = "MISTO", values: dict[str, str] | None = None) -> bytes:
    """Atalho para o campo de envio manual.

    mode: "ASCII" (texto puro com escapes), "HEX" (apenas hex) ou "MISTO".
    """
    if mode == "ASCII":
        return unescape(text)
    if mode == "HEX" and re.search(r'["#%]', text):
        raise SequenceError("No modo HEX use apenas dígitos hexadecimais (ou mude para MISTO)")
    return build(parse(text), values)
