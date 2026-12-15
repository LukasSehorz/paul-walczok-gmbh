"""LaMa-Retusche (Objekte entfernen), nur lokal, 15.12.2026.

Gemeinsamer Helfer fuer karriere.py und laser_film.py.
Das Modell "big-lama" (Apache-2.0, TorchScript-Fassung aus
simple-lama-inpainting, ca. 200 MB) laeuft auf diesem Rechner ueber
PyTorch (CPU). Es wird nichts hochgeladen.

Modell-Datei: Umgebungsvariable LAMA_MODELL oder ~/.cache/lama/big-lama.pt
  Herunterladen (einmalig):
  curl -L -o ~/.cache/lama/big-lama.pt \
    https://github.com/enesmsahin/simple-lama-inpainting/releases/download/v0.1.0/big-lama.pt

Braucht: torch, numpy, pillow, scipy.
"""
import os
import numpy as np
from scipy import ndimage

_MODELL = None


def modell():
    global _MODELL
    if _MODELL is None:
        import torch
        pfad = os.environ.get("LAMA_MODELL", os.path.expanduser("~/.cache/lama/big-lama.pt"))
        if not os.path.exists(pfad):
            raise SystemExit(f"LaMa-Modell fehlt: {pfad} (siehe Kopf von lama.py)")
        _MODELL = torch.jit.load(pfad, map_location="cpu").eval()
    return _MODELL


def _lama(rgb, maske):
    """rgb: HxWx3 uint8/float 0..255, maske: HxW bool. Gibt HxWx3 float zurueck."""
    import torch
    H, W = maske.shape
    ph, pw = (-H) % 8, (-W) % 8
    img = np.pad(np.asarray(rgb, np.float32) / 255.0, ((0, ph), (0, pw), (0, 0)), mode="reflect")
    m = np.pad(maske.astype(np.float32), ((0, ph), (0, pw)), mode="reflect")
    ti = torch.from_numpy(img).permute(2, 0, 1)[None]
    tm = torch.from_numpy((m > 0).astype(np.float32))[None, None]
    with torch.inference_mode():
        out = modell()(ti, tm)[0].permute(1, 2, 0).numpy()
    return np.clip(out[:H, :W] * 255.0, 0, 255)


def fuellen(rgb, maske, kontext=0.6, max_seite=1024, feder=2.0):
    """Entfernt den Bereich `maske` (HxW bool) aus `rgb` (HxWx3 uint8).

    Gearbeitet wird in einem Ausschnitt um die Maske (plus `kontext` mal deren
    Groesse an Umgebung). Ist der Ausschnitt groesser als `max_seite`, wird er
    fuer LaMa verkleinert und das Ergebnis wieder vergroessert. Uebernommen
    wird NUR die Maskenflaeche (mit `feder` Pixel weichem Rand); alles andere
    bleibt Pixel fuer Pixel das Original.
    """
    from PIL import Image
    a = np.asarray(rgb).astype(np.float32)
    ys, xs = np.nonzero(maske)
    if len(ys) == 0:
        return a.astype(np.uint8)
    H, W = maske.shape
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    rh, rw = (y1 - y0), (x1 - x0)
    k = int(max(rh, rw) * kontext) + 16
    y0, y1 = max(0, y0 - k), min(H, y1 + k)
    x0, x1 = max(0, x0 - k), min(W, x1 + k)
    aus = a[y0:y1, x0:x1]
    mk = maske[y0:y1, x0:x1]
    h, w = mk.shape
    f = min(1.0, max_seite / max(h, w))
    if f < 1.0:
        kw, kh = max(8, round(w * f)), max(8, round(h * f))
        klein = np.asarray(Image.fromarray(aus.astype(np.uint8)).resize((kw, kh), Image.LANCZOS))
        mkk = np.asarray(Image.fromarray(mk.astype(np.uint8) * 255).resize((kw, kh), Image.BILINEAR)) > 0
        mkk = ndimage.binary_dilation(mkk, iterations=1)
        erg = _lama(klein, mkk)
        erg = np.asarray(Image.fromarray(np.clip(erg + 0.5, 0, 255).astype(np.uint8)).resize((w, h), Image.LANCZOS)).astype(np.float32)
    else:
        erg = _lama(aus, mk)
    gew = mk.astype(np.float32)
    if feder > 0:
        gew = np.clip(ndimage.gaussian_filter(gew, feder) * 2.0, 0, 1)
        gew = np.maximum(gew, mk.astype(np.float32))  # Maske selbst immer ganz ersetzt
    gew = gew[..., None]
    out = a.copy()
    out[y0:y1, x0:x1] = aus * (1 - gew) + erg * gew
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def vieleck(H, W, punkte):
    """Maske aus einem Vieleck (Liste von (x, y) in Pixeln)."""
    from PIL import Image, ImageDraw
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).polygon([tuple(p) for p in punkte], fill=255)
    return np.asarray(m) > 0

