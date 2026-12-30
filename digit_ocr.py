# -*- coding: utf-8 -*-
"""
digit_ocr.py  ---  Lector de numeros por template matching (sin Tesseract)
==========================================================================
Lee numeros pequenos de la UI (nivel del personaje, coordenadas) comparando
contra plantillas de cada digito capturadas DEL PROPIO JUEGO (misma fuente,
misma resolucion => muy fiable).

Las plantillas se guardan en:
    templates/digits_level/   -> 0.png ... 9.png            (numero de nivel)
    templates/digits_coords/  -> 0.png ... 9.png, dot.png   (coordenadas)

Se "ensenan" con  enseñar_digitos.py  (o desde la sesion en vivo).
Si no hay plantillas, read_number devuelve (None, 0.0) y el programa usa el
campo manual de nivel.
"""

import os
import glob
import cv2
import numpy as np
from imgio import imread_u, imwrite_u

_BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")


def load_templates(kind="level"):
    """Carga plantillas de digitos. kind = 'level' o 'coords'."""
    folder = os.path.join(_BASE, f"digits_{kind}")
    tpls = {}
    if not os.path.isdir(folder):
        return tpls
    for path in glob.glob(os.path.join(folder, "*.png")):
        name = os.path.splitext(os.path.basename(path))[0]
        label = "." if name == "dot" else name
        g = imread_u(path, cv2.IMREAD_GRAYSCALE)
        if g is not None:
            tpls[label] = g
    return tpls


def read_number(img_bgr, templates, threshold=0.62, as_float=False):
    """
    Lee un numero de una imagen (region ya recortada).
    Devuelve (valor, confianza). valor es int/float o None.
    """
    if not templates or img_bgr is None or img_bgr.size == 0:
        return None, 0.0

    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    hits = []  # (x, w, label, score)

    for label, tpl in templates.items():
        th, tw = tpl.shape[:2]
        if gray.shape[0] < th or gray.shape[1] < tw:
            continue
        res = cv2.matchTemplate(gray, tpl, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(res >= threshold)
        for x, y in zip(xs, ys):
            hits.append((int(x), tw, label, float(res[y, x])))

    if not hits:
        return None, 0.0

    # Supresion de no-maximos: mejor score gana; descarta solapados en X
    hits.sort(key=lambda h: h[3], reverse=True)
    chosen = []
    for x, w, label, score in hits:
        if all(abs(x - cx) > max(w, cw) * 0.5 for cx, cw, _, _ in chosen):
            chosen.append((x, w, label, score))

    chosen.sort(key=lambda h: h[0])  # ordenar por posicion horizontal
    text = "".join(c[2] for c in chosen)
    conf = float(np.mean([c[3] for c in chosen])) if chosen else 0.0

    try:
        val = float(text) if (as_float or "." in text) else int(text)
    except ValueError:
        return None, conf
    return val, conf


def save_digit(crop_bgr, label, kind="level"):
    """Guarda una plantilla de digito (label '0'..'9' o '.' -> dot)."""
    folder = os.path.join(_BASE, f"digits_{kind}")
    os.makedirs(folder, exist_ok=True)
    name = "dot" if label == "." else label
    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
    imwrite_u(os.path.join(folder, f"{name}.png"), gray)
    return os.path.join(folder, f"{name}.png")
