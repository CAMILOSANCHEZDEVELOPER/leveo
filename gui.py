# -*- coding: utf-8 -*-
"""
gui.py  ---  Interfaz de LEVEO v3.0 (diseño simple: Caminar / Atacar)
=====================================================================
Muestra:
  - FASE actual (CAMINAR / ATACAR), siempre visible.
  - Un CIRCULO con dos anillos (interno/externo) y un punto que indica por donde
    vamos; letrero del anillo actual y % completado de la vuelta.
  - Coordenadas iniciales y actuales (OCR bajo el minimapa, si esta calibrado).
  - Vueltas dadas, % de vuelta, tiempo que falta (ETA), bichos muertos, kills/h.
  - Cooldown configurable por tecla 1..9 (segundos; 0 = no usar).
  - Iniciar / Detener / Reiniciar / Cerrar (la X tambien cierra).

Ejecutar:  py -3.12 gui.py
"""

import os
import json
import math
import unicodedata
import datetime as dt
import tkinter as tk
from tkinter import ttk


def _norm(s):
    """Minusculas y SIN tildes, para buscar mapas sin que importen acentos/mayus."""
    s = unicodedata.normalize("NFKD", str(s))
    return "".join(c for c in s if not unicodedata.combining(c)).lower().strip()

import engine as eng
import paneles
try:
    import input_dx as _kdx
except Exception:
    _kdx = None
try:
    import cursor as _cur
except Exception:
    _cur = None


def cursor_has_gather():
    """True si ya existe plantilla del cursor de recoger (mina/hierba)."""
    if _cur is None:
        return False
    try:
        _cur.load_templates()
        return _cur._tpls.get("gather") is not None
    except Exception:
        return False


VERSION = "v5.2"


