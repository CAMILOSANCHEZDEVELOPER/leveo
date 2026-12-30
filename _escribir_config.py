# Escribe config.json y captura plantillas desde la pantalla real actual.
import json, os, cv2, numpy as np, mss
from imgio import imwrite_u

os.makedirs("templates/digits_level", exist_ok=True)
s = mss.MSS()
full = np.array(s.grab(s.monitors[1]))
full = cv2.cvtColor(full, cv2.COLOR_BGRA2BGR)

# --- Regiones (pixeles de pantalla real 1920x1080) ---
target_frame_region = [210, 54, 154, 56]     # area de busqueda del marco de objetivo
tpl_box             = [218, 60, 138, 44]      # plantilla (dentro del area)
target_health_region= [236, 71, 112, 16]      # barra verde de vida del objetivo
slot1_region        = [363, 983, 46, 46]       # poder 1 (auto/escopeta) + borde
slot2_region        = [412, 986, 40, 40]       # poder 2 (cuerpo a cuerpo)
level_region        = [24, 90, 28, 20]         # numero de nivel del jugador
level_digit_box     = [29, 91, 13, 18]         # el "1" para plantilla

# --- Guardar plantilla del marco de objetivo ---
x, y, w, h = tpl_box
imwrite_u("templates/target_frame.png", full[y:y+h, x:x+w])

# --- Guardar plantilla del digito "1" ---
x, y, w, h = level_digit_box
imwrite_u("templates/digits_level/1.png",
          cv2.cvtColor(full[y:y+h, x:x+w], cv2.COLOR_BGR2GRAY))

# --- Medir brillo "listo" del poder 2 ---
x, y, w, h = slot2_region
slot2_ready = round(float(cv2.cvtColor(full[y:y+h, x:x+w], cv2.COLOR_BGR2GRAY).mean()), 1)

cfg = {
    "target_frame_region": target_frame_region,
    "target_health_region": target_health_region,
    "slot1_region": slot1_region,
    "slot2_region": slot2_region,
    "level_region": level_region,
    "slot2_ready_brightness": slot2_ready,
    "target_match_threshold": 0.55,
    "dead_threshold": 0.06,
    "melee_min_interval": 1.5,
    "loop_delay": 0.18,
    "retarget_grace": 0.4,
    "brightness_tolerance": 22,
    "hp_green_lo": [33, 60, 60],
    "hp_green_hi": [95, 255, 255],
    "auto_yellow_lo": [20, 110, 120],
    "auto_yellow_hi": [36, 255, 255],
    "auto_yellow_min": 7
}
with open("config.json", "w", encoding="utf-8") as f:
    json.dump(cfg, f, indent=2, ensure_ascii=False)

print("config.json escrito. slot2_ready_brightness =", slot2_ready)
print("Plantillas: templates/target_frame.png , templates/digits_level/1.png")
