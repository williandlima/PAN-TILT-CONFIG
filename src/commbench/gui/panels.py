"""Painel lateral: configuração da porta, sinais de controle."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFormLayout, QGridLayout,
                               QHBoxLayout, QPushButton, QStyle, QWidget)

from commbench.gui.widgets import Led, Panel, section_title
from commbench.transports.base import ModemSignals
from commbench.transports.serial_t import (FLOW, PARITY, STANDARD_BAUDS, STOPBITS,
                                           SerialConfig, list_serial_ports)


class PortPanel(QWidget):
    """Configuração da porta serial."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        lay = QFormLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        lay.setHorizontalSpacing(10)

        row = QHBoxLayout()
        self.port = QComboBox()
        self.port.setEditable(True)      # aceita nomes digitados (ex.: COM25, loop://)
        self.port.setMinimumWidth(130)
        self.port.setToolTip("Porta COM. Pode digitar o nome se ela não aparecer na lista.")
        self.refresh_btn = QPushButton()
        self.refresh_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_BrowserReload))
        self.refresh_btn.setFixedWidth(34)
        self.refresh_btn.setToolTip("Atualizar lista de portas")
        self.refresh_btn.clicked.connect(self.refresh_ports)
        row.addWidget(self.port, 1)
        row.addWidget(self.refresh_btn)
        lay.addRow("Porta", row)

        self.baud = QComboBox()
        self.baud.setEditable(True)
        self.baud.addItems([str(b) for b in STANDARD_BAUDS])
        self.baud.setValidator(QIntValidator(50, 20_000_000, self))
        self.baud.setToolTip("Escolha ou digite qualquer valor (ex.: 31250, 250000)")
        lay.addRow("Baud", self.baud)

        self.bits = QComboBox()
        self.bits.addItems(["8", "7", "6", "5"])
        lay.addRow("Bits de dados", self.bits)

        self.parity = QComboBox()
        self.parity.addItems(list(PARITY))
        lay.addRow("Paridade", self.parity)

        self.stop = QComboBox()
        self.stop.addItems(list(STOPBITS))
        lay.addRow("Stop bits", self.stop)

        self.flow = QComboBox()
        self.flow.addItems(list(FLOW))
        lay.addRow("Fluxo", self.flow)

        self.gap = QDoubleSpinBox()
        self.gap.setRange(0.5, 5000)
        self.gap.setDecimals(1)
        self.gap.setSuffix(" ms")
        self.gap.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        self.gap.setToolTip("Silêncio na linha que encerra um pacote recebido.\n"
                            "Menor = pacotes mais curtos; maior = junta mensagens próximas.")
        lay.addRow("Fim de pacote", self.gap)

        self.refresh_ports()
        self.set_config(SerialConfig())

    def refresh_ports(self) -> None:
        current = self.port.currentText()
        self.port.clear()
        for dev, desc in list_serial_ports():
            self.port.addItem(dev, dev)
            self.port.setItemData(self.port.count() - 1, desc, Qt.ItemDataRole.ToolTipRole)
        if current:
            idx = self.port.findText(current)
            if idx >= 0:
                self.port.setCurrentIndex(idx)
            else:
                self.port.setEditText(current)

    def config(self) -> SerialConfig:
        return SerialConfig(
            port=self.port.currentText().strip(),
            baud=int(self.baud.currentText() or 9600),
            bytesize=int(self.bits.currentText()),
            parity=self.parity.currentText(),
            stopbits=self.stop.currentText(),
            flow=self.flow.currentText(),
            gap_ms=self.gap.value(),
        )

    def set_config(self, c: SerialConfig) -> None:
        if c.port:
            idx = self.port.findText(c.port)
            if idx >= 0:
                self.port.setCurrentIndex(idx)
            else:
                self.port.setEditText(c.port)
        self.baud.setEditText(str(c.baud))
        self.bits.setCurrentText(str(c.bytesize))
        self.parity.setCurrentText(c.parity)
        self.stop.setCurrentText(c.stopbits)
        self.flow.setCurrentText(c.flow)
        self.gap.setValue(c.gap_ms)

    def set_locked(self, locked: bool) -> None:
        """Durante a conexão os parâmetros ficam bloqueados."""
        for w in (self.port, self.refresh_btn, self.baud, self.bits, self.parity,
                  self.stop, self.flow, self.gap):
            w.setEnabled(not locked)


class SignalsPanel(QWidget):
    """LEDs dos sinais: RTS/DTR acionáveis, demais somente leitura, e Break."""

    rts_changed = Signal(bool)
    dtr_changed = Signal(bool)
    break_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setSpacing(6)
        self.rts = Led("RTS", clickable=True, tooltip="Request To Send — clique para alternar")
        self.dtr = Led("DTR", clickable=True, tooltip="Data Terminal Ready — clique para alternar")
        self.brk = Led("BRK", tooltip="Break em andamento")
        self.cts = Led("CTS", tooltip="Clear To Send (entrada)")
        self.dsr = Led("DSR", tooltip="Data Set Ready (entrada)")
        self.dcd = Led("DCD", tooltip="Data Carrier Detect (entrada)")
        self.ri = Led("RI", tooltip="Ring Indicator (entrada)")
        for i, led in enumerate((self.rts, self.dtr, self.brk, self.cts, self.dsr, self.dcd, self.ri)):
            grid.addWidget(led, i // 3, i % 3)
        self.break_btn = QPushButton("Enviar Break")
        self.break_btn.setToolTip("Mantém a linha TX em nível de espaço por 250 ms")
        grid.addWidget(self.break_btn, 3, 0, 1, 3)
        self.rts.toggled.connect(self.rts_changed)
        self.dtr.toggled.connect(self.dtr_changed)
        self.break_btn.clicked.connect(self.break_requested)
        self.set_connected(False)

    def set_connected(self, connected: bool) -> None:
        for led in (self.rts, self.dtr, self.brk, self.cts, self.dsr, self.dcd, self.ri):
            led.set_active(connected)
            if not connected:
                led.set_on(False)
        self.break_btn.setEnabled(connected)

    def show_signals(self, s: ModemSignals) -> None:
        self.rts.set_on(s.rts)
        self.dtr.set_on(s.dtr)
        self.brk.set_on(s.brk)
        self.cts.set_on(s.cts)
        self.dsr.set_on(s.dsr)
        self.dcd.set_on(s.dcd)
        self.ri.set_on(s.ri)


class SidePanel(Panel):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.body.addWidget(section_title("Porta"))
        self.port = PortPanel()
        self.body.addWidget(self.port)
        self.body.addSpacing(8)
        self.body.addWidget(section_title("Sinais"))
        self.signals = SignalsPanel()
        self.body.addWidget(self.signals)
        self.body.addStretch(1)
        self.setMinimumWidth(270)
        self.setMaximumWidth(340)
