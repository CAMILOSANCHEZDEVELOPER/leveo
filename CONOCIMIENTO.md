# 🧠 LEVEO — Base de conocimiento completa

> Documento maestro para que **cualquier IA** (incluido Claude en otro PC) entienda el
> proyecto **de cero y por completo**: el juego, cómo inyectamos teclas con DirectX, la
> visión por computadora, la lógica de los agentes, qué ha funcionado, qué falta y cómo
> está calibrado. Es la memoria técnica del proyecto. Escrito en español, detallado a
> propósito. (Fecha de referencia: 2026-12-31. Versión del programa: **v5.2**.)

---

## 0) Qué es LEVEO y para qué

LEVEO es un **bot de combate por visión por computadora** para **World of Warcraft: Forever**.
Propósito declarado por el usuario: **investigación y pruebas de QA** de automatización por
visión, antes de cualquier despliegue. El personaje es un **Cazador (Hunter) Tauren**
("Rick Harris" / cuenta "Cuervo 49"), en **Mulgore → Mesa de la Nube Roja**.

El objetivo funcional: el personaje **camina solo**, **detecta bichos**, **los engancha**,
**pelea de frente**, **detecta la muerte (0% vida)**, **despoja** y **sigue**. Debe poder
correr de forma **autónoma y fluida** durante horas (una madrugada / 24 h) sin cruzarse los
comandos.

### El juego: "WoW Forever"
- Es un juego **OFICIAL de Blizzard**, estilo **Classic+** (reimagina Kalimdor y Reinos del
  Este y añade zonas nuevas como "Zephras Isle"). **NO es un servidor privado.** Salió el
  **2026-11-04**.
- Implicación importante: usamos **solo** técnicas externas (ver pantalla + teclado/ratón
  sintético). **No** tocamos la memoria ni el proceso del juego.

---

## 1) Restricciones DURAS (reglas del usuario, siempre vigentes)

1. **NO inyección de código** ni lectura de memoria del juego. Solo:
   - **Capturar pantalla** (mss + OpenCV).
   - **Teclado/ratón sintético** vía `SendInput` (DirectX-compatible).
2. **NO pulsar ESC durante el farmeo.** ESC abre el menú de desconexión de WoW. La ventana
   de **despojo se cierra sola al alejarnos**, así que nunca se usa ESC para cerrarla.
3. **No atacar sin objetivo real.** Las teclas de ataque (1–9) solo se pulsan cuando hay
   barra de vida de objetivo. Sin objetivo → cero teclas.
4. La **ventana del programa (GUI) no debe tapar** las zonas que el bot lee de WoW (marcos
   de vida, objetivo, minimapa/coordenadas). Por eso la GUI va arriba-izquierda y compacta.
5. Tras **cada cambio** del programa: **relanzar la GUI y mostrar la versión** en pantalla.
6. El carácter inicial de la carpeta (`´Proyecto leveo`, con acento) **rompe `cv2.imread/
   imwrite`** con rutas Unicode → usar SIEMPRE `imgio.imread_u` / `imgio.imwrite_u`.

---

## 2) DirectX y la inyección de teclas (por qué y cómo)

### El problema
Los juegos con DirectX (DirectInput / Raw Input) **ignoran los mensajes de ventana** tipo
`WM_KEYDOWN`/`WM_CHAR` (lo que usan `SetKeyState`, `keybd_event` con VK, o librerías que
envían mensajes). Por eso "la W no la recibe" si se intenta por mensajes. Además **no**
queremos inyectar en el proceso (regla dura).

### La solución: `SendInput` con SCANCODES de hardware
En `input_dx.py` usamos `SendInput` (Win32) con `KEYEVENTF_SCANCODE`, es decir enviamos el
**scancode físico** de la tecla, como si viniera del teclado real. Así el juego **sí** lo
recibe. Detalles:
- `KEYEVENTF_SCANCODE`: el evento lleva el **scancode**, no el virtual-key.
- `KEYEVENTF_KEYUP`: para soltar la tecla.
- `KEYEVENTF_EXTENDEDKEY`: para teclas extendidas (flechas, etc.).
- El ratón también por `SendInput` (`MOUSEEVENTF_MOVE/LEFTDOWN/LEFTUP/RIGHTDOWN/RIGHTUP`).

### Tabla de SCANCODES usada (set 1, hex→dec como en el código)
```
1=2  2=3  3=4  4=5  5=6  6=7  7=8  8=9  9=10  0=11
w=17  a=30  s=31  d=32  q=16  e=18  r=19  f=33
tab=15  space=57  esc=1  left=75  right=77  up=72  down=80
shift=42  ctrl=29  alt=56
```

