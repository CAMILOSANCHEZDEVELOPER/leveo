# LEVEO — Bot de combate por visión para WoW Classic (servidor propio / QA)

Herramienta de **pruebas QA** para automatizar la rotación de combate de un
cazador en **tu propio servidor** de WoW Classic. **No inyecta código ni lee
memoria del juego**: solo *mira la pantalla* (visión por computadora) y *simula
teclas de teclado* compatibles con DirectX.

> ⚠️ Pensado para tu servidor privado / entorno de pruebas. En servidores
> oficiales de Blizzard automatizar el juego viola los Términos de Servicio y
> puede banear la cuenta.

---

## Cómo funciona (en equipo)

1. **Tú (o Claude controlando el PC)** te mueves y **seleccionas** el mob (Tab o clic).
2. **El bot ve** que el marco de objetivo apareció arriba → empieza a atacar:
   - **Poder 1** = Auto Shot (ataque automático). Lo pulsa **una vez** y queda en
     auto (borde amarillo). Si ya está activo, no lo repite.
   - **Poder 2** = cuerpo a cuerpo. Lo pulsa **cada vez que sale del cooldown**
     (detecta cuándo el icono deja de estar oscuro).
3. Cuando el objetivo **se queda sin vida**, el bot **para** y espera al siguiente.

---

## Instalación (una vez)

Abre PowerShell en esta carpeta y ejecuta:

```powershell
py -3.12 -m pip install -r requirements.txt
```

## Calibración (una vez, o si mueves la UI)

1. Abre WoW en **modo ventana** 1920×1080 (ideal).
2. **Selecciona un mob** (que se vea el marco de objetivo y su barra de vida arriba).
3. Que el **poder 2 esté listo** (sin cooldown).
4. Ejecuta y dibuja los 4 recuadros que te pide:

```powershell
py -3.12 calibrar.py
```

Guarda todo en `config.json` y un recorte en `templates/target_frame.png`.

## Verificar que "ve" bien

Con un mob seleccionado, deja WoW visible y corre:

```powershell
py -3.12 vision.py
```

Debe mostrar `objetivo=True`, la `vida` bajando al golpear, `poder2_listo` y `auto`.

## Lanzar el bot

```powershell
py -3.12 bot.py
```

- Pon el **foco en la ventana de WoW**.
- **F8** = iniciar / pausar · **F9** = salir.
- Selecciona un bicho → el bot lo mata → pasas al siguiente y lo seleccionas.

---

## Archivos

| Archivo | Qué hace |
|---|---|
| `input_dx.py` | Teclas **scancode** vía `SendInput` (DirectX las recibe; las virtual-key no). |
| `vision.py` | Captura pantalla + detecta objetivo, vida, cooldown, auto-ataque. |
| `bot.py` | Bucle principal con la rotación 1/2. |
| `calibrar.py` | Define las regiones de pantalla → `config.json`. |
| `config.json` | Regiones y parámetros (se crea al calibrar; editable). |
| `templates/` | Imagen de referencia del marco de objetivo. |

## Ajustes útiles (`config.json`)

- `target_match_threshold` (0.60): sube si da falsos positivos, baja si no detecta el objetivo.
- `dead_threshold` (0.04): % de barra para considerar muerto el mob.
- `melee_min_interval` (1.5): segundos mínimos entre usos del poder 2.
- `hp_green_lo/hi`: rango HSV del verde de la barra de vida (ajusta si tu UI tiene otro color).

---

## Notas rápidas de WoW (jugabilidad)

- **Nombre ROJO** = hostil (te ataca al acercarte). **AMARILLO** = neutral (no ataca
  si no lo atacas tú). **Verde** = amistoso.
- **Tab** selecciona el enemigo más cercano al frente (hay que estar **cerca**).
- Cazador: abre con **Auto Shot** a distancia; al llegar cuerpo a cuerpo sigue con
  el ataque de melé. Mantén distancia para aprovechar el arma de distancia.
- Coordenadas bajo el minimapa (ej. `45.6, 80.5`) sirven para memorizar rutas y
  dónde reaparecen los mobs.

---

## Próximos pasos (hoja de ruta)

- Añadir más poderes con sus cooldowns (detección por barrido radial del icono).
- Auto-targeting con Tab cuando no haya objetivo (opcional).
- Registro de rutas por coordenadas para farmeo por zonas.
