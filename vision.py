# -*- coding: utf-8 -*-
"""
vision.py  ---  Vision por computadora (mira la pantalla; NO toca el juego)
===========================================================================
Version SIMPLE para el nuevo diseño. Solo necesitamos saber:
  - ¿Hay un objetivo seleccionado y cuanta vida le queda?  -> estamos en COMBATE
  - ¿Cuanta vida tenemos NOSOTROS?                          -> seguridad
  - ¿WoW muestra el letrero rojo "frente a tu objetivo"?    -> nos pegan de espaldas
  - (opcional) coordenadas bajo el minimapa, por OCR        -> mostrarlas en la UI

Regiones [left, top, width, height] salen de config.json (calibrar.py).
mss + OpenCV + numpy.
"""

import json
import os
import time as _time
import numpy as np
import cv2
import mss
import input_dx as _k

_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
_sct = mss.mss()

# ----------------------- Regiones RELATIVAS a la ventana -----------------------
# Si config tiene "relative_regions": true, las regiones se guardan como
# FRACCIONES (0..1) del area cliente de WoW y se convierten a pixeles de pantalla
# en vivo. Asi el bot se adapta a cualquier posicion/tamano de ventana o
# resolucion, sin recalibrar. Si es false, se usan pixeles absolutos (modo viejo).
_rect_cache = {"t": 0.0, "val": None}


def client_rect(cfg):
    """(origen_x, origen_y, ancho, alto) del area cliente de WoW en pantalla.
    Cacheado ~0.5s. Si no se encuentra la ventana, usa el monitor completo."""
    now = _time.time()
    if _rect_cache["val"] and now - _rect_cache["t"] < 0.5:
        return _rect_cache["val"]
    r = None
    try:
        r = _k.get_client_rect(cfg.get("window_title", "World of Warcraft"))
    except Exception:
        r = None
    if not r:
        m = _sct.monitors[1]
        r = (m["left"], m["top"], m["width"], m["height"])
    _rect_cache["t"] = now
    _rect_cache["val"] = r
    return r


def R(cfg, name, kind="rect", default=None):
    """Resuelve una region/punto de config a pixeles de PANTALLA absolutos.
    kind: 'rect' [l,t,w,h] | 'corner' [x0,y0,x1,y1] | 'point' [x,y].
    Con relative_regions la config guarda fracciones del cliente; si no, valores
    absolutos (se devuelven tal cual)."""
    val = cfg.get(name, default)
    if val is None:
        return None
    if not cfg.get("relative_regions"):
        return val
    ox, oy, cw, ch = client_rect(cfg)
    if kind == "point":
        return [int(ox + val[0] * cw), int(oy + val[1] * ch)]
    if kind == "corner":
        return [int(ox + val[0] * cw), int(oy + val[1] * ch),
                int(ox + val[2] * cw), int(oy + val[3] * ch)]
    return [int(ox + val[0] * cw), int(oy + val[1] * ch),
            int(val[2] * cw), int(val[3] * ch)]


def load_config():
    if not os.path.exists(_CONFIG_PATH):
        raise FileNotFoundError(
            "No existe config.json. Ejecuta primero:  py -3.12 calibrar.py")
    with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def grab(region):
    """region = [left, top, width, height] -> imagen BGR (numpy)."""
    left, top, w, h = region
    mon = {"left": int(left), "top": int(top), "width": int(w), "height": int(h)}
    img = np.array(_sct.grab(mon))
    return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)


def grab_full():
    """Captura el monitor principal completo (para calibrar)."""
    img = np.array(_sct.grab(_sct.monitors[1]))
    return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)


# --------------- Barra de vida del OBJETIVO (verde + amarillo + rojo) ---------------
def _bar_mask(hsv, cfg):
    green = cv2.inRange(hsv, np.array(cfg.get("hp_green_lo", [33, 60, 60])),
                        np.array(cfg.get("hp_green_hi", [95, 255, 255])))
    yellow = cv2.inRange(hsv, np.array([16, 80, 90]), np.array([34, 255, 255]))
    red1 = cv2.inRange(hsv, np.array([0, 90, 80]), np.array([12, 255, 255]))
    red2 = cv2.inRange(hsv, np.array([168, 90, 80]), np.array([180, 255, 255]))
    return green | yellow | red1 | red2