### API de `input_dx.py` (lo que el motor usa)
- `key_down(name)` / `key_up(name)`: mantener/soltar una tecla (clave para caminar fluido).
- `hold(name, seconds)`: `key_down` → `sleep` → `key_up` (movimiento por tiempo).
- `tap(name)`: pulsación corta (teclas de ataque 1–9).
- `move_to(x, y)` / `move_human(x, y, speed)`: mover el ratón (humano = curva + micro-temblor).
- `move_human_scan(x, y, probe, dwell, step_px, jitter)`: mueve el ratón de forma humana y
  llama `probe()` **en CADA micro-paso**; si `probe()` devuelve True (p.ej. el cursor se
  volvió espada), **se detiene ahí** y devuelve ese píxel. Es la base de la detección de
  bichos "en todo el trayecto" (antes solo mirábamos los extremos y se escapaban).
- `right_click(x, y)` / `left_click(x, y)`: clics.
- `turn(px, anchor)`: giro de cámara por arrastre de ratón (independiente de keybinds;
  usado para encarar en combate).
- `ensure_foreground(title)` / `is_foreground(title)` / `get_foreground_title()`: foco.
- `get_client_rect` / `get_window_rect`: geometría de la ventana de WoW.

---

## 3) Teclas de movimiento (¡CRÍTICO y autodetectable!)

Config de este personaje (puede variar entre personajes):
- **w** = adelante, **s** = atrás.
- **a / d** = **STRAFE** (andar de lado izquierda/derecha). **NO giran.**
- **q / e** = **GIRAR** (q = girar a la izquierda, e = girar a la derecha).

> ⚠️ **Muy importante:** en algunos personajes estas teclas están **configuradas al revés**
> (lo que gira con lo que se mueve de lado, o el sentido de q/e invertido). **El programa
> debe detectar automáticamente qué tecla hace qué y adaptarse**, sin que el usuario lo
> configure a mano.

### Cómo se autodetecta el sentido del giro
El navegador mide el **rumbo real** por el cambio de coordenadas (leídas bajo el minimapa)
y lo compara con el giro que aplicó. Si el rumbo va **al revés** del esperado **2 veces
seguidas**, **invierte la tecla de giro** (`_turn_pos_key` ↔ `_turn_neg_key`). Así no
importa cómo estén configuradas: aprende solo. Ver `engine._walk_move` (`_cmd_sign`,
`_turn_miss`, `_turn_pos_key`).

### Giro calibrado
- **1.25 s de mantener la tecla de giro = 180°** → `turn_deg_per_sec = 144`.
- Para girar N grados exactos: mantener la tecla `N / 144` segundos (`_turn_degrees`).
- La media vuelta (180°) de la "maniobra de espalda" usa esto.

---

## 4) Visión por computadora

- **Captura:** `vision.grab(region)` / `grab_full()` (mss). Regiones en **fracciones**
  (0..1) del **área cliente** de WoW (`relative_regions=true`), convertidas a píxeles con
  `GetClientRect`. Así el bot **se adapta a cualquier tamaño/posición de ventana o
  resolución** sin recalibrar.
- **Vida del OBJETIVO** (`vision.target_health`): primero un **gate por brillo** del marco
  (`target_frame_present`): sin objetivo, el recuadro bajo la barra es "mundo" claro; con
  objetivo es UI oscura (umbral `target_frame_dark_max`). Luego mide la fracción de barra
  por **máscara HSV** (verde+amarillo+rojo). Esto evita confundir el **pasto verde** con una
  barra llena (bug real que tuvimos).
- **Vida PROPIA** (`vision.player_health`): fracción de píxeles "vivos" (saturados y
  brillantes) en `player_health_region`.
- **Coordenadas** (OCR bajo el minimapa, `engine._read_coords`): `vision.coords_mask` aísla
  el **texto blanco** del pasto (que es amarillo-verde saturado) con `(S<70)&(V>165)`; luego
  se hace match de **plantillas de dígitos** (`templates/digits_coords/0..9.png`), se
  **agrupan** por el hueco grande de la coma en `X | Y`, y como WoW muestra 1 decimal,
  `valor = dígitos/10`. Calibrado y leyendo en vivo (p.ej. 48.9, 86.5).
