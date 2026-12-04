"""Intégration Windows : bibliothèques CUDA, démarrage automatique, barre de titre sombre."""
import ctypes
import os
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "FlowLocal"


def add_cuda_dlls():
    """Rend visibles cuBLAS et cuDNN installés via pip. À appeler avant d'importer ctranslate2."""
    if getattr(sys, "frozen", False):
        base = Path(sys._MEIPASS) / "nvidia"
    else:
        base = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    if not base.exists():
        return
    for sub in base.glob("*/bin"):
        os.add_dll_directory(str(sub))
        os.environ["PATH"] = str(sub) + os.pathsep + os.environ.get("PATH", "")


def autostart_enabled():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled, command):
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except OSError:
                pass


def style_titlebar(hwnd, caption_rgb=(0x14, 0x14, 0x14), text_rgb=(0xEC, 0xEC, 0xEC)):
    """Barre de titre sombre, couleur unie (Windows 11)."""
    try:
        dwm = ctypes.windll.dwmapi
        dark = ctypes.c_int(1)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), 4)

        def colorref(rgb):
            return ctypes.c_int(rgb[0] | (rgb[1] << 8) | (rgb[2] << 16))

        for attr, rgb in ((35, caption_rgb), (34, caption_rgb), (36, text_rgb)):
            c = colorref(rgb)
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(c), 4)
    except Exception:
        pass
