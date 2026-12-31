# -*- coding: utf-8 -*-
"""
gui.py  ---  Interfaz grafica del bot LEVEO
===========================================
Panel COMPACTO y SUPERPUESTO (siempre encima de WoW) que muestra:
  - QUE AGENTE esta trabajando (1 Caminante / 2 Cazador / 3 Defensa / 4 Encarar)
  - QUE esta haciendo ese agente ahora mismo
  - bichos muertos, nivel inicial->final, vida nuestra y del objetivo, tiempo.
Controla el motor (engine.BotEngine): iniciar / detener / reiniciar + horario.

Ejecutar:   py -3.12 gui.py
"""

import os
import datetime as dt
import tkinter as tk

import engine as eng
try:
    import input_dx as _kdx
except Exception:
    _kdx = None

# Version del bot: SUBE este numero en cada mejora. Se ve en el pie y en el titulo.
VERSION = "v2.7"

# Que hace cada fase (corto y al grano) para el panel.
PHASE_DESC = {
    "1": "Recorre la zona en círculo buscando un bicho",
    "2": "Dispara y remata al objetivo seleccionado",
    "3": "Nos atacaron: para y responde al atacante",
    "4": "Gira para quedar de FRENTE al bicho",
    "5": "Revisa que la fase sea la correcta",
    "6": "De frente pero sin rango: avanza hacia el bicho",
    "—": "En pausa",
}

try:
    import vision as v
    _CFG_OK = os.path.exists(v._CONFIG_PATH)
except Exception:
    _CFG_OK = False
    v = None

# ----- Paleta -----
BG = "#1b1d23"
CARD = "#262a33"
PANEL = "#2f3440"
ACCENT = "#e4b04a"      # dorado WoW
GREEN = "#4caf50"
RED = "#e05a4a"
BLUE = "#5aa6e0"
TXT = "#e8e8ea"
SUB = "#9aa0aa"

# Color por agente (para que de un vistazo sepas cual trabaja)
AGENT_COLORS = {"1": GREEN, "2": ACCENT, "3": RED, "4": BLUE, "—": SUB}


