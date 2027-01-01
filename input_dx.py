# -*- coding: utf-8 -*-
"""
input_dx.py  ---  Teclado/raton virtual compatible con DirectX (WoW)
====================================================================
SendInput con SCANCODES de hardware (DirectInput ignora las teclas virtuales
normales: es el clasico "inyecto la W y no la recibe"). Ademas: clic derecho en
un punto (para enganchar al bicho) y giro del personaje arrastrando con clic der.

NO inyecta codigo ni lee memoria: solo simula teclado/raton del SO, como un humano.
"""

import ctypes
import math
import random
import time
from ctypes import wintypes

SendInput = ctypes.windll.user32.SendInput
GetAsyncKeyState = ctypes.windll.user32.GetAsyncKeyState
SetCursorPos = ctypes.windll.user32.SetCursorPos
GetCursorPos = ctypes.windll.user32.GetCursorPos

PUL = ctypes.POINTER(ctypes.c_ulong)


class KeyBdInput(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                ("dwExtraInfo", PUL)]


class MouseInput(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", PUL)]


class HardwareInput(ctypes.Structure):
    _fields_ = [("uMsg", ctypes.c_ulong), ("wParamL", ctypes.c_short),
                ("wParamH", ctypes.c_ushort)]


class Input_I(ctypes.Union):
    _fields_ = [("ki", KeyBdInput), ("mi", MouseInput), ("hi", HardwareInput)]


class Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("ii", Input_I)]


KEYEVENTF_SCANCODE = 0x0008
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_EXTENDEDKEY = 0x0001
INPUT_KEYBOARD = 1

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010

SCANCODES = {
    "1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06,
    "6": 0x07, "7": 0x08, "8": 0x09, "9": 0x0A, "0": 0x0B,
    "w": 0x11, "a": 0x1E, "s": 0x1F, "d": 0x20,
    "q": 0x10, "e": 0x12, "r": 0x13, "f": 0x21,
    "tab": 0x0F, "space": 0x39, "esc": 0x01,
    "left": 0x4B, "right": 0x4D, "up": 0x48, "down": 0x50,
    "shift": 0x2A, "ctrl": 0x1D, "alt": 0x38,
}
EXTENDED = {"up", "down", "left", "right"}


def _send(scan, keyup=False, extended=False):
    extra = ctypes.c_ulong(0)
    flags = KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if keyup else 0)
    if extended:
        flags |= KEYEVENTF_EXTENDEDKEY
    ii_ = Input_I()
    ii_.ki = KeyBdInput(0, scan, flags, 0, ctypes.pointer(extra))
    cmd = Input(INPUT_KEYBOARD, ii_)
    SendInput(1, ctypes.pointer(cmd), ctypes.sizeof(cmd))


def key_down(name):
    n = name.lower()
    _send(SCANCODES[n], False, n in EXTENDED)


def key_up(name):
    n = name.lower()
    _send(SCANCODES[n], True, n in EXTENDED)


def tap(name, duration=0.05):
    key_down(name)
    time.sleep(duration)
    key_up(name)


def hold(name, seconds):
    key_down(name)
    try:
        time.sleep(seconds)
    finally:
        key_up(name)


# --------------------------------- Raton ---------------------------------
def _mouse(flags, dx=0, dy=0):
    extra = ctypes.c_ulong(0)
    ii_ = Input_I()
    ii_.mi = MouseInput(int(dx), int(dy), 0, flags, 0, ctypes.pointer(extra))
    cmd = Input(INPUT_MOUSE, ii_)
    SendInput(1, ctypes.pointer(cmd), ctypes.sizeof(cmd))


def move_to(x, y):
    SetCursorPos(int(x), int(y))


