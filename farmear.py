# Farmeador en segundo plano: corre el motor y registra estado en _estado.txt
# Se detiene creando el archivo _stop.flag (o matando el proceso).
import time, os
import vision as v
import engine

cfg = v.load_config()
e = engine.BotEngine(cfg)
e.start()
t0 = time.time()
STOP = "_stop.flag"
last_kills = 0
with open("_farmlog.txt", "a", encoding="utf-8") as log:
    log.write(f"\n=== Sesion inicio {time.strftime('%H:%M:%S')} ===\n")

try:
    while e.alive:
        if os.path.exists(STOP):
            break
        line = (f"{int(time.time()-t0):4d}s | kills={e.kills} | "
                f"nivel={e.start_level}->{e.current_level} | "
                f"mi_vida={e.player_hp*100:3.0f}% | obj={e.target_hp*100:3.0f}% | "
                f"dead={e.dead} | agente={getattr(e,'agent','-')} | {e.msg}")
        with open("_estado.txt", "w", encoding="utf-8") as f:
            f.write(line + "\n")
        if e.kills != last_kills:
            with open("_farmlog.txt", "a", encoding="utf-8") as log:
                log.write(f"[{time.strftime('%H:%M:%S')}] kill #{e.kills} "
                          f"(nivel {e.current_level}, mi vida {e.player_hp*100:.0f}%)\n")
            last_kills = e.kills
        time.sleep(0.4)
finally:
    e.pause()
    e.shutdown()
    if os.path.exists(STOP):
        os.remove(STOP)