class App:
    def __init__(self, root):
        self.root = root
        root.title(f"LEVEO {VERSION} — Cuervo 49")
        root.configure(bg=BG)
        # Panel compacto. Se coloca a la IZQUIERDA (zona de mundo libre de UI) para
        # NO tapar lo que el bot "ve": marco propio y de objetivo (arriba-izq),
        # minimapa (arriba-dcha), barra de poderes (abajo) y el letrero rojo de
        # "frente a ti" (centro-arriba).
        root.geometry("330x500+24+210")
        root.resizable(False, False)
        # SUPERPUESTA: siempre encima de WoW, PERO sin robar el foco de teclado
        # (no usamos focus_force). WoW conserva el foco y el bot sigue trabajando.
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
        self._auto_fired = {"start": False, "end": False}
        self._day = dt.date.today()

        self._build()
        self._poll()
        # Auto-arranque: si existe _autostart.flag, empezar a farmear solo.
        if os.path.exists("_autostart.flag"):
            self.root.after(1500, self._start)

    # ---------------- UI ----------------
    def _build(self):
        tk.Label(self.root, text=f"⚔ LEVEO {VERSION}", bg=BG, fg=ACCENT,
                 font=("Segoe UI", 15, "bold")).pack(pady=(8, 0))

        # ====== PANEL DE AGENTE ACTIVO (lo mas importante) ======
        ap = tk.Frame(self.root, bg=PANEL, bd=0)
        ap.pack(fill="x", padx=12, pady=(8, 6))
        tk.Label(ap, text="AGENTE ACTIVO", bg=PANEL, fg=SUB,
                 font=("Segoe UI", 8, "bold")).pack(pady=(8, 0))
        self.agent_var = tk.StringVar(value="EN PAUSA")
        self.agent_lbl = tk.Label(ap, textvariable=self.agent_var, bg=PANEL, fg=SUB,
                                  font=("Segoe UI", 15, "bold"))
        self.agent_lbl.pack()
        self.desc_var = tk.StringVar(value="En pausa")
        tk.Label(ap, textvariable=self.desc_var, bg=PANEL, fg=TXT,
                 font=("Segoe UI", 9, "bold"), wraplength=290, justify="center").pack()
        self.action_var = tk.StringVar(value="—")
        tk.Label(ap, textvariable=self.action_var, bg=PANEL, fg=SUB,
                 font=("Segoe UI", 8), wraplength=290, justify="center",
                 height=2).pack(pady=(2, 8))

        # ====== Fila de metricas ======
        card = tk.Frame(self.root, bg=CARD)
        card.pack(fill="x", padx=12, pady=(0, 6))
        self.kills_var = tk.StringVar(value="0")
        tk.Label(card, text="BICHOS MUERTOS", bg=CARD, fg=SUB,
                 font=("Segoe UI", 8, "bold")).pack(pady=(8, 0))
        tk.Label(card, textvariable=self.kills_var, bg=CARD, fg=ACCENT,
                 font=("Segoe UI", 30, "bold")).pack()
        self.lvl_var = tk.StringVar(value="Nivel:  —  →  —")
        tk.Label(card, textvariable=self.lvl_var, bg=CARD, fg=TXT,
                 font=("Segoe UI", 11, "bold")).pack()
        # vidas (nuestra / objetivo) para saber si trabaja bien
        self.hp_var = tk.StringVar(value="Vida: —   Objetivo: —")
        tk.Label(card, textvariable=self.hp_var, bg=CARD, fg=SUB,
                 font=("Segoe UI", 9)).pack()
        self.time_var = tk.StringVar(value="Activo: 00:00:00")
        tk.Label(card, textvariable=self.time_var, bg=CARD, fg=SUB,
                 font=("Segoe UI", 9)).pack(pady=(0, 8))

        # ====== Explorar (auto) ======
        self.auto_explore = tk.BooleanVar(value=True)
        tk.Checkbutton(self.root, variable=self.auto_explore, bg=BG, fg=TXT,
                       selectcolor=CARD, activebackground=BG, activeforeground=TXT,
                       command=self._toggle_explore,
                       text="Explorar y buscar bichos (auto)",
                       font=("Segoe UI", 9, "bold")).pack(pady=(2, 0))
        self._toggle_explore()

        # ====== Nivel inicial + botones ======
        lvlrow = tk.Frame(self.root, bg=BG)
        lvlrow.pack(pady=4)
        tk.Label(lvlrow, text="Nivel inicial:", bg=BG, fg=TXT,
                 font=("Segoe UI", 9)).pack(side="left", padx=(0, 4))
        self.start_lvl_entry = tk.Entry(lvlrow, width=4, justify="center",
                                        font=("Segoe UI", 10))
        self.start_lvl_entry.pack(side="left")
        tk.Button(lvlrow, text="Fijar", command=self._set_level, bg=CARD, fg=TXT,
                  relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=5)

        btns = tk.Frame(self.root, bg=BG)
        btns.pack(pady=6)
        self.btn_start = tk.Button(btns, text="▶ Iniciar", width=8, bg=GREEN,
                                   fg="white", relief="flat",
                                   font=("Segoe UI", 10, "bold"), command=self._start)
        self.btn_start.grid(row=0, column=0, padx=3)
        self.btn_stop = tk.Button(btns, text="⏸ Detener", width=8, bg=RED,
                                  fg="white", relief="flat",
                                  font=("Segoe UI", 10, "bold"), command=self._stop)
        self.btn_stop.grid(row=0, column=1, padx=3)
        self.btn_reset = tk.Button(btns, text="⟲ Reiniciar", width=8, bg=CARD,
                                   fg=TXT, relief="flat",
                                   font=("Segoe UI", 10, "bold"), command=self._reset)
        self.btn_reset.grid(row=0, column=2, padx=3)

        # ====== Horario ======
        sched = tk.Frame(self.root, bg=BG)
        sched.pack(fill="x", padx=12, pady=4)
        self.auto_start = tk.BooleanVar(value=False)
        self.auto_end = tk.BooleanVar(value=False)
        r1 = tk.Frame(sched, bg=BG); r1.pack(fill="x")
        tk.Checkbutton(r1, variable=self.auto_start, bg=BG, fg=TXT, selectcolor=CARD,
                       activebackground=BG, text="Iniciar a:",
                       font=("Segoe UI", 9)).pack(side="left")
        self.start_time = tk.Entry(r1, width=6, justify="center")
        self.start_time.insert(0, "00:00"); self.start_time.pack(side="left", padx=4)
        tk.Checkbutton(r1, variable=self.auto_end, bg=BG, fg=TXT, selectcolor=CARD,
                       activebackground=BG, text="Fin:",
                       font=("Segoe UI", 9)).pack(side="left", padx=(8, 0))
        self.end_time = tk.Entry(r1, width=6, justify="center")
        self.end_time.insert(0, "00:00"); self.end_time.pack(side="left", padx=4)

        # ====== Pie ======
        tk.Label(self.root, text=f"Desarrollado por Cuervo 49  ;)   ·   LEVEO {VERSION}",
                 bg=BG, fg=ACCENT, font=("Segoe UI", 9, "italic")).pack(side="bottom",
                                                                        pady=6)

        if not _CFG_OK:
            self.action_var.set("⚠ Sin calibrar — corre calibrar.py")
            self.btn_start.config(state="disabled")

    # ---------------- acciones ----------------
    def _toggle_explore(self):
        on = bool(self.auto_explore.get())
        if getattr(self.engine, "cfg", None) is not None:
            self.engine.cfg["auto_target"] = on
            self.engine.cfg["roam_enabled"] = on

    def _set_level(self):
        self.engine.set_start_level(self.start_lvl_entry.get().strip())

    def _start(self):
        if self.engine.cfg is None and _CFG_OK and v:
            try:
                self.engine.set_config(v.load_config())
            except Exception:
                pass
        lv = self.start_lvl_entry.get().strip()
        if lv:
            self.engine.set_start_level(lv)
        self._toggle_explore()
        self.engine.start()
        # Traer WoW al frente para que el bot arranque sin que tengas que hacer clic.
        if _kdx is not None:
            try:
                _kdx.ensure_foreground(self.engine.cfg.get("window_title",
                                                           "World of Warcraft"))
            except Exception:
                pass

    def _stop(self):
        self.engine.pause()

    def _reset(self):
        self.engine.reset()

    # ---------------- bucle de refresco ----------------
    def _check_schedule(self):
        now = dt.datetime.now()
        if now.date() != self._day:
            self._day = now.date()
            self._auto_fired = {"start": False, "end": False}
        hhmm = now.strftime("%H:%M")
        if self.auto_start.get() and hhmm == self.start_time.get().strip() \
                and not self._auto_fired["start"]:
            self._auto_fired["start"] = True
            self._start()
        if self.auto_end.get() and hhmm == self.end_time.get().strip() \
                and not self._auto_fired["end"]:
            self._auto_fired["end"] = True
            self._stop()

    def _poll(self):
        e = self.engine
        self.kills_var.set(str(e.kills))
        si = e.start_level if e.start_level is not None else "—"
        cu = e.current_level if e.current_level is not None else si
        self.lvl_var.set(f"Nivel:  {si}  →  {cu}")
        # agente activo + color + descripcion de fase
        ag = getattr(e, "agent", "—")
        num = ag[:1]
        if num == "—":
            self.agent_var.set("EN PAUSA")
        else:
            name = ag.split("·", 1)[-1].strip().upper()
            self.agent_var.set(f"FASE {num} · {name}")
        self.agent_lbl.config(fg=AGENT_COLORS.get(num, TXT))
        self.desc_var.set(PHASE_DESC.get(num, ""))
        self.action_var.set(e.msg)
        # vidas
        php = int(round(getattr(e, "player_hp", 1.0) * 100))
        if getattr(e, "has_target", False):
            thp = int(round(getattr(e, "target_hp", 0.0) * 100))
            self.hp_var.set(f"Vida: {php}%   Objetivo: {thp}%")
        else:
            self.hp_var.set(f"Vida: {php}%   Objetivo: —")
        secs = e.elapsed()
        self.time_var.set("Activo: " + str(dt.timedelta(seconds=secs)).rjust(8, "0")[:8]
                          .replace(" ", "0"))
        # Escribir estado a _estado.txt para poder vigilar el bot desde fuera.
        try:
            with open("_estado.txt", "w", encoding="utf-8") as f:
                f.write(f"activo={e.active} | kills={e.kills} | "
                        f"nivel={e.start_level}->{e.current_level} | "
                        f"mi_vida={php}% | dead={getattr(e,'dead',False)} | "
                        f"agente={ag} | {e.msg}\n")
        except Exception:
            pass
        self._check_schedule()
        self.root.after(200, self._poll)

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