def target_frame_present(cfg):
    """True si el MARCO de objetivo esta en pantalla.
    Clave: el pasto/cielo es VERDE y clarito, y la barra de vida tambien es
    verde -> no podemos distinguir 'objetivo' de 'pasto' solo por color.
    El fondo del marco de objetivo (justo bajo la barra) es UI OSCURA; sin
    objetivo ese mismo recuadro es mundo CLARO. Umbral de brillo lo separa."""
    region = R(cfg, "target_frame_region")
    if not region:
        return True  # sin calibrar -> no bloquear
    img = grab(region)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return float(gray.mean()) < cfg.get("target_frame_dark_max", 110)


def _bar_fraction(cfg):
    img = grab(R(cfg, "target_health_region"))
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    return float((_bar_mask(hsv, cfg).sum(axis=0) > 0).mean())


def target_health(cfg):
    """Fraccion 0.0-1.0 de vida del objetivo. 0 = no hay objetivo (o murio).
    Es NUESTRO unico disparador de combate: solo atacamos si esto es > 0, asi
    NUNCA se ataca sin objetivo real. Primero exige que el MARCO exista (gate
    por brillo), para no confundir el pasto verde con una barra llena."""
    if not target_frame_present(cfg):
        return 0.0
    return _bar_fraction(cfg)


def has_target(cfg):
    """(bool, fraccion). True si hay marco de objetivo con barra clara."""
    if not target_frame_present(cfg):
        return False, 0.0
    frac = _bar_fraction(cfg)
    return frac >= cfg.get("target_bar_min", 0.5), frac


def player_health(cfg):
    """Vida propia 0.0-1.0. 'Lleno' = pixel vivo (saturado y brillante)."""
    if "player_health_region" not in cfg:
        return 1.0
    img = grab(R(cfg, "player_health_region"))
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    s = hsv[:, :, 1].astype(np.int32)
    v = hsv[:, :, 2].astype(np.int32)
    filled = (v > 70) & (s > 55)
    return float(filled.any(axis=0).mean())


def coords_mask(img):
    """Aisla el texto BLANCO de las coordenadas del pasto (que es amarillo-verde,
    saturado). Devuelve mascara en gris: texto=255, fondo=0. Misma limpieza en
    la calibracion y en la lectura -> las plantillas calzan sin fondo."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    s = hsv[:, :, 1]; v = hsv[:, :, 2]
    return ((s < 70) & (v > 165)).astype(np.uint8) * 255


_combat_tpl = None
_combat_tpl_tried = False


def in_combat(cfg):
    """¿Estamos EN COMBATE? (las 'espadas' del marco). Devuelve True/False si hay
    plantilla calibrada (templates/combat_icon.png) + region (combat_region); si
    no esta calibrado devuelve None (desconocido -> el motor usa su respaldo).
    Comparamos la region con la plantilla por correlacion."""
    region = R(cfg, "combat_region")
    if not region:
        return None
    global _combat_tpl, _combat_tpl_tried
    if _combat_tpl is None and not _combat_tpl_tried:
        _combat_tpl_tried = True
        try:
            from imgio import imread_u
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "templates", "combat_icon.png")
            if os.path.exists(path):
                _combat_tpl = imread_u(path)
        except Exception:
            _combat_tpl = None
    if _combat_tpl is None:
        return None
    try:
        img = grab(region)
        th, tw = _combat_tpl.shape[:2]
        if img.shape[0] < th or img.shape[1] < tw:
            return None
        res = cv2.matchTemplate(img, _combat_tpl, cv2.TM_CCOEFF_NORMED)
        return float(res.max()) >= cfg.get("combat_match_min", 0.72)
    except Exception:
        return None


def facing_error(cfg):
    """True si WoW muestra el texto ROJO 'frente a tu objetivo' (nos pegan de
    espaldas / no encaramos). Franja centro-arriba (UIErrorsFrame)."""
    region = R(cfg, "facing_error_region", default=[600, 170, 720, 70])
    try:
        img = grab(region)
    except Exception:
        return False
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h = hsv[:, :, 0]; s = hsv[:, :, 1]; val = hsv[:, :, 2]
    red = (((h <= 12) | (h >= 168)) & (s > 120) & (val > 120))
    return int(red.sum()) >= cfg.get("facing_error_min", 60)


if __name__ == "__main__":
    import time
    cfg = load_config()
    print("Diagnostico de vision. Ctrl+C para salir.\n")
    try:
        while True:
            tgt, frac = has_target(cfg)
            print(f"objetivo={tgt} vida_obj={frac*100:5.1f}% | "
                  f"mi_vida={player_health(cfg)*100:5.1f}% | "
                  f"de_espaldas={facing_error(cfg)}        ", end="\r")
            time.sleep(0.4)
    except KeyboardInterrupt:
        print("\nFin.")
