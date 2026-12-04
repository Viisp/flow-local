import json
import os
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)  # True une fois empaquetée avec PyInstaller (sans Python installé)
APP_DIR = Path(sys._MEIPASS) if FROZEN else Path(__file__).resolve().parent.parent
ASSETS = APP_DIR / "assets"
DATA_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "FlowLocal"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DEFAULTS = {
    "hotkey": "ctrl+alt",
    "mode": "toggle",            # toggle = un appui ouvre l'écoute, hold = maintenir
    "auto_stop": True,           # en mode toggle : se referme tout seul après un silence
    "silence_seconds": 1.4,      # durée de silence avant fermeture (pauses de réflexion : l'allonger)
    "input_device": "",          # "" = défaut Windows
    "output_device": "",
    "model": "large-v3-turbo",
    "language": "fr+en",         # fr+en = français avec anglicismes (choix auto fr/en), ou fr, en, ..., auto
    "clean_fillers": True,
    "voice_commands": True,      # « virgule », « à la ligne »... deviennent de la ponctuation
    "beeps": True,
    "cue_volume": 0.4,           # volume des sons de début et de fin (0 à 1)
    "vocabulary": "",            # noms propres, termes métier (aide le modèle)
    "corrections": [],           # paires [mal écrit, bien écrit] appliquées après la transcription
    "autostart": False,
    "tray_hint_shown": False,
}


class Config:
    def __init__(self):
        self.path = DATA_DIR / "config.json"
        self.data = dict(DEFAULTS)
        try:
            self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
        except Exception:
            pass

    def __getitem__(self, key):
        return self.data[key]

    def set(self, key, value):
        self.data[key] = value
        self.save()

    def save(self):
        try:
            self.path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
