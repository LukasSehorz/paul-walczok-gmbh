"""Teamfoto: Hintergrund mit Nano Banana 3 weichgezeichnet (15.12.2026).

abgeloest am 21.12.2026 durch team_oval.py

Wunsch Lukas (15.12.2026, nach Ansicht der Seite): "immer noch zu scharf".
Wirklich der ganze Hintergrund unscharf, auch direkt hinter und neben den
Personen, und nach links, rechts, oben und unten immer staerker. Links und
rechts noch etwas mehr abschneiden, das Bild bleibt aber laenglich. Dafuer
ausdruecklich Nano Banana 3 ueber kie.ai. "Am Bild darf nichts geaendert
werden", nur der Hintergrund unschaerfer.

Ablauf:
  1. Ausschnitt 3:2 aus Foto 0117 wie team_unscharf.py (gleiche Hoehe).
  2. Dieser Ausschnitt geht an Nano Banana 3 (kie.ai, Modell "nano-banana-3",
     2K). Auftrag: nur den Hintergrund wie mit offener Blende weichzeichnen.
     Das Rohergebnis liegt in "Bilder & Videos/ki/" (nicht im Repo, siehe
     .gitignore) und wird bei weiteren Laeufen wiederverwendet (kein neuer
     Auftrag, keine neuen Kosten). Neu anfordern: NEU=1.
  3. Das KI-Bild wird auf das Original ausgerichtet. Davon wird NUR der
     Hintergrund verwendet, zusaetzlich lokal weichgezeichnet: an den
     Personen schon deutlich (SOCKEL), zu allen vier Raendern hin bis zur
     vollen Staerke. Die Personen kommen Pixel fuer Pixel aus dem Original
     (Maske lokal mit rembg/BiRefNet), die KI veraendert sie also nicht.
     Ergebnis 15.12.2026: Nano Banana 3 lieferte in zwei Versuchen (je
     6 Credits) ein praktisch unveraendertes, scharfes Bild (gemessen gleich
     scharf wie das Original). Die sichtbare Unschaerfe entsteht deshalb in
     Schritt 3 lokal; das KI-Bild dient nur als Hintergrundquelle.
  4. Endausschnitt schmaler: 27:20 (1,35:1) statt 3:2, links und rechts gleich
     viel weg. Ausgabe 1620 x 1200.

Aufruf im Projektordner (venv mit rembg, onnxruntime, scipy, pillow, numpy):
  python tools/fotos-vor-ort/team_nanobanana.py
"""
import json, os, sys, time, urllib.parse, urllib.request
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "..", "ki-bilder"))
import bauen  # noqa: E402
import kie_bild  # noqa: E402

ZIEL_W, ZIEL_H = 1620, 1200          # 27:20
# 15.12.2026 nachmittags (Lukas: "einen Ticken zu stark", soll realistisch
# bleiben; an den Personen nur leicht, nach aussen staerker; Boden nicht
# unscharf; es geht um links, rechts und oben):
STAERKE = float(os.environ.get("STAERKE", "0.7"))   # groesste Unschaerfe, 1.0 = wie team_unscharf.py
SOCKEL = float(os.environ.get("SOCKEL", "0.18"))    # Unschaerfe direkt an den Personen (Anteil der groessten)
VOLL_AB = 0.30                       # groesste Unschaerfe erst ab diesem Abstand zu den Personen (Anteil der Bildbreite)
RAND_AB = 0.30                       # Anstieg zum linken, rechten und oberen Rand (Anteil der Kantenlaenge)
BODEN_VON, BODEN_BIS = 0.56, 0.70    # Boden: ab hier (Anteil der Bildhoehe) laeuft die Unschaerfe an den Personen aus
STUFEN = 12
KI_ORDNER = os.path.join(bauen.WURZEL, "Bilder & Videos", "ki")
KI_ROH = os.path.join(KI_ORDNER, "0117_team_nanobanana3.png")
KI_EIN = os.path.join(KI_ORDNER, "0117_team_ausschnitt_3zu2.jpg")

