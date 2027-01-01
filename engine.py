# -*- coding: utf-8 -*-
"""
engine.py  ---  Cerebro de LEVEO (2 fases: CAMINAR / ATACAR)
============================================================
CAMINAR: recorre un anillo alrededor del punto de INICIO. La referencia fija del
  mundo NO es el minimapa (siempre centrado en ti), son las COORDENADAS X,Y bajo
  el minimapa (OCR). Con coords: "correa" que nos mantiene entre el radio interno
  y el externo del inicio -> garantiza volver cerca del inicio. Sin coords: circulo
  por tiempo (aproximado, deriva). Mientras camina, PASEA el cursor: si se vuelve
  ESPADA (bicho) -> clic derecho (inicia pelea de frente). Si es NODO/DESPOJO, lo
  registra en el mapa (por ahora no recolecta).

ATACAR: solo si hay barra de vida de objetivo (asi NUNCA ataca sin objetivo).
  Rotacion por tecla 1..9 con cooldown propio. Vigilante: si nos pegan de espaldas
  (letrero rojo) gira. Al morir: +1, DESPOJA (clic derecho en el cadaver, espera
  ~1.5s y sigue; la ventana de despojo se cierra sola al alejarnos — NO usamos ESC
  para no abrir el menu), barre alrededor por si otro bicho nos pega.

Inteligencia por POSICION del clic: donde aparece la espada dice si el bicho esta
  lejos (arriba) o cerca (abajo) y a que lado -> se guarda y se puede centrar la
  camara hacia el. NO inyecta codigo ni lee memoria.
"""

import math
import os
import threading
import time

import cv2
import numpy as np

import input_dx as k
import vision as v
import cursor
import digit_ocr
import datos

_MAPLOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mapa_db.csv")


