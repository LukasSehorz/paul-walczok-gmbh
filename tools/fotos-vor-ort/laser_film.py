"""Laserfilm: Zettel in der Gesaesstasche und Alu-Tritt an der Wand entfernen, 15.12.2026.

Kundenwunsch (Word-Dokument vom 10.12.2026): "Zettel in Hose weg" (weisser
Zettel in der Gesaesstasche des Mitarbeiters am Mikroskop, vo-laser.mp4).
Wird von videos.sh aufgerufen, alles lokal (kein Netz, kein Hochladen).

Eingang (Arbeitsordner A, ausserhalb von OneDrive):
  A/roh.yuv      Quellbilder 14,0 bis 27,8 s aus Clip 0219, genau wie bisher
                 skaliert (fps 25, 1280 x 720, yuv420p), 346 Bilder
  A/roh/fNNNN.png  dieselben Bilder als RGB (nur zum Finden und Fuellen)
Ausgang:
  A/neu.yuv      wie roh.yuv, nur im Bereich von Zettel und Tritt veraendert
                 (jedes andere Pixel bleibt Bit fuer Bit gleich)

15.12.2026 nachmittags, zweiter Kundenwunsch: der an die Wand gelehnte
Alu-Tritt rechts oben hinter dem Mitarbeiter soll weg (wie auf dem Standfoto
der Anlage, laser_anlage.py). Das macht laser_tritt.py als Schritt 3b auf den
Bildern ohne Zettel; beides laeuft in einem Lauf vom Original aus, der Film wird
also nur einmal kodiert.

Schritte:
  1. Zettel finden: heller, farbloser Fleck auf dunklem Grund, von Bild zu
     Bild verfolgt (Spur in A/zettel.json).
  2. Je Bild den Zettel (plus 5 px Rand) mit LaMa fuellen (lama.py).
  3. Gegen Flackern: die Fuellung jedes Bildes ist der gewichtete Mittelwert
     der Fuellungen der Nachbarbilder (+-4 Bilder, Gauss 2 Bilder), entlang
     der Spur ausgerichtet.
  3b. Tritt entfernen (laser_tritt.py): Wand verfolgen, eine saubere
     Wandflaeche mit der Kamera mitfuehren, Mitarbeiter und Stuhl schuetzen.
  3c. Werkbank, Koffer und Rollbretter rechts hinter dem Stuhl entfernen
     (laser_werkbank.py, Wunsch Lukas 15.12.2026 abends): saubere Vorlage aus
     einem mit Nano Banana 3 aufgeraeumten Standbild, mit der Kamera
     mitgefuehrt; die Rueckenlehne wird je Bild mit SAM (lokal) geschuetzt.
  4. Nur die Aenderung (RGB-Differenz, nach BT.709 umgerechnet) in die
     YUV-Bilder einsetzen.
Die Schleifen-Ueberblendung und das Kodieren macht danach videos.sh wie bisher.

Aufruf:  python tools/fotos-vor-ort/laser_film.py <Arbeitsordner>
Braucht: torch, numpy, scipy, pillow, opencv-python (venv), LaMa-Modell siehe lama.py.
"""
import glob, json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lama  # noqa: E402
import laser_tritt  # noqa: E402
import laser_werkbank  # noqa: E402

A = sys.argv[1]
ROH = os.path.join(A, "roh")
FUELL = os.path.join(A, "fuell"); os.makedirs(FUELL, exist_ok=True)
GLATT = os.path.join(A, "glatt"); os.makedirs(GLATT, exist_ok=True)
fs = sorted(glob.glob(os.path.join(ROH, "f*.png")))
N = len(fs)
W, H = 1280, 720


def lade(d, i):
    return np.asarray(Image.open(os.path.join(d, f"f{i+1:04d}.png")).convert("RGB")).astype(np.float32)


# 1. Zettel finden und verfolgen
spur = []
prev = None
for i in range(N):
    a = lade(ROH, i)
    L = a.mean(2); sat = a.max(2) - a.min(2)
    cand = (L > 150) & (sat < 45)
    if prev is not None:                       # nur in der Naehe der letzten Lage suchen
        fen = np.zeros_like(cand); px, py = int(prev[0]), int(prev[1])
        fen[max(0, py - 140):py + 140, max(0, px - 140):px + 140] = True
        cand &= fen
    lab, n = ndimage.label(cand)
    best = None
    for k, sl in enumerate(ndimage.find_objects(lab), 1):
        if sl is None:
            continue
        area = int((lab[sl] == k).sum())
        if area < 80 or area > 4000:
            continue
        h = sl[0].stop - sl[0].start; w = sl[1].stop - sl[1].start
        if h > 90 or w > 90:
            continue
        cy = (sl[0].start + sl[0].stop) / 2; cx = (sl[1].start + sl[1].stop) / 2
        if prev is None and not (cx > 700 and cy > 300):
            continue
        comp = lab == k
        ring = ndimage.binary_dilation(comp, iterations=8) & ~ndimage.binary_dilation(comp, iterations=3)
        rl = float(L[ring].mean())
        if rl > 95:                            # Zettel liegt auf dunkler Hose
            continue
        d = 0 if prev is None else float(np.hypot(cx - prev[0], cy - prev[1]))
        score = d + rl * 0.3
        if best is None or score < best[0]:
            best = (score, cx, cy, d)
    if best is None or best[3] > 60:
        sys.exit(f"Bild {i}: Zettel nicht gefunden, abgebrochen (nichts halb Fertiges)")
    prev = (best[1], best[2])
    spur.append([best[1], best[2]])