def get_pos():
    class _P(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
    p = _P()
    GetCursorPos(ctypes.byref(p))
    return (p.x, p.y)


def move_human(x, y, speed=4200.0, jitter=1.1, min_steps=3, max_steps=40):
    """Mueve el raton de forma HUMANA: curva (bezier con una ligera comba),
    aceleracion/desaceleracion (easing suave) y micro-temblor. Asi el barrido
    de la pantalla parece de una persona buscando bichos, se adapta a cualquier
    resolucion y es menos robotico. 'speed' en px/seg aprox.
    """
    x, y = int(x), int(y)
    sx, sy = get_pos()
    dist = math.hypot(x - sx, y - sy)
    if dist < 2:
        SetCursorPos(x, y)
        return
    steps = max(min_steps, min(max_steps, int(dist / 16)))
    duration = min(0.30, max(0.015, dist / speed))
    # punto de control perpendicular -> comba suave (curva, no recta robotica)
    mx, my = (sx + x) / 2.0, (sy + y) / 2.0
    px, py = -(y - sy), (x - sx)              # perpendicular
    plen = math.hypot(px, py) or 1.0
    bow = random.uniform(-0.14, 0.14) * dist
    cx, cy = mx + px / plen * bow, my + py / plen * bow
    dt = duration / steps
    for i in range(1, steps + 1):
        t = i / steps
        e = t * t * (3 - 2 * t)               # smoothstep (ease in-out)
        u = 1 - e
        bx = u * u * sx + 2 * u * e * cx + e * e * x
        by = u * u * sy + 2 * u * e * cy + e * e * y
        if i < steps:
            bx += random.uniform(-jitter, jitter)
            by += random.uniform(-jitter, jitter)
        SetCursorPos(int(bx), int(by))
        time.sleep(dt)
    SetCursorPos(x, y)


def move_human_scan(x, y, probe, dwell=0.025, step_px=12, jitter=0.6):
    """Mueve el raton hasta (x,y) de forma HUMANA (curva + micro-temblor) PERO
    revisando en CADA micro-paso: llama a probe() tras cada movimiento y, si
    devuelve True (p.ej. el cursor se volvio espada), SE DETIENE ahi y devuelve
    esa posicion. Asi detectamos al bicho AUNQUE este entre dos puntos de la
    rejilla (antes solo mirabamos en los extremos y se nos escapaban).
    Velocidad ~ step_px/dwell px/seg (con 12px y 0.025s ~= 480 px/s, humana).
    Devuelve (x,y) donde probe fue True, o None si nunca lo fue."""
    x, y = int(x), int(y)
    sx, sy = get_pos()
    dist = math.hypot(x - sx, y - sy)
    if dist < 2:
        SetCursorPos(x, y)
        time.sleep(dwell)
        return (x, y) if probe() else None
    steps = max(2, int(dist / max(3, step_px)))
    mx, my = (sx + x) / 2.0, (sy + y) / 2.0
    pxn, pyn = -(y - sy), (x - sx)
    plen = math.hypot(pxn, pyn) or 1.0
    bow = random.uniform(-0.10, 0.10) * dist
    cx, cy = mx + pxn / plen * bow, my + pyn / plen * bow
    for i in range(1, steps + 1):
        t = i / steps
        e = t * t * (3 - 2 * t)
        u = 1 - e
        bx = u * u * sx + 2 * u * e * cx + e * e * x
        by = u * u * sy + 2 * u * e * cy + e * e * y
        if i < steps:
            bx += random.uniform(-jitter, jitter)
            by += random.uniform(-jitter, jitter)
        ix, iy = int(bx), int(by)
        SetCursorPos(ix, iy)
        time.sleep(dwell)
        try:
            if probe():
                return (ix, iy)
        except Exception:
            pass
    return None


def right_click(x=None, y=None, pause=0.04):
    """Clic DERECHO. En WoW, clic derecho sobre un bicho = caminar hacia el y
    atacar (de frente). Es nuestra forma de iniciar el combate."""
    if x is not None and y is not None:
        SetCursorPos(int(x), int(y))
        time.sleep(pause)
    _mouse(MOUSEEVENTF_RIGHTDOWN)
    time.sleep(0.03)
    _mouse(MOUSEEVENTF_RIGHTUP)


def left_click(x=None, y=None, pause=0.04):
    if x is not None and y is not None:
        SetCursorPos(int(x), int(y))
        time.sleep(pause)
    _mouse(MOUSEEVENTF_LEFTDOWN)
    time.sleep(0.03)
    _mouse(MOUSEEVENTF_LEFTUP)


def turn(dx_px, anchor=(960, 500), settle=0.05):
    """Gira el PERSONAJE: clic-derecho sostenido + arrastre horizontal del raton.
    dx_px > 0 gira a la DERECHA, < 0 a la IZQUIERDA. Ancla el cursor en el mundo
    3D (no sobre un boton) antes de arrastrar. Se usa para re-encarar al bicho
    cuando nos pega de espaldas."""
    dx_px = int(dx_px)
    if dx_px == 0:
        return
    try:
        SetCursorPos(int(anchor[0]), int(anchor[1]))
        time.sleep(0.02)
    except Exception:
        pass
    steps = max(1, min(30, abs(dx_px) // 12))
    _mouse(MOUSEEVENTF_RIGHTDOWN)
    try:
        time.sleep(0.03)
        per = dx_px / steps
        moved = 0.0
        for _ in range(steps):
            moved += per
            step = int(round(moved))
            _mouse(MOUSEEVENTF_MOVE, step, 0)
            moved -= step
            time.sleep(0.012)
    finally:
        _mouse(MOUSEEVENTF_RIGHTUP)
    time.sleep(settle)


# ---------------------- Foco de la ventana del juego ----------------------
_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32
_SW_RESTORE = 9


def _find_window(substr):
    found = [None]
    substr_l = substr.lower()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def _cb(hwnd, _):
        n = _user32.GetWindowTextLengthW(hwnd)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            _user32.GetWindowTextW(hwnd, buf, n + 1)
            if substr_l in buf.value.lower():
                found[0] = hwnd
                return False
        return True

    _user32.EnumWindows(_cb, 0)
    return found[0]


def get_foreground_title():
    hwnd = _user32.GetForegroundWindow()
    n = _user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    _user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def is_foreground(title="World of Warcraft"):
    try:
        return title.lower() in get_foreground_title().lower()
    except Exception:
        return False


def ensure_foreground(title="World of Warcraft"):
    """Pone WoW al frente (sin redimensionar: eso descalibraria las regiones)."""
    hwnd = _find_window(title)
    if not hwnd:
        return False
    try:
        if _user32.IsIconic(hwnd):
            _user32.ShowWindow(hwnd, _SW_RESTORE)
        fg = _user32.GetForegroundWindow()
        if fg == hwnd:
            return True
        cur = _kernel32.GetCurrentThreadId()
        fg_tid = _user32.GetWindowThreadProcessId(fg, None) if fg else 0
        tgt_tid = _user32.GetWindowThreadProcessId(hwnd, None)
        _user32.keybd_event(0x12, 0, 0, 0)
        _user32.keybd_event(0x12, 0, 2, 0)
        attached = []
        for tid in (fg_tid, tgt_tid):
            if tid and tid != cur:
                _user32.AttachThreadInput(cur, tid, True)
                attached.append(tid)
        _user32.BringWindowToTop(hwnd)
        _user32.SetForegroundWindow(hwnd)
        _user32.SetFocus(hwnd)
        _user32.SetActiveWindow(hwnd)
        for tid in attached:
            _user32.AttachThreadInput(cur, tid, False)
    except Exception:
        return False
    return True


def get_window_rect(title="World of Warcraft"):
    hwnd = _find_window(title)
    if not hwnd:
        return None
    r = wintypes.RECT()
    _user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom, r.right - r.left, r.bottom - r.top)


def get_client_rect(title="World of Warcraft"):
    """Area CLIENTE de WoW (sin barra de titulo) en pixeles de PANTALLA:
    (origen_x, origen_y, ancho, alto). Base de las regiones relativas: con esto
    el bot se adapta a cualquier posicion/tamano de la ventana."""
    hwnd = _find_window(title)
    if not hwnd:
        return None
    cr = wintypes.RECT()
    _user32.GetClientRect(hwnd, ctypes.byref(cr))
    pt = wintypes.POINT(0, 0)
    _user32.ClientToScreen(hwnd, ctypes.byref(pt))
    if cr.right <= 0 or cr.bottom <= 0:
        return None
    return (pt.x, pt.y, cr.right, cr.bottom)


def key_pressed(vk_code):
    return (GetAsyncKeyState(vk_code) & 0x8000) != 0


VK = {"f8": 0x77, "f9": 0x78, "f10": 0x79, "f12": 0x7B, "esc": 0x1B}
