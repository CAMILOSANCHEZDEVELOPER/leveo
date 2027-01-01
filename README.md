# ⚔ LEVEO — bot de combate por visión para WoW Classic

### 🏷️ Versión **v5.2** — aprende a moverse + zona espalda + no caminar en combate

> **Novedades v5.2**
> - 📒 **Aprende a moverse:** en cada avance toma una "foto" de las coordenadas
>   (antes→después, dt, dx/dy, distancia, rumbo) y lo guarda en **datos/movimientos.csv**
>   para analizar nuestra velocidad sesión a sesión.
> - 🔙 **Zona "espalda":** si perdemos el objetivo de frente pero **seguimos en combate**,
>   miramos si hay bicho **adelante** (lo enganchamos); si **no hay nadie adelante**,
>   avanzamos unos segundos (el bicho queda atrás), **giramos 180° exacto** (calibrado)
>   y lo encaramos. Hasta `max_back_tries` intentos antes de rendirse.
> - ⚔ **No volver a caminar mientras haya combate:** el bicho **no se da por muerto**
>   mientras sigamos en combate. Señal de combate: el indicador de **espadas del marco**
>   (`in_combat`, calibrable) y, de respaldo, el aviso rojo *"de espaldas"*. Solo al
>   **salir de combate** con vida 0 → muerte, despojo y vuelta al Agente 1.
> - 🧪 Validado en simulación con **8 escenarios** (kill normal, bicho a la espalda,
>   perder objetivo pero seguir en combate, clic fallido, etc.) sin cruces de comandos.
>
> *(Pendiente opcional: calibrar en vivo el icono exacto de "espadas en combate" para
> blindar el caso raro de perder la selección con el bicho vivo de frente.)*

### 🏷️ Versión **v5.1** — Agente 1 FLUIDO: camina y ve a la vez (frena en seco)

> **Novedades v5.1**
> - 🧵 **Visión concurrente:** un hilo pasea el cursor **mientras el personaje camina**
>   (ya no es "camina → para → escanea"). Caminado más fluido y vigilancia continua.
> - 🛑 **Frena en seco + clic al instante:** en cuanto el hilo ve la **espada**, CONGELA
>   el cursor sobre el bicho, el personaje **suelta W de inmediato** y da **clic derecho
>   justo ahí** → pasa al Agente 2. Rápido, para que el bicho no se escape.
> - 👁 **En combate el cursor NO se pasea** (el hilo de visión solo actúa al caminar):
>   se acabó el "buscaba bicho mientras peleaba".
> - ⚡ **Cursor un poco más rápido** (paso 8→11 px, pausa 0.045→0.03 s) sin perder
>   fiabilidad, porque ahora la visión corre continua en paralelo.
> - *(Pendiente, propuesta ③):* Agente 2 más listo — detectar cuerpo a cuerpo y despojo
>   aún más rápido.

### 🏷️ Versión **v5.0** — DOS AGENTES con traspaso duro (Caminar / Combate)

> **Novedades v5.0 — arreglado "seleccionamos el bicho y seguíamos caminando"**
> El fallo: al enganchar en modo directo, como aún no se había leído la vida del
> objetivo (el personaje todavía corría hacia él), el bot creía que **ya estaba
> muerto** y volvía a caminar. Ahora hay un **traspaso duro** entre dos agentes:
>
> - **① AGENTE 1 · CAMINAR:** barre la pantalla con el cursor (visión por forma del
>   cursor), avanza y, al ver la **espada**, da **clic derecho** e inicia la pelea.
>   En cuanto da ese clic, **deja de caminar** y entrega el control.
> - **② AGENTE 2 · COMBATE:** (A) se acerca y **FIJA** el objetivo (espera a leer su
>   vida; no da por muerto a nadie sin haberlo visto vivo antes). (B) si el bicho
>   quedó a la espalda, **gira para quedar de frente**; de frente, **ataca** (teclas
>   1–9 con su cooldown). (C) detecta con precisión **0% de vida** (muerte confirmada
>   con varias lecturas, sin parpadeos) → **despoja** (clic derecho) → espera **1.5 s**
>   → **vuelve al Agente 1**.
> - El Agente 2 **nunca camina**; solo gira para encarar. Modos **1 preciso** (ataca
>   de frente) y **2 directo** (dispara mientras se acerca) siguen disponibles.

### 🏷️ Versión **v4.3** — caminado SIMPLE: avanzar → escanear → enganchar/girar

