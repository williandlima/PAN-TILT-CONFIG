"""Widgets pequenos reutilizáveis."""

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from commbench.gui import theme


class Led(QWidget):
    """Indicador redondo com rótulo. Se `clickable`, alterna e emite `toggled`."""

    toggled = Signal(bool)

    def __init__(self, label: str, clickable: bool = False, tooltip: str = "", parent=None) -> None:
        super().__init__(parent)
        self._label = label
        self._on = False
        self._clickable = clickable
        self._enabled_look = True
        self.setToolTip(tooltip)
        self.setMinimumHeight(28)
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self) -> QSize:
        return QSize(70, 28)

    def is_on(self) -> bool:
        return self._on

    def set_on(self, on: bool) -> None:
        if on != self._on:
            self._on = on
            self.update()

    def set_active(self, active: bool) -> None:
        self._enabled_look = active
        self.update()

    def mousePressEvent(self, ev) -> None:  # noqa: N802
        if self._clickable and self._enabled_look and ev.button() == Qt.MouseButton.LeftButton:
            self.set_on(not self._on)
            self.toggled.emit(self._on)

    def paintEvent(self, _ev) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QColor(theme.ORANGE if (self._clickable and self._enabled_look) else theme.PANEL2))
        p.setBrush(QColor(theme.PANEL2))
        p.drawRoundedRect(r, 4, 4)
        d = 10
        cy = r.center().y()
        led = QRectF(r.left() + 9, cy - d / 2, d, d)
        if self._on and self._enabled_look:
            glow = QColor(theme.ORANGE)
            glow.setAlpha(80)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(led.adjusted(-3, -3, 3, 3))
            p.setBrush(QColor(theme.ORANGE))
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.LED_OFF))
        p.drawEllipse(led)
        p.setPen(QColor(theme.TEXT if self._enabled_look else theme.MUTED))
        p.drawText(r.adjusted(26, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   self._label)


def section_title(text: str) -> QLabel:
    lbl = QLabel(text.upper())
    lbl.setObjectName("SectionTitle")
    return lbl


class Panel(QFrame):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Panel")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(10, 6, 10, 10)
        self.body.setSpacing(6)
