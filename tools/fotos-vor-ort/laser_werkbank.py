"""Laserfilm: Werkbank, Kisten und Rollbretter hinter dem Stuhl entfernen, 15.12.2026.

Wunsch Lukas (15.12.2026 abends): rechts hinter dem Stuhl des Mitarbeiters am
Mikroskop sollen weg: die Werkbank mit gelbem Rahmen samt allem darauf (Zettel,
Schere, Scheibe, Stangen, das Holzregal mit Werkzeug), alles darunter (blaue
Transportkoffer usw.) und die zwei an die Wand gelehnten Rollbretter. Dahinter
soll ruhig weisse Wand mit grauem Sockel und grauer Boden sein. Der blaue
Regalpfosten bleibt (er laeuft jetzt bis zum Boden), die schraegen Regal-
traversen oben rechts fallen mit weg. Mitarbeiter und Stuhl bleiben.

Wird von laser_film.py als Schritt 3c aufgerufen (nach Zettel und Tritt).

Vorgehen:
  1. Saubere Vorlage: EIN Standbild (Bild 170, Kamera am weitesten rechts, dort
     ist die ganze Stelle zu sehen) wurde einmal mit Nano Banana 3 (kie.ai)
     aufgeraeumt. Rohergebnis: "Bilder & Videos/ki/laser_f0170_nanobanana3_b.png"
     (nicht im Repo). Daraus baut dieses Skript lokal die Vorlage in doppelter
     Aufloesung: Wand, Sockel und Boden hinter dem Stuhl werden an der
     Stuhlkante gespiegelt ergaenzt (bis zum unteren Rand, weich ueberblendet),
     der Regalpfosten wird mit seinem Lochraster bis zum Boden fortgesetzt.
  2. Kamera verfolgen, getrennt fuer Wand und Boden (KLT, Homographie zu Bild
     170). Die Vorlage folgt oberhalb der Bodenlinie der Wand, auf dem Boden
     der Bodenebene; dazwischen ein weicher Uebergang.
  3. Stuhl schuetzen: Rueckenlehne je Bild mit SAM (Segment Anything, lokal ueber
     rembg; zwei Punkte auf der Lehne). Nur so trennt sich die schwarze Lehne von
     der ebenso dunklen Tischunterseite dahinter. Sitzkante zusaetzlich nach
     Farbe (dunkel, farblos), je Zeile an der Lehnenkante abgeschnitten.
  4. Eingesetzt wird nur in der mitgefuehrten Flaeche rechts vom Stuhl (unten bis
     zum Bildrand, am Stuhlfuss vorbei), dazu Holzreste der Rollbretter und
     orange/rote Regalreste daneben; farbige Randpixel am Stuhl werden grau.
  5. Helligkeit: je ein Wert fuer Wand und Boden, dazu der Rest-Unterschied an
     der Grenze der Flaeche, weich nach innen fortgesetzt (Push-Pull). Auf dem
     Boden ein breiterer Uebergang (ca. 20 px) wegen des Stuhlschattens.
Gleicher Lauf = gleiches Ergebnis (kein Zufall, kein Netz ausser dem einmaligen
Laden des SAM-Modells).
Zum Testen: WERKBANK_SPUR=<werkbank_spur.json> und WERKBANK_SAM=<sam_lehne.npz>
uebernehmen Kameraspur und SAM-Masken eines frueheren Laufs mit denselben Bildern.

Aufruf (aus laser_film.py):  laser_werkbank.entfernen(quelle, ziel, arbeit)
Braucht: opencv-python, numpy, scipy, rembg (SAM), pillow.
"""
import glob, json, os
import cv2
import numpy as np
from scipy import ndimage

HIER = os.path.dirname(os.path.abspath(__file__))
KI_ROH = os.path.join(HIER, "..", "..", "Bilder & Videos", "ki", "laser_f0170_nanobanana3_b.png")
R = 169                                    # Bezugsbild (Index), Bild 170
LK = dict(winSize=(21, 21), maxLevel=3,
          criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 40, 0.01))