> **Novedades v4.3 — adiós a los giros raros**
> - 🚶 **Ciclo simple de caminado** (en vez del navegador por waypoints, que hacía
>   giros grandes y parecía "caminar de espaldas"): **1)** avanzar una trazada larga
>   de **W (4 s)** · **2)** parar y **escanear TODA la pantalla** (zona ancha) ·
>   **3)** si aparece la **espada → clic derecho YA** (antes de que el bicho se mueva) ·
>   **4)** si no hay bicho, **girar un poco (Q/E)** para ir trazando el círculo y repetir.
> - 🔄 **Giros pequeños "en banco":** el ángulo por ciclo ≈ trazada/Radio (así el círculo
>   sale del tamaño del anillo); se acumula y se gira solo cuando junta lo suficiente
>   para que el giro sea ejecutable. **Sin giros de 180° bruscos.**
> - 🪢 **Leash:** si nos alejamos más que el radio del anillo, gira más para cerrar y volver.
> - `walk_step` 4 s · zona de escaneo ensanchada a casi toda la pantalla.

### 🏷️ Versión **v4.2** — giro calibrado + círculo fiel + 2 modos de agente

> **Novedades v4.2**
> - 📐 **Giro calibrado: 1.25 s = 180° → 144°/seg** (`turn_deg_per_sec`). El navegador
>   gira los grados exactos con Q/E.
> - ⭕ **Círculo FIEL al tamaño del anillo:** la tolerancia de waypoint ahora es
>   proporcional al **tamaño de trazada real** (medido en vivo), así no corta esquinas y
>   sirve igual para el anillo grande que para el **minimapa** (chico). Validado en
>   simulación: R24→radio ~22.6, Minimapa R14→~13.0, interno R7→~7.1.
> - 🅰️🅱️ **2 modos de agente** (selector *Modo* arriba, A/B en vivo):
>   - **1 preciso:** se posiciona de frente antes de atacar · huye a 35%.
>   - **2 directo:** ataca al instante al enganchar · huye a 25%.
> - ↩ **180° + 3 s atrás** (`back_steps_secs`) para la respuesta a golpe por la espalda.

### 🏷️ Versión **v4.1** — teclas corregidas: GIRAR = Q/E (A/D era strafe)

> **Novedades v4.1 — el error de fondo del movimiento**
> - ⚠️ **A/D NO gira: es andar de lado (strafe).** Girar es **Q (izquierda) / E (derecha)**.
>   Por eso el caminado se veía raro: el navegador "giraba" con A/D y en realidad el
>   personaje se desplazaba de lado. **Ahora el navegador gira con Q/E.**
> - 🧭 **Calibración con VARIOS ESCENARIOS de giro:** botones de media vuelta con E a
>   distintos segundos (0.25 … 1.3 s). Haces clic en cada uno y dices cuál te deja
>   mirando **exacto hacia atrás**; de ahí sale la tasa **°/seg** (se guarda).
>   - También: giro libre q/e, **andar de lado** a/d, **avanzar** w/s, y *↩180°+atrás*.
> - 🎯 **El navegador gira los GRADOS EXACTOS** con la tasa calibrada (`turn_deg_per_sec`).

### 🏷️ Versión **v3.9** — caminado por waypoints (círculo de verdad)

> **Novedades v3.9 — se acabó irse a radio 78**
> - 🧭 **Navegación por waypoints + rumbo real:** el bot pone puntos sobre el círculo
>   de radio R alrededor del inicio y va de punto en punto **midiendo su rumbo real**
>   por las coordenadas. Gira lo justo hacia el siguiente punto y **avanza trazadas
>   largas**. Como siempre apunta a un punto que está *al radio del anillo*, **ya no se
>   dispara recto hacia afuera sin fin** (antes llegaba a radio 78 con objetivo 24).
> - 🔄 **Auto-aprende la dirección de giro:** compara el giro real con el esperado y, si
>   va al revés, invierte la tecla solo. Validado en simulación (converge con cualquier
>   polaridad y velocidad de giro).
> - 💍 **Anillo por POSICIÓN, no por tiempo:** completa el anillo **interno** (½ R) y
>   luego el **externo** (R) por waypoints recorridos; cuenta las vueltas de verdad.
> - 🎒 **Despojo tras CADA kill** con la bolsa calibrada (v3.8).

### 🏷️ Versión **v3.8** — despojo (loot) calibrado

> **Novedades v3.8 — la bolsa de botín ya se reconoce**
> - 🎒 **Plantilla de loot capturada en vivo** (`templates/cursor_loot.png`): el cursor
>   de **bolsa de botín** sobre un cadáver se detecta con parecido **1.000**. Antes esa
>   plantilla **no existía**, por eso el despojo iba a ciegas.
> - 🤖 **Despojo con puntería:** al matar, el bot **busca la bolsa** en espiral alrededor
>   del cadáver y hace **clic derecho justo encima** (auto-loot). Si no la encuentra, cae
>   al clic donde enganchó. Espera ~1.5s y sigue; la ventana se cierra sola al alejarnos
>   (**sin ESC**, como pediste).

