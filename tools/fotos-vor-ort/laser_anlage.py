"""Laserschweissanlage mit aufgeraeumtem Hintergrund (vo-laser-anlage.jpg), 15.12.2026.

Kundenwunsch (Word-Dokument vom 10.12.2026): "Bitte den Hintergrund aufraeumen".
Entfernt werden rechts hinten: Pappkarton an der Wand, die fleckige Holzplatte,
der an die Wand gelehnte Alu-Tritt (samt seinem Schatten) und das Rollbrett mit
dem roten Aufkleber. Laseranlage, Tisch, Kabel, Fusspedal, Gasflasche, blauer
Regalstaender und Stuhl bleiben unveraendert.

Vorgehen (alles lokal, kein Netz, keine KI): Eine Bild-KI (LaMa) fuellte die
grosse Flaeche nur grau und verschmiert. Deshalb wird die Flaeche hier
"konstruiert":
  1. Wand und Boden als glatte Flaechen mit gerader Sockelkante (Zeile YE),
     darauf die echte Koernung von Putz und Estrich aus sauberen Stellen
     desselben Fotos (zufaellig gekachelt und weich ueberblendet).
  2. Die Helligkeit passt sich am Rand stufenlos an das Original an
     (Membran-/Poisson-Ausgleich), dadurch keine Kanten.
  3. Hinter dem Regal (rechts vom Pfosten) bleibt es im Schatten
     (Ausgleich als Verhaeltnis statt Differenz).
  4. Der blaue Pfosten wird bis zum Boden verlaengert (Kopie seines eigenen
     Abschnitts weiter oben), mit kleinem Kontaktschatten.
Alle Masken stehen als Vielecke unten im Skript (Pixel des Originals, ab der
Ecke x 2400 / y 200 gezaehlt). Gleicher Lauf = gleiches Ergebnis.

Am Original 0204 in voller Aufloesung (3840 x 2160), danach Zuschnitt und
Verkleinerung genau wie bauen.py ("vo-laser-anlage", 1400 x 788).
ACHTUNG: bauen.py allein erzeugt wieder die unaufgeraeumte Fassung; danach
dieses Skript erneut ausfuehren.

Aufruf im Projektordner (venv mit numpy, scipy, pillow):
  python tools/fotos-vor-ort/laser_anlage.py
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage, sparse
from scipy.sparse.linalg import spsolve

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bauen  # noqa: E402

name = "vo-laser-anlage"
nr, x0, y0, wanteil, fmt, px, hell = bauen.BILDER[name]
im = bauen.original(nr)
assert im.size == (3840, 2160), im.size
A = np.asarray(im).astype(np.float32)
OX, OY = 2400, 200                      # bearbeiteter Ausschnitt 1440 x 1440
c = A[OY:OY + 1440, OX:OX + 1440].copy()
YE = 942                                # Sockelkante Wand/Boden (im Ausschnitt)
H, W = c.shape[:2]
def poly(pts):
    m = Image.new('L', (W, H), 0); ImageDraw.Draw(m).polygon([tuple(map(float,p)) for p in pts], fill=255); return np.asarray(m) > 0
def postx(y): return 1081 - 0.2 * y
# Schritt 1: Karton, Alu-Tritt mit Schatten, Holzplatte
R1 = poly([(46, 858), (300, 872), (330, 860), (390, 600), (450, 210), (500, 120), (550, 60),
           (926, 60), (962, 190), (postx(250) - 8, 250), (postx(800) - 8, 800), (905, 852),
           (772, 1192), (700, 1186), (400, 1152), (374, 1134), (372, 1120), (46, 1088)])
R1 = ndimage.binary_dilation(R1, iterations=12) & (np.mgrid[0:H, 0:W][1] < postx(np.mgrid[0:H, 0:W][0]) - 3)
ys, xs = np.mgrid[0:H, 0:W]
def hp(img, s=10): return img - np.stack([ndimage.gaussian_filter(img[..., k], s) for k in range(3)], -1)
def quilt(T, h, w, b=160, ov=48, seed=1):
    """Flaeche h x w aus zufaellig gewaehlten Kacheln des Spenders T, weich ueberblendet.
    Gewichte normiert (Summe der Quadrate), damit die Koernung gleich stark bleibt."""
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w, 3), np.float32); ww = np.zeros((h, w, 1), np.float32)
    ramp = np.minimum(np.minimum(np.arange(b + ov) + 1, (b + ov) - np.arange(b + ov)) / ov, 1).astype(np.float32)
    k2 = (ramp[:, None] * ramp[None, :])[..., None]
    for y0 in range(-ov, h, b):
        for x0 in range(-ov, w, b):
            ty = rng.integers(0, T.shape[0] - (b + ov)); tx = rng.integers(0, T.shape[1] - (b + ov))
            tile = T[ty:ty + b + ov, tx:tx + b + ov]
            ya, xa = max(0, y0), max(0, x0); yb, xb = min(h, y0 + b + ov), min(w, x0 + b + ov)
            out[ya:yb, xa:xb] += (tile * k2)[ya - y0:yb - y0, xa - x0:xb - x0]
            ww[ya:yb, xa:xb] += (k2 ** 2)[ya - y0:yb - y0, xa - x0:xb - x0]
    return out / np.sqrt(np.maximum(ww, 1e-6))
wt = quilt(hp(A[10:250, 2450:3300]), H, W, seed=3)
bt = quilt(hp(c[1180:1440, 100:660]), H, W, seed=5)
# Profil quer zur Kante: Wand hell, Kante weich (3 px), am Fuss der Wand ein leichter Schatten
wandv = np.array([184., 181., 178.]); bodenv = np.array([112., 108., 98.])
yy1 = np.arange(H, dtype=np.float32)
t = np.clip((yy1 - (YE - 2)) / 4, 0, 1)[:, None]
prof = wandv * (1 - t) + bodenv * t
sch = 1 - 0.12 * np.exp(-np.clip(yy1 - YE, 0, None) / 18)[:, None] * (yy1 >= YE)[:, None]
prof = prof * sch
G = prof[ys] + 0.0
wtex = wt
btex = bt
tw = np.clip((YE - 4 - ys) / 6, 0, 1)[..., None]
tb = np.clip((ys - YE - 2) / 6, 0, 1)[..., None]
G = G + 0.8 * wtex * tw + btex * tb
# Membran: D harmonisch im Gebiet, D = c - G am Rand. Auf 1/4 Aufloesung.
def membran(diff, reg, known, f=4):
    h, w = reg.shape
    hs, ws = (h + f - 1) // f, (w + f - 1) // f
    regs = np.asarray(Image.fromarray(reg.astype(np.uint8) * 255).resize((ws, hs), Image.BILINEAR)) > 0
    ds = np.stack([np.asarray(Image.fromarray(diff[..., k]).resize((ws, hs), Image.BILINEAR)) for k in range(3)], -1)
    kn = (np.asarray(Image.fromarray(known.astype(np.uint8) * 255).resize((ws, hs), Image.BILINEAR)) > 100) & ~regs
    # Randwerte: Mittel der bekannten Nachbarn (ausserhalb des Gebiets)
    idx = -np.ones((hs, ws), int); n = regs.sum(); idx[regs] = np.arange(n)
    rows, cols, vals = [], [], []; b = np.zeros((n, 3))
    yy, xx = np.nonzero(regs)
    diag = np.zeros(n)
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        ny, nx = yy + dy, xx + dx
        ok = (ny >= 0) & (ny < hs) & (nx >= 0) & (nx < ws)
        ny, nx = np.clip(ny, 0, hs - 1), np.clip(nx, 0, ws - 1)
        inner = ok & regs[ny, nx]
        dirich = ok & ~regs[ny, nx] & kn[ny, nx]
        rows += list(idx[yy, xx][inner]); cols += list(idx[ny, nx][inner]); vals += [-1.0] * int(inner.sum())
        b[dirich] += ds[ny[dirich], nx[dirich]]
        diag += inner | dirich
    diag = np.maximum(diag, 1e-6)
    rows += list(range(n)); cols += list(range(n)); vals += list(diag)
    M = sparse.csr_matrix((vals, (rows, cols)), shape=(n, n))
    sol = spsolve(M.tocsc(), b)
    D = ds.copy(); D[regs] = sol
    return np.stack([np.asarray(Image.fromarray(D[..., k].astype(np.float32)).resize((w, h), Image.BILINEAR)) for k in range(3)], -1)
# Rollbrett (Schritt 2), schon hier, damit es nicht als Rand zaehlt
R2 = poly([(682, 1182), (852, 798), (950, 772), (1062, 782), (1108, 878), (1094, 900), (1040, 1100),
           (970, 1200), (896, 1318), (888, 1342), (775, 1326), (682, 1252)])
diff = (c - G).astype(np.float32)
satc = c.max(2) - c.min(2)
bek = ((~R1) & (~ndimage.binary_dilation(R2, iterations=8)) & (satc < 35) & (xs < postx(ys) - 40)).astype(np.float32)
def normconv(sig):
    nb = ndimage.gaussian_filter(bek, sig)
    return np.stack([ndimage.gaussian_filter(diff[..., k] * bek, sig) / np.maximum(nb, 1e-4) for k in range(3)], -1), nb
d5, n5 = normconv(5); d30, n30 = normconv(30)
wgt = np.clip(n5 / 0.15, 0, 1)[..., None]
diff_s = d5 * wgt + d30 * (1 - wgt)
D = membran(diff_s, R1, bek > 0.5)
synth = G + D
g = np.clip(ndimage.gaussian_filter(R1.astype(np.float32), 3) * 2, 0, 1); g = np.maximum(g, R1)[..., None]
c2 = c * (1 - g) + synth * g
# --- Schritt 2: Rollbrett (R2) auf dem schon bereinigten Bild
c = c2
R2f = ndimage.binary_dilation(R2, iterations=6) & ~R1
R2f |= R2
diff = (c - G).astype(np.float32)
satc = c.max(2) - c.min(2)
bek = ((~R2f) & (satc < 35)).astype(np.float32)
d5, n5 = normconv(5); d30, n30 = normconv(30)
wgt = np.clip(n5 / 0.15, 0, 1)[..., None]
diff_s = d5 * wgt + d30 * (1 - wgt)
D2 = membran(diff_s, R2f, bek > 0.5)
synth2 = G + D2
g = np.clip(ndimage.gaussian_filter(R2f.astype(np.float32), 3) * 2, 0, 1); g = np.maximum(g, R2f)[..., None]
c2 = c * (1 - g) + synth2 * g
# --- Schritt 3: Bereich hinter dem Regal (rechts vom Pfosten) im Schatten
c = c2
PB = 54  # Pfostenbreite
R3 = R2f & (xs > postx(ys) + PB - 4)
pstr = (xs >= postx(ys) - 2) & (xs <= postx(ys) + PB) & (ys < YE + 14)
diff = (c / np.maximum(G, 1)).astype(np.float32)   # hier Verhaeltnis statt Differenz (Schatten)
satc = c.max(2) - c.min(2)
bek = ((~R3) & (satc < 55) & ~pstr).astype(np.float32)
d5, n5 = normconv(5); d30, n30 = normconv(30)
wgt = np.clip(n5 / 0.15, 0, 1)[..., None]
diff_s = d5 * wgt + d30 * (1 - wgt)
D3 = membran(diff_s, R3, bek > 0.5, f=2)
g = np.clip(ndimage.gaussian_filter(R3.astype(np.float32), 4) * 2, 0, 1); g = np.maximum(g, R3)[..., None]
c2 = c * (1 - g) + (G * D3) * g
# --- Schritt 4: Pfosten bis zum Boden verlaengern (Kopie des Pfostens weiter oben)
P0, P1 = 625, 760   # Spenderabschnitt des Pfostens (unter dem gelben Halter)
yend = YE + 12
for y in range(P1, yend):
    ysrc = P0 + (y - P1) % (P1 - P0)
    dx = postx(y) - postx(ysrc)
    xa = int(postx(ysrc)) - 3; xb = int(postx(ysrc)) + PB + 3
    row = c[ysrc, xa:xb]
    # Unterpixel-Verschiebung
    xt = np.arange(xa, xb) + dx
    tx = np.arange(int(xt[0]) + 1, int(xt[-1]))
    for k in range(3):
        vals = np.interp(tx, xt, row[:, k])
        # weiche Raender links/rechts
        w = np.clip(np.minimum(tx - (postx(y) - 2), postx(y) + PB - tx) / 2.0, 0, 1)
        c2[y, tx, k] = c2[y, tx, k] * (1 - w) + vals * w
# Kontaktschatten am Fuss
yy = np.arange(yend - 6, yend + 10)
for y in yy:
    f = 1 - 0.25 * np.exp(-abs(y - yend) / 4)
    x0p, x1p = int(postx(y)) - 4, int(postx(y)) + PB + 4
    c2[y, x0p:x1p] *= f
A[OY:OY + 1440, OX:OX + 1440] = c2
im = Image.fromarray(np.clip(A + 0.5, 0, 255).astype(np.uint8))
if os.environ.get("ROH_OUT"):
    im.save(os.environ["ROH_OUT"])
W0, H0 = im.size
w = wanteil * W0
h = w / fmt
box = (round(x0 * W0), round(y0 * H0), min(round(x0 * W0 + w), W0), min(round(y0 * H0 + h), H0))
im = im.crop(box).resize((px, round(px / fmt)), Image.LANCZOS)
im = bauen.aufhellen(im, hell)
im = im.filter(ImageFilter.UnsharpMask(radius=0.8, percent=45, threshold=2))
ziel = os.environ.get("ZIEL_OUT") or os.path.join(bauen.ZIEL, f"{name}.jpg")
im.save(ziel, "JPEG", quality=bauen.QUALITAET, optimize=True, progressive=True)
print("fertig", ziel, im.size, round(os.path.getsize(ziel) / 1024), "kB")
