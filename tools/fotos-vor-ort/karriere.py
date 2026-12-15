"""Foto fuer den Karriere-Bereich (Stellenanzeigen), 03.12.2026, aufgeraeumt 15.12.2026.

Wunsch Georg Fleischmann (Mail 03.12.2026): Bei den Stellenanzeigen soll
nicht das Laserschweissen zu sehen sein, sondern jemand an einer Dreh- oder
Fraesmaschine. Auf den Fotos und Videos vom Termin vor Ort (18.11.2026) steht
niemand an einer Dreh- oder Fraesmaschine. Gefunden hat sich ein Foto aus dem
eigenen Instagram-Konto von Walczok: ein Mitarbeiter an der Bedienung des
Hermle-Bearbeitungszentrums (Beitrag CVAFgM_M1zd).

nachfordern: Georg bestaetigt, dass der Mitarbeiter noch im Betrieb ist und
mit dem Foto auf der Webseite einverstanden ist. Sonst schickt Georg ein neues
Foto, dann hier nur QUELLE und Ausschnitt tauschen.

Kundenwunsch (Word-Dokument vom 10.12.2026): "Bild bitte auch ein wenig
cleanen". Seit 15.12.2026 wird der braune Karton am unteren Bildrand entfernt:
  1. das rechte Tischbein, das der Karton unten verdeckt, wird mit seinem
     eigenen Abschnitt weiter oben bis zum Bildrand verlaengert;
  2. den Boden dahinter ergaenzt LaMa (lokal, siehe lama.py).
Alles andere bleibt Pixel fuer Pixel das Original (Mann, Maschine, blaue
Walczok-Kiste, Tisch). Den Tisch links aufzuraeumen (lose Blechteile, gruene
Kiste) mit LaMa sah nicht natuerlich aus; seit 15.12.2026 raeumt
karriere_aufraeumen.py (Nano Banana 3) danach den Arbeitsplatz auf.

Sonst wie in bauen.py: nur zuschneiden und verkleinern, kein Filter, keine
Farbaenderung. Ziel 1200 x 900 (4:3 wie der Rahmen auf der Seite).

Aufruf im Projektordner (venv mit torch, scipy, pillow, numpy):
  python tools/fotos-vor-ort/karriere.py
"""
import os, sys
import numpy as np
from PIL import Image, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lama  # noqa: E402

WURZEL = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
QUELLE = os.path.join(WURZEL, "Bilder & Videos", "Walczok_Instagram_Bilder", "075_CVAFgM_M1zd.jpg")
ZIEL = os.environ.get("ZIEL_OUT") or os.path.join(WURZEL, "assets", "img", "karriere-fraesen.jpg")

# Ausschnitt im 1440 x 1440 grossen Original: Kran links, Mitarbeiter mit
# Bedienpult in der Mitte, Kopf bis Schuhe ganz im Bild.
BOX = (100, 370, 1400, 1345)        # 1300 x 975 = 4:3
ZIELGROESSE = (1200, 900)

# Karton (Pixel im Original), Tischbein rechts daneben
KARTON = [(318, 1255), (543, 1312), (548, 1440), (266, 1440), (283, 1340), (304, 1262)]
BEIN_X = (476, 544)                 # Tischbein, links bis rechts
BEIN_SPENDER = (1262, 1302)         # Zeilen, in denen das Bein frei steht

im = ImageOps.exif_transpose(Image.open(QUELLE)).convert("RGB")
assert im.size == (1440, 1440), im.size
a = np.asarray(im).copy()
H, W = a.shape[:2]

# 1. Tischbein nach unten verlaengern (Spenderzeilen wiederholt, ohne Fuge)
y0, y1 = BEIN_SPENDER
x0, x1 = BEIN_X
n = y1 - y0
for y in range(y1, H):
    k = (y - y1) % (2 * n)
    ys = y1 - 1 - k if k < n else y0 + (k - n)      # gespiegelt, damit keine Kante entsteht
    a[y, x0:x1] = a[ys, x0:x1]

# 2. Karton ohne das Bein mit LaMa fuellen
from scipy import ndimage  # noqa: E402
m = lama.vieleck(H, W, KARTON)
m = ndimage.binary_dilation(m, iterations=6)
m[:, x0 + 2:x1 - 2] = False
a = lama.fuellen(a, m, kontext=0.8, max_seite=1024, feder=2.0)

im = Image.fromarray(a)
if os.environ.get("ROH_OUT"):
    im.save(os.environ["ROH_OUT"])
im = im.crop(BOX).resize(ZIELGROESSE, Image.LANCZOS)
im.save(ZIEL, "JPEG", quality=82, optimize=True, progressive=True)
print("fertig", ZIEL, im.size, round(os.path.getsize(ZIEL) / 1024), "kB")