### 🏷️ Versión **v3.7** — detección calibrada y verificada en vivo

> **Novedades v3.7 — la espada ya se detecta**
> - ✅ **Verificado en vivo:** el barrido real del bot detecta el cursor-espada sobre un
>   bicho con parecido **1.000** (atrapó bichos reales en (1130,511) y (825,527)). El fallo
>   era de **precisión/velocidad**, no de la plantilla: el bicho es pequeño y pasábamos
>   demasiado rápido/espaciado.
> - 🐢 **Más fino y con calma:** paso de **8px**, pausa de **0.045s** por micro-paso y
>   **rejilla densa** (7×14) — así caemos encima del bicho aunque sea chico.
> - 🎯 **Barrido enfocado al frente:** se concentra en la **zona central-frontal** (donde
>   están los bichos que podemos enganchar), no en toda la pantalla, para encontrarlos antes.

### 🏷️ Versión **v3.6** — detección continua (ya no se saltan bichos)

**Desarrollado por Cuervo 49** · proyecto de **investigación y QA** sobre automatización
por **visión por computadora** en **WoW Forever** (Classic+ oficial).

> **Novedades v3.6 — arreglo de la detección**
> - 🔎 **Causa del fallo:** antes solo mirábamos la forma del cursor en **unos pocos
>   puntos** de la rejilla, así que el mouse **pasaba por encima de los bichos entre
>   punto y punto sin mirar nunca ahí**.
> - ✅ **Arreglo:** `input_dx.move_human_scan` mueve el cursor **despacio, como humano**,
>   y revisa la forma del cursor **en CADA micro-paso de todo el trayecto**; apenas se
>   vuelve **espada**, se detiene ahí y engancha (clic derecho = combate seguro).
> - 🕸️ **Rejilla densa + serpentina:** 8×12 = 96 puntos, recorrido continuo sin saltos,
>   para no dejar huecos entre filas.
> - La plantilla de espada y el pipeline de lectura están **verificados**; el cursor
>   lee bien (normal/espada/recoger/despojar).

> **Novedades v3.5**
> - 🔵 **Círculos de verdad grandes** (se acabó el espiral diminuto). El caminado ahora
>   es por coordenadas en 3 estados: **salir** casi recto hasta el radio → **orbitar**
>   con giro suave → **correa** de regreso si te alejas. Camina más largo (`walk_step` 1.0,
>   `ring_secs` 150).
> - 📏 **4 tamaños de anillo** en la interfaz (distancia del circuito desde el inicio):
>   **Corta (×1)**, **Media (×2)**, **Larga (×3)** y **Minimapa** (= el círculo que abarca
>   el minimapa al activar; valor `minimap_radius_coords`, ajustable). El anillo interno es
>   la mitad del externo.
> - 🐢 **Mouse más lento y con calma:** `cursor_speed` 1600 y `cursor_settle` 0.12 — el
>   cursor se detiene lo justo en cada punto para **captar bien** la espada; ya no pasamos
>   por encima de los bichos sin registrarlos. Preferimos detectar bien a ir rápido.

> **Novedades v3.4**
> - 🎯 **Nada de disparar en movimiento ni “a lo loco”.** Flujo nuevo en 3 pasos:
>   **enganchar** (clic derecho) → **POSICIONAR de frente** (esperamos a tener objetivo
>   y a encararlo; si el bicho quedó a la espalda, **giramos**) → **ATACAR** solo cuando
>   ya estamos de frente. En plena pelea, si nos pegan de espaldas, giramos y seguimos.
> - 🗺️ **Selector de mapa mejorado:** filtro por **Continente** (Kalimdor, Reinos del
>   Este, Zephras Isle) + **buscador en vivo** que filtra la lista a medida que escribes,
>   **sin importar tildes ni mayúsculas**.
> - La interfaz muestra la nueva fase **◎ POSICIONANDO (de frente)**.