# Alle Masse in Pixeln von Bild 170 (1280 x 720)
# Flaechen zum Verfolgen
WAND = np.array([[690, 0], [1280, 0], [1280, 95], [1150, 215], [960, 215], [960, 330], [900, 330], [870, 150],
                 [800, 150], [800, 110], [690, 110]], np.float32)
BODEN = [np.array([[0, 560], [220, 560], [230, 700], [380, 700], [380, 560], [620, 560], [620, 720], [0, 720]], np.float32),
         np.array([[940, 610], [1280, 610], [1280, 720], [940, 720]], np.float32)]
# Stuhllehne mit Sitz (rechter Teil), genaue Kontur
STUHL = np.array([(913, 200), (920, 191), (935, 189), (946, 191), (953, 196), (958, 202), (960, 210), (960, 280),
                  (957, 292), (952, 305), (946, 322), (943, 338), (946, 350), (947, 380), (947, 405), (950, 412),
                  (950, 425), (946, 432), (945, 440), (944, 470), (941, 488), (934, 500), (922, 507), (905, 512),
                  (880, 515), (870, 500), (875, 440), (880, 400), (885, 330), (895, 270), (905, 225)], np.int32)
# Ersatzflaeche: oben/rechts an der Wand, unten auf dem Boden vor Koffer und Rollbrettern
ZONE_WAND = [(1500, -80), (983, -80), (983, 190), (962, 198), (886, 199), (886, 470)]
# unten bis zum Bildrand, rechts am Stuhlfuss (Fuss reicht in Bild 170 bis x = 945)
# vorbei; sonst bleibt die untere Kofferecke als dunkler Keil auf dem Boden stehen
ZONE_BODEN = [(886, 556), (930, 572), (962, 602), (978, 650), (988, 720), (988, 900), (1500, 900)]


def sockel_oben(x):
    return 408 - 0.0156 * (x - 960)


def bodenlinie(x):
    return 431 - 0.0188 * (x - 960)


def vorlage():
    """Saubere Vorlage in doppelter Aufloesung (2560 x 1440, BGR float)."""
    nb = cv2.imread(KI_ROH)
    if nb is None:
        raise SystemExit("Werkbank: KI-Vorlage fehlt: " + KI_ROH)
    P2 = cv2.resize(nb, (2560, 1440), interpolation=cv2.INTER_AREA).astype(np.float32)
    src = P2.copy()
    # hinter dem Stuhl: an x = 966 gespiegelt, zeilentreu zu Sockel/Bodenlinie
    # bis zum unteren Rand (sonst bleibt ein abgeschnittenes Stuhlbein in der
    # Vorlage, das in anderen Bildern als dunkler Keil auf dem Boden erscheint);
    # oben und links weich ueberblendet (sonst sichtbare Kante in der Wand)
    X0, X1, Y0, Y1 = 850, 966, 187, 720
    ys, xs = np.mgrid[2 * Y0:2 * Y1, 2 * X0:2 * X1].astype(np.float32)
    xr, yr = xs / 2, ys / 2
    xm = 966 + (966 - xr)
    off = np.where(yr < sockel_oben(xr), sockel_oben(xm) - sockel_oben(xr), bodenlinie(xm) - bodenlinie(xr))
    fill = cv2.remap(src, (2 * xm).astype(np.float32), (2 * (yr + off)).astype(np.float32), cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REFLECT)
    w = (np.clip((2 * 966 - xs) / 6.0, 0, 1) * np.clip((ys - 2 * Y0) / 40.0, 0, 1)
         * np.clip((xs - 2 * X0) / 40.0, 0, 1))[..., None]
    P2[2 * Y0:2 * Y1, 2 * X0:2 * X1] = P2[2 * Y0:2 * Y1, 2 * X0:2 * X1] * (1 - w) + fill * w
    # Regalpfosten bis zur Bodenlinie fortsetzen (Lochabstand 15,14 px, Neigung -0,128 px je Zeile)
    src = P2.copy(); PER = 15.14 * 2; SL = -0.128; blk = 5 * PER
    yb0 = 2 * 184; yfl = int(round(2 * bodenlinie(940)))
    xx = np.arange(2560)
    for y in range(yb0, yfl + 1):
        ysrc = y - np.ceil((y - yb0 + 1) / blk) * blk
        i0 = int(np.floor(ysrc)); fr = ysrc - i0
        row = src[i0] * (1 - fr) + src[i0 + 1] * fr
        dx = SL * (y - ysrc)
        sh = np.stack([np.interp(xx - dx, xx, row[:, c]) for c in range(3)], -1)
        xl = 2 * (928 + SL * (y / 2 - 180)); xr_ = 2 * (951 + SL * (y / 2 - 180))
        a = np.clip(np.minimum(xx - (xl - 2), (xr_ + 2) - xx) / 2.0, 0, 1)
        P2[y] = P2[y] * (1 - a[:, None]) + sh * a[:, None]
    # leichter Kontaktschatten am Fuss des Pfostens
    yy, xg = np.mgrid[0:1440, 0:2560]
    fx, fx2 = 2 * (928 + SL * 251), 2 * (951 + SL * 251)
    s = np.exp(-((yy - 2 * bodenlinie(940)) / 5.0) ** 2) * np.clip(np.minimum(xg - fx + 8, fx2 + 8 - xg) / 8, 0, 1) \
        * (yy >= 2 * bodenlinie(940) - 2)
    P2 *= (1 - 0.25 * s)[..., None]
    return P2


