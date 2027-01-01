@echo off
rem Lanzador de LEVEO v3.0 (interfaz grafica).
rem Usa pythonw por ruta COMPLETA: cmd corrompe el acento de la carpeta,
rem asi que no dependemos de 'cd' ni de rutas relativas.
start "" "C:\Program Files\Python312\pythonw.exe" "%~dp0gui.py"
