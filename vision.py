# -*- coding: utf-8 -*-
"""
vision.py
---------
Vision por computadora: lee la pantalla (NO toca memoria del juego) para saber:
  - ¿Hay un objetivo (mob) seleccionado?  -> el marco de objetivo arriba
  - ¿Cuanta vida le queda al objetivo?      -> barra verde del marco
  - ¿El poder 2 (cuerpo a cuerpo) esta listo o en reutilizacion (cooldown)?
  - ¿El ataque automatico (poder 1) ya esta activo? -> borde amarillo

Usa mss (captura rapida) + OpenCV + numpy.
Todas las regiones salen de config.json (se crean con calibrar.py).
"""

import json
import os
import numpy as np
import cv2
import mss
from imgio import imread_u

_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
_TPL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates", "target_frame.png")
_SELF_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates", "self_portrait.png")

# Un solo objeto mss reutilizable (crear uno por frame es lento)
_sct = mss.mss()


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
    img = np.array(_sct.grab(mon))          # BGRA
    return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)


def grab_full():
    """Captura el monitor principal completo (para calibrar)."""
    mon = _sct.monitors[1]
    img = np.array(_sct.grab(mon))
    return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)


# ---------------------------------------------------------------------------
# 1) ¿HAY OBJETIVO?  -> template matching del marco de objetivo
#    El marco es UI superpuesta (siempre igual), no depende del fondo (pasto, cielo).
# ---------------------------------------------------------------------------
_template = None


def _get_template():
    global _template
    if _template is None:
        if not os.path.exists(_TPL_PATH):
            raise FileNotFoundError(
                "Falta templates/target_frame.png. Crealo con calibrar.py "
                "teniendo un mob seleccionado.")
        _template = imread_u(_TPL_PATH, cv2.IMREAD_COLOR)
    return _template


def has_target(cfg, threshold=None):
    """True si el marco de objetivo esta visible (algo seleccionado: enemigo O nosotros)."""
    if threshold is None:
        threshold = cfg.get("target_match_threshold", 0.65)
    region = cfg["target_frame_region"]
    img = grab(region)
    tpl = _get_template()
    # Si el template es mas grande que la region, no se puede comparar
    if tpl.shape[0] > img.shape[0] or tpl.shape[1] > img.shape[1]:
        return False, 0.0
    res = cv2.matchTemplate(img, tpl, cv2.TM_CCOEFF_NORMED)
    score = float(res.max())
    return score >= threshold, score


# ---------------------------------------------------------------------------
# 1b) ¿EL OBJETIVO SOMOS NOSOTROS?  -> retrato del objetivo == nuestro retrato
#     Generico: compara el retrato (no el nombre), capturado en calibracion.
# ---------------------------------------------------------------------------
_self_tpl = None


def _get_self_template():
    global _self_tpl
    if _self_tpl is None:
        if not os.path.exists(_SELF_PATH):
            return None
        _self_tpl = imread_u(_SELF_PATH, cv2.IMREAD_COLOR)
    return _self_tpl


def is_self_target(cfg, threshold=None):
    """True si el objetivo seleccionado es NUESTRO personaje (retrato propio)."""
    if "self_portrait_region" not in cfg:
        return False
    tpl = _get_self_template()
    if tpl is None:
        return False
    if threshold is None:
        threshold = cfg.get("self_match_threshold", 0.70)
    img = grab(cfg["self_portrait_region"])
    if tpl.shape[0] > img.shape[0] or tpl.shape[1] > img.shape[1]:
        return False
    res = cv2.matchTemplate(img, tpl, cv2.TM_CCOEFF_NORMED)
    return float(res.max()) >= threshold


def enemy_target(cfg):
    """True si hay un objetivo y NO somos nosotros (un enemigo atacable)."""
    tgt, score = has_target(cfg)
    if not tgt:
        return False, score
    if is_self_target(cfg):
        return False, score
    return True, score


# ---------------------------------------------------------------------------
# 2) VIDA DEL OBJETIVO  -> fraccion de la barra que sigue "verde"
# ---------------------------------------------------------------------------
def target_health(cfg):
    """Devuelve 0.0 a 1.0 (fraccion de vida restante del objetivo)."""
    region = cfg["target_health_region"]
    img = grab(region)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    # Verde de la barra de vida (ajustable). Tambien capta verde-amarillo.
    lo = np.array(cfg.get("hp_green_lo", [35, 70, 70]))
    hi = np.array(cfg.get("hp_green_hi", [95, 255, 255]))
    mask = cv2.inRange(hsv, lo, hi)
    # Por columnas: que fraccion del ancho tiene verde = vida restante
    col_has = mask.sum(axis=0) > 0
    return float(col_has.mean())


def player_health(cfg):
    """Vida de NUESTRO personaje 0.0-1.0 (barra verde/amarilla/roja segun dano)."""
    if "player_health_region" not in cfg:
        return 1.0
    img = grab(cfg["player_health_region"])
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    s = hsv[:, :, 1].astype(np.int32)
    v = hsv[:, :, 2].astype(np.int32)
    # "Lleno" = pixel vivo (saturado y brillante); lo vacio es gris oscuro.
    filled = (v > 70) & (s > 55)
    col_has = filled.any(axis=0)
    return float(col_has.mean())


# ---------------------------------------------------------------------------
# 3) COOLDOWN del poder 2  -> brillo medio del icono
#    En reutilizacion el icono se oscurece (capa semitransparente) => menos brillo.
# ---------------------------------------------------------------------------
def slot_brightness(cfg, slot_key):
    region = cfg[slot_key]
    img = grab(region)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return float(gray.mean())


def ability_ready(cfg, slot_key="slot2_region"):
    """True si el poder esta listo (brillo >= brillo-listo calibrado - tolerancia)."""
    ready_b = cfg.get(slot_key.replace("_region", "_ready_brightness"))
    if ready_b is None:
        # Sin calibrar: asumir listo (el bucle igual respeta un intervalo minimo)
        return True
    tol = cfg.get("brightness_tolerance", 22)
    return slot_brightness(cfg, slot_key) >= (ready_b - tol)


# ---------------------------------------------------------------------------
# 4) ¿ATAQUE AUTO ACTIVO?  -> borde amarillo/dorado alrededor del poder 1
# ---------------------------------------------------------------------------
def autoattack_active(cfg, slot_key="slot1_region"):
    region = cfg[slot_key]
    img = grab(region)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    lo = np.array(cfg.get("auto_yellow_lo", [20, 120, 130]))
    hi = np.array(cfg.get("auto_yellow_hi", [35, 255, 255]))
    mask = cv2.inRange(hsv, lo, hi)
    # % de pixeles amarillos: el borde activo pinta un marco notable
    pct = float(mask.mean())  # 0..255
    return pct > cfg.get("auto_yellow_min", 8)


if __name__ == "__main__":
    # Diagnostico en vivo: imprime lo que ve cada 0.5s (Ctrl+C para salir)
    import time
    cfg = load_config()
    print("Diagnostico de vision. Ctrl+C para salir.\n")
    try:
        while True:
            tgt, score = has_target(cfg)
            hp = target_health(cfg) if tgt else 0.0
            rdy = ability_ready(cfg)
            auto = autoattack_active(cfg)
            print(f"objetivo={tgt} (score {score:.2f}) | vida={hp*100:5.1f}% "
                  f"| poder2_listo={rdy} | auto={auto}      ", end="\r")
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nFin.")
