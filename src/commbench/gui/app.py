"""Inicialização da aplicação Qt."""

import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from commbench import APP_NAME, __version__

ASSETS = Path(__file__).resolve().parent.parent / "assets"


def run_gui(project_path: str | None = None, selftest: bool = False) -> int:
    if sys.platform == "win32":
        # Ícone próprio na barra de tarefas (senão aparece o do python.exe)
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"CommBench.{__version__}")
        except (AttributeError, OSError):
            pass

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setApplicationVersion(__version__)
    icon = ASSETS / "commbench.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))

    from commbench.gui import theme
    from commbench.gui.main_window import MainWindow

    theme.apply(app)
    win = MainWindow()
    if project_path:
        win.session.event(f"Abrir projeto: {project_path} (disponível na Fase 2)")
    win.show()
    if selftest:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(300, lambda: _selftest(win, app))
    return app.exec()


def _selftest(win, app) -> None:
    """Verificação de ponta a ponta do executável empacotado (sem hardware)."""
    from PySide6.QtCore import QTimer

    from commbench.core.records import Direction
    from commbench.protocol import checksum

    expected = bytes.fromhex("01030010000185CF")
    import tempfile
    log = Path(tempfile.gettempdir()) / "commbench_selftest.log"
    win._save_settings = lambda: None   # não altera as preferências do usuário
    try:
        assert checksum.compute("crc32", b"123456789") == bytes.fromhex("2639F4CB")
        win.side.port.port.setEditText("loop://")
        win.toggle_connection()
        assert win.session.is_open, "porta loop:// não abriu"
        win.send(bytes.fromhex("010300100001") + checksum.compute("crc16_modbus", bytes.fromhex("010300100001")))
    except Exception as exc:  # noqa: BLE001
        log.write_text(f"FALHOU: {exc}\n", encoding="utf-8")
        app.exit(1)
        return

    def check() -> None:
        rx = [r.data for r in win.session.buffer if r.direction == Direction.RX]
        ok = expected in rx
        log.write_text("OK\n" if ok else f"FALHOU: recebido {rx}\n", encoding="utf-8")
        win.session.close()
        app.exit(0 if ok else 1)

    QTimer.singleShot(500, check)
