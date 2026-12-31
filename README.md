# ⚔ LEVEO — bot de combate por visión para WoW Classic

### 🏷️ Versión actual: **v2.7** (última)

**Desarrollado por Cuervo 49** · proyecto de **investigación y QA** sobre automatización
por visión por computadora en un **servidor privado propio** de WoW Classic.

> Esta es la versión **v2.7**: arquitectura de **6 agentes** (Caminante, Cazador,
> Defensa, Encarar, Supervisor, Acercador) + detección de muerte. Es la versión
> de referencia del proyecto.

> LEVEO **NO inyecta código ni lee la memoria del juego**. Solo **mira la pantalla**
> (captura + OpenCV) y envía **teclado virtual** con `SendInput` por *scancodes*
> (compatible con DirectX, que ignora las teclas virtuales normales).

---

## 🧠 Arquitectura: 6 agentes que se turnan

Un solo programa con una máquina de estados. Los agentes nunca pelean por el
teclado: en cada momento manda el que corresponde a la situación.

| Fase | Agente | Qué hace |
|------|--------|----------|
| 1 | **Caminante** | Patrulla la zona en **círculo suave** buscando un bicho (Tab). |
| 2 | **Cazador** | Dispara (**1**) y remata; mele con el **poder 2** en ciclo. **Quieto** una vez que pega. |
| 3 | **Defensa** | Si nos atacan mientras caminamos, **para** al personaje y responde. |
| 4 | **Encarar** | Si no estamos de frente (letrero rojo de WoW), **gira en sitio** hasta encarar. |
| 5 | **Supervisor** | Vigila que la **fase sea la correcta** y corrige incoherencias. |
| 6 | **Acercador** | De frente pero sin rango: **avanza** hacia el bicho hasta poder dispararle. |

Reglas de oro: **pelear 1 a 1**, **quieto mientras se golpea**, nunca disparar sin
objetivo, y **detectar la muerte** para parar y esperar resurrección.

---

## 📁 Piezas

| Archivo | Rol |
|---------|-----|
| `engine.py` | Cerebro: los 6 agentes + detección de muerte. |
| `vision.py` | Visión: objetivo, vidas, letrero "frente a ti", poderes. |
| `input_dx.py` | Teclado DirectX (SendInput + scancodes) y foco de ventana. |
| `gui.py` | Interfaz **LEVEO** (panel de agente activo, contador, niveles, horario). |
| `farmear.py` | Runner headless: corre el motor y registra `_estado.txt`. |
| `digit_ocr.py` | OCR por plantillas (nivel / coordenadas). |
| `imgio.py` | Lectura/escritura de imágenes robusta a rutas no-ASCII. |
| `calibrar.py` | Calibración de las regiones de la pantalla → `config.json`. |

## ▶ Uso

```
py -3.12 gui.py        # interfaz
py -3.12 farmear.py    # headless (segundo plano)
```

Requisitos: Python 3.12, `opencv-python`, `numpy`, `mss`. WoW en ventana visible y
sin tapar la UI (marcos arriba-izquierda, minimapa, barra de poderes).

---

*Proyecto de investigación/QA en servidor propio. Úsese de forma responsable.*
