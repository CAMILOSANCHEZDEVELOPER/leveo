# -*- coding: utf-8 -*-
"""
input_dx.py
-----------
Teclado "virtual" compatible con DirectX / DirectInput (WoW, juegos).

PROBLEMA: keybd_event() y SendInput() con VIRTUAL-KEY (wVk) muchas veces
NO son recibidos por juegos DirectX (como dijiste: "inyectamos la w y no lo recibe").

SOLUCION: usar SendInput con KEYEVENTF_SCANCODE enviando el SCANCODE de hardware.
Asi el sistema lo entrega como si fuera una tecla fisica real y DirectInput lo lee.

No inyecta codigo en el juego: solo simula pulsaciones de teclado del SO.
"""

import ctypes
import time
from ctypes import wintypes

SendInput = ctypes.windll.user32.SendInput
GetAsyncKeyState = ctypes.windll.user32.GetAsyncKeyState
SetCursorPos = ctypes.windll.user32.SetCursorPos

PUL = ctypes.POINTER(ctypes.c_ulong)


class KeyBdInput(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort),
                ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("dwExtraInfo", PUL)]


class HardwareInput(ctypes.Structure):
    _fields_ = [("uMsg", ctypes.c_ulong),
                ("wParamL", ctypes.c_short),
                ("wParamH", ctypes.c_ushort)]


class MouseInput(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long),
                ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("dwExtraInfo", PUL)]


class Input_I(ctypes.Union):
    _fields_ = [("ki", KeyBdInput),
                ("mi", MouseInput),
                ("hi", HardwareInput)]


class Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong),
                ("ii", Input_I)]


# --- Constantes de SendInput ---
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

# --- Tabla de SCANCODES (Set 1) ---
# Son los codigos de hardware; es lo que DirectX necesita.
SCANCODES = {
    "1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06,
    "6": 0x07, "7": 0x08, "8": 0x09, "9": 0x0A, "0": 0x0B,
    "w": 0x11, "a": 0x1E, "s": 0x1F, "d": 0x20,
    "q": 0x10, "e": 0x12, "r": 0x13, "f": 0x21,
    "tab": 0x0F, "space": 0x39, "esc": 0x01,
    "left": 0x4B, "right": 0x4D, "up": 0x48, "down": 0x50,
    "shift": 0x2A, "ctrl": 0x1D, "alt": 0x38,
    "f1": 0x3B, "f2": 0x3C, "f3": 0x3D, "f4": 0x3E,
    "f8": 0x42, "f9": 0x43, "f10": 0x44, "f12": 0x58,
}

# Teclas "extendidas" (requieren el flag EXTENDEDKEY)
EXTENDED = {"ctrl_r", "alt_r", "up", "down", "left", "right"}


def _send(scan, keyup=False, extended=False):
    extra = ctypes.c_ulong(0)
    flags = KEYEVENTF_SCANCODE
    if keyup:
        flags |= KEYEVENTF_KEYUP
    if extended:
        flags |= KEYEVENTF_EXTENDEDKEY
    ii_ = Input_I()
    ii_.ki = KeyBdInput(0, scan, flags, 0, ctypes.pointer(extra))
    cmd = Input(INPUT_KEYBOARD, ii_)
    SendInput(1, ctypes.pointer(cmd), ctypes.sizeof(cmd))


def key_down(name):
    """Mantiene presionada una tecla (p.ej. para avanzar con 'w')."""
    scan = SCANCODES[name.lower()]
    _send(scan, keyup=False, extended=name.lower() in EXTENDED)


def key_up(name):
    """Suelta una tecla."""
    scan = SCANCODES[name.lower()]
    _send(scan, keyup=True, extended=name.lower() in EXTENDED)


def tap(name, duration=0.05):
    """Pulsa y suelta una tecla (p.ej. activar el disparo con '1')."""
    key_down(name)
    time.sleep(duration)
    key_up(name)


def hold(name, seconds):
    """Mantiene una tecla 'seconds' segundos (p.ej. avanzar 2s con 'w')."""
    key_down(name)
    try:
        time.sleep(seconds)
    finally:
        key_up(name)


# --- Clic de raton (para seleccionar nuestro propio marco = objetivo = nosotros) ---
def _mouse(flags):
    extra = ctypes.c_ulong(0)
    ii_ = Input_I()
    ii_.mi = MouseInput(0, 0, 0, flags, 0, ctypes.pointer(extra))
    cmd = Input(INPUT_MOUSE, ii_)
    SendInput(1, ctypes.pointer(cmd), ctypes.sizeof(cmd))


def click(x, y, button="left", move_pause=0.03):
    """Mueve el cursor a (x,y) en pixeles de pantalla real y hace clic."""
    SetCursorPos(int(x), int(y))
    time.sleep(move_pause)
    if button == "right":
        _mouse(MOUSEEVENTF_RIGHTDOWN)
        time.sleep(0.03)
        _mouse(MOUSEEVENTF_RIGHTUP)
    else:
        _mouse(MOUSEEVENTF_LEFTDOWN)
        time.sleep(0.03)
        _mouse(MOUSEEVENTF_LEFTUP)


