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


STALE_KEY = 1.0   # secondes : au-delà, une « autre touche » sans répétition est un reste de relâchement manqué
HOLD_DELAY = 0.25  # mode « maintenir » : la combinaison doit être tenue seule ce temps avant d'ouvrir l'écoute


def combo_state(combo):
    """(combinaison enfoncée, autre touche enfoncée en même temps).
    AltGr envoie Ctrl + Alt à Windows : sans ce contrôle, taper @ ou € ouvrirait la dictée."""
    if not keyboard.is_pressed(combo):
        return False, False
    wanted = {code for step in keyboard.parse_hotkey(combo) for key in step for code in key}
    now = time.time()
    with keyboard._pressed_events_lock:
        others = [e for code, e in keyboard._pressed_events.items() if code not in wanted]
    # une touche vraiment tenue se répète (et se rafraîchit) plusieurs fois par seconde ; une touche dont
    # Windows n'a jamais signalé le relâchement (verrouillage de session...) ne doit pas bloquer le raccourci
    return True, any(now - (e.time or 0) < STALE_KEY for e in others)


class ChordTracker:
    """Décide quand la combinaison compte, à partir de l'état du clavier relevé régulièrement.
    Bascule : agit au relâchement, et seulement si aucune autre touche n'a été pressée pendant l'appui
    (Ctrl + Alt + T, AltGr + 0 pour « @ »... ne déclenchent rien).
    Maintenir : ouvre l'écoute après HOLD_DELAY si la combinaison est tenue seule ; une autre touche
    pressée pendant l'écoute l'annule sans rien écrire."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.down_since = None
        self.spoiled = False
        self.holding = False

    def update(self, mode, down, foreign, now):
        """Renvoie 'toggle', 'start', 'stop', 'cancel' ou None."""
        if down:
            if self.down_since is None:
                self.down_since, self.spoiled = now, False
            if foreign:
                self.spoiled = True
                if self.holding:
                    self.holding = False
                    return "cancel"
            if mode == "hold" and not self.holding and not self.spoiled and now - self.down_since >= HOLD_DELAY:
                self.holding = True
                return "start"
            return None
        if self.down_since is None:
            return None
        spoiled, holding = self.spoiled, self.holding
        self.reset()
        if mode == "hold":
            return "stop" if holding else None
        return None if spoiled else "toggle"


class HotkeyWatcher(threading.Thread):
    def __init__(self, engine, cfg):
        super().__init__(daemon=True)
        self.engine, self.cfg = engine, cfg
        self.paused = False
        self.tracker = ChordTracker()

    def run(self):
        actions = {"toggle": self.engine.toggle, "start": self.engine.start,
                   "stop": self.engine.stop, "cancel": self.engine.cancel}
        while True:
            time.sleep(0.015)
            if self.paused:
                self.tracker.reset()
                continue
            try:
                down, foreign = combo_state(self.cfg["hotkey"])
            except Exception:
                continue
            action = self.tracker.update(self.cfg["mode"], down, foreign, time.time())
            if action:
                actions[action]()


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
