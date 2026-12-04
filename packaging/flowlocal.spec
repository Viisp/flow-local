# PyInstaller : programme autonome (sans Python installé), version NVIDIA (bibliothèques CUDA incluses).
# Lancer depuis la racine du projet :  .venv\Scripts\pyinstaller packaging\flowlocal.spec --noconfirm
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).parent
SITE = Path(sys.prefix) / "Lib" / "site-packages"

datas = [(str(ROOT / "assets" / "icon.ico"), "assets"), (str(ROOT / "assets" / "logo.png"), "assets"),
         (str(ROOT / "assets" / "sounds" / "*.wav"), "assets/sounds")]
binaries, hidden = [], ["PySide6.QtSvg", "PySide6.QtNetwork", "keyboard", "pyperclip"]

# paquets dont les données ou les DLL ne sont pas trouvées automatiquement
for pkg in ("faster_whisper", "ctranslate2", "onnxruntime", "av", "tokenizers", "sounddevice", "_sounddevice_data",
            "huggingface_hub"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hidden += h

# cuBLAS et cuDNN (GPU NVIDIA) : retrouvés dans nvidia/<paquet>/bin par flowlocal/system.py
for bin_dir in (SITE / "nvidia").glob("*/bin"):
    binaries.append((str(bin_dir / "*.dll"), f"nvidia/{bin_dir.parent.name}/bin"))

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "matplotlib", "PIL", "pytest", "IPython"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="FlowLocal",
    console=False,
    icon=str(ROOT / "assets" / "icon.ico"),
)
coll = COLLECT(exe, a.binaries, a.datas, name="FlowLocal", upx=False)
