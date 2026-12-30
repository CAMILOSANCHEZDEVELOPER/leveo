# -*- coding: utf-8 -*-
"""
gui.py  ---  Interfaz grafica del bot LEVEO
===========================================
Controla el motor (engine.BotEngine): iniciar / detener / reiniciar,
programar hora de inicio y fin, ver bichos muertos y nivel inicial->final.

Ejecutar:   py -3.12 gui.py
"""

import os
import datetime as dt
import tkinter as tk
from tkinter import ttk, messagebox

import engine as eng

try:
    import vision as v
    _CFG_OK = os.path.exists(v._CONFIG_PATH)
except Exception:
    _CFG_OK = False
    v = None

# ----- Paleta -----
BG = "#1b1d23"
CARD = "#262a33"
ACCENT = "#e4b04a"      # dorado WoW
GREEN = "#4caf50"
RED = "#e05a4a"
TXT = "#e8e8ea"
SUB = "#9aa0aa"


class App:
    def __init__(self, root):
        self.root = root
        root.title("LEVEO — Cuervo 49")
        root.configure(bg=BG)
        root.geometry("430x560")
        root.resizable(False, False)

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

    # ---------------- UI ----------------
    def _build(self):
        tk.Label(self.root, text="⚔  L E V E O", bg=BG, fg=ACCENT,
                 font=("Segoe UI", 22, "bold")).pack(pady=(14, 0))
        tk.Label(self.root, text="Bot de combate por visión · WoW Classic",
                 bg=BG, fg=SUB, font=("Segoe UI", 9)).pack()

        # --- Tarjeta de estadisticas ---
        card = tk.Frame(self.root, bg=CARD)
        card.pack(fill="x", padx=16, pady=12)

        self.kills_var = tk.StringVar(value="0")
        tk.Label(card, text="BICHOS MUERTOS", bg=CARD, fg=SUB,
                 font=("Segoe UI", 9, "bold")).pack(pady=(10, 0))
        tk.Label(card, textvariable=self.kills_var, bg=CARD, fg=ACCENT,
                 font=("Segoe UI", 40, "bold")).pack()

        row = tk.Frame(card, bg=CARD)
        row.pack(pady=(0, 10))
        self.lvl_var = tk.StringVar(value="Nivel:  —  →  —")
        tk.Label(row, textvariable=self.lvl_var, bg=CARD, fg=TXT,
                 font=("Segoe UI", 12, "bold")).pack()

        self.time_var = tk.StringVar(value="Tiempo activo: 00:00:00")
        tk.Label(card, textvariable=self.time_var, bg=CARD, fg=SUB,
                 font=("Segoe UI", 10)).pack(pady=(0, 10))

        # --- Estado / objetivo ---
        self.status_var = tk.StringVar(value="En pausa")
        tk.Label(self.root, textvariable=self.status_var, bg=BG, fg=GREEN,
                 font=("Segoe UI", 11, "bold")).pack()

        # --- Nivel inicial manual ---
        lvlrow = tk.Frame(self.root, bg=BG)
        lvlrow.pack(pady=6)
        tk.Label(lvlrow, text="Nivel inicial:", bg=BG, fg=TXT,
                 font=("Segoe UI", 10)).pack(side="left", padx=(0, 6))
        self.start_lvl_entry = tk.Entry(lvlrow, width=5, justify="center",
                                        font=("Segoe UI", 11))
        self.start_lvl_entry.pack(side="left")
        tk.Button(lvlrow, text="Fijar", command=self._set_level,
                  bg=CARD, fg=TXT, relief="flat",
                  font=("Segoe UI", 9)).pack(side="left", padx=6)

        # --- Botones de control ---
        btns = tk.Frame(self.root, bg=BG)
        btns.pack(pady=10)
        self.btn_start = tk.Button(btns, text="▶ Iniciar", width=10,
                                   bg=GREEN, fg="white", relief="flat",
                                   font=("Segoe UI", 11, "bold"),
                                   command=self._start)
        self.btn_start.grid(row=0, column=0, padx=5)
        self.btn_stop = tk.Button(btns, text="⏸ Detener", width=10,
                                  bg=RED, fg="white", relief="flat",
                                  font=("Segoe UI", 11, "bold"),
                                  command=self._stop)
        self.btn_stop.grid(row=0, column=1, padx=5)
        self.btn_reset = tk.Button(btns, text="⟲ Reiniciar", width=10,
                                   bg=CARD, fg=TXT, relief="flat",
                                   font=("Segoe UI", 11, "bold"),
                                   command=self._reset)
        self.btn_reset.grid(row=0, column=2, padx=5)

        # --- Programacion horaria ---
        sched = tk.LabelFrame(self.root, text=" Horario (HH:MM) ", bg=BG, fg=ACCENT,
                              font=("Segoe UI", 9, "bold"), bd=1)
        sched.pack(fill="x", padx=16, pady=8)

        self.auto_start = tk.BooleanVar(value=False)
        self.auto_end = tk.BooleanVar(value=False)

        r1 = tk.Frame(sched, bg=BG); r1.pack(fill="x", pady=4, padx=8)
        tk.Checkbutton(r1, variable=self.auto_start, bg=BG, fg=TXT,
                       selectcolor=CARD, activebackground=BG,
                       text="Iniciar a:", font=("Segoe UI", 10)).pack(side="left")
        self.start_time = tk.Entry(r1, width=7, justify="center")
        self.start_time.insert(0, "00:00")
        self.start_time.pack(side="left", padx=6)

        r2 = tk.Frame(sched, bg=BG); r2.pack(fill="x", pady=4, padx=8)
        tk.Checkbutton(r2, variable=self.auto_end, bg=BG, fg=TXT,
                       selectcolor=CARD, activebackground=BG,
                       text="Finalizar a:", font=("Segoe UI", 10)).pack(side="left")
        self.end_time = tk.Entry(r2, width=7, justify="center")
        self.end_time.insert(0, "00:00")
        self.end_time.pack(side="left", padx=6)

        tk.Label(self.root, text="F8 = iniciar/pausar (en el juego)   ·   F9 = salir",
                 bg=BG, fg=SUB, font=("Segoe UI", 8)).pack(pady=(4, 0))

        # --- Pie: credito ---
        tk.Label(self.root, text="Desarrollado por Cuervo 49  ;)", bg=BG,
                 fg=ACCENT, font=("Segoe UI", 10, "italic")).pack(side="bottom",
                                                                  pady=8)

        if not _CFG_OK:
            self.status_var.set("⚠ Sin calibrar — corre calibrar.py")
            self.btn_start.config(state="disabled")

    # ---------------- acciones ----------------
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
        self.engine.start()

    def _stop(self):
        self.engine.pause()

    def _reset(self):
        self.engine.reset()

    # ---------------- bucle de refresco ----------------
    def _check_schedule(self):
        now = dt.datetime.now()
        if now.date() != self._day:          # nuevo dia -> rearmar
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
        secs = e.elapsed()
        self.time_var.set("Tiempo activo: "
                          + str(dt.timedelta(seconds=secs)).rjust(8, "0")[:8]
                          .replace(" ", "0"))
        self.status_var.set(e.msg)
        self.status_var_color()
        self._check_schedule()
        self.root.after(200, self._poll)

    def status_var_color(self):
        pass  # (color fijo; se puede extender)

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
