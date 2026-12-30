# Captura el retrato propio (con NOSOTROS seleccionados como objetivo)
# y agrega al config: self_portrait_region, self_target_click, self_match_threshold.
import json, cv2, numpy as np, mss
from imgio import imwrite_u

self_portrait_region = [360, 60, 60, 48]   # retrato del objetivo (lado derecho del marco)
self_target_click    = [150, 72]           # punto de NUESTRO marco (barra de vida) para auto-seleccion

s = mss.MSS()
full = np.array(s.grab(s.monitors[1]))
full = cv2.cvtColor(full, cv2.COLOR_BGRA2BGR)
x, y, w, h = self_portrait_region
imwrite_u("templates/self_portrait.png", full[y:y+h, x:x+w])

with open("config.json", "r", encoding="utf-8") as f:
    cfg = json.load(f)
cfg["self_portrait_region"] = self_portrait_region
cfg["self_target_click"] = self_target_click
cfg["self_match_threshold"] = 0.62
with open("config.json", "w", encoding="utf-8") as f:
    json.dump(cfg, f, indent=2, ensure_ascii=False)
print("self_portrait.png guardado y config actualizado.")