def cargar_zonas():
    """Nombres de zona desde zonas.json (para el selector de mapa actual)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zonas.json")
    nombres = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for cont in data.get("continentes", {}).values():
            for z in cont.get("zonas", []):
                n = z.get("nombre")
                if n:
                    nombres.append(n)
    except Exception:
        pass
    return nombres or ["Mulgore", "Durotar", "Desconocido"]


def cargar_zonas_cont():
    """Dict {continente: [mapas]} desde zonas.json (para filtrar por continente)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zonas.json")
    out = {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for cont_name, cont in data.get("continentes", {}).items():
            names = [z.get("nombre") for z in cont.get("zonas", []) if z.get("nombre")]
            if names:
                out[cont_name] = names
    except Exception:
        pass
    return out or {"Kalimdor": ["Mulgore", "Durotar"]}

try:
    import vision as v
    _CFG_OK = os.path.exists(v._CONFIG_PATH)
except Exception:
    _CFG_OK = False
    v = None

# ----- Paleta -----
BG = "#1b1d23"; CARD = "#262a33"; PANEL = "#2f3440"
ACCENT = "#e4b04a"; GREEN = "#4caf50"; RED = "#e05a4a"; BLUE = "#5aa6e0"
TXT = "#e8e8ea"; SUB = "#9aa0aa"; RING_OFF = "#3b414d"


class App:
    def __init__(self, root):
        self.root = root
        root.title(f"LEVEO {VERSION} — Cuervo 49")
        root.configure(bg=BG)
        # IMPORTANTE: la ventana NO debe tapar las zonas que el bot LEE de WoW
        # (marco del personaje/objetivo arriba-izquierda y=40..100, coords arriba-
        # derecha, barrido del centro). Por eso arranca BAJO los marcos (y=108) y
        # a la izquierda del barrido (x<500). Si la mueves, respétalo o el bot
        # leera los pixeles de esta ventana en vez del juego (vida/objetivo falsos).
        root.geometry("352x930+8+108")
        root.resizable(False, False)
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass

        cfg = None
        if _CFG_OK:
            try:
                cfg = v.load_config()
            except Exception:
                cfg = None
        self.engine = eng.BotEngine(cfg)

        self._build()
        self._poll()

    # ---------------- UI ----------------
    def _build(self):
        tk.Label(self.root, text=f"⚔ LEVEO {VERSION}", bg=BG, fg=ACCENT,
                 font=("Segoe UI", 15, "bold")).pack(pady=(6, 0))

        # ===== FASE =====
        fp = tk.Frame(self.root, bg=PANEL); fp.pack(fill="x", padx=12, pady=(6, 4))
        tk.Label(fp, text="FASE", bg=PANEL, fg=SUB,
                 font=("Segoe UI", 8, "bold")).pack(pady=(6, 0))
        self.phase_var = tk.StringVar(value="EN PAUSA")
        self.phase_lbl = tk.Label(fp, textvariable=self.phase_var, bg=PANEL, fg=SUB,
                                  font=("Segoe UI", 17, "bold"))
        self.phase_lbl.pack()
        self.msg_var = tk.StringVar(value="En pausa")
        tk.Label(fp, textvariable=self.msg_var, bg=PANEL, fg=TXT,
                 font=("Segoe UI", 8), wraplength=320, justify="center",
                 height=2).pack(pady=(0, 6))

        # ===== CIRCULO / ANILLOS =====
        self.canvas = tk.Canvas(self.root, width=180, height=96, bg=BG,
                                highlightthickness=0)
        self.canvas.pack(pady=(0, 0))
        self.ring_var = tk.StringVar(value="Anillo —")
        tk.Label(self.root, textvariable=self.ring_var, bg=BG, fg=ACCENT,
                 font=("Segoe UI", 11, "bold")).pack()
        # Tamano del anillo (distancia del circuito desde el punto de inicio).
        # Una opcion = el circulo que abarca el MINIMAPA al activar el agente.
        rs = tk.Frame(self.root, bg=BG); rs.pack(pady=(1, 2))
        tk.Label(rs, text="Anillo:", bg=BG, fg=SUB,
                 font=("Segoe UI", 9)).pack(side="left", padx=(0, 3))
        self.ring_size_var = tk.StringVar(value="Media (×2)")
        rsc = ttk.Combobox(rs, textvariable=self.ring_size_var, state="readonly",
                           width=10, font=("Segoe UI", 9),
                           values=["Corta (×1)", "Media (×2)", "Larga (×3)",
                                   "Minimapa"])
        rsc.pack(side="left")
        rsc.bind("<<ComboboxSelected>>", lambda _e: self._apply_ring_size())
        tk.Label(rs, text="  Modo:", bg=BG, fg=SUB,
                 font=("Segoe UI", 9)).pack(side="left", padx=(0, 3))
        prof0 = str((getattr(self.engine, "cfg", None) or {}).get("agent_profile", "1"))
        self.profile_var = tk.StringVar(
            value="2 directo" if prof0 == "2" else "1 preciso")
        pfc = ttk.Combobox(rs, textvariable=self.profile_var, state="readonly",
                           width=10, font=("Segoe UI", 9),
                           values=["1 preciso", "2 directo"])
        pfc.pack(side="left")
        pfc.bind("<<ComboboxSelected>>", lambda _e: self._apply_profile())

        # ===== Coordenadas + vuelta =====
        info = tk.Frame(self.root, bg=CARD); info.pack(fill="x", padx=12, pady=6)
        self.coord_var = tk.StringVar(value="Coords: —    Inicio: —")
        tk.Label(info, textvariable=self.coord_var, bg=CARD, fg=TXT,
                 font=("Segoe UI", 9)).pack(pady=(6, 0))
        self.lap_var = tk.StringVar(value="Vueltas: 0   ·   Vuelta: 0%   ·   Faltan: —")
        tk.Label(info, textvariable=self.lap_var, bg=CARD, fg=SUB,
                 font=("Segoe UI", 9)).pack()
        self.extra_var = tk.StringVar(value="Último bicho: —   ·   Nodos: 0")
        tk.Label(info, textvariable=self.extra_var, bg=CARD, fg=SUB,
                 font=("Segoe UI", 9)).pack(pady=(0, 2))
        # ===== Mapa actual: filtro por continente + buscador en vivo + lista =====
        self._zonas_cont = cargar_zonas_cont()
        msel = tk.Frame(info, bg=CARD); msel.pack(pady=(0, 6), fill="x", padx=8)
        r1 = tk.Frame(msel, bg=CARD); r1.pack(fill="x")
        tk.Label(r1, text="Continente:", bg=CARD, fg=SUB,
                 font=("Segoe UI", 9)).pack(side="left")
        self.cont_var = tk.StringVar(value="Todos")
        cont_vals = ["Todos"] + list(self._zonas_cont.keys())
        cc = ttk.Combobox(r1, textvariable=self.cont_var, values=cont_vals,
                          width=16, state="readonly", font=("Segoe UI", 8))
        cc.pack(side="left", padx=(4, 6))
        cc.bind("<<ComboboxSelected>>", lambda _e: self._rebuild_maps())
        tk.Label(r1, text="Buscar:", bg=CARD, fg=SUB,
                 font=("Segoe UI", 9)).pack(side="left")
        self.map_search = tk.StringVar()
        se = tk.Entry(r1, textvariable=self.map_search, width=9, font=("Segoe UI", 9))
        se.pack(side="left", padx=(4, 0))
        self.map_search.trace_add("write", lambda *_a: self._rebuild_maps())
        r2 = tk.Frame(msel, bg=CARD); r2.pack(fill="x", pady=(3, 0))
        tk.Label(r2, text="Mapa actual:", bg=CARD, fg=SUB,
                 font=("Segoe UI", 9)).pack(side="left", padx=(0, 4))
        cur_map = getattr(self.engine, "current_map", "Mulgore")
        self.map_var = tk.StringVar(value=cur_map)
        self.map_combo = ttk.Combobox(r2, textvariable=self.map_var,
                                      width=24, font=("Segoe UI", 9))
        self.map_combo.pack(side="left")
        self.map_combo.bind("<<ComboboxSelected>>",
                            lambda _e: self.engine.set_map(self.map_var.get()))
        self.map_combo.bind("<Return>",
                            lambda _e: self.engine.set_map(self.map_var.get()))
        self._rebuild_maps()

        # ===== Metricas =====
        card = tk.Frame(self.root, bg=CARD); card.pack(fill="x", padx=12)
        self.kills_var = tk.StringVar(value="0")
        tk.Label(card, text="BICHOS MUERTOS", bg=CARD, fg=SUB,
                 font=("Segoe UI", 8, "bold")).pack(pady=(6, 0))
        tk.Label(card, textvariable=self.kills_var, bg=CARD, fg=ACCENT,
                 font=("Segoe UI", 26, "bold")).pack()
        self.kph_var = tk.StringVar(value="0.0 bichos/hora")
        tk.Label(card, textvariable=self.kph_var, bg=CARD, fg=SUB,
                 font=("Segoe UI", 9)).pack()
        self.hp_var = tk.StringVar(value="Mi vida: —    Objetivo: —")
        self.hp_lbl = tk.Label(card, textvariable=self.hp_var, bg=CARD, fg=SUB,
                               font=("Segoe UI", 9, "bold"))
        self.hp_lbl.pack()
        self.time_var = tk.StringVar(value="Activo: 00:00:00")
        tk.Label(card, textvariable=self.time_var, bg=CARD, fg=SUB,
                 font=("Segoe UI", 9)).pack(pady=(0, 6))

        # ===== Cooldown por tecla =====
        ab = tk.LabelFrame(self.root, text=" Segundos entre cada tecla (0 = no usar) ",
                           bg=BG, fg=SUB, font=("Segoe UI", 8, "bold"), bd=1)
        ab.pack(fill="x", padx=12, pady=(6, 2))
        self.ab_entries = {}
        cur_ab = {}
        if getattr(self.engine, "cfg", None):
            cur_ab = self.engine.cfg.get("abilities", {}) or {}
        grid = tk.Frame(ab, bg=BG); grid.pack(pady=4)
        for i, key in enumerate("123456789"):
            col = i % 3; row = i // 3
            cell = tk.Frame(grid, bg=BG)
            cell.grid(row=row, column=col, padx=4, pady=2)
            tk.Label(cell, text=f"Tecla {key}", bg=BG, fg=TXT,
                     font=("Segoe UI", 8)).pack(side="left")
            e = tk.Entry(cell, width=4, justify="center", font=("Segoe UI", 9))
            e.insert(0, str(cur_ab.get(key, 0)))
            e.pack(side="left", padx=(3, 0))
            self.ab_entries[key] = e
        tk.Button(ab, text="Aplicar teclas", command=self._apply_abilities, bg=CARD,
                  fg=TXT, relief="flat", font=("Segoe UI", 8, "bold")).pack(pady=(0, 5))

        # ===== Recolección (despojar / mina / hierba) =====
        cf = getattr(self.engine, "cfg", None) or {}
        col = tk.LabelFrame(self.root, text=" Recolección ", bg=BG, fg=SUB,
                            font=("Segoe UI", 8, "bold"), bd=1)
        col.pack(fill="x", padx=12, pady=(2, 2))
        self.var_loot = tk.BooleanVar(value=bool(cf.get("loot_enabled", True)))
        self.var_min = tk.BooleanVar(value=bool(cf.get("gather_mineral", False)))
        self.var_herb = tk.BooleanVar(value=bool(cf.get("gather_herb", False)))
        row = tk.Frame(col, bg=BG); row.pack(pady=4)
        ck = dict(bg=BG, fg=TXT, selectcolor=PANEL, activebackground=BG,
                  activeforeground=TXT, font=("Segoe UI", 9), command=self._apply_gather)
        tk.Checkbutton(row, text="Despojar", variable=self.var_loot, **ck).grid(row=0, column=0, sticky="w", padx=4)
        self.ck_min = tk.Checkbutton(row, text="Recoger mina", variable=self.var_min, **ck)
        self.ck_min.grid(row=1, column=0, sticky="w", padx=4)
        self.ck_herb = tk.Checkbutton(row, text="Recoger hierba", variable=self.var_herb, **ck)
        self.ck_herb.grid(row=2, column=0, sticky="w", padx=4)
        self.gather_note = tk.Label(col, text="", bg=BG, fg=SUB,
                                    font=("Segoe UI", 7), wraplength=320, justify="left")
        self.gather_note.pack(pady=(0, 4))
        # Mina/hierba usan el cursor de engranaje: inactivos hasta calibrarlo.
        if not cursor_has_gather():
            for w in (self.ck_min, self.ck_herb):
                w.config(state="disabled")
            self.gather_note.config(
                text="Mina/hierba: cuando veas una, avísame y calibramos el cursor de "
                     "recoger; ahí se activan estos checks. Despojar ya funciona.")

        # ===== Botones =====
        btns = tk.Frame(self.root, bg=BG); btns.pack(pady=4)
        self.btn_start = tk.Button(btns, text="▶ Iniciar", width=8, bg=GREEN,
                                   fg="white", relief="flat",
                                   font=("Segoe UI", 10, "bold"), command=self._start)
        self.btn_start.grid(row=0, column=0, padx=3)
        tk.Button(btns, text="⏸ Detener", width=8, bg=RED, fg="white", relief="flat",
                  font=("Segoe UI", 10, "bold"), command=self._stop).grid(row=0, column=1, padx=3)
        tk.Button(btns, text="⟲ Reiniciar", width=8, bg=CARD, fg=TXT, relief="flat",
                  font=("Segoe UI", 10, "bold"), command=self._reset).grid(row=0, column=2, padx=3)

        # ===== Datos (Histórico / Mapa / Calibrar) =====
        data = tk.Frame(self.root, bg=BG); data.pack(pady=(4, 0))
        tk.Button(data, text="📜 Hist.", width=8, bg=BLUE, fg="white",
                  relief="flat", font=("Segoe UI", 9, "bold"),
                  command=self._abrir_historico).grid(row=0, column=0, padx=2)
        tk.Button(data, text="🗺 Mapa", width=8, bg=BLUE, fg="white",
                  relief="flat", font=("Segoe UI", 9, "bold"),
                  command=self._abrir_nodos).grid(row=0, column=1, padx=2)
        tk.Button(data, text="🧭 Calibrar", width=9, bg="#2a4a5a", fg="white",
                  relief="flat", font=("Segoe UI", 9, "bold"),
                  command=self._abrir_calibracion).grid(row=0, column=2, padx=2)

        tk.Button(self.root, text="✕ Cerrar programa", bg="#3a2020", fg=TXT,
                  relief="flat", font=("Segoe UI", 9, "bold"),
                  activebackground=RED, activeforeground="white",
                  command=self.on_close).pack(pady=(6, 0))

        tk.Label(self.root, text=f"Desarrollado por Cuervo 49  ;)   ·   LEVEO {VERSION}",
                 bg=BG, fg=ACCENT, font=("Segoe UI", 9, "italic")).pack(side="bottom", pady=4)

        if not _CFG_OK:
            self.msg_var.set("⚠ Sin calibrar — corre calibrar.py")
            self.btn_start.config(state="disabled")
        if not getattr(self.engine, "cursor_ready", False):
            self.ring_var.set("⚠ Falta calibrar el cursor-espada (calibrar.py)")

    # ---------------- acciones ----------------
    def _apply_abilities(self):
        abil = {}
        for key, e in self.ab_entries.items():
            try:
                secs = float(e.get().strip().replace(",", "."))
            except ValueError:
                secs = 0.0
            abil[key] = max(0.0, secs)
        if getattr(self.engine, "cfg", None) is not None:
            self.engine.cfg["abilities"] = abil
        self.msg_var.set("Teclas actualizadas: " +
                         ", ".join(f"{k}={v}s" for k, v in abil.items() if v > 0) or
                         "ninguna activa")

    def _apply_gather(self):
        if getattr(self.engine, "cfg", None) is not None:
            self.engine.cfg["loot_enabled"] = bool(self.var_loot.get())
            self.engine.cfg["gather_mineral"] = bool(self.var_min.get())
            self.engine.cfg["gather_herb"] = bool(self.var_herb.get())

    def _fentry(self, entry, default):
        """Lee un float de un Entry (coma o punto); si falla, devuelve default."""
        try:
            return max(0.0, float(entry.get().strip().replace(",", ".")))
        except (ValueError, AttributeError):
            return default

    def _apply_cal_rate(self):
        """Fija la tasa de giro (°/seg) en memoria Y la guarda en config.json para
        que el navegador gire los grados exactos tambien tras reiniciar."""
        rate = self._fentry(self.cal_rate, 180.0)
        if rate < 1.0:
            rate = 1.0
        if getattr(self.engine, "cfg", None) is not None:
            self.engine.cfg["turn_deg_per_sec"] = rate
        try:
            path = v._CONFIG_PATH
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            data["turn_deg_per_sec"] = rate
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            self.msg_var.set(f"Giro calibrado: {rate:.0f}°/seg (guardado)")
        except Exception as e:
            self.msg_var.set(f"Giro {rate:.0f}°/seg (en memoria; no guardó: {e})")

    def _abrir_calibracion(self):
        """Ventana aparte para calibrar el GIRO y el AVANCE. Clic -> el personaje
        gira/avanza esos segundos; el usuario observa y ajusta °/seg."""
        if getattr(self, "_cal_win", None) is not None:
            try:
                self._cal_win.lift(); return
            except Exception:
                pass
        cf = getattr(self.engine, "cfg", None) or {}
        w = tk.Toplevel(self.root); self._cal_win = w
        w.title("Calibración de movimiento")
        w.configure(bg=BG); w.geometry("420x520")
        w.protocol("WM_DELETE_WINDOW",
                   lambda: (setattr(self, "_cal_win", None), w.destroy()))
        cbtn = dict(bg=CARD, fg=TXT, relief="flat", font=("Segoe UI", 9, "bold"),
                    activebackground=BLUE, activeforeground="white", padx=3, pady=2)
        sbtn = dict(bg="#243447", fg="white", relief="flat",
                    font=("Consolas", 9, "bold"), activebackground=GREEN,
                    activeforeground="white", width=6)
        lbl = dict(bg=BG, fg=TXT, font=("Segoe UI", 9))
        ent = dict(width=6, bg=PANEL, fg=TXT, insertbackground=TXT,
                   relief="flat", justify="center", font=("Segoe UI", 10))

        tk.Label(w, text="GIRAR  (q = izquierda · e = derecha)", bg=BG, fg=ACCENT,
                 font=("Segoe UI", 10, "bold")).pack(pady=(8, 0))
        tk.Label(w, text="Escenarios de MEDIA VUELTA con E: clic cada uno y dime cuál "
                 "te deja mirando EXACTO hacia atrás.", **lbl).pack(padx=10)
        # varios escenarios de giro (segundos manteniendo E = derecha)
        grid = tk.Frame(w, bg=BG); grid.pack(pady=4)
        escenarios = [0.25, 0.30, 0.35, 0.40, 0.50, 0.60, 0.75, 0.90, 1.10, 1.30]
        for i, s in enumerate(escenarios):
            deg = 180.0 / s  # °/seg que implicaria si ESTE da 180°
            b = tk.Button(grid, text=f"E {s:g}s", command=lambda ss=s:
                          self.engine.cal_turn(ss, "e"), **sbtn)
            b.grid(row=i // 5, column=i % 5, padx=2, pady=2)
        tk.Label(w, text="(si el perfecto es, p.ej., E 0.6s → giro = 300°/seg; yo lo pongo)",
                 bg=BG, fg=SUB, font=("Segoe UI", 7)).pack()

        r1 = tk.Frame(w, bg=BG); r1.pack(fill="x", padx=10, pady=(4, 2))
        tk.Label(r1, text="Giro libre (seg):", **lbl).pack(side="left")
        self.cal_turn_secs = tk.Entry(r1, **ent); self.cal_turn_secs.insert(0, "0.5")
        self.cal_turn_secs.pack(side="left", padx=4)
        tk.Button(r1, text="◀ izq (q)", command=lambda: self.engine.cal_turn(
            self._fentry(self.cal_turn_secs, 0.5), "q"), **cbtn).pack(side="left", padx=2)
        tk.Button(r1, text="der (e) ▶", command=lambda: self.engine.cal_turn(
            self._fentry(self.cal_turn_secs, 0.5), "e"), **cbtn).pack(side="left", padx=2)

        r3 = tk.Frame(w, bg=BG); r3.pack(fill="x", padx=10, pady=2)
        tk.Label(r3, text="Grados/seg:", **lbl).pack(side="left")
        self.cal_rate = tk.Entry(r3, **ent)
        self.cal_rate.insert(0, str(cf.get("turn_deg_per_sec", 180.0)))
        self.cal_rate.pack(side="left", padx=4)
        tk.Button(r3, text="Aplicar", command=self._apply_cal_rate,
                  **cbtn).pack(side="left", padx=2)
        for d in (90, 180, 360):
            tk.Button(r3, text=f"probar {d}°", command=lambda dd=d:
                      self.engine.cal_turn_deg(dd, "e"), **cbtn).pack(side="left", padx=1)

        tk.Button(w, text="↩ 180° + pasos atrás  (respuesta a golpe por la espalda)",
                  command=self.engine.cal_about_face, bg="#2a3a4a", fg="white",
                  relief="flat", font=("Segoe UI", 9, "bold")).pack(
            fill="x", padx=10, pady=(6, 4))

        tk.Label(w, text="ANDAR DE LADO (strafe: a = izq · d = der)", bg=BG, fg=ACCENT,
                 font=("Segoe UI", 10, "bold")).pack(pady=(6, 0))
        r2 = tk.Frame(w, bg=BG); r2.pack(fill="x", padx=10, pady=2)
        tk.Label(r2, text="Mantener (seg):", **lbl).pack(side="left")
        self.cal_strafe_secs = tk.Entry(r2, **ent); self.cal_strafe_secs.insert(0, "0.5")
        self.cal_strafe_secs.pack(side="left", padx=4)
        tk.Button(r2, text="◀ izq (a)", command=lambda: self.engine.cal_walk(
            self._fentry(self.cal_strafe_secs, 0.5), "a"), **cbtn).pack(side="left", padx=2)
        tk.Button(r2, text="der (d) ▶", command=lambda: self.engine.cal_walk(
            self._fentry(self.cal_strafe_secs, 0.5), "d"), **cbtn).pack(side="left", padx=2)

        tk.Label(w, text="AVANZAR (w = adelante · s = atrás)", bg=BG, fg=ACCENT,
                 font=("Segoe UI", 10, "bold")).pack(pady=(6, 0))
        r4 = tk.Frame(w, bg=BG); r4.pack(fill="x", padx=10, pady=2)
        tk.Label(r4, text="Mantener (seg):", **lbl).pack(side="left")
        self.cal_walk_secs = tk.Entry(r4, **ent); self.cal_walk_secs.insert(0, "0.5")
        self.cal_walk_secs.pack(side="left", padx=4)
        tk.Button(r4, text="Adelante (w)", command=lambda: self.engine.cal_walk(
            self._fentry(self.cal_walk_secs, 0.5), "w"), **cbtn).pack(side="left", padx=2)
        tk.Button(r4, text="Atrás (s)", command=lambda: self.engine.cal_walk(
            self._fentry(self.cal_walk_secs, 0.5), "s"), **cbtn).pack(side="left", padx=2)

        tk.Label(w, text="Pon WoW al frente antes de hacer clic. GIRAR es q/e; a/d es "
                 "andar de lado (strafe). Dime cuál escenario dio el 180° perfecto y lo dejo fijo.",
                 bg=BG, fg=SUB, font=("Segoe UI", 8),
                 wraplength=400, justify="left").pack(padx=10, pady=8)

    def _apply_profile(self):
        """Cambia el modo del agente (Opción 1 preciso / Opción 2 directo)."""
        name = "2" if self.profile_var.get().strip().startswith("2") else "1"
        if hasattr(self.engine, "set_profile"):
            self.engine.set_profile(name)
        self.msg_var.set("Modo del agente: " + self.profile_var.get()
                         + (" (ataca al instante)" if name == "2"
                            else " (posiciona de frente)"))

    def _apply_ring_size(self):
        """Fija el radio del anillo (coords) segun la opcion elegida. 'Minimapa'
        usa minimap_radius_coords (el circulo que abarca el minimapa al activar)."""
        cfg = getattr(self.engine, "cfg", None)
        if cfg is None:
            return
        opt = self.ring_size_var.get()
        mapa = {"Corta (×1)": 12.0, "Media (×2)": 24.0, "Larga (×3)": 36.0}
        if opt == "Minimapa":
            cfg["ring_radius"] = float(cfg.get("minimap_radius_coords", 14.0))
        else:
            cfg["ring_radius"] = mapa.get(opt, 24.0)
        self.msg_var.set(f"Tamaño de anillo: {opt}  (radio {cfg['ring_radius']:.0f})")

    def _start(self):
        if not self.engine.cfg and _CFG_OK and v:
            try:
                self.engine.set_config(v.load_config())
            except Exception:
                pass
        self._apply_abilities()
        self._apply_gather()
        self._apply_ring_size()
        self._apply_profile()
        self.engine.start()
        if _kdx is not None:
            try:
                _kdx.ensure_foreground(self.engine.cfg.get("window_title",
                                                           "World of Warcraft"))
            except Exception:
                pass

    def _abrir_historico(self):
        try:
            paneles.abrir_historico(self.root)
        except Exception as e:
            self.msg_var.set(f"No pude abrir Histórico: {e}")

    def _abrir_nodos(self):
        try:
            paneles.abrir_nodos(self.root)
        except Exception as e:
            self.msg_var.set(f"No pude abrir Mapa/Nodos: {e}")

    def _stop(self):
        self.engine.pause()

    def _reset(self):
        self.engine.reset()

    # ---------------- dibujo del circulo ----------------
    def _rebuild_maps(self):
        """Reconstruye la lista de mapas segun el continente elegido y el texto
        del buscador (sin importar tildes ni mayusculas)."""
        cont = self.cont_var.get()
        if cont == "Todos":
            maps = [m for lst in self._zonas_cont.values() for m in lst]
        else:
            maps = list(self._zonas_cont.get(cont, []))
        q = _norm(self.map_search.get())
        if q:
            maps = [m for m in maps if q in _norm(m)]
        self.map_combo["values"] = maps

    def _draw_circle(self):
        c = self.canvas
        c.delete("all")
        cx, cy = 90, 48
        r_out, r_in = 42, 26
        e = self.engine
        active = getattr(e, "ring", "interno")
        out_col = ACCENT if active == "externo" else RING_OFF
        in_col = ACCENT if active == "interno" else RING_OFF
        c.create_oval(cx - r_out, cy - r_out, cx + r_out, cy + r_out,
                      outline=out_col, width=3)
        c.create_oval(cx - r_in, cy - r_in, cx + r_in, cy + r_in,
                      outline=in_col, width=3)
        # punto de posicion. Con coords reales usamos angulo+radio REALES (suave,
        # no a saltos); sin coords, el reloj de la vuelta (aproximado).
        if getattr(e, "phase", "—") != "—":
            if getattr(e, "ring_mode", "") == "coord":
                ang = getattr(e, "pos_angle", -math.pi / 2)
                rr = r_in + (r_out - r_in) * min(1.0, getattr(e, "pos_r", 0.0))
            else:
                pct = getattr(e, "ring_pct", 0.0)
                ang = -math.pi / 2 + 2 * math.pi * pct
                rr = r_in if active == "interno" else r_out
            px = cx + rr * math.cos(ang); py = cy + rr * math.sin(ang)
            dot = GREEN if getattr(e, "phase", "") == "CAMINAR" else ACCENT
            c.create_oval(px - 7, py - 7, px + 7, py + 7, fill=dot, outline="white")
        # centro: fase corta
        ph = getattr(e, "phase", "—")
        label = {"CAMINAR": "⟳", "POSICIONAR": "◎", "ATACAR": "⚔", "—": "॥"}.get(ph, "")
        c.create_text(cx, cy, text=label, fill=TXT, font=("Segoe UI", 22, "bold"))

    # ---------------- refresco ----------------
    def _poll(self):
        e = self.engine
        ph = getattr(e, "phase", "—")
        if ph == "CAMINAR":
            self.phase_var.set("① AGENTE 1 · CAMINAR"); self.phase_lbl.config(fg=GREEN)
        elif ph == "POSICIONAR":
            self.phase_var.set("② AGENTE 2 · POSICIONAR"); self.phase_lbl.config(fg=TXT)
        elif ph == "ATACAR":
            self.phase_var.set("② AGENTE 2 · ATACAR"); self.phase_lbl.config(fg=ACCENT)
        else:
            self.phase_var.set("EN PAUSA"); self.phase_lbl.config(fg=SUB)
        self.msg_var.set(getattr(e, "msg", ""))

        self._draw_circle()
        ring = getattr(e, "ring", "—")
        mode = getattr(e, "ring_mode", "—")
        modo = {"coord": "por coords", "time": "por tiempo"}.get(mode, "")
        self.ring_var.set(f"Anillo {ring.upper()} {modo}  ·  {getattr(e,'ring_pct',0)*100:.0f}%")
        atk = getattr(e, "attackers", 0)
        golpe = (f"  ⚔ {atk} enemigos" if atk > 1 else
                 ("  ⚠ nos pegan" if getattr(e, "being_hit", False) else ""))
        self.extra_var.set(f"Último bicho: {getattr(e,'last_mob_dist','—')} a la "
                           f"{getattr(e,'last_mob_dir','—')}   ·   "
                           f"Nodos: {getattr(e,'nodes_seen',0)}{golpe}")

        sc = getattr(e, "start_coords", None)
        cc = getattr(e, "coords", None)
        self.coord_var.set(f"Coords: {cc if cc else '—'}    Inicio: {sc if sc else '—'}")
        eta = getattr(e, "eta", 0.0)
        eta_s = f"{int(eta)}s" if eta else "—"
        self.lap_var.set(f"Vueltas: {e.laps}   ·   Vuelta: {getattr(e,'lap_pct',0)*100:.0f}%"
                         f"   ·   Faltan: {eta_s}")

        self.kills_var.set(str(e.kills))
        self.kph_var.set(f"{e.kills_per_hour():.1f} bichos/hora")
        php = int(round(getattr(e, "player_hp", 1.0) * 100))
        self.hp_lbl.config(fg=(RED if getattr(e, "danger", False) else SUB))
        if ph in ("ATACAR", "POSICIONAR"):
            thp = int(round(getattr(e, "target_hp", 0.0) * 100))
            self.hp_var.set(f"Mi vida: {php}%    Objetivo: {thp}%")
        else:
            self.hp_var.set(f"Mi vida: {php}%    Objetivo: —")
        secs = e.elapsed()
        self.time_var.set("Activo: " + str(dt.timedelta(seconds=secs)).rjust(8, "0")[:8]
                          .replace(" ", "0"))

        try:
            with open("_estado.txt", "w", encoding="utf-8") as f:
                f.write(f"activo={e.active} | fase={ph} | anillo={ring} | "
                        f"kills={e.kills} | vueltas={e.laps} | "
                        f"coords={cc} | mi_vida={php}% | {e.msg}\n")
        except Exception:
            pass
        self.root.after(250, self._poll)

    def on_close(self):
        self.engine.shutdown()
        self.root.destroy()


def main():
    root = tk.Tk()
    app = App(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
