"""Laserfilm: Alu-Tritt an der Wand hinter dem Mitarbeiter entfernen, 15.12.2026.

Kundenwunsch: wie auf dem Standfoto der Anlage (laser_anlage.py) soll der an
die Wand gelehnte Alu-Tritt (rechts oben hinter dem Mitarbeiter) weg. Dahinter
ist nur weisse Wand. Wird von laser_film.py aufgerufen, nach dem Zettel, alles
lokal (kein Netz, keine Bild-KI).

Vorgehen (ruhige Fuellung statt LaMa Bild fuer Bild):
  1. Wand verfolgen: KLT-Punkte auf Wand und Tritt, je Bild eine Homographie
     zum ersten Bild ("Referenz"). Alles Weitere rechnet in einem Ausschnitt der
     Referenz (x 860..1160, y 40..380), der die Kamerabewegung mitmacht.
  2. Stuhllehne verfolgen (KLT, aehnlichkeitstreu) und ihre Kante je Bild mit
     GrabCut in einem Band um das verfolgte Vieleck genau bestimmen.
  3. Hintergrund-Median ueber alle Bilder (ohne Hemd, Stuhl, dunkle Flaechen):
     zeigt Wand und Tritt, wo sie je zu sehen waren.
  4. Eine einzige saubere Wandflaeche: im Tritt-Vieleck harmonisch (Membran)
     aus der umgebenden Wand gerechnet, dazu echte Putz-Koernung aus der Wand
     darueber (zufaellig gekachelt). Diese Flaeche ist fest an der Wand und
     wandert mit der Kamera mit, sie flackert also nicht.
  5. Je Bild: Helligkeit/Farbe per Ebene (Gain) aus einem Wandring um das
     Vieleck plus oertliche Anpassung am Rand (weich, 10 px), beides zeitlich
     geglaettet (Kamera regelt die Belichtung nach).
  6. Je Bild Vordergrund schuetzen: Hemd (blau), Kopf/Nacken (Hautfarbe, an
     dunkle Kopfkante gewachsen), Stuhl (Schritt 2), im Kopfbereich zusaetzlich
     alles, was deutlich vom Median abweicht (nur grosse Flaechen). Weiche
     Kante am Hemd und Kopf. Unter dem Tritt bleibt die Holzplatte (feste Kante).
  7. Nur im Vieleck und nur ausserhalb des Vordergrunds die Wand einsetzen.
Alle Masse stehen unten als Pixel des ersten Quellbilds. Gleicher Lauf =
gleiches Ergebnis.

Aufruf (aus laser_film.py):  laser_tritt.entfernen(quelle, ziel, arbeit)
  quelle  Ordner mit fNNNN.png (Zettel schon entfernt)
  ziel    Ordner fuer die Ergebnisbilder fNNNN.png
  arbeit  Ordner fuer Zwischenstaende
Braucht: opencv-python, numpy, scipy.
"""
import glob, json, os
import cv2
import numpy as np
from scipy import ndimage, sparse
from scipy.sparse.linalg import spsolve

X0, Y0, W, H = 860, 40, 300, 340           # Arbeitsausschnitt in der Referenz
T = np.array([[1, 0, X0], [0, 1, Y0], [0, 0, 1.]])
# Tritt (mit Schatten und Kappen), Referenzkoordinaten
POLY = np.array([(918, 98), (1064, 98), (1066, 140), (1069, 140), (1069, 318), (1000, 318),
                 (995, 250), (960, 205), (918, 185)], np.float32)
# Wand und Tritt zum Verfolgen
ROIP = np.array([[880, 20], [1160, 20], [1160, 240], [1075, 240], [1075, 345], [985, 345],
                 [985, 210], [930, 150], [880, 150]], np.float32)
# Stuhllehne im ersten Bild (nach rechts/unten grosszuegig)
C0 = np.array([(1071, 229), (1082, 227), (1097, 225.5), (1107, 227.5), (1120, 240), (1150, 300),
               (1150, 720), (1019, 720), (1019.5, 385), (1020, 360), (1021, 342.5), (1025, 332.5),
               (1031, 324), (1037.5, 315), (1043.75, 306), (1048.75, 296), (1053.75, 285),
               (1058, 272.5), (1061, 260), (1063.75, 247.5), (1065.5, 238.75), (1067.5, 233.75)],
              np.float32)