json.dump(spur, open(os.path.join(A, "zettel.json"), "w"))
print("Spur fertig", N, "Bilder", flush=True)

# 2. je Bild mit LaMa fuellen
R = 96
for i in range(N):
    a = lade(ROH, i).astype(np.uint8)
    cx, cy = int(round(spur[i][0])), int(round(spur[i][1]))
    y0, x0 = max(0, cy - R), max(0, cx - R)
    win = a[y0:cy + R, x0:cx + R].astype(np.float32)
    L = win.mean(2); sat = win.max(2) - win.min(2)
    lab, n = ndimage.label((L > 110) & (sat < 55))
    ly, lx = cy - y0, cx - x0
    k = lab[ly, lx]
    if k == 0:
        idx = ndimage.distance_transform_edt(lab == 0, return_indices=True)[1]
        k = lab[idx[0][ly, lx], idx[1][ly, lx]]
    m = ndimage.binary_fill_holes(ndimage.binary_closing(lab == k, iterations=2))
    m = ndimage.binary_dilation(m, iterations=5)
    full = np.zeros(a.shape[:2], bool); full[y0:y0 + m.shape[0], x0:x0 + m.shape[1]] = m
    b = lama.fuellen(a, full, kontext=2.0, max_seite=1024, feder=1.5)
    Image.fromarray(b).save(os.path.join(FUELL, f"f{i+1:04d}.png"))
    if i % 50 == 0:
        print("gefuellt", i, flush=True)

# 3. zeitlich glaetten (gegen Flackern)
tr = np.array(spur)
trs = np.stack([ndimage.gaussian_filter1d(tr[:, k], 1.5, mode="nearest") for k in range(2)], 1)
RP, K, SIG = 56, 4, 2.0
cache = {}


def v(i):
    if i not in cache:
        cache[i] = lade(FUELL, i)
    return cache[i]


def patch(img, cx, cy):
    gy, gx = np.meshgrid(np.arange(-RP, RP) + cy, np.arange(-RP, RP) + cx, indexing="ij")
    return np.stack([ndimage.map_coordinates(img[..., k], [gy, gx], order=1, mode="nearest") for k in range(3)], -1)


for i in range(N):
    r = lade(ROH, i); a = v(i)
    m = ndimage.binary_dilation(np.abs(a - r).max(2) > 1.5, iterations=2)
    cx, cy = trs[i]
    acc = 0; ws = 0
    for k in range(-K, K + 1):
        j = i + k
        if 0 <= j < N:
            w = np.exp(-0.5 * (k / SIG) ** 2)
            acc = acc + w * patch(v(j), trs[j][0], trs[j][1]); ws += w
    avg = acc / ws
    x0, y0 = int(np.floor(cx)) - RP, int(np.floor(cy)) - RP
    sh = ndimage.shift(avg, (cy - np.floor(cy), cx - np.floor(cx), 0), order=1, mode="nearest")
    reg = np.zeros(m.shape, np.float32); reg[y0:y0 + 2 * RP, x0:x0 + 2 * RP] = 1
    g = ndimage.gaussian_filter(m.astype(np.float32), 1.5)
    g = np.maximum(np.clip(g * 2, 0, 1), m) * reg
    out = a.copy()
    gg = g[y0:y0 + 2 * RP, x0:x0 + 2 * RP][..., None]
    out[y0:y0 + 2 * RP, x0:x0 + 2 * RP] = r[y0:y0 + 2 * RP, x0:x0 + 2 * RP] * (1 - gg) + sh * gg
    Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8)).save(os.path.join(GLATT, f"f{i+1:04d}.png"))
    for k in list(cache):
        if k < i - K:
            del cache[k]
print("geglaettet", flush=True)

# 3b. Alu-Tritt an der Wand entfernen
OHNE = os.path.join(A, "ohne_tritt")
laser_tritt.entfernen(GLATT, OHNE, os.path.join(A, "tritt"))

# 3c. Werkbank, Koffer und Rollbretter rechts hinter dem Stuhl entfernen
SAUBER = os.path.join(A, "ohne_werkbank")
laser_werkbank.entfernen(OHNE, SAUBER, os.path.join(A, "werkbank"))

# 4. nur die Aenderung ins YUV einsetzen (BT.709, begrenzter Bereich)
FS = W * H * 3 // 2
M = np.array([[0.2126, 0.7152, 0.0722],
              [-0.2126 / 1.8556, -0.7152 / 1.8556, 0.9278 / 1.8556],
              [0.7874 / 1.5748, -0.7152 / 1.5748, -0.0722 / 1.5748]])
SY, SC = 219 / 255, 224 / 255
with open(os.path.join(A, "roh.yuv"), "rb") as fi, open(os.path.join(A, "neu.yuv"), "wb") as fo:
    for i in range(N):
        f = np.frombuffer(fi.read(FS), np.uint8).astype(np.float32).copy()
        Y = f[:W * H].reshape(H, W); U = f[W * H:W * H * 5 // 4].reshape(H // 2, W // 2)
        V = f[W * H * 5 // 4:].reshape(H // 2, W // 2)
        d = lade(SAUBER, i) - lade(ROH, i)
        if np.abs(d).max() > 0:
            Y += (d @ M[0]) * SY
            U += ((d @ M[1]) * SC).reshape(H // 2, 2, W // 2, 2).mean((1, 3))
            V += ((d @ M[2]) * SC).reshape(H // 2, 2, W // 2, 2).mean((1, 3))
        fo.write(np.clip(np.round(np.concatenate([Y.ravel(), U.ravel(), V.ravel()])), 0, 255).astype(np.uint8).tobytes())
print("fertig", os.path.join(A, "neu.yuv"))
