"""Barra de envio manual com histórico e pedido de parâmetros."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QWidget)

from commbench.gui import theme
from commbench.protocol.parser import SequenceError, build, params_of, parse, unescape

TERMINATORS = {"Sem final": b"", "CR": b"\r", "LF": b"\n", "CR+LF": b"\r\n"}
MODES = ("MISTO", "HEX", "ASCII")

HELP = ("<b>MISTO</b>: \"texto\" &nbsp; 0x1A ou 1A &nbsp; #255 (decimal) &nbsp; %1010 (binário)<br>"
        "?{nome:u16be} pede um valor &nbsp; ${crc16_modbus} calcula o CRC<br>"
        "<b>HEX</b>: só bytes hexadecimais &nbsp; <b>ASCII</b>: texto com \\r \\n \\t \\xHH")


class ParamDialog(QDialog):
    def __init__(self, params, last: dict[str, str], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Parâmetros do envio")
        form = QFormLayout(self)
        self.edits: dict[str, QLineEdit] = {}
        for p in params:
            e = QLineEdit(last.get(p.name, ""))
            e.setFont(theme.mono_font(10))
            e.setPlaceholderText({"str": "texto", "hex": "DE AD BE EF"}.get(p.kind, "ex.: 16 ou 0x10"))
            form.addRow(f"{p.name}  ({p.kind})", e)
            self.edits[p.name] = e
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Enviar")
        bb.button(QDialogButtonBox.StandardButton.Ok).setObjectName("Primary")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def values(self) -> dict[str, str]:
        return {k: e.text() for k, e in self.edits.items()}


class HistoryLineEdit(QLineEdit):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.history: list[str] = []
        self._idx = 0

    def push(self, text: str) -> None:
        if text and (not self.history or self.history[-1] != text):
            self.history.append(text)
            self.history = self.history[-200:]
        self._idx = len(self.history)

    def keyPressEvent(self, ev) -> None:  # noqa: N802
        if ev.key() == Qt.Key.Key_Up and self.history:
            self._idx = max(0, self._idx - 1)
            self.setText(self.history[self._idx])
        elif ev.key() == Qt.Key.Key_Down and self.history:
            self._idx = min(len(self.history), self._idx + 1)
            self.setText(self.history[self._idx] if self._idx < len(self.history) else "")
        else:
            super().keyPressEvent(ev)


class SendBar(QWidget):
    send_bytes = Signal(bytes)
    error = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = HistoryLineEdit()
        self.edit.setFont(theme.mono_font(10))
        self.edit.setPlaceholderText('Ex.: 01 03 ?{addr:u16be} 00 01 ${crc16_modbus}   ou   "AT+VER?"')
        self.edit.setToolTip(HELP)
        self.mode = QComboBox()
        self.mode.addItems(MODES)
        self.mode.setToolTip(HELP)
        self.term = QComboBox()
        self.term.addItems(list(TERMINATORS))
        self.term.setToolTip("Bytes acrescentados ao final de cada envio")
        self.btn = QPushButton("Enviar")
        self.btn.setObjectName("Primary")
        self.btn.setMinimumWidth(90)
        self.status = QLabel()
        self.status.setObjectName("Muted")
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.mode)
        lay.addWidget(self.term)
        lay.addWidget(self.btn)
        self.edit.returnPressed.connect(self.do_send)
        self.btn.clicked.connect(self.do_send)
        self._last_params: dict[str, str] = {}

    def do_send(self) -> None:
        text = self.edit.text()
        if not text.strip():
            return
        try:
            data = self.compile(text)
        except (SequenceError, KeyError) as exc:
            self.error.emit(str(exc).strip("'\""))
            return
        if data is None:      # usuário cancelou os parâmetros
            return
        self.edit.push(text)
        self.edit.clear()
        self.send_bytes.emit(data)

    def compile(self, text: str) -> bytes | None:
        mode = self.mode.currentText()
        if mode == "ASCII":
            data = unescape(text)
        else:
            if mode == "HEX" and any(c in text for c in '"#%'):
                raise SequenceError("No modo HEX use apenas dígitos hexadecimais (ou mude para MISTO)")
            segs = parse(text)
            params = params_of(segs)
            values: dict[str, str] = {}
            if params:
                dlg = ParamDialog(params, self._last_params, self)
                if dlg.exec() != QDialog.DialogCode.Accepted:
                    return None
                values = dlg.values()
                self._last_params.update(values)
            data = build(segs, values)
        return data + TERMINATORS[self.term.currentText()]

    def set_enabled(self, on: bool) -> None:
        self.btn.setEnabled(on)
