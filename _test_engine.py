import time, sys
import vision as v
import engine

cfg = v.load_config()
e = engine.BotEngine(cfg)
e.start()
t0 = time.time()
dur = float(sys.argv[1]) if len(sys.argv) > 1 else 35
try:
    while time.time() - t0 < dur:
        print(f"t={int(time.time()-t0):2d}s | kills={e.kills} | vida={e.target_hp*100:5.1f}% "
              f"| nivel={e.start_level}->{e.current_level} | {e.msg}", flush=True)
        time.sleep(1.5)
finally:
    e.pause()
    e.shutdown()
print("==== FIN ==== kills totales:", e.kills)
