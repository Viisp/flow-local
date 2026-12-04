"""Raccourci global : maintien (push-to-talk) ou bascule."""
import threading
import time

import keyboard
from PySide6.QtCore import QObject, Signal

KEY_LABELS = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Maj", "windows": "Win", "space": "Espace",
              "right ctrl": "Ctrl droite", "right alt": "Alt droite", "right shift": "Maj droite",
              "caps lock": "Verr. maj", "enter": "Entrée", "esc": "Échap", "tab": "Tab"}


def key_labels(combo):
    return [KEY_LABELS.get(k, k.upper() if len(k) <= 3 else k.capitalize()) for k in combo.split("+")]


class HotkeyWatcher(threading.Thread):
    def __init__(self, engine, cfg):
        super().__init__(daemon=True)
        self.engine, self.cfg = engine, cfg
        self.paused = False

    def run(self):
        was_down = False
        while True:
            time.sleep(0.015)
            if self.paused:
                was_down = False
                continue
            try:
                down = keyboard.is_pressed(self.cfg["hotkey"])
            except Exception:
                continue
            if down and not was_down:
                if self.cfg["mode"] == "hold":
                    self.engine.start()
                else:
                    self.engine.toggle()
            elif not down and was_down and self.cfg["mode"] == "hold":
                self.engine.stop()
            was_down = down


class HotkeyCapture(QObject):
    """Capture la prochaine combinaison pressée."""
    captured = Signal(str)

    def __init__(self, watcher):
        super().__init__()
        self.watcher = watcher

    def start(self):
        self.watcher.paused = True

        def work():
            try:
                combo = keyboard.read_hotkey(suppress=False)
            except Exception:
                combo = ""
            time.sleep(0.3)
            self.watcher.paused = False
            self.captured.emit(combo)

        threading.Thread(target=work, daemon=True).start()