# Versuch 1 (sanfter Auftrag, "lens blur f/1.2") lieferte ein praktisch
# unveraendertes, scharfes Bild. Deshalb deutlicher:
PROMPT = (
    "Portrait mode / bokeh edit. IMPORTANT: the background must become VERY blurry. "
    "Apply a heavy Gaussian-style background blur to everything that is not a person: "
    "shelves, boxes, pallets, machines, the HERMLE machine, the window, walls, the floor and "
    "the trolley must all be strongly out of focus so that no edges, labels or text are readable. "
    "The blur is already strong directly behind and between the people and becomes even "
    "stronger towards the left, right, top and bottom edges of the image. "
    "The nine people (including the two children) stay perfectly sharp and completely "
    "unchanged: same faces, expressions, hair, glasses, clothes, badges, hands, shoes, poses, "
    "colors and lighting. Same framing, same image size, nothing added, removed or moved."
)

# 1. Ausschnitt 3:2 wie team_unscharf.py
nr, x0, y0, wanteil, fmt, px, hell = bauen.BILDER["vo-team"]
im = bauen.original(nr)
W0, H0 = im.size
w = wanteil * W0
h = w / fmt
w32 = h * 3 / 2
rand = (w - w32) / 2
box = (round(x0 * W0 + rand), round(y0 * H0), round(x0 * W0 + rand + w32), round(y0 * H0 + h))
im = im.crop(box).convert("RGB")
W, H = im.size

# 2. Nano Banana 3 (nur wenn noch kein Rohergebnis da ist)
if os.environ.get("NEU") or not os.path.exists(KI_ROH):
    os.makedirs(KI_ORDNER, exist_ok=True)
    im.save(KI_EIN, "JPEG", quality=95)
    vor = kie_bild.guthaben()
    url = kie_bild.hochladen(KI_EIN)
    r = kie_bild.req(kie_bild.API + "/jobs/createTask", {"model": "nano-banana-3", "input": {
        "prompt": PROMPT, "image_input": [url], "aspect_ratio": "3:2", "resolution": "2K", "output_format": "png"}})
    tid = (r.get("data") or {}).get("taskId")
    if not tid:
        raise SystemExit("Auftrag abgelehnt: " + json.dumps(r, ensure_ascii=False)[:400])
    for _ in range(180):
        time.sleep(5)
        d = kie_bild.req(kie_bild.API + "/jobs/recordInfo?" + urllib.parse.urlencode({"taskId": tid}))["data"]
        if d["state"] == "success":
            urllib.request.urlretrieve(json.loads(d["resultJson"])["resultUrls"][0], KI_ROH)
            break
        if d["state"] in ("fail", "failed"):
            raise SystemExit(f"Nano Banana fehlgeschlagen: {d.get('failCode')} {d.get('failMsg')}")
    else:
        raise SystemExit("Zeitueberschreitung bei Nano Banana")
    print("Nano Banana 3 fertig, Guthaben", vor, "->", kie_bild.guthaben(), flush=True)

ki = Image.open(KI_ROH).convert("RGB").resize((W, H), Image.LANCZOS)

# 3a. Maske der Personen (lokal, wie team_unscharf.py)
from rembg import remove, new_session  # noqa: E402
sess = new_session("birefnet-general")
klein = im.copy(); klein.thumbnail((1600, 1600), Image.LANCZOS)
maske = remove(klein, session=sess, only_mask=True, post_process_mask=True).resize((W, H), Image.LANCZOS)
m = np.asarray(maske).astype(np.float32) / 255.0
hart = ndimage.binary_fill_holes(ndimage.binary_closing(m > 0.5, iterations=3))
rand_px = max(2, int(W * 0.0025))
m = np.clip(ndimage.gaussian_filter(hart.astype(np.float32), rand_px) * 1.3 - 0.15, 0, 1)

a = np.asarray(im).astype(np.float32)
k = np.asarray(ki).astype(np.float32)

