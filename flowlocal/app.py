"""Point d'entrée : assemble moteur, raccourci, fenêtre, pastille et icône de la zone de notification."""
import sys
import threading

from . import system

system.add_cuda_dlls()

from PySide6.QtCore import QLockFile, Qt  # noqa: E402
from PySide6.QtGui import QAction, QFont, QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon  # noqa: E402

from .config import ASSETS, DATA_DIR, Config  # noqa: E402
from .engine import Engine  # noqa: E402
from .history import History  # noqa: E402
from .hotkey import HotkeyCapture, HotkeyWatcher  # noqa: E402
from .ui.pill import Pill  # noqa: E402
from .ui.theme import QSS  # noqa: E402
from .ui.window import MainWindow  # noqa: E402


def run():
    app = QApplication(sys.argv)
    app.setApplicationName("Flow Local")
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    font = QFont("Segoe UI Variable Text")
    font.setPixelSize(13)
    app.setFont(font)
    app.setStyleSheet(QSS)

    lock = QLockFile(str(DATA_DIR / "app.lock"))
    if not lock.tryLock(100):
        sys.exit(0)  # déjà lancée

    cfg, history = Config(), History()
    engine = Engine(cfg)
    watcher = HotkeyWatcher(engine, cfg)
    watcher.start()
    capture = HotkeyCapture(watcher)

    def reload_model():
        threading.Thread(target=engine.load_model, daemon=True).start()

    win = MainWindow(engine, cfg, history, capture, reload_model)
    pill = Pill(engine)

    def on_state(state, text):
        win.home.set_status(state, text)
        if state == "recording":
            pill.show_mode("recording")
        elif state == "working":
            pill.show_mode("working")
        else:
            pill.hide_pill()

    def on_result(text, seconds, words):
        history.add(text, seconds, words)
        win.home.refresh()

    engine.state.connect(on_state)
    engine.result.connect(on_result)
    engine.model_ready.connect(win.model.set_compute)

    # zone de notification
    tray = QSystemTrayIcon(QIcon(str(ASSETS / "icon.ico")), app)
    tray.setToolTip("Flow Local")
    menu = QMenu()
    open_act = QAction("Ouvrir Flow Local", menu)
    quit_act = QAction("Quitter", menu)

    def show_window():
        win.show()
        win.raise_()
        win.activateWindow()

    def quit_app():
        win.quitting = True
        tray.hide()
        app.quit()

    open_act.triggered.connect(show_window)
    quit_act.triggered.connect(quit_app)
    menu.addAction(open_act)
    menu.addSeparator()
    menu.addAction(quit_act)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda r: show_window() if r == QSystemTrayIcon.Trigger else None)
    tray.show()

    if "--hidden" not in sys.argv:
        show_window()
    elif not cfg["tray_hint_shown"]:
        cfg.set("tray_hint_shown", True)

    reload_model()
    code = app.exec()
    lock.unlock()
    sys.exit(code)
