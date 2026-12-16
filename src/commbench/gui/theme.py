"""Tema azul-marinho + laranja (decisão D2).

Todas as cores ficam aqui. Contraste de cada cor de texto sobre BG >= 4,5:1.
"""

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

BG = "#0B1A30"          # fundo / monitor
BG_DARK = "#081426"     # barra superior e status
PANEL = "#12284A"
PANEL2 = "#183462"
LINE = "#24477A"
TEXT = "#E6EDF5"
MUTED = "#8A9BB5"
ORANGE = "#FF8C1A"      # ação principal, TX, LEDs acesos
ORANGE_HI = "#FFA64D"
ORANGE_LO = "#CC6E10"
RX = "#7CC4FF"
COMMENT = "#F5D76E"
OK = "#4ADE80"
ERROR = "#FF5C5C"
LED_OFF = "#33415A"

MONO_CANDIDATES = ["Cascadia Mono", "Consolas", "JetBrains Mono", "DejaVu Sans Mono", "Courier New"]
UI_CANDIDATES = ["Segoe UI", "Inter", "Noto Sans", "DejaVu Sans"]


def _first_available(candidates: list[str]) -> str:
    families = set(QFontDatabase.families())
    for name in candidates:
        if name in families:
            return name
    return candidates[-1]


def mono_font(size: int = 10) -> QFont:
    f = QFont(_first_available(MONO_CANDIDATES), size)
    f.setStyleHint(QFont.StyleHint.Monospace)
    return f


QSS = f"""
* {{ color: {TEXT}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget#TopBar, QStatusBar {{ background: {BG_DARK}; }}
QWidget#TopBar {{ border-bottom: 2px solid {ORANGE}; }}
QStatusBar {{ border-top: 1px solid {LINE}; color: {MUTED}; }}
QStatusBar QLabel {{ color: {MUTED}; padding: 0 10px; }}

QLabel#Logo {{ font-size: 16pt; font-weight: 700; padding-right: 14px; }}
QLabel#SectionTitle {{
    color: {ORANGE}; font-weight: 700; letter-spacing: 1px;
    padding: 6px 2px 4px 2px; border-bottom: 1px solid {LINE};
}}
QLabel#Muted {{ color: {MUTED}; }}

QFrame#Panel {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 6px; }}

QPushButton, QToolButton {{
    background: {PANEL2}; border: 1px solid {LINE}; border-radius: 4px;
    padding: 5px 12px; min-height: 18px;
}}
QPushButton:hover, QToolButton:hover {{ border-color: {ORANGE_HI}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {LINE}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {MUTED}; border-color: {PANEL2}; }}
QPushButton:checked, QToolButton:checked {{ border: 1px solid {ORANGE}; color: {ORANGE}; }}
QPushButton#Primary {{ background: {ORANGE}; border-color: {ORANGE}; color: {BG}; font-weight: 700; }}
QPushButton#Primary:hover {{ background: {ORANGE_HI}; }}
QPushButton#Primary:pressed {{ background: {ORANGE_LO}; }}
QPushButton#Primary:disabled {{ background: {PANEL2}; border-color: {PANEL2}; color: {MUTED}; }}
QPushButton#ModeButton {{ font-weight: 700; padding: 6px 14px; }}
QPushButton#ModeButton:checked {{ background: {ORANGE}; border-color: {ORANGE}; color: {BG}; }}
QPushButton#Danger {{ background: {PANEL2}; border-color: {ERROR}; color: {ERROR}; font-weight: 700; }}
QPushButton#Danger:disabled {{ border-color: {PANEL2}; color: {MUTED}; }}

QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {{
    background: {BG}; border: 1px solid {LINE}; border-radius: 4px; padding: 4px 6px;
    selection-background-color: {ORANGE}; selection-color: {BG};
}}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {ORANGE}; }}
QComboBox:disabled, QLineEdit:disabled, QSpinBox:disabled {{ color: {MUTED}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox QAbstractItemView {{
    background: {PANEL}; border: 1px solid {LINE};
    selection-background-color: {ORANGE}; selection-color: {BG};
}}

QPlainTextEdit#Monitor {{
    background: {BG}; border: 1px solid {LINE}; border-radius: 4px;
    selection-background-color: {PANEL2}; selection-color: {TEXT};
}}

QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {LINE}; border-radius: 3px; background: {BG}; }}
QCheckBox::indicator:checked {{ background: {ORANGE}; border-color: {ORANGE}; }}

QScrollBar:vertical {{ background: {BG}; width: 12px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {PANEL2}; border-radius: 5px; min-height: 30px; margin: 2px; }}
QScrollBar::handle:vertical:hover {{ background: {LINE}; }}
QScrollBar:horizontal {{ background: {BG}; height: 12px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {PANEL2}; border-radius: 5px; min-width: 30px; margin: 2px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QSplitter::handle {{ background: {BG}; width: 8px; }}
QToolTip {{ background: {PANEL}; color: {TEXT}; border: 1px solid {ORANGE}; padding: 4px; }}
QMenu {{ background: {PANEL}; border: 1px solid {LINE}; }}
QMenu::item:selected {{ background: {ORANGE}; color: {BG}; }}
QMessageBox QLabel {{ color: {TEXT}; }}
"""


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: BG, QPalette.ColorRole.WindowText: TEXT,
        QPalette.ColorRole.Base: BG, QPalette.ColorRole.AlternateBase: PANEL,
        QPalette.ColorRole.Text: TEXT, QPalette.ColorRole.Button: PANEL2,
        QPalette.ColorRole.ButtonText: TEXT, QPalette.ColorRole.Highlight: ORANGE,
        QPalette.ColorRole.HighlightedText: BG, QPalette.ColorRole.ToolTipBase: PANEL,
        QPalette.ColorRole.ToolTipText: TEXT, QPalette.ColorRole.PlaceholderText: MUTED,
        QPalette.ColorRole.Link: ORANGE,
    }
    for role, color in roles.items():
        pal.setColor(role, QColor(color))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(MUTED))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(MUTED))
    app.setPalette(pal)
    app.setFont(QFont(_first_available(UI_CANDIDATES), 10))
    app.setStyleSheet(QSS)
