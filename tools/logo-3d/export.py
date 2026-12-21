"""STEP -> kompaktes Binaernetz fuer die drehende Bildmarke (assets/3d/marke.bin).

Grundlage ist Georgs SOLIDWORKS-Modell 3d-logo.STEP (Unterlagen Kunden).
Vernetzt mit OCCT (Paket cadquery-ocp), dann:
  - Knotennormalen je B-Rep-Flaeche (glatt innerhalb der Flaeche, scharf an
    Kanten zwischen Flaechen),
  - Flaechengruppen: Flaechen, die tangential ineinanderlaufen (z. B. die
    zwei Haelften eines Zylinders), bekommen dieselbe Gruppennummer. Der
    Browser zieht spaeter nur dort eine Linie, wo zwei GRUPPEN aneinander-
    stossen, an Silhouetten und an Tiefenspruengen (js/marke3d.js).
Format (little endian):
  uint32 nV, uint32 nI, float32 scale, float32 cx, cy, cz
  int16  pos[nV*3]   (Modellkoordinaten / scale * 32767, zentriert)
  int8   nrm[nV*4]   (x, y, z, Platte): 4. Wert 127 = Knoten gehoert zur
                     Platte des Buegels, sonst 0 (der Browser faerbt die
                     Schmalseiten der Platte blau)
  uint16 grp[nV]
  uint16|uint32 idx[nI]  (uint16, wenn nV < 65536)
Die Platte des Buegels ist in Georgs Modell 3 mm dick. Von der Seite war sie
damit nur ein Strich (Lukas, 03.12.2026: "so duenn, wenn man es dreht"). Sie
wird hier auf PLATTE_MM verdickt; die Frontansicht bleibt unveraendert.
21.12.2026, Kundenwunsch (Word-Dokument vom 16.12.2026): Buegel "nur halb so
stark wie jetzt", also 5 statt 10 mm. Seitdem wird die Platte nicht mehr in z
gestreckt (das machte die Kantenrundung zur Ellipse, am Innenbogen entstanden
helle Streifchen), sondern Vorder- und Rueckseite werden je um
PLATTE_MM/2 - 1,5 mm nach aussen geschoben: die Rundung bleibt wie bei Georg.
Aufruf ohne Parameter erzeugt das ausgelieferte Netz (21002 Knoten,
27218 Dreiecke):  python export.py
danach  gzip -9 -n -c ../../assets/3d/marke.bin > ../../assets/3d/marke.bin.gz
und marke.bin loeschen (im Repo liegt nur die .gz).
Optional: python export.py [deflection], Umgebung ANG, PLATTE, LOGO_STEP.
"""
import os, sys, struct
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'logo-sprite'))
import mesh

# Standard 0.4 / 0.35 = Werte des ausgelieferten Netzes (bis 21.12.2026
# standen hier 0.15 / 0.2, die das ausgelieferte Netz nicht ergaben)
defl = float(sys.argv[1]) if len(sys.argv) > 1 else 0.4
V, F, FID = mesh.load_mesh(deflection=defl, angular=float(os.environ.get("ANG", "0.35")), face_ids=True)
nfaces = int(FID.max()) + 1

# --- Platte des Buegels finden und verdicken --------------------------------
# Das Modell besteht aus zwei Koerpern: Bolzen (z bis +-22) und Buegel mit
# Spindeln (z bis +-5,5). Platte = alle Flaechen des Buegels, die ganz in
# |z| <= 1,5 liegen.
PLATTE_MM = float(os.environ.get("PLATTE", "5"))   # bis 21.12.2026: 10
_q = np.round(V / 1e-3).astype(np.int64)
_, _inv = np.unique(_q, axis=0, return_inverse=True)
_par = np.arange(_inv.max() + 1)
def _find(x):
    while _par[x] != x:
        _par[x] = _par[_par[x]]
        x = _par[x]
    return x
for _tri in _inv[F]:
    _a = _find(_tri[0])
    for _k in _tri[1:]:
        _b = _find(_k)
        if _a != _b:
            _par[_b] = _a
_comp = np.array([_find(i) for i in range(len(_par))])[_inv]
buegel = np.zeros(len(V), dtype=bool)
for _c in np.unique(_comp):
    _m = _comp == _c
    if np.abs(V[_m, 2]).max() < 10:
        buegel |= _m
