"""Teamfoto: sanfte, ovale Hintergrund-Unschaerfe um die Gruppe (21.12.2026).

Kundenwunsch (Georg Fleischmann, Word-Datei vom 16.12.2026), woertlich:
  "Der Verlauf von scharf zu unscharf ist mir zu abrupt und man sieht so
  komisch Konturen um die Menschen. Es muss nicht so unscharf sein und die
  Unschaerfe soll eher oval um die Gruppe entstehen. Sollte das nicht moeglich
  sein, dann lassen wir es lieber scharf."
Weiter gueltig: Format 27:20 mit dem bisherigen Ausschnitt (1620 x 1200), Boden
bei den Fuessen scharf, Unschaerfe eher links, rechts und oben, natuerlich und
nicht nach Filter.

Warum die alte Fassung Konturen hatte (team_nanobanana.py, 15.12.2026): Die
Personen wurden per Maske ausgeschnitten und der Hintergrund direkt an der
Maskenkante schon deutlich weichgezeichnet. Scharf und unscharf stiessen dort
hart aneinander, und der weiche Maskenrand zeigte einen schmalen Streifen
scharfen Hintergrunds rund um jede Person.

Ablauf (alles lokal, das Foto geht an keinen fremden Dienst, keine Bild-KI):
  1. Gleicher Ausschnitt wie bisher: 3:2 aus Foto 0117 (bauen.py "vo-team"),
     davon mittig 27:20. Gerechnet wird am Original in voller Aufloesung, mit
     PAD Pixeln Rand rundum, damit das Weichzeichnen am Bildrand echte
     Nachbarpixel hat.
  2. Unschaerfe-Karte t (0 = scharf, 1 = volle Staerke) aus der Geometrie:
     ein Oval (Superellipse) um die Gruppe, innen t = 0, nach aussen sehr
     weich ansteigend (Smootherstep ueber ANSTIEG der Halbachse). Mitte unter
     der Bildmitte, unten sehr lange Halbachse: der Boden bei den Fuessen
     bleibt scharf, die Unschaerfe liegt oben, links und rechts.
  3. Personenschutz ueber die Karte, nicht per Ausschneiden: Eine Maske der
     Personen (rembg/BiRefNet lokal, nur als Messhilfe) liefert den Abstand
     jedes Pixels zur naechsten Person. t wird mit einer weichen Rampe
     multipliziert: auf den Personen und bis PERSONEN_FREI daneben 0, dann
     ueber PERSONEN_RAMPE sanft auf 1. Die Personen bleiben dadurch Pixel fuer
     Pixel wie im scharfen Bild, es gibt keine Maskenkante im Bild und keinen
     Saum, und weil die Unschaerfe zur Person hin auf 0 faellt, reicht der
     Weichzeichner nie bis in die Personen (keine Farbe laeuft aus).
  4. Echte ortsabhaengige Unschaerfe: Stapel aus STUFEN Gauss-Stufen (Sigma 0
     bis STAERKE x Radius), zwischen zwei Stufen linear gemischt.
  5. Wie bauen.py: auf 1620 x 1200 verkleinern, Aufhellung (HELL des Eintrags),
     mild nachschaerfen, JPEG mit bauen.QUALITAET.

Die komplett scharfe Fassung mit gleichem Ausschnitt (Rueckfallweg laut
Kunde) entsteht mit SCHARF=1 (dann ohne Unschaerfe).

Reihenfolge: bauen.py ueberschreibt vo-team.jpg mit der scharfen 2:1-Fassung,
danach dieses Skript laufen lassen.

Aufruf im Projektordner (venv mit numpy, scipy, pillow, rembg, onnxruntime):
  python tools/fotos-vor-ort/team_oval.py
Umgebungsvariablen: ZIEL_OUT (anderes Ziel), SCHARF=1 (ohne Unschaerfe),
T_OUT (Unschaerfe-Karte als PNG), MASKE_OUT (Personenmaske als PNG).
"""
import os, sys
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bauen  # noqa: E402