# 3b. KI-Bild auf das Original ausrichten (Verschiebung ueber die Personen, Phasenkorrelation)
g_a = a.mean(axis=2) * hart
g_k = k.mean(axis=2) * hart
F = np.fft.fft2(g_a) * np.conj(np.fft.fft2(g_k))
kor = np.fft.ifft2(F / np.maximum(np.abs(F), 1e-6)).real
dy, dx = np.unravel_index(np.argmax(kor), kor.shape)
dy = dy - H if dy > H // 2 else dy
dx = dx - W if dx > W // 2 else dx
if abs(dx) > 40 or abs(dy) > 40:
    raise SystemExit(f"KI-Bild weicht zu stark ab (dx={dx}, dy={dy}), bitte ansehen")
k = ndimage.shift(k, (dy, dx, 0), order=1, mode="nearest")
print("Ausrichtung KI-Bild: dx", dx, "dy", dy, flush=True)

# 3c. Hintergrund aus dem KI-Bild, ohne Personen weiter weichzeichnen
frei = (~ndimage.binary_dilation(hart, iterations=max(2, int(W * 0.003)))).astype(np.float32)
radius = W0 * wanteil * 0.011 * STAERKE


def weich_ohne_personen(sig):
    if sig < 0.5:
        return k
    gew = ndimage.gaussian_filter(frei, sig)
    out = np.empty_like(k)
    for c in range(3):
        out[..., c] = ndimage.gaussian_filter(k[..., c] * frei, sig) / np.maximum(gew, 1e-3)
    voll = np.clip(gew / 0.05, 0, 1)[..., None]
    return out * voll + k * (1 - voll)


abst = ndimage.distance_transform_edt(~hart)
x = np.clip(abst / (W * VOLL_AB), 0, 1)
t_pers = SOCKEL + (1 - SOCKEL) * x * x * (3 - 2 * x)
ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
# Boden, auf dem die Personen stehen, bleibt scharf: unterhalb BODEN_VON laeuft
# der Anteil "Abstand zu den Personen" weich aus.
b = np.clip((ys / H - BODEN_VON) / (BODEN_BIS - BODEN_VON), 0, 1)
boden = b * b * (3 - 2 * b)
t_pers = t_pers * (1 - boden)
# Zum linken, rechten und oberen Rand hin staerker (nicht zum unteren)
zum_rand = np.minimum.reduce([xs / W, (W - 1 - xs) / W, ys / H])
r = np.clip(1 - zum_rand / RAND_AB, 0, 1)
t = np.maximum(t_pers, r * r * (3 - 2 * r))

stufen_t = np.linspace(0, 1, STUFEN)
bg = np.zeros_like(k)
vorher = weich_ohne_personen(radius * stufen_t[0])
for i in range(len(stufen_t) - 1):
    lo, hi = stufen_t[i], stufen_t[i + 1]
    naechste = weich_ohne_personen(radius * hi)
    wgt = np.clip((t - lo) / (hi - lo), 0, 1)
    innen = ((t >= lo) & (t <= hi))[..., None]
    bg = np.where(innen, vorher * (1 - wgt[..., None]) + naechste * wgt[..., None], bg)
    vorher = naechste

mm = m[..., None]
out = a * mm + bg * (1 - mm)              # Personen 1:1 aus dem Original
erg = Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))

# 4. schmaler: 27:20, links und rechts gleich viel weg
wn = round(H * ZIEL_W / ZIEL_H)
lx = (W - wn) // 2
erg = erg.crop((lx, 0, lx + wn, H)).resize((ZIEL_W, ZIEL_H), Image.LANCZOS)
erg = bauen.aufhellen(erg, hell)
erg = erg.filter(ImageFilter.UnsharpMask(radius=0.8, percent=45, threshold=2))
ziel = os.environ.get("ZIEL_OUT") or os.path.join(bauen.ZIEL, "vo-team.jpg")
erg.save(ziel, "JPEG", quality=bauen.QUALITAET, optimize=True, progressive=True)
if os.environ.get("KI_VORSCHAU"):
    Image.fromarray(np.clip(k, 0, 255).astype(np.uint8)).crop((lx, 0, lx + wn, H)).resize((ZIEL_W, ZIEL_H)).save(os.environ["KI_VORSCHAU"])
print("fertig", ziel, erg.size, "Ausschnitt", box, "schmaler um je", lx, "px", flush=True)
