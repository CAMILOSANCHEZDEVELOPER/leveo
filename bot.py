# -*- coding: utf-8 -*-
"""
bot.py  ---  LEVEO (bot de combate por vision para WoW Classic, servidor propio / QA)
=====================================================================================

LOGICA (la que pediste):
  - El bot MIRA la pantalla. Cuando detecta que TU ya seleccionaste un mob
    (aparece el marco de objetivo arriba), empieza a atacar.
  - Poder 1 = ATAQUE AUTOMATICO (Auto Shot). Se pulsa UNA vez; queda en auto
    (borde amarillo). Si ya esta activo (borde amarillo), no lo vuelve a pulsar.
  - Poder 2 = cuerpo a cuerpo. Se pulsa cada vez que esta LISTO (sale del cooldown:
    el icono deja de estar oscuro). Respeta ademas un intervalo minimo.
  - Cuando el objetivo se queda SIN VIDA (barra vacia), deja de atacar y espera
    a que selecciones el siguiente.

FLUJO EN EQUIPO:
  - Tu (o yo controlando) te mueves y seleccionas el bicho (Tab / clic).
  - El bot ve la seleccion y lo mata con la rotacion.
  - Al morir, el bot para. Pasas al siguiente, lo seleccionas, y repite.

CONTROL:
  F8  = iniciar / pausar el bot
  F9  = salir
  (Pon el FOCO en la ventana de WoW. El bot no mueve, solo ataca al objetivo.)

NO inyecta codigo ni toca memoria: solo lee pixeles y envia scancodes de teclado.
"""

import time
import sys

import input_dx as k
import vision as v


def main():
    try:
        cfg = v.load_config()
    except FileNotFoundError as e:
        print("[ERROR]", e)
        print("Ejecuta primero:  py -3.12 calibrar.py")
        sys.exit(1)

    # Parametros de rotacion (ajustables en config.json)
    dead_threshold = cfg.get("dead_threshold", 0.04)   # <4% de barra = muerto
    melee_min_interval = cfg.get("melee_min_interval", 1.5)  # seg minimo entre poder 2
    loop_delay = cfg.get("loop_delay", 0.20)           # seg entre revisiones
    retarget_grace = cfg.get("retarget_grace", 0.4)    # anti-parpadeo del marco

    running = False
    last_melee = 0.0
    last_seen_target = 0.0
    f8_was_down = False
    f9_was_down = False

    print("=" * 62)
    print(" LEVEO - bot de combate por vision (WoW Classic / server propio)")
    print("=" * 62)
    print(" F8 = iniciar/pausar    F9 = salir")
    print(" Pon el foco en WoW. Selecciona un mob y el bot lo ataca.\n")

    while True:
        # --- Hotkeys (flanco de bajada para no repetir) ---
        f8 = k.key_pressed(k.VK["f8"])
        if f8 and not f8_was_down:
            running = not running
            print(f"\n>>> Bot {'ACTIVADO' if running else 'EN PAUSA'} <<<")
        f8_was_down = f8

        f9 = k.key_pressed(k.VK["f9"])
        if f9 and not f9_was_down:
            print("\nSaliendo. ¡Buen farmeo!")
            return
        f9_was_down = f9

        if not running:
            time.sleep(0.05)
            continue

        # --- 1) ¿Hay objetivo seleccionado? ---
        tgt, score = v.has_target(cfg)
        now = time.time()
        if tgt:
            last_seen_target = now
        elif now - last_seen_target < retarget_grace:
            # Marco parpadeo un instante: lo tratamos como aun con objetivo
            tgt = True

        if not tgt:
            # Sin objetivo: el bot espera (tu seleccionas el siguiente)
            print("Esperando que selecciones un objetivo...        ", end="\r")
            time.sleep(loop_delay)
            continue

        # --- 2) ¿Sigue vivo? ---
        hp = v.target_health(cfg)
        if hp <= dead_threshold:
            print(f"Objetivo abatido (vida {hp*100:.0f}%). Siguiente!      ", end="\r")
            time.sleep(loop_delay)
            continue

        # --- 3) Asegurar ataque automatico (poder 1) ---
        if not v.autoattack_active(cfg):
            k.tap("1")               # activa Auto Shot; queda en auto (borde amarillo)
            time.sleep(0.05)

        # --- 4) Poder 2 (cuerpo a cuerpo) si esta listo ---
        if (now - last_melee) >= melee_min_interval and v.ability_ready(cfg, "slot2_region"):
            k.tap("2")
            last_melee = now

        print(f"Atacando | vida objetivo: {hp*100:5.1f}%  (score {score:.2f})   ",
              end="\r")
        time.sleep(loop_delay)


if __name__ == "__main__":
    main()
