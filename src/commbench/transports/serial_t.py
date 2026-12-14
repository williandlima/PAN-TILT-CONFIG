"""Porta serial (RS232, RS422/485 via conversor, USB-serial, COM virtual).

Uma thread de leitura por porta. Os bytes recebidos são agrupados em pacotes
pelo intervalo entre bytes (`gap_ms`): se a linha fica em silêncio por mais que
isso, o pacote é fechado. O timestamp é o do PRIMEIRO byte do pacote, tomado na
própria thread de leitura.
"""

import threading
from dataclasses import asdict, dataclass

import serial
from serial.tools import list_ports

from commbench.core import clock
from commbench.transports.base import ModemSignals, Transport

STANDARD_BAUDS = [300, 600, 1200, 2400, 4800, 9600, 14400, 19200, 28800, 38400,
                  57600, 76800, 115200, 230400, 250000, 460800, 500000, 921600,
                  1000000, 2000000]

PARITY = {"Nenhuma": serial.PARITY_NONE, "Par": serial.PARITY_EVEN,
          "Ímpar": serial.PARITY_ODD, "Marca": serial.PARITY_MARK,
          "Espaço": serial.PARITY_SPACE}
STOPBITS = {"1": serial.STOPBITS_ONE, "1.5": serial.STOPBITS_ONE_POINT_FIVE,
            "2": serial.STOPBITS_TWO}
FLOW = ("Nenhum", "RTS/CTS", "Xon/Xoff", "DTR/DSR")


@dataclass
class SerialConfig:
    port: str = ""
    baud: int = 115200
    bytesize: int = 8
    parity: str = "Nenhuma"
    stopbits: str = "1"
    flow: str = "Nenhum"
    gap_ms: float = 20.0          # silêncio que fecha um pacote
    max_packet: int = 4096
    rts_on_open: bool = True
    dtr_on_open: bool = True

    def short(self) -> str:
        p = {"Nenhuma": "N", "Par": "E", "Ímpar": "O", "Marca": "M", "Espaço": "S"}[self.parity]
        return f"{self.port} · {self.baud} {self.bytesize}{p}{self.stopbits}"

    def to_dict(self) -> dict:
        return asdict(self)


def list_serial_ports() -> list[tuple[str, str]]:
    """[(dispositivo, descrição)] ordenado: COM3, COM10..."""
    def key(p):
        name = p.device
        digits = "".join(c for c in name if c.isdigit())
        return (name.rstrip("0123456789"), int(digits) if digits else 0)
    return [(p.device, p.description or p.device) for p in sorted(list_ports.comports(), key=key)]


class SerialTransport(Transport):
    supports_signals = True

    def __init__(self, config: SerialConfig) -> None:
        super().__init__()
        self.config = config
        self._ser: serial.Serial | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._write_lock = threading.Lock()
        self._brk = False

    # ---- ciclo de vida -------------------------------------------------
    def open(self) -> None:
        c = self.config
        if not c.port:
            raise ValueError("Selecione uma porta")
        ser = serial.serial_for_url(c.port, do_not_open=True)
        ser.baudrate = int(c.baud)      # valores fora do padrão são aceitos
        ser.bytesize = int(c.bytesize)
        ser.parity = PARITY[c.parity]
        ser.stopbits = STOPBITS[c.stopbits]
        ser.rtscts = c.flow == "RTS/CTS"
        ser.xonxoff = c.flow == "Xon/Xoff"
        ser.dsrdtr = c.flow == "DTR/DSR"
        # timeout curto: permite detectar o fim do pacote pelo silêncio
        ser.timeout = max(0.001, min(c.gap_ms / 2000.0, 0.01))
        ser.write_timeout = 2.0
        # estado inicial das linhas antes de abrir (evita pulso indesejado)
        if c.flow != "RTS/CTS":
            ser.rts = c.rts_on_open
        if c.flow != "DTR/DSR":
            ser.dtr = c.dtr_on_open
        ser.open()
        self._ser = ser
        self._stop.clear()
        self._thread = threading.Thread(target=self._reader, name=f"rx-{c.port}", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        if self._ser is not None:
            try:
                self._ser.close()
            finally:
                self._ser = None

    @property
    def is_open(self) -> bool:
        return self._ser is not None and self._ser.is_open

    def describe(self) -> str:
        return self.config.short()

    # ---- dados ---------------------------------------------------------
    def write(self, data: bytes) -> None:
        if self._ser is None:
            raise RuntimeError("Porta fechada")
        with self._write_lock:
            self._ser.write(data)
            self._ser.flush()

    def _reader(self) -> None:
        ser = self._ser
        assert ser is not None
        gap = self.config.gap_ms / 1000.0
        maxlen = self.config.max_packet
        buf = bytearray()
        first_ts = last_ts = 0.0
        while not self._stop.is_set():
            try:
                chunk = ser.read(max(1, ser.in_waiting))
            except (serial.SerialException, OSError, TypeError, AttributeError) as exc:
                if not self._stop.is_set() and self.on_error:
                    self.on_error(f"Erro de leitura: {exc}")
                break
            now = clock.now()
            if chunk:
                if buf and now - last_ts > gap:
                    self._emit(bytes(buf), first_ts)
                    buf.clear()
                if not buf:
                    first_ts = now
                buf += chunk
                last_ts = now
                while len(buf) >= maxlen:
                    self._emit(bytes(buf[:maxlen]), first_ts)
                    del buf[:maxlen]
                    first_ts = now
            elif buf and now - last_ts >= gap:
                self._emit(bytes(buf), first_ts)
                buf.clear()
        if buf:
            self._emit(bytes(buf), first_ts)

    def _emit(self, data: bytes, ts: float) -> None:
        if self.on_packet:
            self.on_packet(data, ts)

    # ---- sinais --------------------------------------------------------
    def get_signals(self) -> ModemSignals:
        s = self._ser
        if s is None:
            return ModemSignals()
        try:
            return ModemSignals(rts=bool(s.rts), dtr=bool(s.dtr), cts=bool(s.cts),
                                dsr=bool(s.dsr), dcd=bool(s.cd), ri=bool(s.ri), brk=self._brk)
        except (serial.SerialException, OSError, NotImplementedError, AttributeError):
            # portas virtuais (loop://, alguns drivers) não informam as linhas
            return ModemSignals(rts=bool(s.rts), dtr=bool(s.dtr), brk=self._brk)

    def set_rts(self, value: bool) -> None:
        if self._ser is not None:
            self._ser.rts = value

    def set_dtr(self, value: bool) -> None:
        if self._ser is not None:
            self._ser.dtr = value

    def send_break(self, duration: float = 0.25) -> None:
        if self._ser is None:
            raise RuntimeError("Porta fechada")
        self._brk = True
        try:
            with self._write_lock:
                self._ser.send_break(duration)
        finally:
            self._brk = False