def _mouse_move_rel(dx, dy):
    """Movimiento RELATIVO del raton (lo que WoW usa para girar con clic der)."""
    extra = ctypes.c_ulong(0)
    ii_ = Input_I()
    ii_.mi = MouseInput(int(dx), int(dy), 0, MOUSEEVENTF_MOVE, 0, ctypes.pointer(extra))
    cmd = Input(INPUT_MOUSE, ii_)
    SendInput(1, ctypes.pointer(cmd), ctypes.sizeof(cmd))


def turn(dx_px, anchor=(900, 450), settle=0.05):
    """Gira el PERSONAJE con clic-derecho + arrastre horizontal del raton.
    Universal: no depende de que A/D sean giro o strafe (en esta config son
    strafe). dx_px > 0 gira a la DERECHA, < 0 a la IZQUIERDA. La magnitud en
    pixeles define cuanto gira (ajustable segun la sensibilidad del raton).
    Ancla el cursor en el mundo 3D (no sobre un boton) antes de arrastrar."""
    dx_px = int(dx_px)
    if dx_px == 0:
        return
    # Colocar el cursor sobre el mundo 3D para que el clic-derecho gire la camara.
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
        moved = 0
        acc = 0.0
        for _ in range(steps):
            acc += per
            step = int(round(acc)) - moved
            moved += step
            _mouse_move_rel(step, 0)
            time.sleep(0.012)
    finally:
        _mouse(MOUSEEVENTF_RIGHTUP)
    time.sleep(settle)


# --- Traer la ventana del juego al frente (clave para correr en segundo plano) ---
_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32
_SW_RESTORE = 9
_last_focus = [0.0]


def _find_window(substr):
    """Devuelve el hwnd de la primera ventana cuyo titulo contiene substr."""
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
    """Titulo de la ventana que tiene el foco ahora mismo."""
    hwnd = _user32.GetForegroundWindow()
    n = _user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    _user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def is_foreground(title="World of Warcraft"):
    """True si la ventana del juego es la que tiene el foco (fiable, sin visión)."""
    try:
        return title.lower() in get_foreground_title().lower()
    except Exception:
        return False


def ensure_foreground(title="World of Warcraft"):
    """Restaura (si esta minimizada) y pone al frente la ventana del juego.
    Usa el truco de Alt para saltar el bloqueo de foreground de Windows.
    Devuelve True si encontro la ventana."""
    hwnd = _find_window(title)
    if not hwnd:
        return False
    try:
        # SOLO restaurar si esta MINIMIZADA: asi NO cambiamos el tamaño de la
        # ventana (si la redimensionamos, se descalibran todas las regiones).
        if _user32.IsIconic(hwnd):
            _user32.ShowWindow(hwnd, _SW_RESTORE)
        fg = _user32.GetForegroundWindow()
        if fg == hwnd:
            return True
        # TECNICA FIABLE para robar el foco saltando el bloqueo de Windows:
        # adjuntamos nuestra cola de entrada a la del hilo en primer plano y a la
        # de la ventana destino; asi SetForegroundWindow si surte efecto. (Antes,
        # con solo SetForegroundWindow + Alt, Windows lo bloqueaba y el bot se
        # quedaba esperando a que TU hicieras clic en WoW para que recibiera teclas.)
        cur = _kernel32.GetCurrentThreadId()
        fg_tid = _user32.GetWindowThreadProcessId(fg, None) if fg else 0
        tgt_tid = _user32.GetWindowThreadProcessId(hwnd, None)
        _user32.keybd_event(0x12, 0, 0, 0)        # Alt down (ayuda extra)
        _user32.keybd_event(0x12, 0, 2, 0)        # Alt up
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
    """(left, top, right, bottom, ancho, alto) de la ventana del juego."""
    hwnd = _find_window(title)
    if not hwnd:
        return None
    r = wintypes.RECT()
    _user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom, r.right - r.left, r.bottom - r.top)


# --- Lectura de teclas (para paro de emergencia) sin dependencias extra ---
def key_pressed(vk_code):
    """True si una tecla (codigo virtual) esta presionada AHORA MISMO."""
    return (GetAsyncKeyState(vk_code) & 0x8000) != 0


# Codigos virtuales utiles para hotkeys de control del bot
VK = {"f8": 0x77, "f9": 0x78, "f10": 0x79, "f12": 0x7B, "esc": 0x1B}


if __name__ == "__main__":
    # Prueba rapida: abre el Bloc de notas, da clic dentro y veras "12 w"
    print("Prueba en 3 segundos... pon el foco en una ventana de texto.")
    time.sleep(3)
    tap("1")
    tap("2")
    tap("w")
    print("Listo. Si viste '12w' el envio de scancodes funciona.")
