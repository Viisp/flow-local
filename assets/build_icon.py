"""Compose l'icône finale : le tracé vient du logo généré sur Higgsfield (Recraft, vectoriel),
la tuile est dessinée ici pour avoir des bords parfaits."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

HERE = Path(__file__).resolve().parent
SRC = HERE / "logo-b.svg"
OUT = 2048
VERMILION, PAPER = (242, 84, 45), (245, 241, 234)

app = QGuiApplication(sys.argv)
q = QImage(OUT, OUT, QImage.Format_RGB32)
q.fill(Qt.white)
p = QPainter(q)
QSvgRenderer(str(SRC)).render(p, QRectF(0, 0, OUT, OUT))
p.end()
q.save(str(HERE / "_render.png"))
rgb = np.array(Image.open(HERE / "_render.png").convert("RGB")).astype(int)

orange = (rgb[..., 0] > 200) & (rgb[..., 1] < 140) & (rgb[..., 2] < 110)
ys, xs = np.where(orange)
x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
h = y1 - y0

# silhouette de la tuile ligne par ligne ; au milieu, le côté gauche est droit (le tracé y entre par le bord)
inside = np.zeros(orange.shape, dtype=bool)
for y in range(y0, y1):
    row = np.where(orange[y])[0]
    if row.size == 0:
        continue
    left = x0 if (y0 + 0.3 * h) < y < (y0 + 0.7 * h) else row.min()
    inside[y, left:row.max() + 1] = True

# on retire une marge fine le long du bord pour ne pas garder l'anti-crénelage extérieur
inner = np.array(Image.fromarray((inside * 255).astype("uint8")).filter(ImageFilter.MinFilter(7))) > 0
region_full = rgb[..., 1]
alpha_full = np.clip((region_full - 84) / 171.0, 0, 1) * inner
alpha_full = np.where(orange, 0, alpha_full)
region, alpha = region_full[y0:y1, x0:x1], alpha_full[y0:y1, x0:x1]

gy, gx = np.where(alpha > 0.1)
gx0, gx1, gy0, gy1 = gx.min(), gx.max() + 1, gy.min(), gy.max() + 1
col = np.where(alpha[:, gx0 + 2] > 0.5)[0]
thick = col.max() - col.min() + 1
cap_y = (col.min() + col.max()) / 2

# bout gauche arrondi : on efface le premier demi-cercle coupé net et on le redessine rond
alpha = alpha[:, gx0:gx1]
r = thick // 2
alpha[:, :r + 2] = 0
glyph = Image.fromarray((alpha * 255).astype("uint8"))
d = ImageDraw.Draw(glyph)
d.ellipse([0, cap_y - r, 2 * r, cap_y + r], fill=255)
glyph = glyph.crop((0, gy0 - 2, gx1 - gx0 + 2, gy1 + 2))
gl = np.array(glyph)

# tuile parfaite + glyphe centré
SS = 2
tile = Image.new("RGBA", (OUT, OUT), (0, 0, 0, 0))
mask_tile = Image.new("L", (OUT * SS // SS, OUT), 0)
td = ImageDraw.Draw(tile)
m = int(OUT * 0.04)
td.rounded_rectangle([m, m, OUT - m, OUT - m], radius=int(OUT * 0.215), fill=VERMILION + (255,))

target_w = OUT * 0.60
s = target_w / glyph.width
g2 = glyph.resize((int(glyph.width * s), int(glyph.height * s)), Image.LANCZOS)
colored = Image.new("RGBA", g2.size, PAPER + (255,))
colored.putalpha(g2)
tile.alpha_composite(colored, ((OUT - g2.width) // 2, (OUT - g2.height) // 2))

final = tile.resize((1024, 1024), Image.LANCZOS)
final.save(HERE / "logo.png")
final.save(HERE / "icon.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)])
(HERE / "_render.png").unlink(missing_ok=True)
print("ok", glyph.size, thick)