- **"De espaldas"** (`vision.facing_error`): detecta el **texto ROJO** "debes estar de
  frente a tu objetivo" (franja centro-arriba, UIErrorsFrame) por máscara roja HSV. Señal de
  que nos pegan por la espalda / no encaramos.
- **En combate** (`vision.in_combat`): compara `combat_region` con `templates/combat_icon.png`
  (las "espadas" del marco) por `matchTemplate`. Devuelve True/False, o **None si no está
  calibrado** (entonces el motor usa el respaldo = `facing_error`). **PENDIENTE de calibrar
  en vivo** (capturar el icono mientras se pelea), igual que se hizo con el cursor/espada y
  la bolsa de botín.

---

## 5) Detección de bichos por el CURSOR (el corazón del sistema)

Idea: en WoW el **cursor cambia de forma** según lo que hay debajo (mano/flecha sobre el
mundo, **espada** sobre un enemigo atacable, **engranaje** sobre mina/hierba, **bolsa**
sobre un cadáver despojable).

- WoW Forever usa **cursor por hardware**, así que `GetCursorInfo` (Win32) **sí** ve la
  forma real del cursor. (Al principio temíamos que mss no capturara el cursor; la solución
  correcta es leer el **handle/imagen** del cursor por API, no del screenshot.)
- `cursor.py`: carga plantillas 32×32 (BGR) y `cursor.cursor_kind(threshold)` compara el
  cursor actual con las plantillas por `matchTemplate`, devolviendo la clase
  (`attack`/`normal`/`loot`/`gather`) y su puntaje.
- Plantillas guardadas (capturadas **en vivo**, verificadas con puntaje ~1.000):
  - `templates/cursor_attack.png` — **espada** (hay bicho atacable). ✅
  - `templates/cursor_normal.png` — mano/flecha (mundo). ✅
  - `templates/cursor_loot.png` — **bolsa** de botín (cadáver). ✅
  - `cursor_gather.png` — engranaje (mina/hierba). ⏳ **PENDIENTE** (capturar cuando
    aparezca una mina/hierba).
- **Barrido:** `move_human_scan` pasea el cursor y detecta en cada micro-paso. Velocidad
  ajustable por `cursor_scan_dwell` (pausa) y `cursor_scan_step` (paso en px). Más lento =
  más fiable; como ahora la visión corre **en paralelo** al caminar, se puede ir un poco
  más rápido sin perder calidad (valores actuales: step 11 px, dwell 0.03 s).

---

## 6) Movimiento fluido (qué ha funcionado)

- **Avanzar 3–4 segundos** por tramo va **bien y se siente fluido** mientras el cursor va
  **viendo la pantalla en paralelo**. (`walk_step`; ahora 2.0 s por defecto porque frenamos
  en seco al detectar, pero 3–4 s también funciona.)
- **Caminar y ver a la vez (concurrente):** un **hilo de visión** (`_sweep_worker`) pasea el
  cursor **mientras** el hilo principal mantiene **W** presionada (`key_down`/`key_up`).
  Esto da caminado fluido + vigilancia continua, en vez de "camina → para → escanea".
- **Frenar en seco + clic:** en cuanto el hilo ve la **espada**, **congela el cursor sobre
  el bicho** y avisa; el principal **suelta W al instante** y da **clic derecho justo ahí**
  → empieza el combate (el juego te lleva y te encara). Rápido, para que el bicho no escape.
- **En combate el cursor NO se pasea** (el hilo de visión solo actúa en fase CAMINAR). Evita
  el problema de "buscaba bicho mientras peleaba".
- **Registro de movimiento para aprender:** cada avance guarda una "foto" de las
  coordenadas (antes→después, dt, dx/dy, distancia, rumbo) en `datos/movimientos.csv`, para
  analizar nuestra velocidad real sesión a sesión y mejorar el desplazamiento.

### El círculo / anillo (recorrido)
- Caminamos trazando un **círculo** alrededor del punto de inicio, usando las **coordenadas
  reales** como referencia (el minimapa gira/mueve, por eso NO nos fiamos de su imagen para
  el radio; usamos las coordenadas X,Y).
- Giros **pequeños acumulados** ("banco"): el ángulo por ciclo ≈ trazada/Radio, así el
  círculo sale del **tamaño del anillo** elegido. Sin giros de 180° bruscos (eso hacía que
  pareciera que "caminábamos de espaldas").
- **Leash:** si nos alejamos más que el radio, giramos un poco más para cerrar y volver.
- **4 tamaños de anillo** (desde el punto de inicio): **Corta (×1)**, **Media (×2)**,
  **Larga (×3)**, **Minimapa** (el círculo que abarca el minimapa; `minimap_radius_coords`).