fz = np.zeros(nfaces)
np.maximum.at(fz, FID, np.abs(V[F][:, :, 2]).max(axis=1))
fb = np.zeros(nfaces, dtype=bool)
fb[FID] = buegel[F[:, 0]]
platte_f = fb & (fz <= 1.5 + 1e-4)
platte_v = np.zeros(len(V), dtype=bool)
platte_v[F[platte_f[FID]].ravel()] = True
V = V.copy()
# Verschieben statt strecken (21.12.2026): Knoten mit z > 0 nach vorn, mit
# z < 0 nach hinten, Knoten auf der Mittelebene bleiben. Die Dreiecke ueber
# der Mittelebene werden zur geraden Schmalseite; keines kippt (geprueft).
_z = V[platte_v, 2]
V[platte_v, 2] = _z + np.sign(np.where(np.abs(_z) < 1e-4, 0.0, _z)) * (PLATTE_MM / 2.0 - 1.5)
print('Platte:', int(platte_f.sum()), 'Flaechen,', int(platte_v.sum()), 'Knoten, Dicke', PLATTE_MM, 'mm')

# Dreiecksnormalen
a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
tn = np.cross(b - a, c - a)
area = np.linalg.norm(tn, axis=1, keepdims=True)
tn_u = tn / np.maximum(area, 1e-12)

# Knotennormalen (Flaechen teilen keine Knoten -> automatisch je Flaeche)
vn = np.zeros_like(V)
for k in range(3):
    np.add.at(vn, F[:, k], tn)
vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)

# Tangentiale Nachbarflaechen finden: Kanten ueber Positionsschluessel abgleichen
q = np.round(V / 1e-3).astype(np.int64)
key = q[:, 0] * 73856093 ^ q[:, 1] * 19349663 ^ q[:, 2] * 83492791
from collections import defaultdict
edges = defaultdict(list)
for t, (i, j, k) in enumerate(F):
    for u, v in ((i, j), (j, k), (k, i)):
        ku, kv = key[u], key[v]
        e = (ku, kv) if ku < kv else (kv, ku)
        edges[e].append(t)

parent = list(range(nfaces))
def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x
TANG = np.cos(np.radians(15))
for e, ts in edges.items():
    if len(ts) != 2:
        continue
    t1, t2 = ts
    f1, f2 = FID[t1], FID[t2]
    if f1 == f2:
        continue
    if float(np.dot(tn_u[t1], tn_u[t2])) > TANG:
        r1, r2 = find(f1), find(f2)
        if r1 != r2:
            parent[r1] = r2
roots = {}
fgrp = np.array([roots.setdefault(find(f), len(roots)) for f in range(nfaces)], dtype=np.uint16)
vgrp = np.zeros(len(V), dtype=np.uint16)
vgrp[F[:, 0]] = fgrp[FID]; vgrp[F[:, 1]] = fgrp[FID]; vgrp[F[:, 2]] = fgrp[FID]

lo, hi = V.min(0), V.max(0)
ctr = (lo + hi) / 2
ctr[0] = 0.0; ctr[2] = 0.0   # Drehachse = Mittelachse des Bolzens (x=0, z=0)
P = V - ctr
scale = float(np.abs(P).max())
pos = np.round(P / scale * 32767).astype(np.int16)
nrm = np.zeros((len(V), 4), dtype=np.int8)
nrm[:, :3] = np.round(vn * 127).astype(np.int8)
nrm[platte_v, 3] = 127
idx = F.astype(np.uint16 if len(V) < 65536 else np.uint32)

out = os.path.join(os.path.dirname(__file__), '..', '..', 'assets', '3d', 'marke.bin')
os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, 'wb') as fh:
    fh.write(struct.pack('<IIffff', len(V), idx.size, scale, *ctr))
    fh.write(pos.tobytes()); fh.write(nrm.tobytes()); fh.write(vgrp.tobytes()); fh.write(idx.tobytes())
print('Knoten', len(V), 'Dreiecke', len(F), 'Flaechen', nfaces, 'Gruppen', len(roots),
      'Datei', os.path.getsize(out) // 1024, 'KB', 'BBox', lo.round(2), hi.round(2))
