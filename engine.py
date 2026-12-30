# -*- coding: utf-8 -*-
"""
engine.py  ---  Motor del bot LEVEO (controlable desde la interfaz)
===================================================================
Corre en un hilo aparte para que la GUI no se congele.
Expone estado (bichos muertos, nivel, vida del objetivo, etc.) y
metodos para iniciar/pausar/reiniciar.

Rotacion:
  - Poder 1 = ataque automatico (se activa una vez; borde amarillo = ya activo).
  - Poder 2 = cuerpo a cuerpo (se repite al salir del cooldown).
  - Al vaciarse la barra de vida del objetivo -> +1 bicho muerto y para.
"""

import threading
import time
import cv2

import input_dx as k
import vision as v
import digit_ocr


class BotEngine:
    def __init__(self, cfg=None):
        self.cfg = cfg
        self.lock = threading.Lock()

        self.alive = True        # el hilo sigue vivo
        self.active = False      # el bot esta atacando

        # Estadisticas
        self.kills = 0
        self.start_level = None
        self.current_level = None
        self.session_start = None

        # Estado interno de combate
        self._engaged = False
        self._last_hp = 0.0
        self._last_level_read = 0.0
        self._last_melee = 0.0

        # Estado para la GUI (solo lectura)
        self.has_target = False
        self.target_hp = 0.0
        self.player_hp = 1.0
        self.danger = False
        self.msg = "En pausa"

        self._ability_last = {}   # ultimo uso por tecla de poder

        self._level_tpls = digit_ocr.load_templates("level")

        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    # ---------------- control desde la GUI ----------------
    def set_config(self, cfg):
        with self.lock:
            self.cfg = cfg
            self._level_tpls = digit_ocr.load_templates("level")

    def start(self):
        with self.lock:
            self.active = True
            if self.session_start is None:
                self.session_start = time.time()
            self.msg = "Activado"

    def pause(self):
        with self.lock:
            self.active = False
            self.msg = "En pausa"

    def reset(self):
        with self.lock:
            self.kills = 0
            self._engaged = False
            self.session_start = time.time() if self.active else None
            self.start_level = self.current_level
            self.msg = "Reiniciado"

    def set_start_level(self, lvl):
        with self.lock:
            try:
                self.start_level = int(lvl)
                if self.current_level is None:
                    self.current_level = int(lvl)
            except (TypeError, ValueError):
                pass

    def shutdown(self):
        self.alive = False

    def elapsed(self):
        if self.session_start is None:
            return 0
        return int(time.time() - self.session_start)

    # ---------------- bucle principal ----------------
    def _read_level(self):
        if not self.cfg or "level_region" not in self.cfg or not self._level_tpls:
            return
        if time.time() - self._last_level_read < 3.0:
            return
        self._last_level_read = time.time()
        try:
            img = v.grab(self.cfg["level_region"])
            val, conf = digit_ocr.read_number(img, self._level_tpls)
            if val is not None and 1 <= val <= 80:
                if self.start_level is None:
                    self.start_level = val
                self.current_level = val
        except Exception:
            pass

    def _register_kill(self):
        """Cuenta el bicho y se auto-selecciona (clic en nuestro marco)."""
        with self.lock:
            self.kills += 1
        self._engaged = False
        self.msg = "¡Bicho abatido! Me selecciono a mi..."
        # Clic en NUESTRO marco (por posicion, no por nombre) -> objetivo = nosotros.
        # Limpia el cadaver y deja el bot en espera del siguiente enemigo.
        click_pt = self.cfg.get("self_target_click")
        if click_pt:
            try:
                k.click(click_pt[0], click_pt[1])
            except Exception:
                pass

    def _region_brightness(self, region):
        img = v.grab(region)
        return float(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).mean())

    def _use_abilities(self, now):
        """Recorre los poderes configurados (2..0) y usa cada uno si esta listo.
        Universal: lo que no este configurado/calibrado simplemente no se usa."""
        tol = self.cfg.get("brightness_tolerance", 22)
        for ab in self.cfg.get("ability_slots", []):
            key = str(ab["key"])
            region = ab["region"]
            min_int = ab.get("min_interval", 1.0)
            ready_b = ab.get("ready_brightness")
            last = self._ability_last.get(key, 0.0)
            if (now - last) < min_int:
                continue
            # listo = icono brillante (no oscurecido por cooldown)
            if ready_b is not None and self._region_brightness(region) < (ready_b - tol):
                continue
            k.tap(key)
            self._ability_last[key] = now
            time.sleep(0.03)

    def _loop(self):
        while self.alive:
            if not self.active or not self.cfg:
                time.sleep(0.05)
                continue

            try:
                self._read_level()
                dead = self.cfg.get("dead_threshold", 0.06)
                delay = self.cfg.get("loop_delay", 0.18)
                flee_th = self.cfg.get("flee_threshold", 0.30)

                # --- NUESTRA vida (solo para mostrar/avisar; NO para dejar de atacar) ---
                php = v.player_health(self.cfg)
                self.player_hp = php
                self.danger = php < flee_th
                now = time.time()

                enemy, score = v.enemy_target(self.cfg)

                if enemy:
                    hp = v.target_health(self.cfg)
                    self.has_target = True
                    self.target_hp = hp
                    self._last_hp = hp

                    if hp > dead:
                        # SIEMPRE atacar al enemigo seleccionado hasta matarlo.
                        # (Nunca congelarse por vida baja: quedarse quieto = morir.)
                        self._engaged = True
                        # Poder 1: ataque automatico (solo si no esta ya activo)
                        if not v.autoattack_active(self.cfg):
                            k.tap("1")
                            time.sleep(0.04)
                        # Poderes 2..0 (los que esten configurados)
                        self._use_abilities(now)
                        warn = "  ¡CUIDADO VIDA BAJA!" if self.danger else ""
                        self.msg = f"Atacando ({hp*100:.0f}%) | mi vida {php*100:.0f}%{warn}"
                    else:
                        if self._engaged:
                            self._register_kill()
                else:
                    if self._engaged and self._last_hp <= 0.35:
                        self._register_kill()
                    self._engaged = False
                    self.has_target = False
                    self.target_hp = 0.0
                    if v.is_self_target(self.cfg):
                        self.msg = f"Listo (vida {php*100:.0f}%). Selecciona el siguiente..."
                    elif not self.msg.startswith("¡Bicho"):
                        self.msg = f"Esperando objetivo... (mi vida {php*100:.0f}%)"

                time.sleep(delay)
            except Exception as e:
                self.msg = f"Error: {e}"
                time.sleep(0.3)