- Anillo **interno (½R)** ↔ **externo (R)** alternando por vuelta. La GUI muestra anillo
  actual, % de vuelta, coords, vueltas y ETA.

---

## 7) Arquitectura de 2 AGENTES (con traspaso duro)

Estado `phase`: `CAMINAR` (Agente 1) · `POSICIONAR`/`ATACAR` (Agente 2) · `—` (pausa).
El bucle principal (`engine._loop`) despacha: si `phase in (ATACAR, POSICIONAR)` → Agente 2
(`_do_attack`); si no → Agente 1 (`_do_walk`). Hay además un **hilo de visión** aparte.

### 🟢 AGENTE 1 · CAMINAR (`_do_walk`)
1. El hilo de visión barre el cursor en paralelo.
2. Camina con **W** (fluido) hasta que:
   - detecta **espada** → frena en seco → **clic derecho** justo ahí → **pasa al Agente 2**;
   - o termina el tramo → mide coords (registra movimiento) → **gira un poco** (círculo).
3. Si la vida propia < `flee_hp` (35%): **no engancha**, se retira (sin ESC).

### 🟡 AGENTE 2 · COMBATE (`_do_attack`) — **nunca camina en círculo aquí**
- **(A) ADQUIRIR:** tras el clic derecho el juego nos lleva al bicho. Esperamos a **leer la
  vida** del objetivo para confirmar que enganchamos (`_acquired`). **Nunca** damos por
  muerto sin haberlo visto vivo antes (`_seen_alive`) — esto arregló el bug de "muerte
  instantánea falsa" en modo directo. Si no enganchamos en `acquire_timeout` (6 s) **y no
  seguimos en combate**, volvemos a caminar.
- **(B) CON OBJETIVO VIVO:** si nos pegan de espaldas (`facing_error`) **giramos** para
  quedar de frente (`k.turn`); de frente, **atacamos** con las teclas 1–9 (cada una con su
  **cooldown** configurable). `giveup_timeout` (25 s) por seguridad.
- **(C) SIN OBJETIVO:**
  - Si **seguimos en combate** (`in_combat` calibrado, o respaldo `facing_error`): el bicho
    **sigue vivo** (probablemente a la espalda) → **maniobra de espalda** (no caminamos en
    círculo). Hasta `max_back_tries` (5) intentos.
  - Si **salimos de combate** y la vida era 0 → `_confirm_dead` (re-lee varias veces, y si
    vuelve el combate no cuenta muerte) → **+1 kill**, **despojar**, volver al Agente 1.

### 🔙 Maniobra de espalda (`_back_maneuver`) — idea del usuario
Perdimos el objetivo de frente pero seguimos en combate:
1. ¿Hay bicho **adelante** (`front_region`)? → lo **enganchamos**.
2. Si **no hay nadie adelante**: **avanzamos** unos segundos (`back_sep_secs`, el bicho queda
   a la espalda) → **giramos 180° exacto** (144°/s) → **reenganchamos** de frente.

### 🎒 Despojo (`_loot`)
- Busca la **bolsa** (`cursor_loot`) en **espiral** alrededor del punto de enganche y hace
  **clic derecho justo encima** (auto-loot activado en WoW). Espera `loot_wait` (1.5 s) y
  sigue. La ventana se cierra sola al alejarnos. **Sin ESC.**

### Modos del agente (A/B para comparar)
- **1 preciso:** se posiciona **de frente** antes de atacar · huye a 35%.
- **2 directo:** **ataca al instante** al enganchar (dispara mientras se acerca) · huye a 25%.
- Se cambian en caliente desde la GUI (`set_profile`). Flag interno `attack_immediately`.

---

## 8) Recolección (mina / hierba / despojo)

- **Despojar**: ✅ activo (cursor_loot calibrado).
- **Recoger mina / hierba**: checks en la GUI; comparten el **cursor de engranaje**
  (`cursor_gather`, ⏳ pendiente de capturar). Cuando aparezca una, se calibra y se activan.

---

## 9) Interfaz (GUI, `gui.py`)

