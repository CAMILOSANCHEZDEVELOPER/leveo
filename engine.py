# -*- coding: utf-8 -*-
"""
engine.py  ---  Cerebro del bot LEVEO (reescrito: DOS MODOS que se turnan)
===========================================================================
Corre en un hilo aparte para que la GUI no se congele.

Diseno de "dos agentes" (pedido por el usuario), implementados como DOS MODOS
de un mismo programa que NUNCA corren a la vez:

  AGENTE 1 — CAMINANTE  (self.mode == "walk")
    - Patrulla la zona (anillo circular por COORDENADAS si estan calibradas,
      o barrido si no) y cada cierto tiempo pulsa Tab para buscar un bicho.
    - En cuanto Tab engancha un ENEMIGO claro -> SE DETIENE y entrega el control
      al Cazador.

  AGENTE 2 — CAZADOR  (self.mode == "hunt")
    - Dispara/golpea al bicho seleccionado.
    - Si el disparo no sale (no hacemos dano) -> se ACERCA rapido para el primer
      golpe y lo atrae. En cuanto conecta el primer golpe -> QUIETO EN TODAS LAS
      VARIABLES (no camina), lo remata en el sitio (la tecla 1 lo re-encara
      girando sin caminar).
    - Mele: usa el poder 2 en ciclo (cooldown configurable, def. 6.5s); si hay
      senal de mele calibrada (p.ej. slot 7 iluminado = bicho en cuerpo a cuerpo)
      solo lo usa cuando esa senal esta activa.
    - Cuando la vida del bicho llega a 0 (muerto) -> cuenta +1 y DEVUELVE el
      control al Caminante.

Teclas: SendInput scancodes (DirectX). NO inyecta codigo ni lee memoria.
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
        self.active = False      # el bot esta trabajando

        # Estadisticas
        self.kills = 0
        self.start_level = None
        self.current_level = None
        self.session_start = None

        # --- MODO actual: "walk" (Caminante) o "hunt" (Cazador) ---
        self.mode = "walk"

        # Estado de combate (Cazador)
        self._engaged = False
        self._engage_start = 0.0      # cuando empezo esta pelea
        self._last_hp = 0.0           # ultima vida vista del objetivo
        self._prev_hp = 1.0           # vida del objetivo en el tick anterior
        self._last_damage_time = 0.0  # ultima vez que el objetivo perdio vida
        self._has_damaged = False     # ya conectamos el PRIMER golpe en esta pelea
        self._target_lost_at = 0.0    # gracia anti-parpadeo al perder el marco
        self._last_attack1 = 0.0      # ultima pulsacion del poder 1
        self._last_approach = 0.0     # ultimo paso de acercamiento
        self._ability_last = {}       # ultimo uso por tecla de poder

        # Estado del Caminante
        self._last_acquire = 0.0      # ultimo Tab de busqueda
        self._roam_bursts = 0         # tramos caminados
        self._center = None           # centro del anillo (coords al iniciar)
        self._resting = False         # descansando para regenerar vida

        # Agentes 3 (defensa) y 4 (encarar)
        self._prev_php = 1.0          # vida NUESTRA del tick anterior (detectar que nos pegan)
        self._last_face = 0.0         # ultimo giro de encarar (Agente 4)
        self._face_dir = "right"      # lado de giro para encarar
        self._facing_turn_start = 0.0 # cuando empezo esta sesion de giro (una sola direccion)

        # Patrulla en ESPIRAL (cubre circulo interior -> exterior y reinicia)
        self._spiral_leg = 2          # largo del tramo actual (en bursts)
        self._spiral_count = 0        # bursts hechos en el tramo actual
        self._spiral_turns = 0        # giros de 90 hechos (para expandir cada 2)

        # Lectura de nivel / foco
        self._last_level_read = 0.0
        self._last_focus_try = 0.0

        # Estado para la GUI (solo lectura)
        self.has_target = False
        self.target_hp = 0.0
        self.player_hp = 1.0
        self.danger = False
        self.msg = "En pausa"
        self.agent = "—"             # QUE agente esta activo (para la GUI)
        self._facing_err = False     # letrero rojo "debes estar frente a ti"
        self.dead = False            # el personaje murio (vida 0 sostenida)
        self._dead_since = 0.0       # desde cuando vemos vida ~0

        self._level_tpls = digit_ocr.load_templates("level")

        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    # ======================= control desde la GUI =======================
    def set_config(self, cfg):
        with self.lock:
            self.cfg = cfg
            self._level_tpls = digit_ocr.load_templates("level")

    def start(self):
        with self.lock:
            self.active = True
            self.mode = "walk"            # siempre arranca caminando
            self._center = None           # recapturar centro del anillo al iniciar
            if self.session_start is None:
                self.session_start = time.time()
            self.agent = "1 · Caminante"
            self.msg = "Activado (Caminante)"

    def pause(self):
        with self.lock:
            self.active = False
            self.agent = "—"
            self.msg = "En pausa"

    def reset(self):
        with self.lock:
            self.kills = 0
            self._engaged = False
            self.mode = "walk"
            self._center = None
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

    # ======================= utilidades =======================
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

    def _region_brightness(self, region):
        img = v.grab(region)
        return float(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).mean())

    def _read_coords(self):
        """Lee las coordenadas (X, Y) que WoW muestra bajo el minimapa, por OCR.
        Devuelve (x, y) en 0..100 o None si no esta calibrado / no se pudo leer.
        Requiere en config: 'coords_region' [left,top,w,h]. Usa plantillas de
        digitos 'coords' si existen, si no reusa las de 'level'."""
        region = self.cfg.get("coords_region")
        if not region:
            return None
        try:
            tpls = getattr(self, "_coord_tpls", None)
            if tpls is None:
                tpls = digit_ocr.load_templates("coords") or self._level_tpls
                self._coord_tpls = tpls
            if not tpls:
                return None
            img = v.grab(region)
            # Partimos la casilla en mitad izquierda (X) y derecha (Y)
            w = img.shape[1]
            xi = img[:, : w // 2]
            yi = img[:, w // 2:]
            xv, _ = digit_ocr.read_number(xi, tpls)
            yv, _ = digit_ocr.read_number(yi, tpls)
            if xv is None or yv is None:
                return None
            return (float(xv), float(yv))
        except Exception:
            return None

    def _register_kill(self):
        """+1 bicho. NO pulsa ESC (el bicho murio con vida 0; ESC sin objetivo
        abriria el menu de WoW). WoW deselecciona solo al cadaver."""
        with self.lock:
            self.kills += 1
        self.msg = "¡Bicho abatido! vuelve el Caminante"

    # ======================= bucle principal =======================
    def _loop(self):
        while self.alive:
            if not self.active or not self.cfg:
                time.sleep(0.05)
                continue
            try:
                now = time.time()
                self._read_level()
                self.player_hp = v.player_health(self.cfg)
                self.danger = self.player_hp < self.cfg.get("flee_threshold", 0.30)

                # ----- DETECCION DE MUERTE: vida ~0 sostenida -> parar y esperar -----
                if self.player_hp <= self.cfg.get("dead_player_hp", 0.04):
                    if self._dead_since == 0.0:
                        self._dead_since = now
                    if (now - self._dead_since) > self.cfg.get("dead_confirm_secs", 4.0):
                        self.dead = True
                else:
                    self._dead_since = 0.0
                    if self.dead and self.player_hp > 0.5:
                        self.dead = False          # resucitamos -> reanudar solo
                        self.msg = "Resucitado -> reanudo el farmeo"
                if self.dead:
                    self.agent = "x MUERTO"
                    self.msg = "MUERTO - esperando resurreccion (no ataco)"
                    time.sleep(0.5)
                    continue                       # no mandar teclas mientras muertos

                if not self._ensure_focus():
                    continue   # WoW no esta al frente: no mandamos teclas este tick

                # Senal MAS fiable de que no estamos encarados: letrero rojo de WoW.
                self._facing_err = v.facing_error(self.cfg)

                # AGENTE 5 (Supervisor): corrige la FASE si es incoherente.
                self._agent5_supervisor(now)
                # AGENTE 4 (siempre vigilando): si NO estamos encarados al bicho
                # (letrero rojo, o nos pega y no le hacemos dano) -> girar en sitio.
                self._agent4_facing(now)

                if self.mode == "hunt":
                    self._mode_hunt()
                else:
                    # AGENTE 3: si nos ATACARON mientras caminabamos -> PARAR y responder.
                    if not self._agent3_aggro(now):
                        self._mode_walk()

                self._prev_php = self.player_hp     # base para detectar dano el proximo tick
                time.sleep(self.cfg.get("loop_delay", 0.18))
            except Exception as e:
                self.msg = f"Error: {e}"
                time.sleep(0.3)

    def _ensure_focus(self):
        """True si WoW esta al frente y podemos mandar teclas. False si tuvimos
        que traerlo (o si el usuario tiene LEVEO al frente): saltar el tick."""
        if not self.cfg.get("keep_foreground", True):
            return True
        title = self.cfg.get("window_title", "World of Warcraft")
        if k.is_foreground(title):
            return True
        fgt = (k.get_foreground_title() or "").lower()
        if "leveo" in fgt:
            # el usuario trajo la ventana de LEVEO: no le robamos el foco
            self.msg = "Ventana de LEVEO al frente (pulsa Detener o vuelve a WoW)"
            time.sleep(0.2)
            return False
        now = time.time()
        if (now - self._last_focus_try) > self.cfg.get("focus_interval", 1.0):
            k.ensure_foreground(title)
            self._last_focus_try = now
            self.msg = "Trayendo WoW al frente..."
        time.sleep(0.12)
        return False

    # ----------------- AGENTE 1: CAMINANTE -----------------
    def _mode_walk(self):
        now = time.time()
        php = self.player_hp

        # Descansar si la vida esta baja: no buscamos pelea hasta regenerar.
        if php < self.cfg.get("rest_below", 0.45):
            self._resting = True
        elif php >= self.cfg.get("rest_until", 0.85):
            self._resting = False
        if self._resting:
            self.agent = "1 · Caminante"
            self.msg = f"Descansando para regenerar (vida {php*100:.0f}%)..."
            return

        # Buscar bicho: Tab periodico. Si engancha un ENEMIGO claro -> Cazador.
        if (now - self._last_acquire) > self.cfg.get("acquire_interval", 0.8):
            k.tap("tab")
            self._last_acquire = now
            time.sleep(0.18)                 # dar tiempo a que aparezca el marco
            enemy, frac = v.enemy_target(self.cfg)   # exige barra CLARA (no pasto)
            if enemy:
                self._enter_hunt()
                return

        # Patrullar (circulo suave / anillo por coordenadas).
        self.agent = "1 · Caminante"
        self._patrol_step(now)
        self.msg = f"Caminante: patrullando en circulo y buscando bicho (vida {php*100:.0f}%)"

    def _patrol_step(self, now):
        """Patrulla la zona. Si las coordenadas (OCR) estan calibradas, patrulla un
        ANILLO por radio alrededor del centro; si no, usa una ESPIRAL expansiva que
        cubre un area creciente alrededor del inicio (circulo interior -> exterior) y
        reinicia, sin depender de leer texto (robusto en cualquier terreno)."""
        step = self.cfg.get("roam_step", 1.0)
        pos = self._read_coords()
        if pos is not None and self._center is None:
            self._center = pos

        if pos is not None and self._center is not None:
            # --- Patrulla por COORDENADAS: anillo de radio fijo ---
            dx = pos[0] - self._center[0]
            dy = pos[1] - self._center[1]
            dist = (dx * dx + dy * dy) ** 0.5
            if dist > self.cfg.get("patrol_radius", 6.0):
                k.hold("right", self.cfg.get("roam_big_turn", 1.2))   # volver al centro
            else:
                self._roam_bursts += 1
                if self._roam_bursts % max(1, self.cfg.get("roam_turn_every", 3)) == 0:
                    k.hold("right", self.cfg.get("roam_turn", 0.35))
            k.hold("w", step)
            return

        # --- Patrulla en CIRCULO SUAVE (sin coordenadas) ---
        # Avanza SIEMPRE de frente con un giro SUAVE y constante -> traza un circulo
        # amplio (del tamano del minimapa). Cada 'loop_period' tramos hace unos pocos
        # tramos RECTOS (dash) para trasladar el circulo a terreno nuevo y cubrir mas
        # area. Sin giros bruscos ni retrocesos (arregla el "caminar raro").
        self._roam_bursts += 1
        period = max(6, self.cfg.get("loop_period", 20))
        dash = self.cfg.get("dash_bursts", 4)
        phase = self._roam_bursts % period
        k.hold("w", step)
        if phase >= dash:
            k.hold("right", self.cfg.get("roam_turn", 0.18))   # giro suave -> circulo grande

    def _enter_hunt(self):
        """El Caminante entrega el control al Cazador."""
        self.mode = "hunt"
        self._engaged = True
        self._engage_start = time.time()
        self._last_damage_time = time.time()
        self._prev_hp = 1.0
        self._has_damaged = False
        self._target_lost_at = 0.0
        self._last_approach = 0.0
        self.has_target = True
        self.agent = "2 · Cazador"
        self.msg = "¡Objetivo! -> Cazador toma el control"

    def _end_hunt(self, msg):
        """El Cazador devuelve el control al Caminante."""
        self.mode = "walk"
        self._engaged = False
        self._engage_start = 0.0
        self._prev_hp = 1.0
        self._has_damaged = False
        self._target_lost_at = 0.0
        self.has_target = False
        self.target_hp = 0.0
        self._last_acquire = time.time()    # breve pausa antes del proximo Tab
        self.agent = "1 · Caminante"
        self.msg = msg

    # ----------------- AGENTE 3: DEFENSA (nos atacan caminando) -----------------
    def _agent3_aggro(self, now):
        """Si nos ATACAN mientras caminamos, lo PRIMERO es DETENER al personaje
        (no seguir caminando y alejandonos), fijar al atacante con Tab y pasar al
        Cazador. Devuelve True SIEMPRE que nos esten pegando (para no caminar este
        tick), aunque el Tab aun no haya enganchado al atacante."""
        taking = self.player_hp < (self._prev_php - self.cfg.get("hit_delta", 0.01))
        if not taking:
            return False
        # PARAR: al devolver True, el bucle NO llama a _mode_walk este tick.
        self.agent = "3 · Defensa"
        k.tap("tab")                       # fijar al mas cercano (probable atacante)
        time.sleep(0.12)
        enemy, _ = v.enemy_target(self.cfg)
        if enemy:
            self.msg = "Agente 3: ¡nos atacaron! -> paro y el Cazador responde"
            self._enter_hunt()
        else:
            self.msg = "Agente 3: ¡nos atacan! deteniendo y buscando al atacante..."
        return True

    # ----------------- AGENTE 4: ENCARAR (siempre vigilando) -----------------
    def _agent4_facing(self, now):
        """NO estamos encarados al bicho -> giramos EN SITIO (no caminar) hasta
        quedar de FRENTE. Gira SIEMPRE EN LA MISMA DIRECCION, un poco en cada tick,
        acumulando hasta que el letrero rojo desaparece (= ya encaramos). Si tras
        'face_flip_after' seg no lo logra en un lado, prueba el otro. (Antes
        alternaba de lado cada tick y los giros se cancelaban -> solo giraba ~30%.)
        Gatillo PRINCIPAL: letrero rojo de WoW. Respaldo: nos pegan sin devolverla."""
        if not self.has_target:
            self._facing_turn_start = 0.0
            return False
        taking = self.player_hp < (self._prev_php - self.cfg.get("hit_delta", 0.02))
        nod = now - self._last_damage_time
        behind = taking and nod >= self.cfg.get("behind_nodamage", 1.5)
        if not (self._facing_err or behind):
            self._facing_turn_start = 0.0     # ya encaramos: fin de la sesion de giro
            return False
        if self._facing_turn_start == 0.0:
            self._facing_turn_start = now     # empezar sesion de giro
        elif (now - self._facing_turn_start) > self.cfg.get("face_flip_after", 2.5):
            # mucho rato girando sin encarar en este lado -> probar al otro
            self._face_dir = "left" if self._face_dir == "right" else "right"
            self._facing_turn_start = now
        k.hold(self._face_dir, self.cfg.get("face_turn", 0.3))   # giro por tick (MISMA dir)
        k.tap("1")                                               # intenta atacar/auto-encarar
        if self.mode != "hunt":
            self._enter_hunt()
        self.agent = "4 · Encarar"
        self.msg = "Agente 4: girando para quedar de FRENTE al bicho..."
        return True

    # ----------------- AGENTE 5: SUPERVISOR de fase -----------------
    def _agent5_supervisor(self, now):
        """Vigila que estemos en la FASE correcta y corrige incoherencias:
         - 'hunt' sin objetivo y sin recuperarlo por mucho rato -> volver a Caminante.
         - 'walk' pero con un ENEMIGO ya seleccionado -> pasar al Cazador.
        Devuelve True si corrigio algo."""
        if self.mode == "hunt":
            if (not self.has_target and self._target_lost_at
                    and (now - self._target_lost_at) > self.cfg.get("supervisor_lost", 2.5)):
                self._end_hunt("Supervisor: sin objetivo -> vuelve el Caminante")
                return True
            return False
        # modo walk: ¿ya hay un bicho seleccionado? -> cazarlo (no re-Tabear a otro)
        enemy, _ = v.enemy_target(self.cfg)
        if enemy:
            self.agent = "5 · Supervisor"
            self.msg = "Supervisor: hay bicho seleccionado -> pasa al Cazador"
            self._enter_hunt()
            return True
        return False

    # ----------------- AGENTE 2: CAZADOR -----------------
    def _mode_hunt(self):
        now = time.time()
        php = self.player_hp
        dead = self.cfg.get("dead_threshold", 0.06)

        hp = v.target_health(self.cfg)
        self_tgt = v.is_self_target(self.cfg)
        has_enemy = (hp > dead) and not self_tgt

        if not has_enemy:
            # No vemos barra de objetivo. ¿Murio o lo perdimos vivo?
            if self._last_hp <= self.cfg.get("dead_confirm_hp", 0.15):
                # estaba casi muerto y desaparecio -> MUERTO
                if (now - self._engage_start) > self.cfg.get("min_fight_time", 0.8):
                    self._register_kill()
                self._end_hunt("¡Bicho abatido! vuelve el Caminante")
                return
            # lo perdimos VIVO: gracia corta por si fue un parpadeo (mismo bicho).
            if self._target_lost_at == 0.0:
                self._target_lost_at = now
            if (now - self._target_lost_at) < self.cfg.get("retarget_grace", 0.6):
                self.msg = "Cazador: confirmando objetivo..."
                return
            # gracia agotada -> volver a caminar. NO ESC (no hay barra -> abriria menu).
            self._end_hunt("Cazador: perdi el objetivo, vuelve el Caminante")
            return

        # --- Hay objetivo enemigo: ATACAR ---
        self.has_target = True
        self.target_hp = hp
        self._last_hp = hp
        self._target_lost_at = 0.0

        if hp < self._prev_hp - 0.02:          # bajo la vida -> le pegamos
            self._last_damage_time = now
            self._has_damaged = True
        self._prev_hp = hp
        nod = now - self._last_damage_time

        # 1) Poder 1: disparo / inicio de ataque. Lo reafirmamos periodicamente
        #    para que NUNCA deje de atacar (ni a distancia ni en mele).
        if (now - self._last_attack1) > self.cfg.get("reattack_interval", 1.5):
            k.tap("1")
            self._last_attack1 = now
            time.sleep(0.04)

        # 2) Mele: poder 2 en ciclo (y solo si el bicho esta en cuerpo a cuerpo,
        #    cuando hay senal calibrada).
        self._do_melee(now)

        # 3) MOVIMIENTO: solo ANTES del primer golpe (acercarse para el 1er disparo
        #    y atraer al bicho). En cuanto conectamos -> QUIETO en todas las variables.
        #    Si estamos MAL ENCARADOS (letrero rojo) NO caminamos: el Agente 4 ya
        #    giro en sitio; caminar nos alejaria dandole la espalda.
        if self._has_damaged:
            self.agent = "2 · Cazador"
            self.msg = f"Cazador: quieto, rematando ({hp*100:.0f}%) | vida {php*100:.0f}%"
        elif self._facing_err:
            # mal encarado: el Agente 4 ya gira; NO caminamos (nos alejaria de espaldas)
            self.msg = "Cazador: encarando antes de disparar..."
        elif nod > self.cfg.get("reface_nodamage", 0.9):
            # AGENTE 6 (Acercador): estamos de FRENTE pero el disparo no sale ->
            # avanzamos ARTO hacia el bicho (zancadas largas) hasta entrar en rango.
            if (now - self._last_approach) > self.cfg.get("approach_interval", 0.7):
                k.tap("1")
                k.hold("w", self.cfg.get("approach_step", 0.9))
                self._last_approach = now
            self.agent = "6 · Acercador"
            self.msg = "Agente 6: de frente pero sin rango -> avanzo hacia el bicho"
        else:
            self.agent = "2 · Cazador"
            self.msg = f"Cazador: disparando ({hp*100:.0f}%)"

        # Rendirse si tras mucho rato no le hacemos dano (inalcanzable / se fugo).
        # Aqui HAY barra (objetivo presente) -> ESC lo deselecciona sin abrir menu.
        if ((now - self._engage_start) > self.cfg.get("giveup_timeout", 15.0)
                and nod > self.cfg.get("giveup_nodamage", 6.0)):
            k.tap("esc")
            self._end_hunt("Cazador: no logro dañarlo, vuelve el Caminante")

    def _do_melee(self, now):
        """Usa el poder cuerpo a cuerpo (def. tecla '2') en ciclo (def. 6.5s).
        Si hay 'melee_signal_slot' calibrado (p.ej. el slot 7 que se ilumina al
        entrar en mele), SOLO lo usa cuando esa senal esta activa."""
        mk = str(self.cfg.get("melee_key", "2"))
        cd = self.cfg.get("melee_cooldown", 6.5)
        signal = self.cfg.get("melee_signal_slot")
        in_melee = True
        if signal:
            thr = self.cfg.get("melee_signal_bright", 60.0)
            try:
                in_melee = self._region_brightness(signal) >= thr
            except Exception:
                in_melee = True
        last = self._ability_last.get(mk, 0.0)
        if in_melee and (now - last) >= cd:
            k.tap(mk)
            self._ability_last[mk] = now
            time.sleep(0.03)
