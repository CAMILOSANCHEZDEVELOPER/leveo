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


def _bar_mask(hsv, cfg):
    """Mascara de la barra de vida del objetivo: VERDE (vida alta) + ROJO (vida baja).
    Robusto a cualquier nivel de vida: el marco se detecta igual lleno que casi muerto."""
    green = cv2.inRange(hsv, np.array(cfg.get("hp_green_lo", [35, 80, 80])),
                        np.array(cfg.get("hp_green_hi", [95, 255, 255])))
    # AMARILLO: los bichos NEUTRALES (nombre amarillo) muestran la barra del
    # marco de objetivo en amarillo, que no es ni verde ni rojo. Sin esto, el
    # bot "no veia" objetivo sobre un bicho neutral y no atacaba.
    yellow = cv2.inRange(hsv, np.array([16, 80, 90]), np.array([34, 255, 255]))
    red1 = cv2.inRange(hsv, np.array([0, 90, 80]), np.array([12, 255, 255]))
    red2 = cv2.inRange(hsv, np.array([168, 90, 80]), np.array([180, 255, 255]))
    return green | yellow | red1 | red2


def has_target(cfg, threshold=None):
    """True si hay un objetivo seleccionado. Detecta la BARRA DE VIDA del marco
    (verde O roja), no una plantilla: asi funciona a cualquier nivel de vida
    (antes, con la barra en rojo, la plantilla verde dejaba de coincidir)."""
    region = cfg["target_health_region"]
    img = grab(region)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    bar = _bar_mask(hsv, cfg)
    col_has = bar.sum(axis=0) > 0
    frac = float(col_has.mean())            # fraccion del ancho con barra
    thr = cfg.get("target_bar_min", 0.5) if threshold is None else threshold
    return frac >= thr, frac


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
    """Devuelve 0.0 a 1.0 (fraccion de vida restante del objetivo).

    Usa la barra COMPLETA (verde + amarillo + ROJO): a vida baja la barra es roja,
    y si solo mirabamos verde leia ~0% con el bicho todavia al 20% -> el bot creia
    'muerto/sin objetivo' y DEJABA DE ATACAR. Con rojo incluido lee 0.20 de verdad."""
    region = cfg["target_health_region"]
    img = grab(region)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    bar = _bar_mask(hsv, cfg)
    col_has = bar.sum(axis=0) > 0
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


def facing_error(cfg):
    """True si WoW muestra el letrero ROJO de error en el centro-arriba de la
    pantalla (p.ej. 'Debes estar frente a tu objetivo'). Es la senal MAS fiable
    de que NO estamos encarados al bicho. Detecta texto rojo brillante en la
    region 'facing_error_region' [left,top,w,h] (por defecto el sitio estandar
    del UIErrorsFrame de WoW, centrado arriba)."""
    region = cfg.get("facing_error_region", [600, 170, 720, 70])
    try:
        img = grab(region)
    except Exception:
        return False
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h = hsv[:, :, 0]; s = hsv[:, :, 1]; val = hsv[:, :, 2]
    # Rojo brillante: matiz cerca de 0 o 180, saturado y claro (el texto de error).
    red = (((h <= 12) | (h >= 168)) & (s > 120) & (val > 120))
    cnt = int(red.sum())
    # El texto ocupa varias columnas: exigimos una cantidad minima de pixeles rojos.
    return cnt >= cfg.get("facing_error_min", 60)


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
