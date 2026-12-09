"""Fenêtre principale : barre latérale + pages."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from .. import system
from ..config import ASSETS
from . import icons
from .pages import AudioPage, HistoryPage, HomePage, ModelPage, SettingsPage, ShortcutsPage
from .palette import install as install_palette
from .theme import C
from .widgets import label


class MainWindow(QMainWindow):
    hidden_to_tray = Signal()

    def __init__(self, engine, cfg, history, capture, reload_model):
        super().__init__()
        self.setWindowTitle("Flow Local")
        self.setWindowIcon(QIcon(str(ASSETS / "icon.ico")))
        self.resize(980, 720)
        self.setMinimumSize(860, 640)
        self.quitting = False

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(184)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(16, 20, 16, 16)
        sl.setSpacing(2)

        brand = QHBoxLayout()
        brand.setContentsMargins(4, 0, 0, 0)
        brand.setSpacing(10)
        logo = QLabel()
        pm = QPixmap(str(ASSETS / "logo.png")).scaled(56, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pm.setDevicePixelRatio(2)
        logo.setPixmap(pm)
        logo.setFixedSize(28, 28)
        brand.addWidget(logo)
        name = label("Flow Local", "h2")
        name.setStyleSheet("font-size: 15px;")
        brand.addWidget(name)
        brand.addStretch()
        sl.addLayout(brand)
        sl.addSpacing(24)

        self.stack = QStackedWidget()
        self.home = HomePage(engine, cfg, history, capture)
        self.audio = AudioPage(engine, cfg)
        self.model = ModelPage(engine, cfg, reload_model)
        self.history_page = HistoryPage(history)
        self.shortcuts = ShortcutsPage(cfg, capture)
        self.settings = SettingsPage(cfg)
        pages = [("Dictée", "mic", self.home), ("Raccourcis", "keyboard", self.shortcuts),
                 ("Audio", "volume", self.audio), ("Modèle", "cpu", self.model),
                 ("Historique", "clock", self.history_page), ("Réglages", "settings", self.settings)]

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for i, (text, ic, page) in enumerate(pages):
            b = QPushButton(text)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setIcon(icons.icon(ic, C.t2, C.t1))
            b.setIconSize(QSize(16, 16))
            b.setChecked(i == 0)
            b.clicked.connect(lambda _=False, idx=i: self.stack.setCurrentIndex(idx))
            self.group.addButton(b)
            sl.addWidget(b)
            self.stack.addWidget(page)
        self.home.open_shortcuts.connect(lambda: self.go(1))
        sl.addStretch()
        sl.addWidget(label("Traitement local sur ce PC", "faint"))

        lay.addWidget(side)
        lay.addWidget(self.stack, 1)
        install_palette(self)

    def sync_settings(self):
        """Réaffiche les réglages après un changement fait dans le panneau de réglages rapides."""
        for page in (self.shortcuts, self.audio, self.model, self.settings):
            page.sync()

    def go(self, index):
        self.stack.setCurrentIndex(index)
        self.group.buttons()[index].setChecked(True)

    def showEvent(self, e):
        super().showEvent(e)
        system.style_titlebar(int(self.winId()))
        self.sync_settings()

    def closeEvent(self, e):
        if self.quitting:
            e.accept()
        else:
            e.ignore()
            self.hide()
            self.hidden_to_tray.emit()
