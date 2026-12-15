"""Karrierefoto aufraeumen mit Nano Banana 3 (15.12.2026).

Kundenwunsch (Word-Dokument vom 10.12.2026): "Bild bitte auch ein wenig
cleanen". Lukas (15.12.2026): alles, was herumsteht und nicht gebraucht wird,
aus dem Bild nehmen (blaue Kiste, Metallteile links, gruene Kiste usw.), damit
es aufgeraeumt aussieht. Lokal (LaMa) sah das nicht natuerlich aus, deshalb
Nano Banana 3 ueber kie.ai.

Ablauf:
  1. Eingang ist das Ergebnis von karriere.py (Karton schon entfernt). Beim
     ersten Lauf wird es als "Bilder & Videos/ki/karriere_eingang.jpg"
     gesichert, weil dieses Skript karriere-fraesen.jpg ueberschreibt.
  2. Nano Banana 3 raeumt den Arbeitsplatz links auf. Rohergebnis in
     "Bilder & Videos/ki/karriere_nanobanana3.png" (nicht im Repo), wird
     wiederverwendet; neu anfordern mit NEU=1.
  3. Vom KI-Bild wird nur die linke Bildhaelfte (Arbeitsplatz) uebernommen.
     Mitarbeiter (Maske lokal mit rembg/BiRefNet) und alles rechts davon
     (Bedienpult, Kabel, Hermle) bleiben Pixel fuer Pixel das Original.
Reihenfolge bei neuem Bau: karriere.py, danach dieses Skript.

Aufruf im Projektordner (venv mit rembg, onnxruntime, scipy, pillow, numpy):
  python tools/fotos-vor-ort/karriere_aufraeumen.py
"""
import json, os, shutil, sys, time, urllib.parse, urllib.request
import numpy as np
from PIL import Image
from scipy import ndimage

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "ki-bilder"))
import kie_bild  # noqa: E402

WURZEL = os.path.normpath(os.path.join(HIER, "..", ".."))
ZIEL = os.environ.get("ZIEL_OUT") or os.path.join(WURZEL, "assets", "img", "karriere-fraesen.jpg")
KI_ORDNER = os.path.join(WURZEL, "Bilder & Videos", "ki")
EINGANG = os.path.join(KI_ORDNER, "karriere_eingang.jpg")
KI_ROH = os.path.join(KI_ORDNER, "karriere_nanobanana3.png")
SCHUTZ_AB = float(os.environ.get("SCHUTZ_AB", "0.50"))   # ab hier (Anteil der Breite) immer Original

PROMPT = (
    "Tidy up this photo of a machinist at the control panel of a HERMLE milling machine. "
    "Remove the clutter in the left half of the image: the blue plastic box with the "
    "'Walczok' label, the green plastic box, the loose sheet-metal parts and angle brackets, "
    "the round metal bowl and the curved sheet-metal piece, the red small box, the red "
    "T-handle tools, the papers and all small loose parts, bolts and blocks lying on the "
    "workbenches. The workbench tops stay, but are clean and empty (wooden top and grey "
    "worktop, drawers below). Fill the freed areas naturally with what would be behind them. "
    "Do NOT change the man, his face, clothes, pose, the control panel with its red frame and "
    "cable, the HERMLE machine, the yellow column, the staircase, the shelves in the background, "
    "the lighting, colors or framing. Same image size, photorealistic, no added objects."
)

os.makedirs(KI_ORDNER, exist_ok=True)
if not os.path.exists(EINGANG):
    shutil.copyfile(os.path.join(WURZEL, "assets", "img", "karriere-fraesen.jpg"), EINGANG)
im = Image.open(EINGANG).convert("RGB")
W, H = im.size

if os.environ.get("NEU") or not os.path.exists(KI_ROH):
    vor = kie_bild.guthaben()
    url = kie_bild.hochladen(EINGANG)
    r = kie_bild.req(kie_bild.API + "/jobs/createTask", {"model": "nano-banana-3", "input": {
        "prompt": PROMPT, "image_input": [url], "aspect_ratio": "4:3", "resolution": "2K", "output_format": "png"}})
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
a = np.asarray(im).astype(np.float32)
k = np.asarray(ki).astype(np.float32)

# Mitarbeiter: Maske lokal
from rembg import remove, new_session  # noqa: E402
m = np.asarray(remove(im, session=new_session("birefnet-general"), only_mask=True,
                      post_process_mask=True)).astype(np.float32) / 255.0
person = ndimage.binary_dilation(m > 0.4, iterations=4)

# Schutz: Person und alles rechts von SCHUTZ_AB, weicher Uebergang
schutz = person.copy()
schutz[:, int(W * SCHUTZ_AB):] = True
s = ndimage.gaussian_filter(schutz.astype(np.float32), 6)
s = np.clip(s * 1.5, 0, 1)[..., None]
out = a * s + k * (1 - s)
Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8)).save(ZIEL, "JPEG", quality=82, optimize=True, progressive=True)
if os.environ.get("KI_VORSCHAU"):
    ki.save(os.environ["KI_VORSCHAU"])
print("fertig", ZIEL, (W, H), flush=True)