Muestra (sin tapar lo que el bot lee): **versión**, **FASE** (① AGENTE 1 · CAMINAR / ②
AGENTE 2 · POSICIONAR / ② AGENTE 2 · ATACAR / EN PAUSA), **círculo** con anillo interno/
externo y punto de posición, **coordenadas** inicial/actual, **vueltas**, **% de vuelta**,
**ETA**, **contador de bichos** y **bichos/hora**, **mi vida / vida objetivo** (roja si hay
peligro), **cooldowns por tecla 1–9** (Aplicar), **Anillo** (Corta/Media/Larga/Minimapa),
**Modo** (1 preciso / 2 directo), **selector de mapa** (por **continente**: Todos/Kalimdor/
Reinos del Este/Zephras Isle + **buscador** que filtra al escribir, sin tildes ni
mayúsculas), checks de **recolección**, y botones **Histórico**, **Mapa**, **🧭 Calibrar**,
**✕ Cerrar** (la X también cierra; ambos hacen `engine.shutdown`).

### 🧭 Ventana de calibración
Botones para **girar** (q/e) en varios escenarios de tiempo (para hallar el 180° exacto),
**grados/seg** (aplicar), **strafe** (a/d), **avanzar** (w/s) y **↩ 180° + pasos atrás**.
Sirve para calibrar el giro y el avance en vivo.

---

## 10) Datos / memoria (aprendizaje)

Carpeta `datos/` (CSV legibles en Excel; se generan en runtime, **no** se versionan):
- `sesiones.csv`: una fila por Iniciar→Detener (`inicio, fin, duracion_s, kills, mapa`).
- `eventos.csv`: bichos/nodos/despojos/obstáculos con `fecha, hora, tipo, mapa, x, y, extra`.
- `movimientos.csv`: una fila por avance — `fecha, hora, mapa, accion, x0, y0, x1, y1,
  dt_s, dx, dy, dist, rumbo_grados` (para **aprender a movernos**).
- `zonas.json`: "cerebro" de mapas/zonas (continente, nodos, etc.).
- `mapa_db.csv`: base de datos de mapas/coordenadas de referencia.

La GUI tiene paneles **Histórico** (kills por sesión, filtros por fecha/hora/cantidad, orden)
y **Mapa** (nodos/bichos con X,Y por mapa).

---

## 11) Archivos del proyecto

- `gui.py` — interfaz (Tkinter), versión, lanza el motor, paneles.
- `engine.py` — **cerebro**: bucle, 2 agentes, hilo de visión, caminado, combate, despojo,
  navegación por coords, calibración, logging.
- `vision.py` — captura + visión (vida objetivo/propia, coords, de-espaldas, en-combate).
- `input_dx.py` — teclado/ratón por `SendInput` + scancodes (DirectX-compatible).
- `cursor.py` — detección de la **forma del cursor** (espada/mano/bolsa/engranaje).
- `datos.py` — persistencia CSV (sesiones/eventos/movimientos).
- `paneles.py` — paneles de Histórico/Mapa de la GUI.
- `calibrar.py` — calibración inicial de regiones (vida, objetivo, coords, cursor).
- `digit_ocr.py` — OCR de dígitos (coords/nivel) por plantillas.
- `imgio.py` — `imread_u`/`imwrite_u` (rutas con acentos, ¡imprescindible aquí!).
- `config.json` — toda la configuración/calibración (ver abajo).
- `zonas.json`, `mapa_db.csv`, `mapa_bichos.md` — conocimiento de mapas/bichos.
- `templates/` — plantillas (cursor, dígitos).
- `iniciar lvl.bat` — lanzador (doble clic) que abre la GUI con `pythonw` por ruta completa.

---

## 12) `config.json` — claves importantes

- **Regiones** (fracciones 0..1): `target_frame_region`, `target_health_region`,
  `player_health_region`, `coords_region`, `facing_error_region`, `sweep_region` (barrido
  de bichos, ancho casi toda la pantalla), `front_region`/`back_region` (frente/espalda),
  `combat_region` (para in_combat; aún sin definir → usa respaldo), `turn_anchor`.
- **Movimiento:** `walk_step` (s por tramo), `walk_turn_deg/_exec_min/_max`,
  `turn_leash_gain`, `move_eps`, `wp_reach*` (tolerancia de waypoint proporcional a la
  trazada), `ring_radius`, `minimap_radius_coords`.
- **Giro:** `turn_deg_per_sec` (**144**, calibrado 1.25 s = 180°), `turn_gain`, `turn_max`,
  `back_steps_secs`.
- **Combate:** `abilities` (cooldown por tecla 1–9), `dead_threshold`, `engage_wait`,
  `acquire_timeout`, `giveup_timeout`, `dead_confirm_reads/_gap`, `turn_cooldown`, `face_px`,
  `attack_immediately` (modo directo), `back_sep_secs`, `max_back_tries`, `combat_match_min`.
