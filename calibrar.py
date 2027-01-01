# -*- coding: utf-8 -*-
"""
calibrar.py  ---  Calibracion de LEVEO v3.0
===========================================
Dos partes:
  A) REGIONES de pantalla (barras de vida y letrero de encarar) -> config.json
  B) CURSOR: aprende como se ve el cursor ESPADA (atacar) y la MANO (normal),
     para que el bot sepa donde hay bichos mientras pasea el raton.

Requiere WoW en ventana (1920x1080 ideal), UI visible y sin tapar.
Ejecutar:  py -3.12 calibrar.py
"""

import json
import os
import time
import cv2
import vision as v
import cursor
import input_dx as k

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

PASOS = [
    ("target_health_region",
     "BARRA DE VIDA DEL OBJETIVO: encierra SOLO la barra de vida del objetivo (arriba)."),
    ("player_health_region",
     "TU BARRA DE VIDA: encierra SOLO tu propia barra de vida."),
    ("facing_error_region",
     "LETRERO ROJO 'frente a tu objetivo': franja centro-arriba.\n"
     "   (Opcional: ENTER sin dibujar para el valor por defecto.)"),
    ("coords_region",
     "COORDENADAS bajo el minimapa (ej. '45.6, 80.5').\n"
     "   (Opcional: ENTER sin dibujar para omitir — se mostrara '—'.)"),
]

DEFAULTS = {
    "hp_green_lo": [33, 60, 60], "hp_green_hi": [95, 255, 255],
    "target_bar_min": 0.5, "dead_threshold": 0.06, "dead_confirm_hp": 0.15,
    "min_fight_time": 0.8, "facing_error_min": 60,
    "abilities": {"1": 1.5, "2": 0, "3": 0, "4": 0, "5": 0,
                  "6": 0, "7": 0, "8": 0, "9": 0},
    "ring_secs": 60.0, "inner_turn": 0.30, "outer_turn": 0.16, "walk_step": 0.6,
    "sweep_region": [520, 300, 1400, 820], "sweep_cols": 7, "sweep_rows": 5,
    "sweep_per_tick": 4, "cursor_threshold": 0.90, "cursor_settle": 0.04,
    "engage_wait": 0.6, "giveup_timeout": 20.0, "turn_cooldown": 0.8,
    "face_px": 260, "turn_anchor": [960, 500], "flee_hp": 0.30,
    "loop_delay": 0.12, "keep_foreground": True, "window_title": "World of Warcraft",
}


def pedir_roi(img, titulo):
    disp = img.copy()
    cv2.putText(disp, titulo.split("\n")[0][:70], (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
    win = "Calibrar - arrastra, ENTER=ok  c=cancelar"
    r = cv2.selectROI(win, disp, showCrosshair=True, fromCenter=False)
    cv2.destroyWindow(win)
    x, y, w, h = [int(n) for n in r]
    return None if (w == 0 or h == 0) else [x, y, w, h]


def calibrar_cursor():
    print("\n" + "=" * 60)
    print(" PARTE B — CURSOR (mano vs espada)")
    print("=" * 60)
    print("Vuelve a la ventana de WoW. Haremos 2 capturas del cursor.")
    input("1) Pon el cursor sobre PASTO/suelo (cursor MANO/flecha) y pulsa ENTER aqui...")
    time.sleep(0.2)
    ok = cursor.save_current("normal")
    print("   mano guardada" if ok else "   ⚠ no se pudo capturar la mano")
    input("2) Pon el cursor ENCIMA de un BICHO (cursor ESPADA) y pulsa ENTER aqui...")
    time.sleep(0.2)
    ok = cursor.save_current("attack")
    print("   espada guardada" if ok else "   ⚠ no se pudo capturar la espada")
    print("Comprueba con:  py -3.12 cursor.py  (debe decir espada=True sobre un bicho)")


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

    capturadas = []
    for clave, texto in PASOS:
        print("\n" + "-" * 60)
        print(texto)
        roi = pedir_roi(img, texto)
        if roi is None:
            print(f"   (sin cambios para {clave})")
            continue
        cfg[clave] = roi
        capturadas.append(clave)
        print(f"   {clave} = {roi} (px)")

    for key, val in DEFAULTS.items():
        cfg.setdefault(key, val)

    # Modo RELATIVO: guardamos las regiones nuevas como FRACCIONES del area
    # cliente de WoW (asi el bot se adapta a cualquier tamano de ventana).
    cfg["relative_regions"] = True
    try:
        ox, oy, cw, ch = v.client_rect(cfg)
        for clave in capturadas:
            x, y, w, h = cfg[clave]
            cfg[clave] = [round((x - ox) / cw, 5), round((y - oy) / ch, 5),
                          round(w / cw, 5), round(h / ch, 5)]
            print(f"   {clave} -> fraccion {cfg[clave]}")
    except Exception as e:
        print(f"   ⚠ no pude convertir a fraccion ({e}); quedan en pixeles.")
        cfg["relative_regions"] = False

    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    print(f"\nRegiones guardadas en: {CONFIG_PATH}")

    try:
        calibrar_cursor()
    except Exception as e:
        print("Cursor no calibrado:", e)

    print("\n" + "=" * 60)
    print("Listo. Verifica vision:  py -3.12 vision.py")
    print("Verifica cursor:         py -3.12 cursor.py")
    print("Lanza el bot:            py -3.12 gui.py")
    print("=" * 60)


if __name__ == "__main__":
    main()
