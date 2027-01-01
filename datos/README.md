# datos/ — memoria persistente de LEVEO

Los CSV de esta carpeta **se generan al usar el bot** (no se versionan; ver `.gitignore`).
Son legibles en Excel y sirven para analizar y aprender sesión a sesión.

- **sesiones.csv** — una fila por cada Iniciar→Detener.
  Columnas: `inicio, fin, duracion_s, kills, mapa`.

- **eventos.csv** — una fila por cada cosa vista/hecha.
  Columnas: `fecha, hora, tipo, mapa, x, y, extra`.
  `tipo` = `bicho` | `nodo` | `mina` | `hierba` | `despojo` | `obstaculo`.

- **movimientos.csv** — una fila por cada avance (W), para **aprender a movernos**.
  Columnas: `fecha, hora, mapa, accion, x0, y0, x1, y1, dt_s, dx, dy, dist, rumbo_grados`.
  Mide cuánto cambian las coordenadas en cuánto tiempo (nuestra velocidad real).

Sin coordenadas calibradas, `x`/`y` quedan vacías (se registra igual el resto). Todo es
*append-only* y tolerante a fallos: registrar nunca debe tumbar el bot.