ZIEL_W, ZIEL_H = 1620, 1200            # 27:20 wie bisher

# Alle Lagen und Laengen in Pixeln des fertigen Bildes (1620 x 1200).
OVAL_MITTE = (800, 620)                # etwas unter der Bildmitte (600), Gruppe steht leicht rechts der Mitte
HALBACHSE_LINKS = 600                  # Innenrand des scharfen Ovals links: x = 200 auf Hoehe der Mitte
HALBACHSE_RECHTS = 560                 # rechts: x = 1360
HALBACHSE_OBEN = 500                   # oben: y = 120 (Scheitel der Koepfe)
HALBACHSE_UNTEN = 1250                 # unten weit ausserhalb: Boden bei den Fuessen bleibt scharf
# Ovalgroesse als Faktor auf die Halbachsen (links, rechts, oben), < 1 = Unschaerfe
# beginnt naeher an der Gruppe. Ueberschreibbar per Umgebungsvariable OVAL_SKALA.
OVAL_SKALA = float(os.environ.get("OVAL_SKALA", "0.6"))   # 21.12.2026 nachmittags (Lukas: mehr Flaeche Richtung Personen)
HALBACHSE_LINKS *= OVAL_SKALA
HALBACHSE_RECHTS *= OVAL_SKALA
HALBACHSE_OBEN *= OVAL_SKALA
FORM_P = 2.6                           # 2 = Ellipse, groesser = eckiger (Superellipse)
ANSTIEG = 0.7                          # Breite des weichen Anstiegs, Anteil der Halbachse (links 420 px, oben 350 px)
PERSONEN_FREI = 5                      # bis zu diesem Abstand neben einer Person bleibt alles scharf
PERSONEN_RAMPE = 130                   # danach steigt die Unschaerfe ueber diese Strecke sanft an
# Groesste Unschaerfe als Anteil von RADIUS (wie team_unscharf.py STAERKE 1.0).
# Die Fassung vom 15.12.2026 hatte 0.7, hier gut die Haelfte davon weniger:
# 0.30 = Sigma rund 9,6 px im Original, 7,9 px im fertigen Bild.
# 21.12.2026 nachmittags: Lukas meinte nicht staerker, sondern mehr Flaeche
# Richtung Personen. Staerke bleibt 0.30, das Oval wird enger (OVAL_SKALA).
STAERKE = float(os.environ.get("STAERKE", "0.30"))
STUFEN = 16
PAD = 64                               # Rand im Original fuer das Weichzeichnen


def smootherstep(x):
    x = np.clip(x, 0, 1)
    return x * x * x * (x * (x * 6 - 15) + 10)


# 1. Ausschnitt wie team_nanobanana.py: 3:2, davon mittig 27:20
nr, x0, y0, wanteil, fmt, px, hell = bauen.BILDER["vo-team"]
im = bauen.original(nr)
W0, H0 = im.size
w = wanteil * W0
h = w / fmt
w32 = h * 3 / 2
rand = (w - w32) / 2
box32 = (round(x0 * W0 + rand), round(y0 * H0), round(x0 * W0 + rand + w32), round(y0 * H0 + h))
H = box32[3] - box32[1]
wn = round(H * ZIEL_W / ZIEL_H)
lx = (box32[2] - box32[0] - wn) // 2
box = (box32[0] + lx, box32[1], box32[0] + lx + wn, box32[3])
S = wn / ZIEL_W                        # Originalpixel je Ausgabepixel
pbox = (box[0] - PAD, box[1] - PAD, box[2] + PAD, box[3] + PAD)
if pbox[0] < 0 or pbox[1] < 0 or pbox[2] > W0 or pbox[3] > H0:
    sys.exit(f"Rand {pbox} liegt ausserhalb von {W0}x{H0}")
a = np.asarray(im.crop(pbox)).astype(np.float32)
hh, ww = a.shape[:2]
RADIUS = W0 * wanteil * 0.011          # wie team_unscharf.py (Pixel im Original)