> **Novedades v3.3**
> - 🖱️ **Mouse humano:** el cursor recorre la pantalla con **curva, aceleración/frenado
>   y micro-temblor** (`input_dx.move_human`) — parece una persona buscando bichos, no un
>   robot. Velocidad configurable (`cursor_speed`).
> - 📐 **Se adapta a cualquier tamaño/posición de ventana y resolución:** con
>   `relative_regions: true`, todas las regiones y puntos de `config.json` son
>   **fracciones (0..1) del área cliente de WoW**, no píxeles fijos. En vivo se convierten
>   a píxeles según `vision.client_rect` (vía `GetClientRect`+`ClientToScreen`). Si mueves
>   o redimensionas WoW, el bot sigue leyendo bien **sin recalibrar**.
> - 🪟 **La ventana de LEVEO ya NO tapa lo que el bot lee** (marcos de vida, coords,
>   zona de barrido): se abre bajo los marcos (+8,+108) y compacta.
> - 🎯 **Coords recalibradas** (el texto bajo el minimapa va centrado; región más ancha).

> LEVEO **NO inyecta código ni lee la memoria del juego**. Solo **mira la pantalla**
> (captura + OpenCV), consulta la **forma del cursor** del sistema y envía
> **teclado/ratón virtual** con `SendInput` por *scancodes* (compatible con DirectX).
> Hace lo mismo que un humano: mirar, mover el ratón y pulsar teclas.

---

## 🧠 Cómo funciona (2 fases, sin complicaciones)

Se acabaron los 6 agentes. Ahora solo hay **dos fases** y un **vigilante**:

### 🟢 CAMINAR
Recorre la zona trazando un **círculo**: primero el **anillo interno** y luego el
**externo** (usando el minimapa como referencia de perímetro), y vuelve al punto de
partida. Mientras camina, **pasea el cursor** por la pantalla. Cuando el cursor se
convierte en **espada** (debajo hay un bicho), hace **clic derecho**: el juego te
lleva hasta el bicho y empieza el combate **de frente**.

### 🟡 ATACAR
**Solo** ataca si de verdad hay **barra de vida de objetivo** (esto arregla el bug de
"atacaba sin objetivo"). Ejecuta la rotación de teclas: **cada tecla 1–9 con su
propio cooldown** que configuras en la interfaz (0 = no usar). Empieza con la **1**
(disparo) y tú activas la **2**, **3**… cuando confirmes que pelea bien.

### 👁 Vigilante (lo único extra, y simple)
Si nos pegan **de espaldas** (WoW muestra el letrero rojo "frente a tu objetivo"),
**gira** para encarar y sigue atacando. Al morir el bicho: **+1 al contador**, barre
un cuadro cerca por si **otro bicho** nos está pegando; si lo hay, lo engancha; si no,
vuelve a **CAMINAR**.

🛟 **Seguridad:** si tu vida baja de `flee_hp` (35%), deja de pelear y se retira.

---

## 🖥 La interfaz muestra

- **FASE** actual (CAMINANDO / ATACANDO), siempre visible.
- Un **círculo con dos anillos** (interno/externo) y un punto que indica por dónde vas.
- **Anillo actual** y **% de la vuelta** completado.
- **Coordenadas** iniciales y actuales (si calibras `coords_region`).
- **Vueltas** dadas y **tiempo que falta** (ETA) para cerrar la vuelta.
- **Bichos muertos**, **bichos/hora**, tu vida y la del objetivo, tiempo activo.
- **Cooldown por tecla 1–9** (segundos) + botón *Aplicar teclas*.
- **Iniciar / Detener / Reiniciar / Cerrar** (la **X** también cierra).

---

## 📁 Piezas

| Archivo | Rol |
|---------|-----|
| `engine.py` | Cerebro: 2 fases (Caminar/Atacar) + vigilante + barrido de cursor. |
| `cursor.py` | Lee la **forma del cursor** (mano/espada) por API de Windows. |
| `vision.py` | Visión simple: barra de objetivo, vida propia, letrero de encarar. |
| `input_dx.py` | Teclado/ratón DirectX (scancodes), clic derecho, giro, foco. |
| `gui.py` | Interfaz **LEVEO** (círculo, anillos, coords, cooldowns, contador). |
| `digit_ocr.py` / `imgio.py` | OCR de coordenadas / imágenes con rutas no-ASCII. |
| `calibrar.py` | Calibra regiones **y** aprende el cursor espada/mano → `config.json`. |

## ⚙ Instalación y uso

```
py -3.12 -m pip install -r requirements.txt
py -3.12 calibrar.py     # una vez: regiones + cursor (con WoW abierto)
py -3.12 gui.py          # lanzar el bot  (o doble clic en "iniciar lvl.bat")
```

Comprobaciones útiles: `py -3.12 vision.py` (barras) y `py -3.12 cursor.py`
(debe decir `espada=True` al poner el ratón sobre un bicho).

---

*Proyecto de investigación/QA en servidor propio. Úsese de forma responsable.*