KANTE = 312                                  # Oberkante der Holzplatte unter dem Tritt (Referenz)
LK = dict(winSize=(21, 21), maxLevel=3,
          criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 40, 0.01))


def _vieleck(poly, shape, ero=0):
    m = np.zeros(shape, np.uint8)
    cv2.fillPoly(m, [np.round(poly).astype(np.int32)], 255)
    if ero:
        m = cv2.erode(m, np.ones((2 * ero + 1, 2 * ero + 1), np.uint8))
    return m


def wand_verfolgen(G, N):
    """Homographie Referenz -> Bild i (KLT, Hin-/Rueckpruefung, RANSAC)."""
    def bgm(img):
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        m = ((hsv[..., 1] < 50) & (hsv[..., 2] > 60)).astype(np.uint8) * 255
        return cv2.erode(m, np.ones((7, 7), np.uint8))

    def detect(g, im, Hm, excl=None):
        p = cv2.perspectiveTransform(ROIP[None], Hm)[0]
        m = np.zeros(g.shape, np.uint8); cv2.fillPoly(m, [p.astype(np.int32)], 255)
        m = cv2.bitwise_and(m, bgm(im))
        if excl is not None:
            for q in excl:
                cv2.circle(m, (int(q[0]), int(q[1])), 8, 0, -1)
        q = cv2.goodFeaturesToTrack(g, 300, 0.003, 7, mask=m, blockSize=7)
        return np.zeros((0, 2), np.float32) if q is None else q.reshape(-1, 2)

    im = cv2.imread(G % 1); g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    Hm = np.eye(3)
    cur = detect(g, im, Hm); ref = cur.copy()
    Hs = [Hm.copy()]; pg = g
    for i in range(1, N):
        im = cv2.imread(G % (i + 1)); g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        nxt, st, _ = cv2.calcOpticalFlowPyrLK(pg, g, cur, None, **LK)
        back, st2, _ = cv2.calcOpticalFlowPyrLK(g, pg, nxt, None, **LK)
        ok = (st[:, 0] == 1) & (st2[:, 0] == 1) & (np.linalg.norm(back - cur, axis=1) < 0.4)
        bm = bgm(im)
        xy = np.clip(np.round(nxt).astype(int), [0, 0], [1279, 719])
        ok &= bm[xy[:, 1], xy[:, 0]] > 0
        cur, ref = nxt[ok], ref[ok]
        Hn, inl = cv2.findHomography(ref, cur, cv2.RANSAC, 1.5, maxIters=3000)
        inl = inl[:, 0] == 1
        cur, ref = cur[inl], ref[inl]
        if len(cur) < 30:
            raise SystemExit(f"Tritt: Wand in Bild {i} verloren, abgebrochen")
        Hm, _ = cv2.findHomography(ref, cur, 0)
        if len(cur) < 120:
            new = detect(g, im, Hm, cur)
            if len(new):
                rn = cv2.perspectiveTransform(new[None], np.linalg.inv(Hm))[0]
                cur = np.vstack([cur, new]).astype(np.float32); ref = np.vstack([ref, rn]).astype(np.float32)
        Hs.append(Hm.copy()); pg = g
    return Hs


