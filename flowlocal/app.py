"""Point d'entrée : assemble moteur, raccourci, fenêtre, pastille et icône de la zone de notification."""
import ctypes
import sys
import threading

from . import system

system.add_cuda_dlls()

from PySide6.QtGui import QAction, QFont, QIcon  # noqa: E402
from PySide6.QtNetwork import QLocalServer, QLocalSocket  # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon  # noqa: E402

from . import autoupdate  # noqa: E402
from .config import ASSETS, DATA_DIR, Config  # noqa: E402
from .engine import Engine  # noqa: E402
from .history import History  # noqa: E402
from .hotkey import HotkeyCapture, HotkeyWatcher  # noqa: E402
from .ui.pill import Pill  # noqa: E402
from .ui.quick import QuickSettings  # noqa: E402
from .ui.theme import QSS  # noqa: E402
from .ui.window import MainWindow  # noqa: E402
from .version import VERSION  # noqa: E402


SERVER_NAME = "FlowLocal-single-instance"


def run():
    # identité propre dans la barre des tâches : sans elle, Windows affiche l'icône de pythonw.exe
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Viisp.FlowLocal")
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setApplicationName("Flow Local")
    app.setWindowIcon(QIcon(str(ASSETS / "icon.ico")))
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    font = QFont("Segoe UI Variable Text")
    font.setPixelSize(13)
    app.setFont(font)
    app.setStyleSheet(QSS)

    # une seule instance : un second lancement (raccourci, barre des tâches) rouvre la fenêtre de la première
    probe = QLocalSocket()
    probe.connectToServer(SERVER_NAME)
    if probe.waitForConnected(400):
        probe.write(b"show")
        probe.waitForBytesWritten(400)
        sys.exit(0)
    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer()
    server.listen(SERVER_NAME)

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
    engine.progress.connect(win.home.set_progress)

    # zone de notification
    tray = QSystemTrayIcon(QIcon(str(ASSETS / "icon.ico")), app)
    tray.setToolTip("Flow Local")
    menu = QMenu()
    open_act = QAction("Ouvrir Flow Local", menu)
    quit_act = QAction("Quitter", menu)

    def show_window():
        if win.isMinimized():
            win.showNormal()
        win.show()
        win.raise_()
        win.activateWindow()

    def on_second_launch():
        conn = server.nextPendingConnection()
        if conn:
            conn.disconnected.connect(conn.deleteLater)
        show_window()

    def on_hidden_to_tray():
        if not cfg["tray_hint_shown"]:
            cfg.set("tray_hint_shown", True)
            tray.showMessage("Flow Local reste actif", "Clique sur l'icône près de l'horloge pour les réglages rapides, double-clique pour rouvrir la fenêtre.",
                             QSystemTrayIcon.Information, 5000)

    server.newConnection.connect(on_second_launch)
    win.hidden_to_tray.connect(on_hidden_to_tray)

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
    quick = QuickSettings(cfg)
    quick.open_window.connect(show_window)
    quick.quit_app.connect(quit_app)
    quick.changed.connect(win.sync_settings)
    engine.state.connect(quick.set_status)

    def on_tray(reason):
        if reason == QSystemTrayIcon.Trigger:        # un clic : réglages rapides
            quick.show_near_cursor()
        elif reason == QSystemTrayIcon.DoubleClick:  # double-clic : fenêtre complète
            quick.hide()
            show_window()

    tray.activated.connect(on_tray)
    tray.show()

    # mise à jour de Flow Local : jamais pendant une dictée
    upd = autoupdate.Updater(
        "Flow Local", "flow-local", VERSION, auto=lambda: cfg["auto_update"], quit_app=quit_app, data_dir=DATA_DIR,
        busy=lambda: engine.recording or bool(getattr(engine, "busy", False)),
        relaunch_args=lambda: "" if win.isVisible() else "--hidden", parent_window=lambda: win if win.isVisible() else None)
    upd.start()

    if "--hidden" not in sys.argv:
        show_window()

    reload_model()
    code = app.exec()
    server.close()
    sys.exit(code)
