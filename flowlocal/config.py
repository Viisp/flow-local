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
    "folds": {},
    "tabs": {},                 # onglet ouvert de chaque page de réglages                # sections des réglages ouvertes / fermées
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
    "auto_update": False,        # mise à jour de Flow Local : False = demander « Mettre à jour ? », True = toute seule
}


def read_json(path, default):
    """Lit un fichier JSON. Un fichier abîmé est mis de côté (.bad.json) au lieu d'être écrasé en silence."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        return default
    except ValueError:
        try:
            os.replace(path, path.with_suffix(".bad.json"))
        except OSError:
            pass
        return default


def write_json(path, data, **kw):
    """Écrit d'abord un fichier à côté puis le met à la place : une coupure en pleine écriture
    (PC éteint, plantage) laisse l'ancien fichier intact au lieu d'un fichier à moitié écrit."""
    tmp = path.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, **kw), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass


class Config:
    def __init__(self):
        self.path = DATA_DIR / "config.json"
        self.data = dict(DEFAULTS)
        saved = read_json(self.path, {})
        if isinstance(saved, dict):
            self.data.update(saved)

    def __getitem__(self, key):
        return self.data[key]

    def set(self, key, value):
        self.data[key] = value
        self.save()

    def save(self):
        write_json(self.path, self.data, indent=2)