def stuhl_masken(G, N):
    """Maske der Stuhllehne je Bild (Bildkoordinaten)."""
    cv2.setRNGSeed(1)

    def det(g, A, excl):
        poly = cv2.transform(C0[None], A)[0]
        m = _vieleck(poly, g.shape, 4)
        m[min(719, int(poly[:, 1].min()) + 130):, :] = 0        # nur oberer Teil der Lehne
        for p in excl:
            cv2.circle(m, (int(p[0]), int(p[1])), 6, 0, -1)
        p = cv2.goodFeaturesToTrack(g, 200, 0.005, 6, mask=m, blockSize=5)
        return np.zeros((0, 2), np.float32) if p is None else p.reshape(-1, 2)

    im = cv2.imread(G % 1); g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    A = np.array([[1, 0, 0], [0, 1, 0]], np.float64)
    cur = det(g, A, []); ref = cur.copy(); As = [A]; pg = g
    for i in range(1, N):
        im = cv2.imread(G % (i + 1)); g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        nx, s1, _ = cv2.calcOpticalFlowPyrLK(pg, g, cur, None, **LK)
        bk, s2, _ = cv2.calcOpticalFlowPyrLK(g, pg, nx, None, **LK)
        ok = (s1[:, 0] == 1) & (s2[:, 0] == 1) & (np.linalg.norm(bk - cur, axis=1) < 0.4)
        cur, ref = nx[ok], ref[ok]
        An, inl = cv2.estimateAffinePartial2D(ref, cur, method=cv2.RANSAC, ransacReprojThreshold=1.0)
        if An is None:
            raise SystemExit(f"Tritt: Stuhl in Bild {i} verloren, abgebrochen")
        inl = inl[:, 0] == 1; cur, ref = cur[inl], ref[inl]; A = An
        if len(cur) < 60:
            new = det(g, A, cur)
            if len(new):
                rn = cv2.transform(new[None], cv2.invertAffineTransform(A))[0]
                cur = np.vstack([cur, new]).astype(np.float32); ref = np.vstack([ref, rn]).astype(np.float32)
        As.append(A); pg = g
    masks = np.zeros((N, 720, 1280), bool)
    for i in range(N):
        im = cv2.imread(G % (i + 1)); p = cv2.transform(C0[None], np.array(As[i]))[0]
        full = _vieleck(p, im.shape[:2])
        gm = np.full(im.shape[:2], cv2.GC_BGD, np.uint8)
        gm[cv2.dilate(full, np.ones((25, 25), np.uint8)) > 0] = cv2.GC_PR_BGD
        gm[full > 0] = cv2.GC_PR_FGD
        gm[cv2.erode(full, np.ones((21, 21), np.uint8)) > 0] = cv2.GC_FGD
        ys_, xs_ = np.nonzero(gm != cv2.GC_BGD)
        y0, y1 = max(0, ys_.min() - 10), int(min(720, p[:, 1].min() + 200))
        x0, x1 = max(0, xs_.min() - 10), min(1280, xs_.max() + 10)
        sub = gm[y0:y1, x0:x1].copy(); bg = np.zeros((1, 65)); fg = np.zeros((1, 65))
        cv2.grabCut(im[y0:y1, x0:x1], sub, None, bg, fg, 4, cv2.GC_INIT_WITH_MASK)
        m = np.zeros(im.shape[:2], bool)
        m[y0:y1, x0:x1] = (sub == cv2.GC_FGD) | (sub == cv2.GC_PR_FGD)
        m[y1:] = full[y1:] > 0
        m &= cv2.dilate(full, np.ones((9, 9), np.uint8)) > 0    # nicht weiter als 4 px ueber das Vieleck
        lab, n = ndimage.label(m)
        if n > 1:
            sz = ndimage.sum(m, lab, range(1, n + 1)); m = lab == (1 + int(np.argmax(sz)))
        masks[i] = ndimage.binary_fill_holes(m)
    return masks


def _membran(val, reg, known):
    n = int(reg.sum()); idx = -np.ones(reg.shape, int); idx[reg] = np.arange(n)
    yy, xx = np.nonzero(reg); rows = []; cols = []; vals = []; b = np.zeros((n, 3)); diag = np.zeros(n)
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        ny, nx = yy + dy, xx + dx; ok = (ny >= 0) & (ny < H) & (nx >= 0) & (nx < W)
        ny, nx = np.clip(ny, 0, H - 1), np.clip(nx, 0, W - 1)
        inner = ok & reg[ny, nx]; dir_ = ok & ~reg[ny, nx] & known[ny, nx]
        rows += list(idx[yy, xx][inner]); cols += list(idx[ny, nx][inner]); vals += [-1.0] * int(inner.sum())
        b[dir_] += val[ny[dir_], nx[dir_]]; diag += inner | dir_
    eps = 1e-4; b += eps * val[known].mean(0)
    rows += list(range(n)); cols += list(range(n)); vals += list(diag + eps)
    sol = spsolve(sparse.csr_matrix((vals, (rows, cols)), shape=(n, n)).tocsc(), b)
    out = val.copy(); out[reg] = sol
    return out


