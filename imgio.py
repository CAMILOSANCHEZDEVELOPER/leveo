# -*- coding: utf-8 -*-
"""
imgio.py  ---  Lectura/escritura de imagenes segura para rutas con acentos/Unicode
(OpenCV imread/imwrite fallan con rutas no-ASCII en Windows, como '´Proyecto leveo').
"""
import os
import numpy as np
import cv2


def imread_u(path, flags=cv2.IMREAD_COLOR):
    try:
        data = np.fromfile(path, dtype=np.uint8)
        if data.size == 0:
            return None
        return cv2.imdecode(data, flags)
    except Exception:
        return None


def imwrite_u(path, img):
    ext = os.path.splitext(path)[1] or ".png"
    ok, buf = cv2.imencode(ext, img)
    if ok:
        buf.tofile(path)
    return ok
