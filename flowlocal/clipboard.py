"""Copie complète du presse-papiers Windows (texte, mise en forme, images, fichiers) pour le remettre
tel quel après avoir collé une dictée. pyperclip ne garde que le texte : une image copiée était perdue."""
import ctypes
import time
from ctypes import wintypes

MAX_BYTES = 64_000_000   # au-delà (très grosse image...), on ne garde pas de copie : trop lourd
# formats qui ne sont pas des blocs mémoire (objets graphiques) : Windows les recrée à partir des autres
_SKIP = {2, 3, 9, 14, 0x80, 0x82, 0x83, 0x8E}
GMEM_MOVEABLE = 0x0002

try:
    _u32, _k32 = ctypes.windll.user32, ctypes.windll.kernel32
except AttributeError:   # hors Windows (tests)
    _u32 = _k32 = None
else:
    _u32.OpenClipboard.argtypes = [wintypes.HWND]
    _u32.OpenClipboard.restype = wintypes.BOOL
    _u32.EnumClipboardFormats.argtypes = [wintypes.UINT]
    _u32.EnumClipboardFormats.restype = wintypes.UINT
    _u32.GetClipboardData.argtypes = [wintypes.UINT]
    _u32.GetClipboardData.restype = ctypes.c_void_p
    _u32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
    _u32.SetClipboardData.restype = ctypes.c_void_p
    _k32.GlobalSize.argtypes = [ctypes.c_void_p]
    _k32.GlobalSize.restype = ctypes.c_size_t
    _k32.GlobalLock.argtypes = [ctypes.c_void_p]
    _k32.GlobalLock.restype = ctypes.c_void_p
    _k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    _k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    _k32.GlobalAlloc.restype = ctypes.c_void_p
    _k32.GlobalFree.argtypes = [ctypes.c_void_p]


def _open():
    """Une autre application peut tenir le presse-papiers un court instant : on réessaie."""
    for _ in range(20):
        if _u32.OpenClipboard(None):
            return True
        time.sleep(0.01)
    return False


def snapshot():
    """Liste [(format, octets)] de tout ce qui est copié, ou None si impossible."""
    if _u32 is None or not _open():
        return None
    items, total = [], 0
    try:
        fmt = _u32.EnumClipboardFormats(0)
        while fmt:
            if fmt not in _SKIP:
                h = _u32.GetClipboardData(fmt)
                size = _k32.GlobalSize(h) if h else 0
                if size:
                    total += size
                    if total > MAX_BYTES:
                        return None
                    p = _k32.GlobalLock(h)
                    if p:
                        try:
                            items.append((fmt, ctypes.string_at(p, size)))
                        finally:
                            _k32.GlobalUnlock(h)
            fmt = _u32.EnumClipboardFormats(fmt)
    finally:
        _u32.CloseClipboard()
    return items


def restore(items):
    """Remet la copie faite par snapshot(). Renvoie False si le presse-papiers est resté inaccessible."""
    if _u32 is None or not _open():
        return False
    try:
        _u32.EmptyClipboard()
        for fmt, data in items:
            h = _k32.GlobalAlloc(GMEM_MOVEABLE, max(len(data), 1))
            if not h:
                continue
            p = _k32.GlobalLock(h)
            if not p:
                _k32.GlobalFree(h)
                continue
            ctypes.memmove(p, data, len(data))
            _k32.GlobalUnlock(h)
            if not _u32.SetClipboardData(fmt, h):
                _k32.GlobalFree(h)       # refusé : la mémoire reste à nous
    finally:
        _u32.CloseClipboard()
    return True
