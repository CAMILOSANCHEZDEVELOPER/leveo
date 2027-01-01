# -*- coding: utf-8 -*-
"""
paneles.py  ---  Ventanas de datos de LEVEO
===========================================
  - abrir_historico(root): HISTORIAL de sesiones (cada Iniciar->Detener) con
    filtros por fecha, hora, kills minimos y mapa; orden por cualquier columna
    (clic en el encabezado alterna mayor/menor).
  - abrir_nodos(root): MAPA/NODOS -> todos los eventos (bichos, minas, hierbas,
    nodos, despojos, obstaculos) con sus coordenadas y columna de MAPA; filtro
    por tipo y mapa; orden por columna.

Usan ttk.Treeview (tabla real, ordenable). Leen de datos.py.
"""

import tkinter as tk
from tkinter import ttk

import datos

BG = "#1b1d23"; CARD = "#262a33"; TXT = "#e8e8ea"; SUB = "#9aa0aa"; ACCENT = "#e4b04a"


def _style(win):
    win.configure(bg=BG)
    st = ttk.Style(win)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    st.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=TXT,
                 rowheight=22, borderwidth=0)
    st.configure("Treeview.Heading", background="#333845", foreground=ACCENT,
                 font=("Segoe UI", 9, "bold"))
    st.map("Treeview", background=[("selected", "#3d5a80")])


def _num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


class _Tabla:
    """Treeview ordenable + filtrable sobre una lista de dicts."""

    def __init__(self, parent, cols, widths, numeric=()):
        self.cols = cols
        self.numeric = set(numeric)
        self.rows = []
        self._sort_col = None
        self._sort_desc = True
        fr = tk.Frame(parent, bg=BG); fr.pack(fill="both", expand=True, padx=8, pady=6)
        self.tv = ttk.Treeview(fr, columns=cols, show="headings", height=18)
        for c, w in zip(cols, widths):
            self.tv.heading(c, text=c.upper(), command=lambda cc=c: self.sort_by(cc))
            self.tv.column(c, width=w, anchor="center")
        vs = ttk.Scrollbar(fr, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=vs.set)
        self.tv.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")

    def set_rows(self, rows):
        self.rows = rows
        self._render(rows)

    def _render(self, rows):
        self.tv.delete(*self.tv.get_children())
        for r in rows:
            self.tv.insert("", "end", values=[r.get(c, "") for c in self.cols])

    def sort_by(self, col):
        if self._sort_col == col:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_col = col; self._sort_desc = True
        is_num = col in self.numeric
        def key(r):
            v = r.get(col, "")
            if is_num:
                n = _num(v)
                return (n is None, n if n is not None else 0)
            return (False, str(v))
        self._render(sorted(self.visible, key=key, reverse=self._sort_desc))

    # 'visible' = lo que hay en pantalla (para que el orden respete el filtro)
    @property
    def visible(self):
        shown = [self.tv.item(i, "values") for i in self.tv.get_children()]
        out = []
        for vals in shown:
            out.append({c: v for c, v in zip(self.cols, vals)})
        return out


# ------------------------------------------------------------------ HISTORIAL
def abrir_historico(root):
    win = tk.Toplevel(root); win.title("LEVEO · Histórico de sesiones")
    win.geometry("760x560+410+90"); _style(win)
    tk.Label(win, text="📜 Histórico de sesiones", bg=BG, fg=ACCENT,
             font=("Segoe UI", 13, "bold")).pack(pady=(8, 2))

    f = tk.Frame(win, bg=BG); f.pack(fill="x", padx=8)
    e_fecha = _campo(f, "Fecha (YYYY-MM-DD)", 0)
    e_hdesde = _campo(f, "Hora desde (HH)", 1, width=6)
    e_hhasta = _campo(f, "Hora hasta (HH)", 2, width=6)
    e_kmin = _campo(f, "Kills ≥", 3, width=6)
    e_mapa = _campo(f, "Mapa", 4)

    tabla = _Tabla(win, ["inicio", "fin", "duracion_s", "kills", "mapa"],
                   [150, 150, 90, 70, 150], numeric=("duracion_s", "kills"))
    resumen = tk.Label(win, text="", bg=BG, fg=SUB, font=("Segoe UI", 9))
    resumen.pack(pady=(0, 4))

    def aplicar():
        fecha = e_fecha.get().strip()
        hd = _num(e_hdesde.get()); hh = _num(e_hhasta.get())
        kmin = _num(e_kmin.get()); mapa = e_mapa.get().strip().lower()
        rows = []
        for s in datos.cargar_sesiones():
            ini = s.get("inicio", "")
            if fecha and not ini.startswith(fecha):
                continue
            hora = _num(ini[11:13]) if len(ini) >= 13 else None
            if hd is not None and (hora is None or hora < hd):
                continue
            if hh is not None and (hora is None or hora > hh):
                continue
            if kmin is not None and (s.get("kills") or 0) < kmin:
                continue
            if mapa and mapa not in str(s.get("mapa", "")).lower():
                continue
            rows.append(s)
        tabla.set_rows(rows)
        total_k = sum(int(r.get("kills") or 0) for r in rows)
        resumen.config(text=f"{len(rows)} sesiones · {total_k} bichos en total")

    btns = tk.Frame(win, bg=BG); btns.pack(pady=4)
    tk.Button(btns, text="Aplicar filtros", command=aplicar, bg=CARD, fg=TXT,
              relief="flat", font=("Segoe UI", 9, "bold")).grid(row=0, column=0, padx=4)
    tk.Button(btns, text="Limpiar", command=lambda: (_clear(e_fecha, e_hdesde, e_hhasta,
              e_kmin, e_mapa), aplicar()), bg=CARD, fg=TXT, relief="flat",
              font=("Segoe UI", 9)).grid(row=0, column=1, padx=4)
    tk.Button(btns, text="Refrescar", command=aplicar, bg=CARD, fg=TXT, relief="flat",
              font=("Segoe UI", 9)).grid(row=0, column=2, padx=4)
    tk.Label(win, text="Clic en un encabezado para ordenar (mayor/menor).",
             bg=BG, fg=SUB, font=("Segoe UI", 8)).pack(pady=(0, 6))
    aplicar()
    return win


