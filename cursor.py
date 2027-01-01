# -*- coding: utf-8 -*-
"""
cursor.py  ---  Lee la FORMA del cursor del raton (clave del diseño)
====================================================================
Mientras caminamos, paseamos el cursor. La forma del cursor nos dice que hay bajo
el puntero SIN inyectar nada (mss no captura el puntero; se lo preguntamos a
Windows con GetCursorInfo y dibujamos su bitmap con DrawIconEx para compararlo):

  - ESPADA  -> hay un BICHO atacable        -> clic derecho = iniciar pelea.
  - MANO/flecha -> suelo/nada.
  - ENGRANAJE/mano-con-chispa -> NODO (hierba o mineral) u objeto interactuable.
  - BOLSA   -> DESPOJO (cadaver saqueable).

Aprendemos cada forma en calibracion (templates/cursor_*.png) y comparamos con
cv2.matchTemplate. NO inyecta codigo ni lee memoria.
"""

import os
import ctypes
from ctypes import wintypes
import numpy as np
import cv2
from imgio import imread_u, imwrite_u

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

_TPL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
_PATHS = {
    "attack": os.path.join(_TPL_DIR, "cursor_attack.png"),   # espada
    "normal": os.path.join(_TPL_DIR, "cursor_normal.png"),   # mano/flecha
    "gather": os.path.join(_TPL_DIR, "cursor_gather.png"),   # nodo (hierba/mineral)
    "loot":   os.path.join(_TPL_DIR, "cursor_loot.png"),     # despojo (bolsa)
}
N = 32


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class CURSORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("hCursor", ctypes.c_void_p), ("ptScreenPos", POINT)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]


_DI_NORMAL = 0x0003
_CURSOR_SHOWING = 0x00000001

user32.GetCursorInfo.argtypes = [ctypes.POINTER(CURSORINFO)]
user32.GetCursorInfo.restype = wintypes.BOOL
user32.DrawIconEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int,
                              ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                              wintypes.UINT, wintypes.HANDLE, wintypes.UINT]
user32.DrawIconEx.restype = wintypes.BOOL


def cursor_image():
    """Cursor ACTUAL como imagen BGR de NxN, o None."""
    ci = CURSORINFO()
    ci.cbSize = ctypes.sizeof(CURSORINFO)
    if not user32.GetCursorInfo(ctypes.byref(ci)):
        return None
    if not (ci.flags & _CURSOR_SHOWING) or not ci.hCursor:
        return None
    hdc_screen = user32.GetDC(0)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
    hbmp = gdi32.CreateCompatibleBitmap(hdc_screen, N, N)
    old = gdi32.SelectObject(hdc_mem, hbmp)
    try:
        rect = wintypes.RECT(0, 0, N, N)
        user32.FillRect(hdc_mem, ctypes.byref(rect), gdi32.GetStockObject(4))  # BLACK
        user32.DrawIconEx(hdc_mem, 0, 0, ci.hCursor, N, N, 0, None, _DI_NORMAL)
        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = N; bmi.biHeight = -N; bmi.biPlanes = 1
        bmi.biBitCount = 32; bmi.biCompression = 0
        buf = (ctypes.c_ubyte * (N * N * 4))()
        if not gdi32.GetDIBits(hdc_mem, hbmp, 0, N, buf, ctypes.byref(bmi), 0):
            return None
        arr = np.frombuffer(buf, dtype=np.uint8).reshape(N, N, 4)
        return np.ascontiguousarray(arr[:, :, :3])
    except Exception:
        return None
    finally:
        gdi32.SelectObject(hdc_mem, old)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(0, hdc_screen)


# ------------------ plantillas (aprendidas en calibracion) ------------------
_tpls = {}


def _load(path):
    if os.path.exists(path):
        img = imread_u(path, cv2.IMREAD_COLOR)
        if img is not None and img.shape[:2] != (N, N):
            img = cv2.resize(img, (N, N))
        return img
    return None


def load_templates():
    global _tpls, _attack_tpl
    _tpls = {kind: _load(p) for kind, p in _PATHS.items()}
    _attack_tpl = _tpls.get("attack")   # compat
    return _attack_tpl is not None


# compat con codigo viejo
_attack_tpl = None


def save_current(kind="attack"):
    """Guarda el cursor ACTUAL como plantilla del tipo dado."""
    if kind not in _PATHS:
        return False
    img = cursor_image()
    if img is None:
        return False
    os.makedirs(_TPL_DIR, exist_ok=True)
    imwrite_u(_PATHS[kind], img)
    load_templates()
    return True


def _score(a, b):
    if a is None or b is None:
        return -1.0
    return float(cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED).max())


def cursor_kind(threshold=0.88):
    """Devuelve (tipo, score) del cursor actual: 'attack'/'gather'/'loot'/'normal'
    /'unknown'. Elige la plantilla mas parecida por encima del umbral."""
    if not _tpls:
        load_templates()
    cur = cursor_image()
    if cur is None:
        return "unknown", 0.0
    best, best_s = "unknown", -1.0
    for kind, tpl in _tpls.items():
        s = _score(cur, tpl)
        if s > best_s:
            best, best_s = kind, s
    if best_s < threshold:
        return "unknown", best_s
    return best, best_s


def is_attack_cursor(threshold=0.90):
    """(bool, score). True solo si el cursor es la ESPADA (hay bicho atacable)."""
    kind, s = cursor_kind(threshold)
    return kind == "attack", s


if __name__ == "__main__":
    import time
    load_templates()
    have = [k for k, t in _tpls.items() if t is not None]
    print("Plantillas cargadas:", have or "NINGUNA (corre calibrar.py)")
    print("Mueve el cursor. Ctrl+C para salir.\n")
    try:
        while True:
            kind, s = cursor_kind()
            print(f"cursor={kind:8s} score={s:.2f}        ", end="\r")
            time.sleep(0.3)
    except KeyboardInterrupt:
        print("\nFin.")