def _verfolgen(G, N, polys, art, thr):
    """Homographie Bild 170 -> Bild i (KLT vor- und rueckwaerts, RANSAC)."""
    def maske(im, Hm):
        m = np.zeros(im.shape[:2], np.uint8)
        for p in polys:
            q = cv2.perspectiveTransform(p[None], Hm)[0]
            cv2.fillPoly(m, [np.round(q).astype(np.int32)], 255)
        hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
        if art == "wand":
            ok = ((hsv[..., 1] < 60) & (hsv[..., 2] > 60)) | ((hsv[..., 0] > 95) & (hsv[..., 0] < 130) & (hsv[..., 1] > 80))
        else:
            ok = (hsv[..., 1] < 70) & (hsv[..., 2] > 70)
        return m & cv2.erode(ok.astype(np.uint8) * 255, np.ones((5, 5), np.uint8))

    Hs = [None] * N; Hs[R] = np.eye(3)
    for rich in (1, -1):
        im = cv2.imread(G % (R + 1)); g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        q = cv2.goodFeaturesToTrack(g, 500, 0.003, 7, mask=maske(im, np.eye(3)), blockSize=7).reshape(-1, 2)
        cur = q.copy(); ref = q.copy(); pg = g; i = R
        while 0 <= i + rich < N:
            i += rich; im = cv2.imread(G % (i + 1)); g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
            nx, s1, _ = cv2.calcOpticalFlowPyrLK(pg, g, cur, None, **LK)
            bk, s2, _ = cv2.calcOpticalFlowPyrLK(g, pg, nx, None, **LK)
            ok = (s1[:, 0] == 1) & (s2[:, 0] == 1) & (np.linalg.norm(bk - cur, axis=1) < 0.4)
            cur, ref = nx[ok], ref[ok]
            _, inl = cv2.findHomography(ref, cur, cv2.RANSAC, thr, maxIters=4000)
            inl = inl[:, 0] == 1; cur, ref = cur[inl], ref[inl]
            if len(cur) < 25:
                raise SystemExit(f"Werkbank: {art} in Bild {i} verloren, abgebrochen")
            Hm, _ = cv2.findHomography(ref, cur, 0)
            if len(cur) < 200:
                m = maske(im, Hm)
                for p in cur:
                    cv2.circle(m, (int(p[0]), int(p[1])), 7, 0, -1)
                nw = cv2.goodFeaturesToTrack(g, 500 - len(cur), 0.003, 7, mask=m, blockSize=7)
                if nw is not None:
                    nw = nw.reshape(-1, 2); rn = cv2.perspectiveTransform(nw[None], np.linalg.inv(Hm))[0]
                    cur = np.vstack([cur, nw]).astype(np.float32); ref = np.vstack([ref, rn]).astype(np.float32)
            Hs[i] = Hm.copy(); pg = g
    return Hs