if os.environ.get("SCHARF"):
    t = np.zeros((hh, ww), np.float32)
else:
    # 2. Oval aus der Geometrie
    ys, xs = np.mgrid[0:hh, 0:ww].astype(np.float32)
    X = (xs - PAD) / S
    Y = (ys - PAD) / S
    cx, cy = OVAL_MITTE
    dx = np.where(X < cx, (X - cx) / HALBACHSE_LINKS, (X - cx) / HALBACHSE_RECHTS)
    dy = np.where(Y < cy, (Y - cy) / HALBACHSE_OBEN, (Y - cy) / HALBACHSE_UNTEN)
    r = (np.abs(dx) ** FORM_P + np.abs(dy) ** FORM_P) ** (1 / FORM_P)
    t_oval = smootherstep((r - 1) / ANSTIEG)

    # 3. Personenschutz ueber die Karte (Maske nur als Messhilfe, lokal)
    from rembg import remove, new_session  # noqa: E402
    sess = new_session("birefnet-general")
    roh = Image.fromarray(a.astype(np.uint8))
    klein = roh.copy(); klein.thumbnail((1600, 1600), Image.LANCZOS)
    m = remove(klein, session=sess, only_mask=True, post_process_mask=True).resize((ww, hh), Image.LANCZOS)
    m = np.asarray(m).astype(np.float32) / 255.0
    hart = ndimage.binary_fill_holes(ndimage.binary_closing(m > 0.5, iterations=3))
    abst = ndimage.distance_transform_edt(~hart) / S          # in Ausgabepixeln
    t = t_oval * smootherstep((abst - PERSONEN_FREI) / PERSONEN_RAMPE)
    if os.environ.get("MASKE_OUT"):
        Image.fromarray((hart * 255).astype(np.uint8)).crop((PAD, PAD, PAD + wn, PAD + H)).resize((ZIEL_W, ZIEL_H)).save(os.environ["MASKE_OUT"])

# 4. Gauss-Stapel, zwischen den Stufen linear gemischt. Bei t = 0 kommt das
#    Original unveraendert heraus (Gewicht der naechsten Stufe ist dann 0).
sig_max = RADIUS * STAERKE


def lage(s):
    sig = sig_max * s
    if sig < 0.3:
        return a
    return np.stack([ndimage.gaussian_filter(a[..., c], sig, mode="nearest") for c in range(3)], -1)


stufen_t = np.linspace(0, 1, STUFEN)
out = a.copy()
vorher = lage(stufen_t[0])
for i in range(STUFEN - 1):
    lo, hi = stufen_t[i], stufen_t[i + 1]
    if not (t > lo).any():
        break
    naechste = lage(hi)
    wgt = np.clip((t - lo) / (hi - lo), 0, 1)[..., None]
    innen = ((t > lo) & (t <= hi))[..., None]
    out = np.where(innen, vorher * (1 - wgt) + naechste * wgt, out)
    vorher = naechste

# 5. Wie bauen.py: zuschneiden, verkleinern, aufhellen, mild nachschaerfen
erg = Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8)).crop((PAD, PAD, PAD + wn, PAD + H))
erg = erg.resize((ZIEL_W, ZIEL_H), Image.LANCZOS)
erg = bauen.aufhellen(erg, hell)
erg = erg.filter(ImageFilter.UnsharpMask(radius=0.8, percent=45, threshold=2))
ziel = os.environ.get("ZIEL_OUT") or os.path.join(bauen.ZIEL, "vo-team.jpg")
erg.save(ziel, "JPEG", quality=bauen.QUALITAET, optimize=True, progressive=True)
if os.environ.get("T_OUT"):
    Image.fromarray((np.clip(t, 0, 1) * 255 + 0.5).astype(np.uint8)).crop((PAD, PAD, PAD + wn, PAD + H)).resize((ZIEL_W, ZIEL_H)).save(os.environ["T_OUT"])
print("fertig", ziel, erg.size, "Ausschnitt", box, "Sigma max %.1f px (Original)" % sig_max, flush=True)