# --------------------------------------------------------------- NODOS / MAPA
def abrir_nodos(root):
    win = tk.Toplevel(root); win.title("LEVEO · Mapa / Nodos y bichos")
    win.geometry("820x600+410+90"); _style(win)
    tk.Label(win, text="🗺 Mapa · nodos, bichos y obstáculos", bg=BG, fg=ACCENT,
             font=("Segoe UI", 13, "bold")).pack(pady=(8, 2))

    f = tk.Frame(win, bg=BG); f.pack(fill="x", padx=8)
    tipos = {}
    tk.Label(f, text="Tipos:", bg=BG, fg=SUB, font=("Segoe UI", 9)).pack(side="left")
    for t in ["bicho", "mina", "hierba", "nodo", "despojo", "obstaculo"]:
        var = tk.BooleanVar(value=True)
        tipos[t] = var
        tk.Checkbutton(f, text=t, variable=var, bg=BG, fg=TXT, selectcolor=CARD,
                       activebackground=BG, activeforeground=TXT,
                       font=("Segoe UI", 8)).pack(side="left", padx=2)
    e_mapa = tk.Entry(f, width=16, font=("Segoe UI", 9))
    e_mapa.pack(side="right"); tk.Label(f, text="Mapa:", bg=BG, fg=SUB,
                                        font=("Segoe UI", 9)).pack(side="right")

    tabla = _Tabla(win, ["fecha", "hora", "tipo", "mapa", "x", "y", "extra"],
                   [90, 70, 80, 150, 60, 60, 120], numeric=("x", "y"))
    resumen = tk.Label(win, text="", bg=BG, fg=SUB, font=("Segoe UI", 9))
    resumen.pack(pady=(0, 4))

    def aplicar():
        activos = {t for t, v in tipos.items() if v.get()}
        mapa = e_mapa.get().strip().lower()
        rows = []
        for ev in datos.cargar_eventos():
            if ev.get("tipo") not in activos:
                continue
            if mapa and mapa not in str(ev.get("mapa", "")).lower():
                continue
            rows.append(ev)
        tabla.set_rows(rows)
        por = {}
        for r in rows:
            por[r.get("tipo")] = por.get(r.get("tipo"), 0) + 1
        resumen.config(text=f"{len(rows)} registros · " +
                       " · ".join(f"{k}:{v}" for k, v in sorted(por.items())))

    btns = tk.Frame(win, bg=BG); btns.pack(pady=4)
    tk.Button(btns, text="Aplicar", command=aplicar, bg=CARD, fg=TXT, relief="flat",
              font=("Segoe UI", 9, "bold")).grid(row=0, column=0, padx=4)
    tk.Button(btns, text="Refrescar", command=aplicar, bg=CARD, fg=TXT, relief="flat",
              font=("Segoe UI", 9)).grid(row=0, column=1, padx=4)
    tk.Label(win, text="Las coordenadas (x,y) se llenan cuando el OCR de coords esté "
             "calibrado; igual se guarda tipo, mapa y hora.", bg=BG, fg=SUB,
             font=("Segoe UI", 8)).pack(pady=(0, 6))
    aplicar()
    return win


# ---- helpers UI ----
def _campo(parent, label, col, width=12):
    cell = tk.Frame(parent, bg=BG); cell.grid(row=0, column=col, padx=4, pady=4)
    tk.Label(cell, text=label, bg=BG, fg=SUB, font=("Segoe UI", 8)).pack()
    e = tk.Entry(cell, width=width, font=("Segoe UI", 9), justify="center")
    e.pack()
    return e


def _clear(*entries):
    for e in entries:
        e.delete(0, "end")
