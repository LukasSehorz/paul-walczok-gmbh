"""Foto fuer "Von der Maschine zum fertigen Teil", Paar "Messen", 15.12.2026.

Kundenwunsch (Word-Dokument vom 10.12.2026) zum frueheren Bild "Teil an der
Messuhr" (vo-ref-messuhr.jpg, Foto 0171): "Anderes Bild, Teil nicht zu
erkennen". Ersatz ist ein Foto aus dem eigenen Instagram-Konto von Walczok
(Beitrag CUZxuREMu6Q): ein Mitarbeiter misst ein ringfoermiges Bauteil an der
Koordinatenmessmaschine. Derselbe Mitarbeiter wie auf dem Karrierefoto
(karriere.py).

nachfordern: Georg bestaetigt, dass der Mitarbeiter mit dem Foto
einverstanden ist (derselbe wie auf dem Karrierefoto).

Wie bei karriere.py: nur zuschneiden und verkleinern, keine Farbaenderung,
keine Retusche. Ausschnitt 4:3 quer ueber die volle Breite des 1440 x 1440
grossen Originals: Kopf mit etwas Luft, Haende mit Taster, Bauteil auf der
Granitplatte und die Saeule der Maschine; unten endet das Bild an den Knien.
Ziel 1000 x 750 wie die anderen 4:3-Bilder im Abschnitt.

Aufruf im Projektordner (pillow):
  python3 tools/fotos-vor-ort/messmaschine.py
"""
import os
from PIL import Image, ImageOps

WURZEL = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
QUELLE = os.path.join(WURZEL, "Bilder & Videos", "Walczok_Instagram_Bilder", "076_CUZxuREMu6Q.jpg")
ZIEL = os.environ.get("ZIEL_OUT") or os.path.join(WURZEL, "assets", "img", "vo-ref-messmaschine.jpg")

BOX = (0, 40, 1440, 1120)           # 1440 x 1080 = 4:3
ZIELGROESSE = (1000, 750)

im = ImageOps.exif_transpose(Image.open(QUELLE)).convert("RGB")
assert im.size == (1440, 1440), im.size
im = im.crop(BOX).resize(ZIELGROESSE, Image.LANCZOS)
# Ohne exif-Argument schreibt Pillow keine Kameradaten mit
im.save(ZIEL, "JPEG", quality=82, optimize=True, progressive=True)
print("fertig", ZIEL, im.size, round(os.path.getsize(ZIEL) / 1024), "kB")
