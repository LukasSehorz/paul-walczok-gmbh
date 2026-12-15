"""Laserkopf mit Mikroskop (vo-laser-kopf.jpg), neuer Ausschnitt 15.12.2026.

Kundenwunsch (Word-Dokument vom 10.12.2026) zum Laser-Block: "Bitte den
Hintergrund aufraeumen". Das Bild daneben (vo-laser-anlage.jpg) wurde dafuer
retuschiert (laser_anlage.py). Auf diesem zweiten Foto (0206) standen rechts
weiter der an die Wand gelehnte Alu-Tritt und die fleckige Holzplatte.

Vorgehen:
  1. Neuer Ausschnitt (steht in bauen.py unter "vo-laser-kopf"): links etwas
     weniger blaues Regal, rechts endet das Bild kurz hinter den Okularen des
     Mikroskops. Damit sind die Holzplatte und fast der ganze Tritt draussen.
     Ein reiner Zuschnitt ohne jeden Tritt haette die Okulare abgeschnitten
     (der Tritt steht schraeg und kommt unten bis an die Tischecke).
  2. Der schmale Keil, den der Tritt am rechten Rand noch zeigt (Holm samt
     Schatten an der Wand, Fuss an der Tischecke), wird mit LaMa gefuellt
     (lokal, siehe lama.py). Gefuellt wird im fertigen Ausschnitt, damit der
     Rest des Tritts nicht als Vorlage dient.
Alles andere bleibt Pixel fuer Pixel das Original (Laserkopf, Mikroskop,
Bildschirm, Drahtspule, Tisch, Zange an der Tischkante). Danach wie in
bauen.py: verkleinern auf 1400 x 788, mild nachschaerfen, kein Filter.
ACHTUNG: bauen.py allein erzeugt die Fassung mit Tritt-Rest; danach dieses
Skript erneut ausfuehren.

Aufruf im Projektordner (venv mit torch, scipy, pillow, numpy):
  python tools/fotos-vor-ort/laser_kopf.py
"""
import os, sys
import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bauen  # noqa: E402
import lama   # noqa: E402

name = "vo-laser-kopf"
nr, x0, y0, wanteil, fmt, px, hell = bauen.BILDER[name]
im = bauen.original(nr)
assert im.size == (3840, 2160), im.size
W0, H0 = im.size
w = wanteil * W0
h = w / fmt
box = (round(x0 * W0), round(y0 * H0), min(round(x0 * W0 + w), W0), min(round(y0 * H0 + h), H0))
a = np.asarray(im.crop(box)).copy()
H, W = a.shape[:2]

# Tritt-Rest (Pixel im Original 3840 x 2160): Holm mit Schatten an der Wand,
# Fuss an der Tischecke, dahinter bis zur Tischkante (Kante bleibt stehen).
TRITT = [(3330, 780), (3292, 820), (3264, 1000), (3207, 1300), (3185, 1470),
         (3176, 1600), (3172, 1650), (3175, 1690), (3162, 1700), (3150, 1722),
         (3152, 1728), (3191, 1800), (3229, 1880), (3243, 1910), (3330, 1910)]
m = lama.vieleck(H, W, [(x - box[0], y - box[1]) for x, y in TRITT])
a = lama.fuellen(a, m, kontext=0.5, max_seite=1024, feder=2.0)

im = Image.fromarray(a)
if os.environ.get("ROH_OUT"):
    im.save(os.environ["ROH_OUT"])
im = im.resize((px, round(px / fmt)), Image.LANCZOS)
im = bauen.aufhellen(im, hell)
im = im.filter(ImageFilter.UnsharpMask(radius=0.8, percent=45, threshold=2))
ziel = os.environ.get("ZIEL_OUT") or os.path.join(bauen.ZIEL, f"{name}.jpg")
im.save(ziel, "JPEG", quality=bauen.QUALITAET, optimize=True, progressive=True)
print("fertig", ziel, im.size, round(os.path.getsize(ziel) / 1024), "kB")
