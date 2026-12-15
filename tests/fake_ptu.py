"""PTU falso por TCP, só para testes do modo produção/engenharia.

Repete o que o procedimento PTC registrou numa unidade real (firmware v3.5.0):
eco de cada byte, '*' para comando aceito, '* Tilt/Pan reset speed is N' na
consulta, e a mensagem de partida ao religar. O resto é resposta de teste —
NÃO é formato confirmado do PTU (o texto do V, em especial, é inventado aqui
de propósito, só para exercitar o programa).

Modos de defeito, para ver a folha mostrar a falha:
  ds_saves=False   -> DS responde '*' mas não grava (após religar volta o antigo)
  refuse={"RPS500"} -> esses comandos respondem '!'
  silent={"DS"}    -> esses comandos não respondem
"""

import socket
import threading
import time

BANNER = (b"\x00\x00?\x00\r\n### PAN-TILT CONTROLLER\r\n"
          b"### v3.5.0, (C)2010-2017 FLIR Systems, Inc., All Rights Reserved\r\nInitializing...")


class FakePtu:
    def __init__(self, ds_saves: bool = True, refuse=(), silent=(), version_reply="* v3.5.0") -> None:
        self.saved = {"RTS": 1000, "RPS": 1000}
        self.cur = dict(self.saved)
        self.ds_saves = ds_saves
        self.refuse = {c.upper() for c in refuse}
        self.silent = {c.upper() for c in silent}
        self.version_reply = version_reply
        self.received: list[str] = []
        self._srv = socket.socket()
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(("127.0.0.1", 0))
        self._srv.listen(1)
        self.port = self._srv.getsockname()[1]
        self._conn: socket.socket | None = None
        threading.Thread(target=self._serve, daemon=True).start()

    @property
    def url(self) -> str:
        return f"socket://127.0.0.1:{self.port}"

    def _send(self, data: bytes) -> None:
        if self._conn is not None:
            self._conn.sendall(data)

    def _serve(self) -> None:
        self._conn, _ = self._srv.accept()
        buf = b""
        while True:
            try:
                data = self._conn.recv(256)
            except OSError:
                return
            if not data:
                return
            self._send(data)                          # eco (EE)
            buf += data
            while b"\r" in buf or b"\n" in buf:
                i = min(x for x in (buf.find(b"\r"), buf.find(b"\n")) if x >= 0)
                cmd, buf = buf[:i].strip().upper().decode(), buf[i + 1:]
                if cmd:
                    self.received.append(cmd)
                    resp = self._answer(cmd)
                    if resp is not None:
                        time.sleep(0.01)
                        self._send((resp + "\r\n").encode())

    def _answer(self, cmd: str) -> str | None:
        if cmd in self.silent:
            return None
        if cmd in self.refuse:
            return "! Illegal argument"
        if cmd in ("RTS", "RPS"):
            return f"* {'Tilt' if cmd == 'RTS' else 'Pan'} reset speed is {self.cur[cmd]}"
        if cmd[:3] in ("RTS", "RPS") and cmd[3:].isdigit():
            self.cur[cmd[:3]] = int(cmd[3:])
            return "*"
        if cmd == "DS":
            if self.ds_saves:
                self.saved = dict(self.cur)
            return "*"
        if cmd == "V":
            return self.version_reply
        if cmd in ("PS", "TS", "PU", "TU", "PNU", "PXU", "TNU", "TXU", "PR", "TR"):
            return "* 1000"
        return "! Illegal command"

    def power_cycle(self) -> None:
        """Desliga e liga: volta ao que foi gravado e manda a mensagem de partida."""
        self.cur = dict(self.saved)
        self._send(BANNER)
        time.sleep(0.3)
        self._send(b"!T!T!P!P*\r\n")

    def close(self) -> None:
        for s in (self._conn, self._srv):
            try:
                if s is not None:
                    s.close()
            except OSError:
                pass
