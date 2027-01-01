# Mapa de bichos y notas de juego — LEVEO

> Conocimiento acumulado para trazar rutas de farmeo. Se amplía con cada sesión.

## Personaje de pruebas
- **Rick Harris** — Tauren Cazador (Hunter). Nivel 1 al iniciar el proyecto.
- Poder **1** = disparo/auto-ataque a distancia (rifle). Poder **2** = cuerpo a cuerpo.

## Zona actual: "Mesa de la Nube Roja" (Red Cloud Mesa, Mulgore)
Zona de inicio Tauren. Llanura abierta con árboles dispersos.

### Bichos observados
| Bicho | Nivel | Reacción | Notas |
|---|---|---|---|
| **Zancudo de llanura** (Plainstrider) | 1–2 | Neutral (nombre **amarillo**) | Deambulan por la pradera. No atacan al acercarse, pero **contraatacan** al ser disparados. Fáciles pero pueden venir de a 2. |

### Coordenadas observadas (bajo el minimapa)
- Pradera de farmeo (Zancudos): **~45–46, 61–84**
- Cementerio / Ángel de la Resurrección: **~42.6, 78.3** (al norte de la pradera)

> El número de coordenadas vive bajo el minimapa (ej. `45.8, 84.4`). Para leerlo
> automáticamente hace falta que WoW esté **al frente** (si otra ventana tapa el
> minimapa, no se ve). Lectura automática de coords = pendiente (OCR de dígitos).

### Rutas (por trazar)
- [ ] Circuito por la pradera ~45,80 fijando Zancudos uno a uno.
- [ ] Marcar puntos de reaparición (respawn) de los Zancudos.

---

## Notas de jugabilidad WoW (aprendidas)
- **Nombre ROJO** = hostil (ataca al acercarse). **AMARILLO** = neutral (solo si lo atacas). **VERDE** = amistoso.
- **Tab** fija al enemigo más cercano **al frente**; hay que estar relativamente cerca y mirando hacia él.
- **Clic en el piso** mueve al personaje (click-to-move activado). **Clic en un bicho** lo selecciona.
- **Clic en nuestro propio marco** nos selecciona a nosotros mismos (se usa tras matar, para limpiar el cadáver).
- **A/D** giran, **Q/E** son strafe, **W/S** adelante/atrás.
- Al **morir** aparece el **Ángel de la Resurrección** (modo fantasma, pantalla gris-azul).
  A **nivel < 10 NO hay penalización** por resucitar en el cementerio (lo confirma el juego).

## ⚠️ Aprendizaje de QA (muy importante)
En las primeras pruebas el bot **mató al Zancudo y contó +1**, pero el personaje
**murió** después (2 Zancudos a la vez, o quedó recibiendo golpes mientras el bot
esperaba el siguiente objetivo). Quedó registrado un kill con *"mi vida 4%"*.

✅ **RESUELTO en v3.0:** se añadió el **Agente 0 · Supervivencia** con prioridad
máxima. Lee NUESTRA barra de vida y, si baja de `flee_hp` (35%), deja de pelear,
suelta el objetivo y huye si lo siguen golpeando; no vuelve a farmear hasta
regenerar a `survive_until` (80%). Ajustable en `config.json`.
