"""Foto fuer den Karriere-Bereich (Stellenanzeigen), 03.12.2026.

Wunsch Georg Fleischmann (Mail 03.12.2026): Bei den Stellenanzeigen soll
nicht das Laserschweissen zu sehen sein, sondern jemand an einer Dreh- oder
Fraesmaschine. Auf den Fotos und Videos vom Termin vor Ort (18.11.2026) steht
niemand an einer Dreh- oder Fraesmaschine. Gefunden hat sich ein Foto aus dem
eigenen Instagram-Konto von Walczok: ein Mitarbeiter an der Bedienung des
Hermle-Bearbeitungszentrums (Beitrag CVAFgM_M1zd).

nachfordern: Georg bestaetigt, dass der Mitarbeiter noch im Betrieb ist und
mit dem Foto auf der Webseite einverstanden ist. Sonst schickt Georg ein neues
Foto, dann hier nur QUELLE und Ausschnitt tauschen.

Wie in bauen.py: nur zuschneiden und verkleinern, kein Filter, keine
Farbaenderung. Ziel 1200 x 900 (4:3 wie der Rahmen auf der Seite).

Aufruf im Projektordner:  python3 tools/fotos-vor-ort/karriere.py
"""
import os
from PIL import Image, ImageOps

WURZEL = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
QUELLE = os.path.join(WURZEL, "Bilder & Videos", "Walczok_Instagram_Bilder", "075_CVAFgM_M1zd.jpg")
ZIEL = os.path.join(WURZEL, "assets", "img", "karriere-fraesen.jpg")

# Ausschnitt im 1440 x 1440 grossen Original: Kran links, Mitarbeiter mit
# Bedienpult in der Mitte, Kopf bis Schuhe ganz im Bild.
BOX = (100, 370, 1400, 1345)        # 1300 x 975 = 4:3
ZIELGROESSE = (1200, 900)

im = ImageOps.exif_transpose(Image.open(QUELLE)).convert("RGB")
assert im.size == (1440, 1440), im.size
im = im.crop(BOX).resize(ZIELGROESSE, Image.LANCZOS)
im.save(ZIEL, "JPEG", quality=82, optimize=True, progressive=True)
print("fertig", ZIEL, im.size, round(os.path.getsize(ZIEL) / 1024), "kB")
