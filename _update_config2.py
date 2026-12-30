import json
with open("config.json", "r", encoding="utf-8") as f:
    cfg = json.load(f)

cfg["player_health_region"] = [90, 73, 116, 10]
cfg["flee_threshold"] = 0.30      # vida < 30% -> parar
cfg["safe_pull_hp"] = 0.55        # no iniciar nueva pelea si vida < 55%

# Sistema de poderes universal: slot 1 = auto (aparte). 2..0 = poderes.
cfg["ability_slots"] = [
    {"key": "2", "region": cfg["slot2_region"],
     "ready_brightness": cfg.get("slot2_ready_brightness", 66.9),
     "min_interval": 1.5}
    # Para añadir mas poderes: calibrar su slot y agregar aqui, p.ej.:
    # {"key": "3", "region": [459,986,40,40], "ready_brightness": XX, "min_interval": 6.0},
]

with open("config.json", "w", encoding="utf-8") as f:
    json.dump(cfg, f, indent=2, ensure_ascii=False)
print("config actualizado con vida del jugador y poderes.")