def _quilt(Tx, h, w, b=24, ov=8, seed=7):
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w, 3), np.float32); ww = np.zeros((h, w, 1), np.float32)
    ramp = np.minimum(np.minimum(np.arange(b + ov) + 1, (b + ov) - np.arange(b + ov)) / ov, 1).astype(np.float32)
    k2 = (ramp[:, None] * ramp[None, :])[..., None]
    for y0 in range(-ov, h, b):
        for x0 in range(-ov, w, b):
            ty = rng.integers(0, Tx.shape[0] - (b + ov)); tx = rng.integers(0, Tx.shape[1] - (b + ov))
            tile = Tx[ty:ty + b + ov, tx:tx + b + ov]
            ya, xa = max(0, y0), max(0, x0); yb, xb = min(h, y0 + b + ov), min(w, x0 + b + ov)
            out[ya:yb, xa:xb] += (tile * k2)[ya - y0:yb - y0, xa - x0:xb - x0]
            ww[ya:yb, xa:xb] += (k2 ** 2)[ya - y0:yb - y0, xa - x0:xb - x0]
    return out / np.sqrt(np.maximum(ww, 1e-6))


def entfernen(quelle, ziel, arbeit):
    os.makedirs(ziel, exist_ok=True); os.makedirs(arbeit, exist_ok=True)
    G = os.path.join(quelle, "f%04d.png")
    N = len(glob.glob(os.path.join(quelle, "f*.png")))

    # 1. Wand verfolgen
    Hs = wand_verfolgen(G, N)
    json.dump([h.tolist() for h in Hs], open(os.path.join(arbeit, "tritt_wand.json"), "w"))
    print("Tritt: Wand verfolgt", flush=True)
    # 2. Stuhl
    SM = stuhl_masken(G, N)
    print("Tritt: Stuhl verfolgt", flush=True)

    # 3. Ausschnitte in Referenzkoordinaten, Median-Hintergrund
    st = np.zeros((N, H, W, 3), np.uint8); bad = np.zeros((N, H, W), bool)
    va = np.zeros((N, H, W), bool); CH = np.zeros((N, H, W), bool)
    for i in range(N):
        im = cv2.imread(G % (i + 1)); M = Hs[i] @ T
        w = cv2.warpPerspective(im, M, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
        v = cv2.warpPerspective(np.full(im.shape[:2], 255, np.uint8), M, (W, H),
                                flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP) > 0
        sm = cv2.morphologyEx(SM[i].astype(np.uint8), cv2.MORPH_OPEN,
                              cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
        ch = cv2.warpPerspective(sm, M, (W, H), flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP) > 0
        hs = cv2.cvtColor(w, cv2.COLOR_BGR2HSV)
        c = cv2.morphologyEx(((hs[..., 1] > 55) | (hs[..., 2] < 80)).astype(np.uint8), cv2.MORPH_OPEN,
                             np.ones((9, 9), np.uint8))
        bl = cv2.morphologyEx(((hs[..., 1] > 40) & (hs[..., 0] > 95) & (hs[..., 0] < 130)).astype(np.uint8),
                              cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        fgi = (cv2.dilate(c, np.ones((5, 5), np.uint8)) > 0) | (cv2.dilate(bl, np.ones((7, 7), np.uint8)) > 0) \
            | ndimage.binary_dilation(ch, iterations=3)
        st[i] = w; va[i] = v; CH[i] = ch; bad[i] = fgi | ~v
    del SM
    s = st.astype(np.float32); s[bad] = np.nan
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            med = np.nanmedian(s, 0)
    del s
    cnt = np.clip((~bad).sum(0), 0, 255).astype(np.uint8)
    Bm = np.nan_to_num(med, nan=0).astype(np.uint8).astype(np.float32)   # wie gespeichertes PNG
    cv2.imwrite(os.path.join(arbeit, "tritt_hintergrund.png"), Bm.astype(np.uint8))

    # 4. Wandflaeche im Vieleck
    poly = POLY - [X0, Y0]
    P = _vieleck(poly, (H, W)) > 0
    ys, xs = np.mgrid[0:H, 0:W]
    KOPF = (xs + X0 < 1000) & (ys + Y0 < 205)
    hsvB = cv2.cvtColor(Bm.astype(np.uint8), cv2.COLOR_BGR2HSV)
    wallB = (~P) & (cnt >= 20) & (hsvB[..., 1] < 40) & (hsvB[..., 2] > 140)
    nb = ndimage.gaussian_filter(wallB.astype(np.float32), 2)
    Bsm = np.stack([ndimage.gaussian_filter(Bm[..., k] * wallB, 2) for k in range(3)], -1) / np.maximum(nb, 1e-4)[..., None]
    Wp = _membran(Bsm, ndimage.binary_dilation(P, iterations=3), wallB & (nb > 0.5))
    hpB = Bm - np.stack([ndimage.gaussian_filter(Bm[..., k], 3) for k in range(3)], -1)
    tex = _quilt(hpB[12:56, 85:185], H, W)                 # saubere Wand ueber dem Tritt
    pin = np.clip(ndimage.gaussian_filter(P.astype(np.float32), 2) * 2, 0, 1)
    Wp = Wp + tex * pin[..., None]
    cv2.imwrite(os.path.join(arbeit, "tritt_wand.png"), np.clip(Wp, 0, 255).astype(np.uint8))

    # 5./6. je Bild Vordergrund und Belichtung
    ring = ndimage.binary_dilation(P, iterations=30) & ~ndimage.binary_dilation(P, iterations=3) & wallB
    Bb = cv2.GaussianBlur(Bm, (0, 0), 1.0)
    ring2 = ndimage.binary_dilation(P, iterations=25) & ~P & wallB    # fuer die oertliche Anpassung
    coef = np.zeros((N, 3, 3)); fgall = np.zeros((N, H, W), np.float32)
    lokal = np.ones((N, H, W, 3), np.float16)
    Am = np.stack([np.ones(H * W), (xs.ravel() - 150) / 150., (ys.ravel() - 170) / 170.], 1)
    ell = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (r, r))
    for i in range(N):
        w = st[i].astype(np.float32)
        d = np.abs(cv2.GaussianBlur(w, (0, 0), 1.0) - Bb).max(2)
        d[cnt < 8] = 0
        hsv = cv2.cvtColor(st[i], cv2.COLOR_BGR2HSV)
        sat = hsv[..., 1].astype(np.float32)
        fb = ((hsv[..., 1] > 70) & (hsv[..., 0] > 95) & (hsv[..., 0] < 130)).astype(np.uint8)   # Hemd
        fb = cv2.morphologyEx(fb, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        fb = ndimage.binary_fill_holes(fb).astype(np.uint8)
        fs = ((hsv[..., 1] > 70) & (hsv[..., 2] > 70) & ((hsv[..., 0] < 25) | (hsv[..., 0] > 165))).astype(np.uint8)
        fs = cv2.morphologyEx(fs, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)) * KOPF.astype(np.uint8)
        lab, nl = ndimage.label(fs)
        if nl:                                               # Kopf und Nacken
            sz = ndimage.sum(fs, lab, range(1, nl + 1)); fs = np.isin(lab, 1 + np.nonzero(sz >= 150)[0])
            fs = cv2.morphologyEx(fs.astype(np.uint8), cv2.MORPH_CLOSE, ell(13))
            dunkel = (hsv[..., 2] < 150) & (hsv[..., 1] > 40) & KOPF
            fsb = fs > 0
            for _ in range(10):
                fsb = fsb | (ndimage.binary_dilation(fsb) & dunkel)
            fs = cv2.morphologyEx(fsb.astype(np.uint8), cv2.MORPH_OPEN, ell(11)) * KOPF.astype(np.uint8)
            rand = (fs > 0) & ~ndimage.binary_erosion(fs > 0, iterations=3)
            fs[rand & (hsv[..., 2] < 80) & (ys + Y0 > 135)] = 0
            fs = (ndimage.gaussian_filter(fs.astype(np.float32), 1.2) > 0.5).astype(np.uint8)
        fd = cv2.morphologyEx((d > 25).astype(np.uint8), cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
        # nur im Kopfbereich (dort kann Haar ohne Hautfarbe sein); sonst sind Abweichungen
        # vom Median meist verschobene Tritt-Teile (Kappe, Beine stehen vor der Wand)
        fd = (fd > 0) & ~ndimage.binary_dilation((fb | fs) > 0, iterations=6) & KOPF
        fd = cv2.morphologyEx(fd.astype(np.uint8), cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
        lab, nl = ndimage.label(fd)
        if nl:                                               # nur grosse Abweichungen
            sz = ndimage.sum(fd, lab, range(1, nl + 1)); fd = np.isin(lab, 1 + np.nonzero(sz >= 400)[0]).astype(np.uint8)
        ch = CH[i].astype(np.uint8)                          # unten: Buckel (Tritt-Fuesse) am Stuhl weg
        ch_o = cv2.morphologyEx(ch, cv2.MORPH_OPEN, ell(15))
        ch = np.where(ys + Y0 > 285, ch_o, ch)
        kern = ndimage.binary_fill_holes((fb | fd | ch | fs) > 0)
        band = ndimage.binary_dilation(kern, iterations=3) & ~kern
        nahe = ndimage.binary_dilation((fb | fs) > 0, iterations=3)
        a = np.clip((sat - 40) / 65, 0, 1) * np.clip((hsv[..., 2].astype(np.float32) - 60) / 30, 0, 1) * (band & nahe)
        rest = np.clip(ndimage.gaussian_filter(kern.astype(np.float32), 0.8) * 1.6, 0, 1) * ~nahe
        fgall[i] = np.maximum.reduce([kern.astype(np.float32), a, rest])
        sel = (ring & ~(fgall[i] > 0.5) & va[i]).ravel()
        for c in range(3):
            r = (w[..., c] / np.maximum(Wp[..., c], 1)).ravel()[sel]
            coef[i, c] = np.linalg.lstsq(Am[sel], r, rcond=None)[0]
        # oertlich: Rest gegenueber der Ebene am Rand des Vielecks (z. B. Schatten am Regal)
        kn = (ring2 & ~(fgall[i] > 0.3) & va[i]).astype(np.float32)
        eb = (Am @ coef[i].T).reshape(H, W, 3)
        rr = w / np.maximum(Wp, 1) / np.maximum(eb, 1e-3)
        nk = ndimage.gaussian_filter(kn, 10)
        loc = np.stack([ndimage.gaussian_filter(rr[..., c] * kn, 10) for c in range(3)], -1) / np.maximum(nk, 1e-6)[..., None]
        wg = np.clip(nk / 0.05, 0, 1)[..., None]
        lokal[i] = (1 + wg * (loc - 1)).astype(np.float16)
    coefs = ndimage.gaussian_filter1d(coef, 1.5, axis=0, mode="nearest")
    lokal = ndimage.gaussian_filter1d(lokal.astype(np.float32), 1.5, axis=0, mode="nearest").astype(np.float16)
    if os.environ.get("TRITT_DEBUG"):
        np.save(os.path.join(arbeit, "fg.npy"), fgall); np.save(os.path.join(arbeit, "stuhl.npy"), CH)
        np.save(os.path.join(arbeit, "stapel.npy"), st)

    # 7. einsetzen
    Psoft = np.clip(ndimage.gaussian_filter(P.astype(np.float32), 1.5) * 2, 0, 1)
    Psoft = np.maximum(Psoft, ndimage.binary_erosion(P, iterations=2))
    Psoft[ys + Y0 >= KANTE] = 0          # Oberkante der Holzplatte: harte, feste Grenze
    for i in range(N):
        R = Wp * (Am @ coefs[i].T).reshape(H, W, 3) * lokal[i].astype(np.float32)
        Aw = Psoft * (1 - fgall[i])
        M = Hs[i] @ T
        Rf = cv2.warpPerspective(R.astype(np.float32), M, (1280, 720), flags=cv2.INTER_LINEAR)
        Af = cv2.warpPerspective(Aw.astype(np.float32), M, (1280, 720), flags=cv2.INTER_LINEAR)[..., None]
        im = cv2.imread(G % (i + 1)).astype(np.float32)
        o = im * (1 - Af) + Rf * Af
        cv2.imwrite(os.path.join(ziel, "f%04d.png" % (i + 1)), np.clip(o + 0.5, 0, 255).astype(np.uint8))
    print("Tritt: fertig", N, "Bilder", flush=True)
