# -*- coding: utf-8 -*-
"""
datos.py  ---  Memoria persistente de LEVEO (historial + mapa del mundo)
========================================================================
Dos archivos CSV (legibles por el usuario, abribles en Excel) en datos/:

  sesiones.csv : una fila por cada Iniciar->Detener
      inicio, fin, duracion_s, kills, mapa
  eventos.csv  : una fila por cada cosa que vemos/hacemos
      fecha, hora, tipo, mapa, x, y, extra
      tipo = bicho | nodo | mina | hierba | despojo | obstaculo

Sin coordenadas calibradas, x e y quedan vacias (se registra igual: tipo,
mapa, hora). Cuando coords_region este calibrado, se llenan.

Todo es append-only y tolerante a fallos: registrar nunca debe tumbar el bot.
"""

import csv
import os
import time

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos")
SESIONES = os.path.join(_DIR, "sesiones.csv")
EVENTOS = os.path.join(_DIR, "eventos.csv")

MOVIMIENTOS = os.path.join(_DIR, "movimientos.csv")

_SES_COLS = ["inicio", "fin", "duracion_s", "kills", "mapa"]
_EVT_COLS = ["fecha", "hora", "tipo", "mapa", "x", "y", "extra"]
# Aprendizaje del MOVIMIENTO: una fila por cada avance (W). Cuanto cambio X,Y en
# cuanto tiempo -> para aprender nuestra velocidad y a movernos por el mundo.
_MOV_COLS = ["fecha", "hora", "mapa", "accion", "x0", "y0", "x1", "y1",
             "dt_s", "dx", "dy", "dist", "rumbo_grados"]


def _ensure():
    try:
        os.makedirs(_DIR, exist_ok=True)
        if not os.path.exists(SESIONES):
            with open(SESIONES, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(_SES_COLS)
        if not os.path.exists(EVENTOS):
            with open(EVENTOS, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(_EVT_COLS)
        if not os.path.exists(MOVIMIENTOS):
            with open(MOVIMIENTOS, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(_MOV_COLS)
    except Exception:
        pass


def registrar_movimiento(mapa, x0, y0, x1, y1, dt, accion="avanzar"):
    """Guarda un AVANCE: foto de las coordenadas antes/despues y cuanto cambiaron
    en cuanto tiempo. Sirve para aprender nuestra velocidad y a desplazarnos.
    Tolerante a fallos y a coords None (no registra si faltan)."""
    if None in (x0, y0, x1, y1):
        return
    _ensure()
    try:
        import math
        dx = float(x1) - float(x0)
        dy = float(y1) - float(y0)
        dist = math.hypot(dx, dy)
        rumbo = math.degrees(math.atan2(dy, dx))
        now = time.localtime()
        with open(MOVIMIENTOS, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([
                time.strftime("%Y-%m-%d", now),
                time.strftime("%H:%M:%S", now),
                mapa or "Desconocido", accion,
                round(float(x0), 1), round(float(y0), 1),
                round(float(x1), 1), round(float(y1), 1),
                round(float(dt), 2), round(dx, 2), round(dy, 2),
                round(dist, 2), round(rumbo, 1)])
    except Exception:
        pass


def registrar_sesion(inicio_ts, fin_ts, kills, mapa):
    """Guarda una sesion terminada (Iniciar->Detener)."""
    _ensure()
    try:
        dur = int(max(0, fin_ts - inicio_ts))
        with open(SESIONES, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([
                time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(inicio_ts)),
                time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(fin_ts)),
                dur, int(kills), mapa or "Desconocido"])
    except Exception:
        pass


def registrar_evento(tipo, mapa, x=None, y=None, extra=""):
    """Guarda un evento (bicho muerto, nodo/mina/hierba, despojo, obstaculo)."""
    _ensure()
    try:
        now = time.localtime()
        with open(EVENTOS, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([
                time.strftime("%Y-%m-%d", now),
                time.strftime("%H:%M:%S", now),
                tipo, mapa or "Desconocido",
                "" if x is None else round(float(x), 1),
                "" if y is None else round(float(y), 1),
                extra])
    except Exception:
        pass


def cargar_sesiones():
    """Lista de dicts (mas reciente primero). [] si no hay archivo."""
    _ensure()
    out = []
    try:
        with open(SESIONES, "r", newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                try:
                    row["kills"] = int(row.get("kills") or 0)
                    row["duracion_s"] = int(row.get("duracion_s") or 0)
                except ValueError:
                    pass
                out.append(row)
    except Exception:
        pass
    out.reverse()
    return out


def cargar_eventos(tipos=None):
    """Lista de dicts (mas reciente primero). tipos: set/list para filtrar."""
    _ensure()
    out = []
    try:
        with open(EVENTOS, "r", newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if tipos and row.get("tipo") not in tipos:
                    continue
                out.append(row)
    except Exception:
        pass
    out.reverse()
    return out


if __name__ == "__main__":
    _ensure()
    print("Archivos de datos:")
    print(" ", SESIONES)
    print(" ", EVENTOS)
    print("sesiones:", len(cargar_sesiones()), "| eventos:", len(cargar_eventos()))
