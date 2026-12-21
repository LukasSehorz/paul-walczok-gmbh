"""Teamfoto mit unscharfem Hintergrund (03.12.2026, neu 15.12.2026).

abgeloest am 21.12.2026 durch team_oval.py

Kundenwunsch (Georg Fleischmann, 03.12.2026): "Den Hintergrund beim
Gruppenfoto wollten wir evtl. ins Unscharfe verlaufen lassen."
Kundenwunsch (Word-Dokument vom 10.12.2026): "Das Gruppenfoto rechts und links
verkleinern. Der Verlauf soll von den Menschen langsam von klar nach unscharf
gehen."

Vorgehen, damit an den Personen KEIN Pixel veraendert wird:
  1. Original 0117 laden. Ausschnitt seit 15.12.2026: 3:2 statt 2:1, gleiche
     Hoehe wie bisher (bauen.py "vo-team"), links und rechts je gleich viel
     weggeschnitten, Gruppe mittig. Ausgabe 1800 x 1200.
  2. Ein KI-Modell erkennt nur die Personen (Maske). Es laeuft LOKAL ueber
     rembg (Modell BiRefNet "birefnet-general", liegt unter ~/.rembg);
     das Foto mit den Kindern geht an keinen fremden Dienst.
  3. Der Hintergrund OHNE die Personen wird weichgezeichnet (die Flaeche der
     Personen wird vorher aus der Umgebung aufgefuellt, sonst entsteht ein
     blauer Schein um die Hemden). Die Unschaerfe "verlaeuft" (15.12.2026):
     direkt an den Personen 0 (scharf), dann gleichmaessig weich ansteigend
     (smoothstep) bis zur vollen Staerke erst in 13 % der Bildbreite Abstand.
     Kein Sockel mehr. Zwoelf Stufen, dazwischen stufenlos gemischt, damit
     kein Band sichtbar ist. Am Boden vor den Fuessen bleibt es schaerfer,
     damit die Personen nicht "schweben".
  4. Personen 1:1 aus dem Original darueberlegen, verkleinern, mild
     nachschaerfen wie bauen.py.
Das scharfe Teamfoto (2:1) erzeugt bauen.py. ACHTUNG: bauen.py ueberschreibt
vo-team.jpg mit der scharfen 2:1-Fassung, danach dieses Skript erneut
ausfuehren.

Aufruf im Projektordner (venv mit rembg, onnxruntime, scipy, pillow, numpy):
  python tools/fotos-vor-ort/team_unscharf.py [modell] [staerke]
"""
import os, sys
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bauen  # noqa: E402

MODELL = sys.argv[1] if len(sys.argv) > 1 else "birefnet-general"
STAERKE = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0   # 1.0 = Unschaerfe wie bis 15.12.2026
ZIEL_W, ZIEL_H = 1800, 1200
VOLL_AB = 0.13          # volle Unschaerfe ab diesem Abstand zu den Personen (Anteil der Bildbreite)
STUFEN = 12

name = "vo-team"
nr, x0, y0, wanteil, fmt, px, hell = bauen.BILDER[name]
im = bauen.original(nr)
W0, H0 = im.size
w = wanteil * W0
h = w / fmt                       # Hoehe wie bisher (2:1-Ausschnitt)
w32 = h * ZIEL_W / ZIEL_H         # neue Breite fuer 3:2
rand = (w - w32) / 2              # links und rechts gleich viel weg
box = (round(x0 * W0 + rand), round(y0 * H0), round(x0 * W0 + rand + w32), round(y0 * H0 + h))
im = im.crop(box)
W, H = im.size
radius = W0 * wanteil * 0.011 * STAERKE    # gleiche groesste Unschaerfe wie bisher (Pixel im Original)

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
rand_px = max(2, int(W * 0.0025))
weich = ndimage.gaussian_filter(hart.astype(np.float32), rand_px)
m = np.clip(weich * 1.3 - 0.15, 0, 1)

# 3. Hintergrund ohne Personen weichzeichnen
a = np.asarray(im).astype(np.float32)
frei = (~ndimage.binary_dilation(hart, iterations=max(2, int(W * 0.002)))).astype(np.float32)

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

stufen_t = np.linspace(0, 1, STUFEN)
# Unschaerfe-Karte t (0 = scharf, 1 = volle Unschaerfe): ab der Personenkante 0,
# weicher Anstieg bis VOLL_AB
abst = ndimage.distance_transform_edt(~hart)
x = np.clip(abst / (W * VOLL_AB), 0, 1)
t = x * x * (3 - 2 * x)
ys = np.arange(H)[:, None].astype(np.float32)
boden = np.clip((ys - H * 0.80) / (H * 0.18), 0, 1)
t = t * (1 - 0.55 * boden)

bg = np.zeros_like(a)
vorher = weich_ohne_personen(radius * stufen_t[0])
for i in range(len(stufen_t) - 1):
    lo, hi = stufen_t[i], stufen_t[i + 1]
    naechste = weich_ohne_personen(radius * hi)
    wgt = np.clip((t - lo) / (hi - lo), 0, 1)
    innen = ((t >= lo) & (t <= hi))[..., None]
    bg = np.where(innen, vorher * (1 - wgt[..., None]) + naechste * wgt[..., None], bg)
    vorher = naechste

mm = m[..., None]
out = a * mm + bg * (1 - mm)
erg = Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))

# 4. wie bauen.py: verkleinern, mild nachschaerfen, speichern
erg = erg.resize((ZIEL_W, ZIEL_H), Image.LANCZOS)
erg = bauen.aufhellen(erg, hell)
erg = erg.filter(ImageFilter.UnsharpMask(radius=0.8, percent=45, threshold=2))
ziel = os.environ.get("ZIEL_OUT") or os.path.join(bauen.ZIEL, f"{name}.jpg")
erg.save(ziel, "JPEG", quality=bauen.QUALITAET, optimize=True, progressive=True)
if os.environ.get("MASKE_OUT"):
    Image.fromarray((m * 255).astype(np.uint8)).resize((ZIEL_W, ZIEL_H)).save(os.environ["MASKE_OUT"])
if os.environ.get("T_OUT"):
    Image.fromarray((t * 255).astype(np.uint8)).resize((ZIEL_W, ZIEL_H)).save(os.environ["T_OUT"])
print("fertig", ziel, erg.size, "Ausschnitt", box, "Modell", MODELL, "Radius", round(radius, 1))
