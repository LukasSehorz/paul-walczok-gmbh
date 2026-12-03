"""Teamfoto mit unscharfem Hintergrund (03.12.2026).

Kundenwunsch (Georg Fleischmann): "Den Hintergrund beim Gruppenfoto wollten
wir evtl. ins Unscharfe verlaufen lassen."

Vorgehen, damit an den Personen KEIN Pixel veraendert wird:
  1. Original 0117 laden und genau wie bauen.py ("vo-team") zuschneiden.
  2. Ein KI-Modell erkennt nur die Personen (Maske). Es laeuft LOKAL ueber
     rembg (Modell BiRefNet "birefnet-general"; u2net_human_seg verlor Beine
     und ein Gesicht); das Foto mit den Kindern geht an keinen fremden Dienst.
  3. Der Rest des Bildes wird weichgezeichnet und "verlaeuft": an den
     Personen leicht, nach aussen staerker. Am Boden vor den Fuessen bleibt
     es schaerfer, damit die Personen nicht "schweben".
  4. Personen 1:1 aus dem Original darueberlegen, dann wie bauen.py auf
     2000 x 1000 verkleinern und mild nachschaerfen.
Das scharfe Teamfoto liegt im Git-Verlauf (vor dem 03.12.2026) und entsteht
jederzeit neu mit bauen.py. ACHTUNG: bauen.py ueberschreibt vo-team.jpg mit
der scharfen Fassung, danach dieses Skript erneut ausfuehren.

Aufruf im Projektordner (venv mit rembg, scipy, pillow, numpy):
  python tools/fotos-vor-ort/team_unscharf.py [modell] [staerke]
"""
import os, sys
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bauen  # noqa: E402

MODELL = sys.argv[1] if len(sys.argv) > 1 else "birefnet-general"
STAERKE = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0   # 1.0 = Radius 1,1 % der Bildbreite

name = "vo-team"
nr, x0, y0, wanteil, fmt, px, hell = bauen.BILDER[name]
im = bauen.original(nr)
W, H = im.size
w = wanteil * W
h = w / fmt
box = (round(x0 * W), round(y0 * H), round(x0 * W + w), round(y0 * H + h))
im = im.crop((box[0], box[1], min(box[2], W), min(box[3], H)))
W, H = im.size

# 2. Maske der Personen (lokal)
from rembg import remove, new_session  # noqa: E402
sess = new_session(MODELL)
klein = im.copy(); klein.thumbnail((1600, 1600), Image.LANCZOS)
maske = remove(klein, session=sess, only_mask=True, post_process_mask=True)
maske = maske.resize((W, H), Image.LANCZOS)
m = np.asarray(maske).astype(np.float32) / 255.0

# Maske leicht schliessen (Luecken zwischen Armen/Haaren) und weich auslaufen
hart = m > 0.5
hart = ndimage.binary_closing(hart, iterations=3)
hart = ndimage.binary_fill_holes(hart)
rand = max(2, int(W * 0.0025))
weich = ndimage.gaussian_filter(hart.astype(np.float32), rand)
m = np.clip(weich * 1.3 - 0.15, 0, 1)

# 3. Hintergrund weichzeichnen, die Unschaerfe "verlaeuft": direkt an den
#    Personen leicht, nach aussen hin staerker. Am Boden vor den Fuessen
#    bleibt es schaerfer, damit die Personen nicht "schweben".
#    Weichgezeichnet wird nur der Hintergrund OHNE die Personen (die Flaeche
#    der Personen wird aus der Umgebung aufgefuellt), sonst entsteht ein
#    blauer Schein um die Hemden.
radius = W * 0.011 * STAERKE
a = np.asarray(im).astype(np.float32)
frei = (~ndimage.binary_dilation(hart, iterations=max(2, int(W * 0.002))))
frei = frei.astype(np.float32)

def weich_ohne_personen(sig):
    if sig < 0.5:
        return a
    gew = ndimage.gaussian_filter(frei, sig)
    out = np.empty_like(a)
    for k in range(3):
        out[..., k] = ndimage.gaussian_filter(a[..., k] * frei, sig) / np.maximum(gew, 1e-3)
    # wo gar kein Hintergrund in der Naehe ist (mitten in der Gruppe): Original
    voll = np.clip(gew / 0.05, 0, 1)[..., None]
    return out * voll + a * (1 - voll)

stufen_t = [0.0, 0.33, 0.66, 1.0]
stufen = [weich_ohne_personen(radius * t) for t in stufen_t]

# Unschaerfe-Karte t (0 = scharf, 1 = volle Unschaerfe)
abst = ndimage.distance_transform_edt(~hart)
x = np.clip(abst / (W * 0.10), 0, 1)
t = 0.35 + 0.65 * (x * x * (3 - 2 * x))           # weicher Anstieg
ys = np.arange(H)[:, None].astype(np.float32)
boden = np.clip((ys - H * 0.80) / (H * 0.18), 0, 1)
t = t * (1 - 0.55 * boden)
t = np.minimum(t, np.clip(abst / (W * 0.012), 0, 1) * 1.0 + 0.35)  # Kante weich anlaufen

bg = np.zeros_like(a)
for i in range(len(stufen_t) - 1):
    lo, hi = stufen_t[i], stufen_t[i + 1]
    w = np.clip((t - lo) / (hi - lo), 0, 1)
    innen = ((t >= lo) & (t <= hi))[..., None]
    mix = stufen[i] * (1 - w[..., None]) + stufen[i + 1] * w[..., None]
    bg = np.where(innen, mix, bg)

mm = m[..., None]
out = a * mm + bg * (1 - mm)
erg = Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))

# 4. wie bauen.py: verkleinern, mild nachschaerfen, speichern
hoehe = round(px / fmt)
erg = erg.resize((px, hoehe), Image.LANCZOS)
erg = bauen.aufhellen(erg, hell)
erg = erg.filter(ImageFilter.UnsharpMask(radius=0.8, percent=45, threshold=2))
ziel = os.path.join(bauen.ZIEL, f"{name}.jpg")
erg.save(ziel, "JPEG", quality=bauen.QUALITAET, optimize=True, progressive=True)
if os.environ.get("MASKE_OUT"):
    Image.fromarray((m * 255).astype(np.uint8)).resize((px, hoehe)).save(os.environ["MASKE_OUT"])
print("fertig", ziel, erg.size, "Modell", MODELL, "Radius", round(radius, 1))