class BotEngine:
    def __init__(self, cfg=None):
        self.cfg = cfg or {}
        self.lock = threading.Lock()
        self.alive = True
        self.active = False

        self.phase = "—"
        self.msg = "En pausa"

        # Estadisticas / UI
        self.kills = 0
        self.laps = 0
        self.nodes_seen = 0
        self.session_start = None
        self.player_hp = 1.0
        self.target_hp = 0.0
        self.target_level = None
        self.danger = False
        self.being_hit = False
        self.start_coords = None
        self.coords = None
        self.last_mob_dir = "—"
        self.last_mob_dist = "—"

        # Mapa actual + historial de la sesion
        self.current_map = (cfg or {}).get("map_name", "Desconocido")
        self.session_kills = 0
        self._session_open = False
        self._session_inicio = 0.0
        # Deteccion simple de obstaculo (atascado)
        self._stuck_ref = None
        self._stuck_since = 0.0
        self._last_obstacle = 0.0

        # Anillo
        self.ring = "interno"
        self.ring_pct = 0.0
        self.lap_pct = 0.0
        self.eta = 0.0
        self.ring_mode = "—"        # "coord" / "time"
        self._ring_start = 0.0
        self.pos_angle = -math.pi / 2   # para el punto de la GUI (coords reales)
        self.pos_r = 0.0
        self.attackers = 0              # enemigos detectados alrededor

        # Combate
        self._engage_start = 0.0
        self._prev_hp = 1.0
        self._last_hp = 0.0
        self._prev_php = 1.0
        self._ab_last = {}
        self._last_turn = 0.0
        self._engage_pt = None
        self._positioned = False        # True = ya estamos DE FRENTE -> podemos atacar

        # Barrido
        self._sweep_pts = []
        self._sweep_i = 0
        self._probe_kind = None
        self.last_cursor = "—"
        # Vision CONCURRENTE del Agente 1: un hilo pasea el cursor mientras
        # caminamos; al ver la ESPADA avisa y CONGELA el cursor sobre el bicho,
        # para que el hilo principal frene en seco y de clic derecho justo ahi.
        self._scan_found = threading.Event()
        self._scan_hit = None
        self._coord_tpls = digit_ocr.load_templates("coords")
        self._digit_only = {l: t for l, t in self._coord_tpls.items() if l.isdigit()}
        self._level_tpls = digit_ocr.load_templates("level")

        cursor.load_templates()
        self.cursor_ready = cursor._tpls.get("attack") is not None

        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        self._sweep_thread = threading.Thread(target=self._sweep_worker, daemon=True)
        self._sweep_thread.start()

    # ======================= control =======================
    def set_config(self, cfg):
        with self.lock:
            self.cfg = cfg or {}
            self._sweep_pts = []
            self._coord_tpls = digit_ocr.load_templates("coords")
            self._digit_only = {l: t for l, t in self._coord_tpls.items() if l.isdigit()}
            cursor.load_templates()
            self.cursor_ready = cursor._tpls.get("attack") is not None

    def start(self):
        with self.lock:
            self.active = True
            self.phase = "CAMINAR"
            self.ring = "interno"
            self._ring_start = time.time()
            self.start_coords = None
            if self.session_start is None:
                self.session_start = time.time()
            # Abrir una sesion de historial (Iniciar -> Detener)
            self.session_kills = 0
            self._session_inicio = time.time()
            self._session_open = True
            self.msg = "Activado — caminando"

    def _close_session(self):
        """Guarda la sesion abierta en el historial (si la hay)."""
        if self._session_open:
            datos.registrar_sesion(self._session_inicio, time.time(),
                                   self.session_kills, self.current_map)
            self._session_open = False

    def set_map(self, name):
        with self.lock:
            self.current_map = (name or "Desconocido").strip() or "Desconocido"

    def set_profile(self, name):
        """Dos MODOS del agente para comparar en vivo (A/B):
          - Opción 1 'Preciso':  se POSICIONA de frente antes de atacar; huye a 35%.
          - Opción 2 'Directo':  ATACA al instante al enganchar; huye a 25%.
        Solo cambia unos parametros; el resto (deteccion, caminado, loot) es igual."""
        name = "2" if str(name).strip().startswith("2") else "1"
        with self.lock:
            if name == "2":
                self.cfg["attack_immediately"] = True
                self.cfg["flee_hp"] = 0.25
            else:
                self.cfg["attack_immediately"] = False
                self.cfg["flee_hp"] = 0.35
            self.cfg["agent_profile"] = name
            self.msg = (f"Modo del agente: Opción {name} "
                        f"({'directo' if name == '2' else 'preciso'})")

    # ===================== CALIBRACION (botones GUI) =====================
    def _cal_run(self, fn, label):
        """Ejecuta una accion de calibracion en un hilo (hold bloquea). Pone WoW
        al frente primero. Solo una a la vez."""
        if getattr(self, "_cal_busy", False):
            return
        self._cal_busy = True

        def run():
            try:
                k.ensure_foreground(self._c("window_title", "World of Warcraft"))
                time.sleep(0.15)
                self.msg = f"Calibrando: {label}"
                fn()
                self.msg = f"Calibracion OK: {label}"
            except Exception as e:
                self.msg = f"Calibracion fallo: {e}"
            finally:
                self._cal_busy = False

        threading.Thread(target=run, daemon=True).start()

    def cal_turn(self, seconds, key="e"):
        """Mantiene 'key' 'seconds' segundos. GIRO: e=derecha, q=izquierda.
        STRAFE (andar de lado): d=derecha, a=izquierda. w/s = adelante/atras."""
        s = max(0.0, float(seconds))
        self._cal_run(lambda: k.hold(key, s), f"tecla {key} {s:.2f}s")

    def cal_turn_deg(self, deg, key="e"):
        """Gira 'deg' grados usando la tasa calibrada turn_deg_per_sec (e=derecha)."""
        rate = max(1.0, float(self._c("turn_deg_per_sec", 180.0)))
        s = abs(float(deg)) / rate
        self._cal_run(lambda: k.hold(key, s), f"giro {deg:.0f}° = {s:.2f}s {key}")

    def cal_walk(self, seconds, key="w"):
        """Avanza (w) o retrocede (s) 'seconds' segundos."""
        s = max(0.0, float(seconds))
        self._cal_run(lambda: k.hold(key, s), f"{'atras' if key=='s' else 'adelante'} {s:.2f}s")

    def cal_about_face(self):
        """Media vuelta (180°) + unos pasos atras: lo que haremos cuando nos pegan
        de espaldas. Usa turn_deg_per_sec y back_steps_secs."""
        rate = max(1.0, float(self._c("turn_deg_per_sec", 180.0)))
        tsec = 180.0 / rate
        bsec = float(self._c("back_steps_secs", 0.6))

        def seq():
            k.hold("e", tsec)        # girar media vuelta (e = derecha)
            k.hold("s", bsec)        # retroceder unos pasos

        self._cal_run(seq, f"180°+atras ({tsec:.2f}s giro e + {bsec:.2f}s atras)")

    def pause(self):
        with self.lock:
            self._close_session()
            self.active = False
            self.phase = "—"
            self.msg = "En pausa"

    def reset(self):
        with self.lock:
            # Cerrar la sesion actual y, si seguimos activos, abrir una nueva.
            self._close_session()
            self.kills = 0
            self.laps = 0
            self.nodes_seen = 0
            self.session_kills = 0
            self.phase = "CAMINAR" if self.active else "—"
            self.ring = "interno"
            self._ring_start = time.time()
            self.start_coords = None
            self.session_start = time.time() if self.active else None
            if self.active:
                self._session_inicio = time.time()
                self._session_open = True
            self.msg = "Reiniciado"

    def shutdown(self):
        with self.lock:
            self._close_session()   # no perder la sesion al cerrar el programa
        self.alive = False

    def elapsed(self):
        return 0 if self.session_start is None else int(time.time() - self.session_start)

    def kills_per_hour(self):
        s = self.elapsed()
        return 0.0 if (s < 5 or self.kills == 0) else self.kills * 3600.0 / s

    def _c(self, key, default):
        return self.cfg.get(key, default)

    # ======================= utilidades =======================
    def _build_sweep(self, region_key="sweep_region", cols_key="sweep_cols",
                     rows_key="sweep_rows",
                     default=(0.27083, 0.27453, 0.72917, 0.78989),
                     dcols=7, drows=5):
        reg = v.R(self.cfg, region_key, "corner", list(default))
        cols = max(2, self._c(cols_key, dcols))
        rows = max(2, self._c(rows_key, drows))
        x0, y0, x1, y1 = reg
        pts = []
        for r in range(rows):
            ys = y0 + (y1 - y0) * r / (rows - 1)
            # serpentina: filas pares izq->der, impares der->izq (recorrido
            # continuo, sin saltos grandes -> el barrido humano no deja huecos).
            crange = range(cols) if r % 2 == 0 else range(cols - 1, -1, -1)
            for c in crange:
                xs = x0 + (x1 - x0) * c / (cols - 1)
                pts.append((int(xs), int(ys)))
        return pts

    def _read_coords(self):
        """Lee X,Y bajo el minimapa. Metodo robusto: limpia el texto blanco del
        pasto, matchea SOLO digitos (ignora punto/coma, que son diminutos y poco
        fiables), los agrupa por el hueco grande de la coma en X|Y, y como WoW
        muestra 1 decimal, valor = digitos/10. Devuelve (x,y) o None."""
        reg = v.R(self.cfg, "coords_region", "rect")
        if not reg or not self._digit_only:
            return None
        try:
            mask = v.coords_mask(v.grab(reg))
            ch = self._match_digits(mask)
            if not ch:
                return None
            groups = [[ch[0]]]
            gap = self._c("coords_gap", 11)
            for prev, cur in zip(ch, ch[1:]):
                if cur[0] - prev[0] > gap:
                    groups.append([cur])        # hueco grande = coma = pasa a Y
                else:
                    groups[-1].append(cur)
            if len(groups) < 2:
                return None
            xs = "".join(c[2] for c in groups[0])
            ys = "".join(c[2] for c in groups[1])
            if not xs or not ys:
                return None
            x = int(xs) / 10.0
            y = int(ys) / 10.0
            if not (0 <= x <= 100 and 0 <= y <= 100):
                return None
            return (round(x, 1), round(y, 1))
        except Exception:
            return None

    def _match_digits(self, mask, thr=0.70):
        """Devuelve [(x, w, label), ...] de digitos hallados, ordenados por x."""
        hits = []
        for lab, tpl in self._digit_only.items():
            th, tw = tpl.shape[:2]
            if mask.shape[0] < th or mask.shape[1] < tw:
                continue
            res = cv2.matchTemplate(mask, tpl, cv2.TM_CCOEFF_NORMED)
            ys, xs = np.where(res >= thr)
            for x, y in zip(xs, ys):
                hits.append((int(x), tw, lab, float(res[y, x])))
        hits.sort(key=lambda h: h[3], reverse=True)
        chosen = []
        for x, w, lab, sc in hits:
            if all(abs(x - cx) > max(w, cw) * 0.6 for cx, cw, _, _ in chosen):
                chosen.append((x, w, lab, sc))
        chosen.sort(key=lambda h: h[0])
        return [(c[0], c[1], c[2]) for c in chosen]

    def _read_target_level(self):
        reg = v.R(self.cfg, "target_level_region", "rect")
        if not reg or not self._level_tpls:
            return None
        try:
            val, _ = digit_ocr.read_number(v.grab(reg), self._level_tpls)
            return val if (val and 1 <= val <= 80) else None
        except Exception:
            return None

    def _log(self, event, extra=""):
        if not self._c("log_map", True):
            return
        try:
            with open(_MAPLOG, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')},{event},"
                        f"{self.coords},{extra}\n")
        except Exception:
            pass

    def _classify_point(self, x, y):
        """A partir de donde aparecio la espada: direccion y distancia aproximada."""
        reg = v.R(self.cfg, "sweep_region", "corner", [520, 300, 1400, 820])
        cx = (reg[0] + reg[2]) / 2.0
        self.last_mob_dir = ("izquierda" if x < cx - 120 else
                             "derecha" if x > cx + 120 else "centro")
        ry = (y - reg[1]) / max(1.0, (reg[3] - reg[1]))
        self.last_mob_dist = "lejos" if ry < 0.33 else ("cerca" if ry > 0.66 else "media")
        return cx

    # ======================= bucle principal =======================
    def _loop(self):
        while self.alive:
            if not self.active or not self.cfg:
                time.sleep(0.05)
                continue
            try:
                now = time.time()
                self.player_hp = v.player_health(self.cfg)
                self.danger = self.player_hp < self._c("flee_hp", 0.30)
                self.coords = self._read_coords()
                if self.start_coords is None and self.coords is not None:
                    self.start_coords = self.coords
                # Posicion real para el punto de la GUI (suave, no por reloj)
                if self.coords is not None and self.start_coords is not None:
                    dx = self.coords[0] - self.start_coords[0]
                    dy = self.coords[1] - self.start_coords[1]
                    radius = self._ring_radius()
                    self.pos_r = min(1.0, math.hypot(dx, dy) / max(1.0, radius))
                    if abs(dx) > 0.05 or abs(dy) > 0.05:
                        self.pos_angle = math.atan2(dy, dx)

                if not self._ensure_focus():
                    continue

                if self.player_hp < self._c("flee_hp", 0.30):
                    # NO usamos ESC (abriria el menu). El objetivo se suelta solo
                    # al alejarnos por rango mientras corremos.
                    self.phase = "CAMINAR"
                    self.msg = f"¡Vida baja ({self.player_hp*100:.0f}%)! No peleo, me retiro"
                    k.hold("w", self._c("walk_step", 0.6))
                    time.sleep(0.2)
                    self._prev_php = self.player_hp
                    continue

                if self.phase in ("ATACAR", "POSICIONAR"):
                    self._do_attack(now)
                else:
                    self._do_walk(now)

                self._prev_php = self.player_hp
                time.sleep(self._c("loop_delay", 0.12))
            except Exception as e:
                self.msg = f"Error: {e}"
                time.sleep(0.3)

    def _ensure_focus(self):
        if not self._c("keep_foreground", True):
            return True
        title = self._c("window_title", "World of Warcraft")
        if k.is_foreground(title):
            return True
        if "leveo" in (k.get_foreground_title() or "").lower():
            self.msg = "Ventana de LEVEO al frente (vuelve a WoW o pulsa Detener)"
            time.sleep(0.2)
            return False
        k.ensure_foreground(title)
        self.msg = "Trayendo WoW al frente..."
        time.sleep(0.12)
        return False

    # ----------------- barrido del cursor -----------------
    def _probe(self, points):
        """Pasea el cursor hacia 'points' A VELOCIDAD HUMANA y revisa la forma del
        cursor EN TODO EL TRAYECTO (no solo en los extremos): si en cualquier punto
        intermedio el cursor se vuelve ESPADA, hay un bicho AHI -> devuelve ese pixel
        (y luego un clic derecho inicia el combate si o si). Tambien capta nodos de
        recoger/despojar que crucemos. Antes solo mirabamos en la rejilla y los
        bichos entre punto y punto se escapaban."""
        if not self.cursor_ready:
            return None
        thr = self._c("cursor_threshold", 0.85)
        dwell = self._c("cursor_scan_dwell", 0.025)
        steppx = self._c("cursor_scan_step", 12)
        jit = self._c("cursor_scan_jitter", 0.6)
        self._probe_kind = None

        def probe():
            kind, _ = cursor.cursor_kind(thr)
            if kind in ("attack", "gather", "loot"):
                self._probe_kind = kind
                self.last_cursor = kind
                return True
            return False

        for (x, y) in points:
            if not self.active:
                return None
            hit = k.move_human_scan(x, y, probe, dwell=dwell, step_px=steppx, jitter=jit)
            if hit is None:
                continue
            kind = self._probe_kind
            if kind == "attack":
                return hit                       # ¡bicho! -> enganchar ahi
            if kind == "gather":
                self.nodes_seen += 1
                gm = self._c("gather_mineral", False)
                gh = self._c("gather_herb", False)
                tipo = "mina" if (gm and not gh) else ("hierba" if (gh and not gm) else "nodo")
                cx, cy = (self.coords or (None, None))
                self._log("nodo", "gather")
                datos.registrar_evento(tipo, self.current_map, cx, cy, "gather")
                if gm or gh:
                    self.msg = "Nodo (mina/hierba) -> recojo"
                    k.right_click(hit[0], hit[1])
                    time.sleep(self._c("gather_wait", 2.5))
                    return None
            elif kind == "loot":
                self.nodes_seen += 1
                self._log("despojo", "loot")
        return None

    def _scan_attackers(self, points):
        """Barre 'points' alrededor del personaje. Cuenta cuantos dan cursor
        ESPADA (= bichos) y devuelve (cuantos, punto_mas_cercano_al_centro).
        Asi sabemos si nos pegan 1, 2 o 3 y a cual ir primero (el mas cercano)."""
        if not self.cursor_ready:
            return 0, None
        thr = self._c("cursor_threshold", 0.90)
        settle = self._c("cursor_settle", 0.04)
        spd = self._c("cursor_speed", 4200.0)
        reg = v.R(self.cfg, "near_sweep_region", "corner", [820, 430, 1100, 740])
        cx = (reg[0] + reg[2]) / 2.0
        cy = (reg[1] + reg[3]) / 2.0
        hits = []
        for (x, y) in points:
            if not self.active:
                break
            k.move_human(x, y, speed=spd)
            time.sleep(settle)
            kind, _ = cursor.cursor_kind(thr)
            if kind == "attack":
                hits.append((x, y))
        if not hits:
            return 0, None
        best = min(hits, key=lambda p: (p[0] - cx) ** 2 + (p[1] - cy) ** 2)
        return len(hits), best

    # ----------------- FASE: CAMINAR -----------------
    # ----------------- AGENTE 1 · VISION CONCURRENTE -----------------
    def _sweep_worker(self):
        """Hilo de VISION del Agente 1: SOLO en fase CAMINAR pasea el cursor de
        forma continua (mientras el personaje camina en paralelo) y, al ver la
        ESPADA, CONGELA el cursor sobre el bicho y avisa (_scan_found). El hilo
        principal lo consume: frena en seco y da clic derecho JUSTO ahi. En
        combate este hilo NO mueve el cursor (se queda quieto)."""
        while self.alive:
            if (not self.active or self.phase != "CAMINAR"
                    or not self.cursor_ready or self._scan_found.is_set()):
                time.sleep(0.03)
                continue
            if not self._sweep_pts:
                self._sweep_pts = self._build_sweep()
            thr = self._c("cursor_threshold", 0.85)
            dwell = self._c("cursor_scan_dwell", 0.03)
            steppx = self._c("cursor_scan_step", 11)
            jit = self._c("cursor_scan_jitter", 0.5)
            pt = self._sweep_pts[self._sweep_i % len(self._sweep_pts)]
            self._sweep_i += 1
            self._probe_kind = None

            def cb():
                kind, _ = cursor.cursor_kind(thr)
                if kind in ("attack", "gather", "loot"):
                    self._probe_kind = kind
                    self.last_cursor = kind
                    return True
                return False

            try:
                hit = k.move_human_scan(pt[0], pt[1], cb,
                                        dwell=dwell, step_px=steppx, jitter=jit)
            except Exception:
                hit = None
            if (hit and self._probe_kind == "attack"
                    and self.phase == "CAMINAR" and self.active):
                self._scan_hit = hit
                self._scan_found.set()
                # CONGELAR el cursor aqui (sobre el bicho) hasta que el principal
                # lo consuma -> el clic derecho caera justo en el bicho.
                while (self._scan_found.is_set() and self.alive and self.active
                       and self.phase == "CAMINAR"):
                    time.sleep(0.02)

    def _walk_forward(self, max_secs):
        """Camina FLUIDO: mantiene W presionada y la suelta EN SECO en cuanto el
        hilo de vision detecta un bicho. Devuelve True si paramos por bicho."""
        k.key_down("w")
        t0 = time.time()
        found = False
        try:
            while self.active and (time.time() - t0) < max_secs:
                if self._scan_found.is_set():
                    found = True
                    break
                time.sleep(0.03)
        finally:
            k.key_up("w")
        return found

    def _do_walk(self, now):
        """AGENTE 1 (fluido): camina con el cursor barriendo EN PARALELO. En cuanto
        el hilo de vision ve la espada -> FRENA EN SECO y clic derecho JUSTO en el
        bicho (rapido, para que no se escape) -> pasa al Agente 2. Sin bicho, gira
        un poco para ir trazando el circulo."""
        self._ensure_walk_state()
        self.phase = "CAMINAR"
        if not self._sweep_pts:
            self._sweep_pts = self._build_sweep()

        # ¿deteccion pendiente del hilo de vision? frena en seco y engancha YA.
        if self._engage_if_detected(now):
            return

        # avanzar un tramo (el cursor va barriendo en paralelo). Si detecta a
        # mitad del avance, _walk_forward suelta W al instante.
        p0 = self._read_coords() or self.coords
        t_ini = time.time()
        self._walk_forward(self._c("walk_step", 2.0))
        dt = time.time() - t_ini
        if not self.active:
            return
        if self._engage_if_detected(now):
            return

        p1 = self._read_coords() or self.coords
        if p0 and p1:
            mvx, mvy = p1[0] - p0[0], p1[1] - p0[1]
            d = math.hypot(mvx, mvy)
            if d >= self._c("move_eps", 0.25):
                self._prev_heading = math.atan2(mvy, mvx)
                self._stroke_ema = (d if self._stroke_ema <= 0
                                    else 0.7 * self._stroke_ema + 0.3 * d)
            self.coords = p1
            # FOTO del avance: aprender cuanto cambian las coords por segundo.
            datos.registrar_movimiento(self.current_map, p0[0], p0[1],
                                       p1[0], p1[1], dt, "avanzar")

        # sin bicho: girar un poco para ir cerrando el circulo.
        self._walk_turn(now, p1)

    def _engage_if_detected(self, now):
        """Si el hilo de vision marco un bicho: clic derecho JUSTO ahi (el cursor
        ya esta congelado sobre el) y paso al Agente 2. Devuelve True si enganche."""
        if not self._scan_found.is_set():
            return False
        hit = self._scan_hit
        if self.danger:                    # vida baja: no engancho, sigo/retirada
            self._scan_found.clear()
            return False
        if hit:
            self._enter_attack(now, hit)   # da clic derecho y pasa a COMBATE
        self._scan_found.clear()           # libera el cursor del hilo de vision
        return hit is not None

    def _walk_turn(self, now, pos):
        """Gira un poco (Q/E) tras cada trazada para trazar el circulo del tamano
        del anillo elegido. El angulo por ciclo ~ trazada/Radio (asi el circulo
        sale del tamano R). Como ese angulo es chico, lo ACUMULO en un 'banco' y
        giro solo cuando junta lo suficiente (para que el giro sea ejecutable).
        Si nos alejamos mas que R del inicio, giro MAS para cerrar y volver."""
        rate = max(1.0, self._c("turn_deg_per_sec", 144.0))
        R = max(1.0, self._ring_radius())

        # angulo base para un circulo de radio R:  theta(rad) ~ trazada / R
        if self._stroke_ema > 0:
            base = math.degrees(self._stroke_ema / R)
        else:
            base = self._c("walk_turn_deg", 20.0)

        # leash: cuanto mas lejos del inicio que R, mas giro (cierra y vuelve).
        dist = 0.0
        if pos and self.start_coords:
            dist = math.hypot(self.start_coords[0] - pos[0],
                              self.start_coords[1] - pos[1])
            if dist > R:
                base += (dist - R) * self._c("turn_leash_gain", 6.0)

        # banco de giro: acumulo y ejecuto cuando llega al minimo ejecutable.
        self._turn_bank += base
        exec_min = self._c("walk_turn_exec_min", 10.0)
        turned = 0.0
        if self._turn_bank >= exec_min:
            turned = min(self._turn_bank, self._c("walk_turn_max", 90.0))
            secs = turned / rate
            if secs > 0.02:
                k.hold(self._turn_pos_key, secs)   # giro consistente = circulo
            self._turn_bank -= turned

        # vueltas por giro acumulado (360 grados) + alternar anillo.
        self._cum_turn += turned
        if self._cum_turn >= 360.0:
            self._cum_turn -= 360.0
            self.laps += 1
            self.ring = "externo" if self.ring == "interno" else "interno"
            self._log("vuelta", f"lap={self.laps} anillo={self.ring}")
        self.ring_pct = self._cum_turn / 360.0
        self.lap_pct = (0.0 if self.ring == "interno" else 0.5) + self.ring_pct / 2.0
        self.eta = 0.0
        self.ring_mode = "coord" if self.coords else "tiempo"
        self.msg = (f"Caminando · {self.ring} · {self.ring_pct*100:.0f}% · "
                    f"r={dist:.0f}/{R:.0f}")

    def _check_stuck(self, now, pos):
        """Si caminamos pero las coords no cambian -> obstaculo. Lo registra una
        vez (con debounce) para ir aprendiendo muros/montanas infranqueables."""
        if pos is None:
            return
        if self._stuck_ref is None or math.hypot(pos[0] - self._stuck_ref[0],
                                                 pos[1] - self._stuck_ref[1]) > 0.5:
            self._stuck_ref = pos
            self._stuck_since = now
            return
        atascado_s = now - self._stuck_since
        if atascado_s > self._c("stuck_secs", 3.0) and (now - self._last_obstacle) > 8.0:
            datos.registrar_evento("obstaculo", self.current_map, pos[0], pos[1],
                                   f"atascado {atascado_s:.0f}s")
            self._log("obstaculo", f"{atascado_s:.0f}s")
            self._last_obstacle = now
            # intenta despegarse girando y retrocediendo
            k.hold("right", self._c("unstuck_turn", 1.2))
            k.hold("s", self._c("walk_step", 0.6))
            self.msg = f"Obstaculo detectado en {pos} -> esquivo (anotado)"

    def _ring_radius(self):
        """Radio OBJETIVO (en coords) del anillo actual. ring_radius lo fija el
        selector de Tamano de anillo en la GUI (una opcion = tamano del minimapa).
        El anillo interno es la mitad del externo."""
        R = float(self._c("ring_radius", 24.0))
        return R * 0.5 if self.ring == "interno" else R

    def _ensure_walk_state(self):
        """Estado del navegador por waypoints (lazy init)."""
        if not hasattr(self, "_wp_list"):
            self._wp_list = []
            self._wp_i = 0
            self._wp_R = None
            self._prev_pos = None
            self._turn_pos_key = "e"   # GIRAR: e=derecha, q=izquierda (a/d son STRAFE)
            self._prev_heading = None
            self._cmd_sign = 0         # sentido del giro aplicado el tick anterior
            self._turn_miss = 0
            self._wp_t_last = 0.0
            self._wp_dt = 0.0          # media movil de segundos por waypoint (ETA)
            self._wp_visited = 0       # waypoints recorridos en la vuelta actual
            self._stroke_ema = 0.0     # media movil del tamano de trazada (coords)
            self._cum_turn = 0.0       # giro acumulado en la vuelta (para vueltas)
            self._turn_bank = 0.0      # banco de giro pendiente (para que sea ejecutable)

    def _build_waypoints(self, R, reset_index=True):
        """Puntos sobre el circulo de radio R (coords) alrededor del INICIO. El bot
        va de waypoint en waypoint -> traza un circulo de verdad, con trazadas
        largas, y SIEMPRE apunta a un punto que esta AL radio R (nunca se dispara
        recto hacia afuera sin fin). reset_index=True (primer trazado) arranca por el
        waypoint mas cercano; al cambiar de anillo lo dejamos en False para no
        reiniciar el recorrido y seguir la secuencia."""
        n = max(6, int(self._c("wp_count", 12)))
        sx, sy = self.start_coords
        self._wp_list = [(sx + R * math.cos(2 * math.pi * i / n),
                          sy + R * math.sin(2 * math.pi * i / n)) for i in range(n)]
        self._wp_R = R
        if reset_index:
            if self.coords:
                px, py = self.coords
                self._wp_i = min(range(n), key=lambda i: (self._wp_list[i][0] - px) ** 2
                                 + (self._wp_list[i][1] - py) ** 2)
            else:
                self._wp_i = 0
            self._wp_visited = 0
        else:
            self._wp_i %= n

    def _turn_neg_key(self):
        return "q" if self._turn_pos_key == "e" else "e"

    def _walk_move(self, now):
        """Navega un CIRCULO alrededor del inicio por WAYPOINTS, con RUMBO REAL
        medido del movimiento (coords). En cada paso: calcula el rumbo deseado al
        waypoint, gira lo justo (giro proporcional al error, auto-aprende que tecla
        gira en que sentido) y AVANZA una trazada larga. Asi nunca se dispara recto
        a radio 78: siempre apunta a un punto que esta AL radio del anillo, y al
        completar la vuelta regresa cerca del inicio. Sin coords: circulo por
        tiempo (aproximado)."""
        step = self._c("walk_step", 1.5)
        pos = self.coords
        self._check_stuck(now, pos)
        self._ensure_walk_state()

        if pos is None or self.start_coords is None:
            self.ring_mode = "time"
            k.hold("w", step)
            k.hold(self._turn_pos_key, self._c("orbit_turn", 0.18))
            self.msg = (f"Caminando · (sin coords: aproximado) · "
                        f"vuelta {self.laps+1}")
            return

        self.ring_mode = "coord"
        R = self._ring_radius()
        if self._wp_R != R or not self._wp_list:
            self._build_waypoints(R)

        # tolerancia de "llegada" al waypoint: proporcional al TAMANO DE TRAZADA
        # real (medido en vivo), con tope por fraccion del radio. Asi es fiel al
        # tamano del anillo (no corta esquinas) y sirve lo mismo para el anillo
        # grande que para el chico (minimapa).
        stroke_reach = self._c("wp_reach_strokes", 1.4) * self._stroke_ema
        wp_reach = max(self._c("wp_reach_min", 1.2),
                       min(stroke_reach if stroke_reach > 0 else 1e9,
                           R * self._c("wp_reach_frac", 0.30)))

        n = len(self._wp_list)
        tgt = self._wp_list[self._wp_i]
        if math.hypot(tgt[0] - pos[0], tgt[1] - pos[1]) <= wp_reach:
            # ETA: media movil de segundos por waypoint
            if self._wp_t_last:
                dt = max(0.05, now - self._wp_t_last)
                self._wp_dt = dt if self._wp_dt <= 0 else 0.7 * self._wp_dt + 0.3 * dt
            self._wp_t_last = now
            self._wp_i = (self._wp_i + 1) % n
            self._wp_visited += 1
            if self._wp_visited >= n:                # vuelta COMPLETA del anillo
                self._wp_visited = 0
                self.laps += 1
                self._log("vuelta", f"lap={self.laps} anillo={self.ring}")
                # alternar anillo interno <-> externo (por POSICION, no por tiempo)
                self.ring = "externo" if self.ring == "interno" else "interno"
                self._build_waypoints(self._ring_radius(), reset_index=False)
                n = len(self._wp_list)
            tgt = self._wp_list[self._wp_i]
        # progreso de la vuelta por waypoints recorridos
        ringp = self._wp_visited / n
        self.ring_pct = ringp
        self.lap_pct = (0.0 if self.ring == "interno" else 0.5) + ringp / 2.0
        wps_left = (n - self._wp_visited) + (n if self.ring == "interno" else 0)
        self.eta = wps_left * (self._wp_dt if self._wp_dt > 0 else 0.0)
        dist = math.hypot(pos[0] - self.start_coords[0], pos[1] - self.start_coords[1])

        # rumbo REAL a partir del movimiento desde el paso anterior
        heading = None
        if self._prev_pos is not None:
            mvx, mvy = pos[0] - self._prev_pos[0], pos[1] - self._prev_pos[1]
            mvd = math.hypot(mvx, mvy)
            if mvd >= self._c("move_eps", 0.25):
                heading = math.atan2(mvy, mvx)
                # media movil del tamano de trazada (para escalar wp_reach)
                self._stroke_ema = (mvd if self._stroke_ema <= 0
                                    else 0.7 * self._stroke_ema + 0.3 * mvd)
        self._prev_pos = pos

        # APRENDER que tecla gira en que sentido: comparo el giro REAL del rumbo con
        # el que esperaba del giro que apliqué el tick anterior. Si va al reves 2
        # veces seguidas, invierto la tecla (robusto, sin calibrar a mano).
        if heading is not None and self._prev_heading is not None and self._cmd_sign:
            dh = math.atan2(math.sin(heading - self._prev_heading),
                            math.cos(heading - self._prev_heading))
            if abs(dh) > 0.12:
                observed = 1 if dh > 0 else -1
                if observed != self._cmd_sign:
                    self._turn_miss += 1
                    if self._turn_miss >= 2:
                        self._turn_pos_key = self._turn_neg_key()
                        self._turn_miss = 0
                else:
                    self._turn_miss = 0
        if heading is not None:
            self._prev_heading = heading

        if heading is None:
            # aun no sabemos el rumbo: avanza para generar movimiento y medirlo
            self._cmd_sign = 0
            k.hold("w", step)
            self.msg = (f"Caminando · wp {self._wp_i+1}/{len(self._wp_list)} · "
                        f"radio {dist:.0f}/{R:.0f} · vuelta {self.laps+1}")
            return

        desired = math.atan2(tgt[1] - pos[1], tgt[0] - pos[0])
        err = math.atan2(math.sin(desired - heading), math.cos(desired - heading))
        aerr = abs(err)

        # gira hacia el waypoint, luego AVANZA (trazada larga). Si tenemos la tasa
        # calibrada (grados/seg), giramos los GRADOS EXACTOS; si no, proporcional.
        if aerr > self._c("turn_deadband", 0.15):
            rate = float(self._c("turn_deg_per_sec", 0.0))
            if rate > 1.0:
                turn_dur = min(self._c("turn_max", 0.7), math.degrees(aerr) / rate)
            else:
                turn_dur = min(self._c("turn_max", 0.7),
                               aerr / math.pi * self._c("turn_gain", 0.9) + 0.02)
            key = self._turn_pos_key if err > 0 else self._turn_neg_key()
            k.hold(key, turn_dur)
            self._cmd_sign = 1 if key == self._turn_pos_key else -1
        else:
            self._cmd_sign = 0
        k.hold("w", step)
        self.msg = (f"Caminando · wp {self._wp_i+1}/{len(self._wp_list)} · "
                    f"radio {dist:.0f}/{R:.0f} · {self.lap_pct*100:.0f}% · "
                    f"vuelta {self.laps+1}")

    # ======================= AGENTE 2 · COMBATE =======================
    # Traspaso DURO: en cuanto el Agente 1 da clic derecho, el control pasa aqui
    # y NO se vuelve a caminar hasta que el bicho muere (0% vida) y se despoja, o
    # hasta confirmar que el clic no engancho a nadie.
    def _enter_attack(self, now, pt):
        """Agente 1 -> Agente 2. Clic derecho en el bicho (el juego nos lleva y
        encara) y entramos en COMBATE. Aqui NO caminamos."""
        x, y = pt
        self._engage_pt = pt
        cx = self._classify_point(x, y)
        if self._c("center_camera_on_engage", False):
            k.turn(int((x - cx) * self._c("camera_turn_factor", 0.5)),
                   anchor=tuple(v.R(self.cfg, "turn_anchor", "point", [960, 500])))
        k.right_click(x, y)
        self.phase = "POSICIONAR"      # Agente 2, sub-fase acercando/posicionando
        self._acquired = False         # ¿ya seleccionamos el bicho?
        self._seen_alive = False       # ¿lo hemos visto vivo con vida>0 alguna vez?
        self._back_tries = 0           # intentos de reenganche por la espalda
        self._positioned = False
        self._engage_start = now
        self._last_hp = 0.0
        self._ab_last = {}
        self._last_turn = 0.0
        self.target_hp = 0.0
        self.target_level = None
        self._log("bicho", f"dir={self.last_mob_dir},dist={self.last_mob_dist}")
        self.msg = "Agente 2: clic derecho -> me acerco y selecciono el bicho"
        time.sleep(self._c("engage_wait", 0.6))

    def _fire_abilities(self, now):
        """Pulsa las teclas 1-9 respetando el cooldown que puso el usuario."""
        abil = self._c("abilities", {"1": 1.5})
        used = []
        for key in "123456789":
            secs = float(abil.get(key, 0) or 0)
            if secs <= 0:
                continue
            if (now - self._ab_last.get(key, 0.0)) >= secs:
                k.tap(key)
                self._ab_last[key] = now
                used.append(key)
                time.sleep(0.03)
        return used

    def _confirm_dead(self):
        """Muerte PRECISA: re-lee la vida del objetivo varias veces; solo es
        muerte si queda ~0% (o sin marco) en TODAS las lecturas (evita parpadeos)."""
        thr = self._c("dead_threshold", 0.06)
        for _ in range(int(self._c("dead_confirm_reads", 3))):
            time.sleep(self._c("dead_confirm_gap", 0.12))
            if not self.active:
                return False
            if v.target_health(self.cfg) > thr:
                return False
            if v.in_combat(self.cfg) is True:   # volvio/sigue el combate -> no muerto
                return False
        return True

    def _back_to_walk(self, msg):
        """Devuelve el control al Agente 1 (caminar)."""
        self._scan_found.clear()       # descarta cualquier deteccion vieja
        self.phase = "CAMINAR"
        self._acquired = False
        self._seen_alive = False
        self._positioned = False
        self.target_hp = 0.0
        self.msg = msg

    def _turn_degrees(self, deg, key=None):
        """Gira 'deg' grados EXACTOS con la tasa calibrada (turn_deg_per_sec)."""
        rate = max(1.0, self._c("turn_deg_per_sec", 144.0))
        key = key or getattr(self, "_turn_pos_key", "e")
        k.hold(key, max(0.0, float(deg) / rate))

    def _scan_region_for_mob(self, region_key, default_reg, cols=5, rows=3):
        """Barre una zona (frente o espalda) buscando la ESPADA. Punto o None."""
        if not self.cursor_ready:
            return None
        pts = self._build_sweep(region_key, region_key + "_cols",
                                region_key + "_rows", default_reg, cols, rows)
        return self._probe(pts)

    def _in_combat(self):
        """¿Seguimos en combate? Prioriza el indicador calibrado (espadas del
        marco); si no esta calibrado, respaldo: nos pegan de espaldas (texto rojo)
        = hay un bicho vivo. Devuelve True/False."""
        inc = v.in_combat(self.cfg)
        if inc is not None:
            return inc
        return bool(v.facing_error(self.cfg))

    def _back_maneuver(self, now):
        """ESPALDA (idea del usuario): perdimos el objetivo de frente pero seguimos
        en combate. Miro si hay bicho ADELANTE -> lo engancho. Si NO hay nadie
        adelante, el que me pega esta detras: camino unos segundos (el bicho queda
        a mi espalda), giro 180 EXACTO y reengancho de frente."""
        self.phase = "POSICIONAR"
        front = self._scan_region_for_mob("front_region",
                                          (0.30, 0.34, 0.70, 0.55), 5, 2)
        if front:
            self.msg = "Agente 2: bicho adelante -> lo engancho"
            self._enter_attack(now, front)
            return
        self.msg = "Agente 2: me pegan por la espalda -> avanzo, giro 180 y encaro"
        k.hold("w", self._c("back_sep_secs", 3.0))
        if not self.active:
            return
        self._turn_degrees(180.0)
        time.sleep(self._c("engage_wait", 0.6))
        hit = self._scan_region_for_mob("front_region",
                                        (0.30, 0.34, 0.70, 0.55), 5, 2)
        if hit:
            self._enter_attack(now, hit)
        else:
            self._engage_start = now   # reinicia el reloj para el siguiente intento

    def _do_attack(self, now):
        """AGENTE 2. (A) Se acerca y FIJA el objetivo. (B) Con objetivo: si esta a
        la espalda GIRA de frente; de frente, ATACA. (C) Sin objetivo: si SEGUIMOS
        EN COMBATE (espadas del marco / nos pegan de espaldas) el bicho NO ha
        muerto -> maniobra de espalda (180) y reengancho; solo cuando salimos de
        combate y la vida es 0 -> muerte, despojo y vuelvo al Agente 1. Nunca
        camina en circulo aqui y no da por muerto sin haberlo visto vivo."""
        hp = v.target_health(self.cfg)
        has = hp > self._c("dead_threshold", 0.06)
        facing_bad = v.facing_error(self.cfg)
        inc = v.in_combat(self.cfg)                 # True / False / None
        elapsed = now - self._engage_start
        directo = bool(self._c("attack_immediately", False))
        still_combat = inc if inc is not None else facing_bad

        # ---------- (A) ADQUIRIR: el juego nos lleva al bicho tras el clic ----------
        if not self._acquired:
            self.phase = "POSICIONAR"
            if directo:
                self._fire_abilities(now)
            if has:
                self._acquired = True
                self._seen_alive = True
                self._back_tries = 0
                self.target_hp = hp
                self._last_hp = hp
                self.msg = "Agente 2: objetivo FIJADO"
            elif elapsed > self._c("acquire_timeout", 6.0):
                if still_combat:                    # seguimos en combate: no abandono
                    self._back_tries = getattr(self, "_back_tries", 0) + 1
                    if self._back_tries <= self._c("max_back_tries", 3):
                        self._seen_alive = True
                        self._back_maneuver(now)
                    else:
                        self._back_to_walk("Agente 2: no logro reenganchar -> camino")
                else:
                    self._back_to_walk("Agente 2: no enganche a nadie -> camino")
            else:
                self.msg = "Agente 2: acercandome y seleccionando el bicho..."
            return

        # ---------- (B) CON OBJETIVO VIVO: posicionar de frente y atacar ----------
        if has:
            self._seen_alive = True
            self._back_tries = 0
            self.target_hp = hp
            self._last_hp = hp
            if self.target_level is None:
                self.target_level = self._read_target_level()
            if facing_bad and (now - self._last_turn) > self._c("turn_cooldown", 0.8):
                k.turn(self._c("face_px", 260),
                       anchor=tuple(v.R(self.cfg, "turn_anchor", "point", [960, 500])))
                self._last_turn = now
                self.phase = "POSICIONAR"
                self.msg = f"Agente 2: bicho a mi espalda, giro de frente ({hp*100:.0f}%)"
                return
            self.phase = "ATACAR"
            used = self._fire_abilities(now) if (directo or not facing_bad) else []
            lvl = f" niv{self.target_level}" if self.target_level else ""
            extra = f" · teclas {'+'.join(used)}" if used else ""
            self.msg = f"Agente 2: atacando de frente{lvl} ({hp*100:.0f}%){extra}"
            if elapsed > self._c("giveup_timeout", 25.0):
                self._back_to_walk("Agente 2: no pude matarlo a tiempo -> camino")
            return

        # ---------- (C) SIN OBJETIVO: ¿seguimos en combate? ----------
        if self._seen_alive and still_combat:
            # el bicho SIGUE VIVO (probablemente a la espalda). NO caminamos en
            # circulo: maniobra de espalda para reencararlo.
            self._back_tries = getattr(self, "_back_tries", 0) + 1
            if self._back_tries <= self._c("max_back_tries", 3):
                self._back_maneuver(now)
            else:
                self._back_to_walk("Agente 2: no logro reenganchar -> camino")
            return

        # fuera de combate + lo vimos vivo -> confirmamos MUERTE (0%)
        if self._seen_alive and self._confirm_dead():
            with self.lock:
                self.kills += 1
                self.session_kills += 1
            self._log("kill", f"n={self.kills}")
            cx, cy = (self.coords or (None, None))
            lvl = f"niv{self.target_level}" if self.target_level else ""
            datos.registrar_evento("bicho", self.current_map, cx, cy, lvl)
            self.msg = "Agente 2: ¡bicho MUERTO (0%)! despojando..."
            self._loot(now)
            self._back_to_walk("Despojado -> vuelvo al Agente 1 (caminar)")
            return

        if elapsed > self._c("giveup_timeout", 25.0):
            self._back_to_walk("Agente 2: perdi el objetivo -> camino")

    def _loot(self, now):
        """Despoja: BUSCA la bolsa de botin (cursor-loot) alrededor del cadaver y
        hace clic derecho JUSTO encima (auto-loot). Si no la encuentra, cae al clic
        donde enganchamos. Espera y sigue; la ventana de despojo se cierra sola al
        alejarnos. NO usa ESC (abriria el menu de WoW)."""
        if not self._c("loot_enabled", True):
            return
        cx, cy = self._engage_pt or v.R(self.cfg, "loot_point", "point", [960, 560])
        cx, cy = int(cx), int(cy)
        thr = self._c("cursor_threshold", 0.82)
        rad = int(self._c("loot_search_radius", 80))
        step = int(self._c("loot_search_step", 10))
        dwell = self._c("loot_search_dwell", 0.04)
        found = None
        # rejilla en espiral desde el centro hacia afuera (el cadaver suele estar
        # muy cerca de donde murio el bicho): asi lo encontramos antes.
        offs = sorted(
            [(dx, dy) for dy in range(-rad, rad + 1, step)
                      for dx in range(-rad, rad + 1, step)],
            key=lambda o: o[0] * o[0] + o[1] * o[1])
        for (dx, dy) in offs:
            if not self.active:
                return
            x, y = cx + dx, cy + dy
            try:
                k.move_to(x, y)
            except Exception:
                continue
            time.sleep(dwell)
            kind, _ = cursor.cursor_kind(thr)
            if kind == "loot":
                found = (x, y)
                break
        target = found or (cx, cy)
        self.last_cursor = "loot" if found else self.last_cursor
        try:
            k.right_click(int(target[0]), int(target[1]))
        except Exception:
            pass
        time.sleep(self._c("loot_wait", 1.5))