- **Cursor/visión:** `cursor_threshold`, `cursor_scan_dwell`, `cursor_scan_step`,
  `cursor_scan_jitter`, `cursor_speed`.
- **Despojo/recolección:** `loot_enabled`, `loot_wait`, `loot_search_radius/_step/_dwell`,
  `gather_mineral`, `gather_herb`.
- `relative_regions: true` — regiones en fracciones (adaptable a cualquier ventana).

---

## 13) Historial de problemas RESUELTOS (lecciones)

1. **"La W no la recibe"** → usar `SendInput` con **scancodes** (DirectX), no mensajes/VK.
2. **Atacaba sin objetivo** → las teclas 1–9 solo se pulsan si hay barra de vida de objetivo.
3. **Pasto verde = "vida llena" falsa** → gate por **brillo del marco** antes de medir barra.
4. **No detectaba bichos** → barrido **continuo** (`move_human_scan`) que mira en **cada
   micro-paso**, no solo en los extremos; cursor por **hardware** legible por API.
5. **Despojo a ciegas** → capturar `cursor_loot` y buscar la **bolsa** antes del clic.
6. **Círculo diminuto / se alejaba a radio 78** → navegación por **coords** + `wp_reach`
   proporcional a la trazada (fiel al tamaño del anillo).
7. **Caminado errático / "caminar de espaldas"** → era confundir **strafe (a/d)** con
   **giro (q/e)**; ahora giro con q/e + **autodetección** del sentido; y ciclo simple
   avanzar→ver→girar poco.
8. **"Seleccionaba el bicho y seguía caminando"** → **traspaso duro** a Agente 2; no dar por
   muerto sin `_seen_alive`; modo directo ya no da muerte instantánea falsa.
9. **Cursor se paseaba en combate** → el hilo de visión **solo** actúa en fase CAMINAR.
10. **La GUI tapaba los marcos de WoW** → GUI compacta arriba-izquierda que no cubre lo leído.

### Lo que FALTA / pendiente
- Calibrar **`cursor_gather`** (mina/hierba) y **`combat_icon`** (espadas de combate en el
  marco) en vivo.
- **Prueba en vivo** completa del combate y de la maniobra de espalda (hecha en simulación).
- Hueco conocido: con `in_combat` sin calibrar, si se pierde la **selección** con el bicho
  vivo **de frente** (raro), podría contarlo como muerto; el icono de combate lo blindaría.

---

## 14) Cómo ejecutar

1. Abrir **WoW en ventana** (no exclusivo), con la UI visible (marcos de vida, objetivo,
   coordenadas bajo el minimapa).
2. Una vez: `py -3.12 calibrar.py` (calibra regiones). Para cursores/combate, capturar en
   vivo cuando aparezcan (espada, bolsa, engranaje, icono de combate).
3. Lanzar: doble clic en **`iniciar lvl.bat`** (o `py -3.12 gui.py`).
4. En la GUI: poner cooldown de la tecla 1 (y 2/3), elegir **Anillo** y **Modo**, y
   **▶ Iniciar**. Detener/Cerrar cuando se quiera.

---

## 15) Notas para otra IA que analice esto

- **Concurrencia:** hay 2 hilos relevantes — el **bucle principal** (camina/pelea, un solo
  flujo, sin cruces) y el **hilo de visión** (`_sweep_worker`) que **solo** mueve el cursor
  en fase CAMINAR. La sincronización es por `threading.Event` (`_scan_found`) + el flag de
  fase. En combate el worker queda **quieto**.
- **Estado del combate:** variables clave — `_acquired` (fijamos objetivo), `_seen_alive`
  (lo vimos vivo), `_back_tries` (intentos de reenganche), `_engage_start` (reloj), y la
  señal `still_combat = in_combat ?? facing_error`.
- **No fiarse del minimapa como imagen** para el radio: usar **coordenadas X,Y** (OCR).
- **Todo es tolerante a fallos**: registrar/leer nunca debe tumbar el bot; las lecturas de
  visión pueden fallar un frame y se reintenta.
- **Adaptabilidad de teclas:** nunca asumir que q/e giran y a/d hacen strafe; **detectarlo**
  midiendo el efecto real sobre las coordenadas e invertir si hace falta.

---

*Fin del documento. Mantener actualizado con cada versión (ver README.md para el changelog
por versión).*