def _stuhl(G, N, tmpl):
    """Aehnlichkeitstreue Bewegung der Stuhllehne, Bild 170 -> Bild i."""
    tm = cv2.erode(tmpl, np.ones((7, 7), np.uint8)); tm[540:] = 0
    As = [None] * N; As[R] = np.array([[1, 0, 0], [0, 1, 0.]])
    for rich in (1, -1):
        g = cv2.cvtColor(cv2.imread(G % (R + 1)), cv2.COLOR_BGR2GRAY)
        q = cv2.goodFeaturesToTrack(g, 300, 0.002, 5, mask=tm, blockSize=5).reshape(-1, 2)
        cur = q.copy(); ref = q.copy(); pg = g; i = R; A = As[R]
        while 0 <= i + rich < N:
            i += rich; g = cv2.cvtColor(cv2.imread(G % (i + 1)), cv2.COLOR_BGR2GRAY)
            nx, s1, _ = cv2.calcOpticalFlowPyrLK(pg, g, cur, None, **LK)
            bk, s2, _ = cv2.calcOpticalFlowPyrLK(g, pg, nx, None, **LK)
            ok = (s1[:, 0] == 1) & (s2[:, 0] == 1) & (np.linalg.norm(bk - cur, axis=1) < 0.4)
            cur, ref = nx[ok], ref[ok]
            An, inl = cv2.estimateAffinePartial2D(ref, cur, method=cv2.RANSAC, ransacReprojThreshold=1.0)
            if An is None:
                raise SystemExit(f"Werkbank: Stuhl in Bild {i} verloren, abgebrochen")
            inl = inl[:, 0] == 1; cur, ref = cur[inl], ref[inl]; A = An
            if len(cur) < 80:
                mm = cv2.warpAffine(tm, A, (1280, 720), flags=cv2.INTER_NEAREST)
                for p in cur:
                    cv2.circle(mm, (int(p[0]), int(p[1])), 5, 0, -1)
                nw = cv2.goodFeaturesToTrack(g, 300 - len(cur), 0.002, 5, mask=mm, blockSize=5)
                if nw is not None:
                    nw = nw.reshape(-1, 2); rn = cv2.transform(nw[None], cv2.invertAffineTransform(A))[0]
                    cur = np.vstack([cur, nw]).astype(np.float32); ref = np.vstack([ref, rn]).astype(np.float32)
            As[i] = A; pg = g
    return As


def _abbildung(Hw, Hb, DELTA=100.0):
    """Je Bildpixel die Stelle in der Vorlage (Bild-170-Koordinaten)."""
    ys, xs = np.mgrid[0:720, 0:1280].astype(np.float64)
    q = np.stack([xs.ravel(), ys.ravel(), np.ones(xs.size)])

    def inv(H):
        p = np.linalg.inv(H) @ q
        return p[0] / p[2], p[1] / p[2]
    xw, yw = inv(Hw); xb, yb = inv(Hb)
    w = np.where(yw <= bodenlinie(xw), 1.0, np.clip(1 - (yb - bodenlinie(xb)) / DELTA, 0, 1))
    return ((w * xw + (1 - w) * xb).reshape(720, 1280), (w * yw + (1 - w) * yb).reshape(720, 1280),
            w.reshape(720, 1280))


