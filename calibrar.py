# -*- coding: utf-8 -*-
"""
calibrar.py  ---  Calibracion de regiones para el bot LEVEO
===========================================================
Las coordenadas dependen de TU resolucion y de donde esta la UI.
Esto se hace UNA VEZ (o cuando muevas la interfaz).

ANTES DE EJECUTAR:
  1. Abre WoW en modo ventana (o pantalla completa en ventana), 1920x1080 ideal.
  2. SELECCIONA UN MOB (Tab o clic) para que aparezca el marco de objetivo arriba
     y su barra de vida.
  3. Que el poder 2 este LISTO (no en cooldown) para medir su brillo "listo".
  4. Deja WoW visible y ejecuta:   py -3.12 calibrar.py
     (El script toma una foto de la pantalla; luego dibujas recuadros.)

COMO DIBUJAR CADA RECUADRO:
  - Arrastra con el mouse sobre la zona indicada.
  - ENTER o ESPACIO para confirmar.  'c' para cancelar ese recuadro.
"""

import json
import os
import time
import cv2
import numpy as np
import vision as v

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
TPL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")


PASOS = [
    ("target_frame_region",
     "MARCO DE OBJETIVO: encierra el RETRATO + borde del marco de objetivo (arriba).\n"
     "   Algo bien distintivo de la UI (no pasto). Ej: retrato del bicho + su borde."),
    ("target_health_region",
     "BARRA DE VIDA DEL OBJETIVO: encierra SOLO la barra verde de vida del objetivo."),
    ("slot1_region",
     "PODER 1 (ataque auto / escopeta): encierra el icono del slot 1 de la barra."),
    ("slot2_region",
     "PODER 2 (cuerpo a cuerpo): encierra el icono del slot 2 de la barra."),
    ("level_region",
     "NIVEL DEL PERSONAJE: encierra SOLO el numero de nivel de TU marco\n"
     "   (el circulo pequeno junto a tu retrato). Justo el numero."),
    ("coords_region",
     "COORDENADAS: encierra el texto de coordenadas bajo el minimapa\n"
     "   (ej. '45.6, 80.5'). Opcional: ENTER sin dibujar para omitir."),
]


def pedir_roi(img, titulo):
    disp = img.copy()
    cv2.putText(disp, titulo.split("\n")[0][:70], (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
    win = "Calibrar - arrastra, ENTER=ok  c=cancelar"
    r = cv2.selectROI(win, disp, showCrosshair=True, fromCenter=False)
    cv2.destroyWindow(win)
    x, y, w, h = [int(n) for n in r]
    if w == 0 or h == 0:
        return None
    return [x, y, w, h]


def main():
    print(__doc__)
    input(">>> Ten un MOB seleccionado y pulsa ENTER para capturar la pantalla...")
    time.sleep(0.3)
    img = v.grab_full()
    H, W = img.shape[:2]
    print(f"Pantalla capturada: {W}x{H}\n")

    cfg = {}
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception:
            cfg = {}

    for clave, texto in PASOS:
        print("\n" + "-" * 60)
        print(texto)
        roi = pedir_roi(img, texto)
        if roi is None:
            print(f"   (sin cambios para {clave})")
            continue
        cfg[clave] = roi
        print(f"   {clave} = {roi}")

        # El marco de objetivo tambien se guarda como TEMPLATE (imagen de referencia)
        if clave == "target_frame_region":
            os.makedirs(TPL_DIR, exist_ok=True)
            x, y, w, h = roi
            crop = img[y:y + h, x:x + w]
            cv2.imwrite(os.path.join(TPL_DIR, "target_frame.png"), crop)
            # Expandimos un poco la region de busqueda para tolerar micro-movimientos
            m = 6
            cfg["target_frame_region"] = [
                max(0, x - m), max(0, y - m),
                min(W - max(0, x - m), w + 2 * m),
                min(H - max(0, y - m), h + 2 * m)]
            print("   -> template guardado en templates/target_frame.png")

    # Medir brillo "listo" del poder 2 (asumimos que ahora esta disponible)
    if "slot2_region" in cfg:
        b = v.slot_brightness(cfg, "slot2_region")
        cfg["slot2_ready_brightness"] = round(b, 1)
        print(f"\nBrillo 'listo' del poder 2 medido: {b:.1f}")

    # Valores por defecto de la rotacion (puedes editarlos luego)
    cfg.setdefault("target_match_threshold", 0.60)
    cfg.setdefault("dead_threshold", 0.04)
    cfg.setdefault("melee_min_interval", 1.5)
    cfg.setdefault("loop_delay", 0.20)
    cfg.setdefault("retarget_grace", 0.4)
    cfg.setdefault("brightness_tolerance", 22)
    cfg.setdefault("hp_green_lo", [35, 70, 70])
    cfg.setdefault("hp_green_hi", [95, 255, 255])
    cfg.setdefault("auto_yellow_lo", [20, 120, 130])
    cfg.setdefault("auto_yellow_hi", [35, 255, 255])
    cfg.setdefault("auto_yellow_min", 8)

    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)

    print("\n" + "=" * 60)
    print(f"Guardado en: {CONFIG_PATH}")
    print("Ahora verifica la deteccion con:   py -3.12 vision.py")
    print("Y lanza el bot con:                py -3.12 bot.py")
    print("=" * 60)


if __name__ == "__main__":
    main()
