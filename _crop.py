# Herramienta de inspeccion: recorta _cal_full.png, amplia y dibuja rejilla
# de coordenadas ABSOLUTAS (de pantalla real) para leer pixeles exactos.
import sys, cv2, numpy as np
x, y, w, h = map(int, sys.argv[1:5])
scale = int(sys.argv[5]) if len(sys.argv) > 5 else 4
img = cv2.imread("_cal_full.png")
crop = img[y:y+h, x:x+w].copy()
big = cv2.resize(crop, (w*scale, h*scale), interpolation=cv2.INTER_NEAREST)
# rejilla cada 10 px originales
for cx in range(0, w+1, 10):
    col = cx*scale
    c = (0,0,255) if (x+cx) % 50 == 0 else (60,60,60)
    cv2.line(big, (col,0), (col,h*scale), c, 1)
    if (x+cx) % 50 == 0:
        cv2.putText(big, str(x+cx), (col+1, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0,0,255), 1)
for cy in range(0, h+1, 10):
    row = cy*scale
    c = (0,0,255) if (y+cy) % 50 == 0 else (60,60,60)
    cv2.line(big, (0,row), (w*scale,row), c, 1)
    if (y+cy) % 50 == 0:
        cv2.putText(big, str(y+cy), (2, row+12), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0,255,255), 1)
cv2.imwrite("_crop.png", big)
print("saved _crop.png region", [x,y,w,h], "scale", scale)