def _kante_glaetten(st, x_links):
    """Stuhlmaske: rechte Kante je Zeile und obere Kante je Spalte glaetten.
    Dunkle Nachbarn (Tischkante, Rollen, Schatten) haengen sonst als Buckel am
    Stuhl. Was mehr als 4 px ueber die geglaettete Kante hinausragt, faellt weg;
    kleine Kerben (helle Glanzstellen am Rand) werden bis zur Kante gefuellt."""
    st = st.copy()
    ys = np.where(st[:, x_links:].any(1))[0]
    if len(ys) < 20:
        return st
    for _ in range(2):
        r = np.full(720, -1, np.int32)
        for y in ys:
            xs = np.where(st[y, x_links:])[0]
            r[y] = x_links + xs.max()
        rv = r[ys].astype(np.float32)
        rs = ndimage.median_filter(rv, 21, mode="nearest")
        rs = ndimage.uniform_filter1d(np.minimum(rv, rs + 4), 5, mode="nearest")
        for y, e in zip(ys, rs):
            st[y, int(round(e)) + 1:] = False
            xs = np.where(st[y, x_links:])[0]
            if len(xs):
                st[y, max(x_links + xs.min(), int(round(e)) - 8):int(round(e)) + 1] = True
        # obere Kante je Spalte
        xs_ = np.where(st[:, x_links:].any(0))[0] + x_links
        t = np.array([np.where(st[:, x])[0].min() for x in xs_], np.float32)
        ts = ndimage.median_filter(t, 21, mode="nearest")
        for x, a, b in zip(xs_, t, ts):
            if a < b - 4:
                st[:int(round(b)) - 4, x] = False
        ys = np.where(st[:, x_links:].any(1))[0]
        if len(ys) < 20:
            break
    return st


def _auffuellen(d, k):
    """Weiche Fuellung (Push-Pull): Werte d an den Stellen k, glatt dazwischen."""
    D = [d * k[..., None]]; K = [k.copy()]
    while min(K[-1].shape) > 8:
        D.append(cv2.pyrDown(D[-1])); K.append(cv2.pyrDown(K[-1]))
    out = D[-1] / np.maximum(K[-1], 1e-6)[..., None]
    for l in range(len(D) - 2, -1, -1):
        up = cv2.pyrUp(out, dstsize=(K[l].shape[1], K[l].shape[0]))
        w = np.clip(K[l] * 4, 0, 1)[..., None]
        out = w * (D[l] / np.maximum(K[l], 1e-6)[..., None]) + (1 - w) * up
    return out


def _sam_lehnen(G, N, As, kern0, arbeit):
    """Rueckenlehne je Bild mit SAM (Segment Anything, lokal ueber rembg, das
    Modell wird einmal geladen, kein Bild verlaesst den Rechner). Zwei Punkte
    auf der Lehne: tiefste Stelle der dunklen, mitgefuehrten Lehnenform und eine
    Stelle im oberen Fuenftel. SAM trennt die Lehne sauber von der dunklen
    Tischunterseite dahinter, was nach Farbe allein nicht geht.
    Ergebnis wird im Arbeitsordner zwischengespeichert (sam_lehne.npz)."""
    # WERKBANK_SAM: Masken eines frueheren Laufs mit denselben Eingangsbildern
    ziel = os.environ.get("WERKBANK_SAM") or os.path.join(arbeit, "sam_lehne.npz")
    if os.path.exists(ziel):
        d = np.load(ziel)
        return np.unpackbits(d["m"], axis=-1)[..., :1280].astype(bool), d["p"]
    from PIL import Image
    from rembg import new_session, remove
    sess = new_session("sam")
    ms = np.zeros((N, 720, 1280), bool); ps = np.zeros((N, 2, 2), np.int32)
    for i in range(N):
        im = cv2.imread(G % (i + 1))
        hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
        m = (hsv[..., 2] < 70) & (hsv[..., 1] < 90) & \
            (cv2.warpAffine(kern0, As[i], (1280, 720), flags=cv2.INTER_NEAREST) > 0)
        dt = cv2.distanceTransform(m.astype(np.uint8), cv2.DIST_L2, 5)
        y, x = np.unravel_index(dt.argmax(), dt.shape)
        ys = np.where(m.any(1))[0]; yo = ys.min() + (ys.max() - ys.min()) // 5
        dt[yo + 25:] = 0; y2, x2 = np.unravel_index(dt.argmax(), dt.shape)
        pr = [{"type": "point", "label": 1, "data": [int(x), int(y)]},
              {"type": "point", "label": 1, "data": [int(x2), int(y2)]}]
        mk = np.array(remove(Image.fromarray(im[..., ::-1]), session=sess, only_mask=True, sam_prompt=pr)) > 127
        ms[i] = mk; ps[i] = [(x, y), (x2, y2)]
        if i % 50 == 0:
            print("Werkbank: SAM Bild", i, flush=True)
    np.savez_compressed(ziel, m=np.packbits(ms, axis=-1), p=ps)
    return ms, ps


