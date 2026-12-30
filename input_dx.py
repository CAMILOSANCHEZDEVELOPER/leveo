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