def entfernen(quelle, ziel, arbeit):
    os.makedirs(ziel, exist_ok=True); os.makedirs(arbeit, exist_ok=True)
    G = os.path.join(quelle, "f%04d.png")
    N = len(glob.glob(os.path.join(quelle, "f*.png")))
    if N != 346:
        raise SystemExit(f"Werkbank: erwartet 346 Bilder, gefunden {N}")

    P2 = vorlage()
    cv2.imwrite(os.path.join(arbeit, "werkbank_vorlage.png"), np.clip(P2 + 0.5, 0, 255).astype(np.uint8))
    tmpl = np.zeros((720, 1280), np.uint8); cv2.fillPoly(tmpl, [STUHL], 255)
    spur = os.environ.get("WERKBANK_SPUR")          # nur zum Testen: Spur eines frueheren Laufs
    if spur:
        d = json.load(open(spur))
        Hw = [np.array(h) for h in d["wand"]]; Hb = [np.array(h) for h in d["boden"]]
        As = [np.array(a) for a in d["stuhl"]]
    else:
        Hw = _verfolgen(G, N, [WAND], "wand", 1.5)
        Hb = _verfolgen(G, N, BODEN, "boden", 2.0)
        As = _stuhl(G, N, tmpl)
    json.dump({"wand": [h.tolist() for h in Hw], "boden": [h.tolist() for h in Hb],
               "stuhl": [a.tolist() for a in As]}, open(os.path.join(arbeit, "werkbank_spur.json"), "w"))
    print("Werkbank: verfolgt", flush=True)

    ell = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (r, r))
    kern0 = cv2.erode(tmpl, ell(15))
    lehnen, lpunkte = _sam_lehnen(G, N, As, kern0, arbeit)
    yy_ = np.arange(720)[:, None]
    gains = np.ones((N, 2, 3), np.float32)
    zonen, staehle = [], []
    alphas = np.zeros((N, 720, 1280), np.float16)
    for i in range(N):
        im = cv2.imread(G % (i + 1)); f = im.astype(np.float32)
        mx, my, wb = _abbildung(Hw[i], Hb[i])
        Pw = cv2.remap(P2, (2 * mx).astype(np.float32), (2 * my).astype(np.float32), cv2.INTER_LINEAR,
                       borderMode=cv2.BORDER_REPLICATE)
        # Ersatzflaeche im Bild i
        pw = cv2.perspectiveTransform(np.array([ZONE_WAND], np.float32), Hw[i])[0]
        pb = cv2.perspectiveTransform(np.array([ZONE_BODEN], np.float32), Hb[i])[0]
        zone = np.zeros((720, 1280), np.uint8)
        cv2.fillPoly(zone, [np.round(np.vstack([pw, pb])).astype(np.int32)], 255)
        # Stuhl je Bild aus der Farbe: schwarzer/dunkelgrauer Kunststoff in der
        # Naehe der mitgefuehrten Form, verbunden mit ihrem Kern. Die dunkelblauen
        # Koffer (gesaettigt) zaehlen nicht dazu. Loecher (heller Griff in der
        # Lehne) werden geschlossen, damit dort nichts ersetzt wird.
        hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
        hh, ss, vv = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        dunkel = (vv < 90) & (ss < 110) & ~((hh >= 95) & (hh <= 135) & (ss > 70))
        st0 = cv2.warpAffine(tmpl, As[i], (1280, 720), flags=cv2.INTER_NEAREST) > 0
        kern = cv2.warpAffine(kern0, As[i], (1280, 720), flags=cv2.INTER_NEAREST) > 0
        umg = cv2.dilate(st0.astype(np.uint8), ell(15)) > 0
        kand = dunkel & umg
        lab, _ = ndimage.label(kand)
        ids = np.unique(lab[kern & kand]); ids = ids[ids > 0]
        st = np.isin(lab, ids) | kern
        st = cv2.morphologyEx(st.astype(np.uint8), cv2.MORPH_CLOSE, ell(9)) > 0
        st = ndimage.binary_fill_holes(st)
        st = (cv2.morphologyEx(st.astype(np.uint8), cv2.MORPH_OPEN, ell(9)) > 0) | kern
        st = _kante_glaetten(st, max(0, int(np.where(st0.any(0))[0].min()) if st0.any() else 0))
        # Lehne aus SAM (saubere Kontur), Farbmaske nur noch unterhalb der Lehne
        # (Sitzkante); Splitter an der SAM-Maske weg, Loecher zu
        sm = cv2.morphologyEx(lehnen[i].astype(np.uint8), cv2.MORPH_OPEN, ell(7))
        lab, _ = ndimage.label(sm)
        ids = {lab[p[1], p[0]] for p in lpunkte[i]} - {0}
        sm = ndimage.binary_fill_holes(np.isin(lab, list(ids))) if ids else np.zeros_like(st)
        if sm.any():
            # Farbmaske je Zeile an der rechten Lehnenkante abschneiden; unterhalb
            # der Lehne gilt deren unterste rechte Kante (sonst bleibt der dunkle
            # Raum unter dem Regal als schwarzer Block am Stuhl haengen)
            zeilen = np.where(sm.any(1))[0]
            rk = np.full(720, -1, np.int32)
            for y in zeilen:
                rk[y] = np.where(sm[y])[0].max()
            unten = zeilen.max()
            rk[unten + 1:] = rk[max(zeilen.min(), unten - 20):unten + 1].max()
            rk[:zeilen.min()] = -1
            xx_ = np.arange(1280)[None, :]
            st = sm | (st & (xx_ <= rk[:, None] + 2))
        st = ndimage.binary_dilation(st, iterations=1)
        # holzfarbene Reste (Rollbretter) in Luecken des Stuhls, nie auf dem Stuhl
        holz = (hh >= 5) & (hh <= 32) & (ss >= 30) & (ss <= 170) & ((vv > 105) | ((vv > 65) & (zone > 0)))
        nahe = cv2.dilate(st.astype(np.uint8), ell(41)) > 0
        holz = cv2.morphologyEx((holz & nahe).astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)) > 0
        # Holz ist nie Stuhl: nur die SAM-Lehne bleibt sicher geschuetzt (in der
        # Luecke zwischen Sitz und Lehne scheint sonst ein Rollbrett durch)
        holz = ndimage.binary_dilation(holz, iterations=2) & ~ndimage.binary_dilation(sm, iterations=2)
        # orange/gelbe/rote Reste des Regals (Traversen-Haken am Pfosten, rotes Kabel)
        # direkt neben
        # der Ersatzflaeche: ebenfalls aus der Vorlage
        gelb = ((hh <= 35) | (hh >= 165)) & (ss > 120) & (vv > 90) & (cv2.dilate(zone, ell(31)) > 0)
        gelb = ndimage.binary_dilation(cv2.morphologyEx(gelb.astype(np.uint8), cv2.MORPH_OPEN,
                                                        np.ones((2, 2), np.uint8)) > 0, iterations=3) & ~st
        holz = holz | gelb
        zs = np.clip(cv2.GaussianBlur(zone.astype(np.float32) / 255, (0, 0), 2.5) * 1.6, 0, 1)
        # auf dem Boden weicher Uebergang (ca. 20 px), damit der Schatten des
        # Stuhls nicht als Kante an der Grenze der Ersatzflaeche steht
        zb = np.clip(cv2.distanceTransform((zone > 0).astype(np.uint8), cv2.DIST_L2, 5) / 20.0, 0, 1)
        zs = wb * zs + (1 - wb) * cv2.GaussianBlur(zb.astype(np.float32), (0, 0), 2)
        a = np.where((zone > 0) & ~st, zs, 0.0)
        a = np.maximum(a, np.clip(ndimage.gaussian_filter(holz.astype(np.float32), 0.7) * 1.5, 0, 1) * ~st)
        alphas[i] = a
        # Helligkeit: je ein Wert fuer Wand und Boden aus einem schmalen Streifen
        # echter Wand/echten Bodens direkt neben der Ersatzflaeche (glatt, farblos)
        r = f / np.maximum(Pw, 1)
        band = (cv2.dilate(zone, ell(61)) > 0) & (zone == 0) & ~(cv2.dilate(st.astype(np.uint8), ell(9)) > 0)
        glatt = np.abs(cv2.GaussianBlur(f, (0, 0), 2) - f).max(2) < 5
        ok = band & glatt & (ss < 40) & (vv > 90) & (np.abs(r.mean(2) - 1) < 0.25)
        for k, sel in enumerate((wb > 0.5, wb <= 0.5)):
            m = ok & sel
            if m.sum() > 150:
                gains[i, k] = np.median(r[m], 0)
            elif i > 0:
                gains[i, k] = gains[i - 1, k]
        zonen.append(zone); staehle.append(st)
        if i % 50 == 0:
            print("Werkbank: Bild", i, gains[i].round(3).tolist(), flush=True)
    gains = ndimage.gaussian_filter1d(gains, 3.0, axis=0, mode="nearest")
    if os.environ.get("WERKBANK_DEBUG"):
        np.save(os.path.join(arbeit, "alpha.npy"), alphas)
        np.save(os.path.join(arbeit, "gains.npy"), gains)

    for i in range(N):
        im = cv2.imread(G % (i + 1)).astype(np.float32)
        mx, my, wb = _abbildung(Hw[i], Hb[i])
        Pw = cv2.remap(P2, (2 * mx).astype(np.float32), (2 * my).astype(np.float32), cv2.INTER_LINEAR,
                       borderMode=cv2.BORDER_REPLICATE)
        a = alphas[i].astype(np.float32)[..., None]
        gn = wb[..., None] * gains[i, 0] + (1 - wb[..., None]) * gains[i, 1]
        Q = Pw * gn
        # Rest-Unterschied an der Grenze der Ersatzflaeche messen (nur glatte,
        # farblose Wand/Boden direkt daneben, nicht am Stuhl, nicht am Pfosten)
        # und weich nach innen fortsetzen: keine Stufe an der Grenze.
        zone = zonen[i]; st = staehle[i]
        hsv = cv2.cvtColor(im.astype(np.uint8), cv2.COLOR_BGR2HSV)
        glatt = np.abs(cv2.GaussianBlur(im, (0, 0), 2) - im).max(2) < 6
        pl = np.abs(cv2.GaussianBlur(Q, (0, 0), 2) - Q).max(2) < 6
        rand = (cv2.dilate(zone, ell(25)) > 0) & (zone == 0) & ~(cv2.dilate(st.astype(np.uint8), ell(15)) > 0)
        k = (rand & glatt & pl & (hsv[..., 1] < 45) & (hsv[..., 2] > 80)).astype(np.float32)
        d = np.clip(cv2.GaussianBlur(im - Q, (0, 0), 1.5), -40, 40)
        D = _auffuellen(d.astype(np.float32), k) if k.sum() > 50 else np.zeros_like(im)
        o = im * (1 - a) + (Q + D) * a
        # farbiger Saum an der Stuhlkante (gelbe Traverse, rotes Kabel scheinen in
        # den Randpixeln durch): diese Randpixel grau machen
        saum = st & ~ndimage.binary_erosion(st, iterations=6) & (hsv[..., 1] > 70) \
            & ((hsv[..., 0] <= 35) | (hsv[..., 0] >= 165))
        if saum.any():
            o[saum] = (o[saum] @ np.array([0.114, 0.587, 0.299]))[:, None]
        cv2.imwrite(os.path.join(ziel, "f%04d.png" % (i + 1)), np.clip(o + 0.5, 0, 255).astype(np.uint8))
    print("Werkbank: fertig", N, "Bilder", flush=True)


if __name__ == "__main__":
    import sys
    entfernen(sys.argv[1], sys.argv[2], sys.argv[3])
