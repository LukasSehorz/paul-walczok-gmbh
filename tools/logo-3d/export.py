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
  int8   nrm[nV*4]   (x, y, z, 0)
  uint16 grp[nV]
  uint16|uint32 idx[nI]  (uint16, wenn nV < 65536)
Aufruf: python export.py [deflection]
"""
import os, sys, struct
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'logo-sprite'))
import mesh

defl = float(sys.argv[1]) if len(sys.argv) > 1 else 0.15
V, F, FID = mesh.load_mesh(deflection=defl, angular=float(os.environ.get("ANG","0.2")), face_ids=True)
nfaces = int(FID.max()) + 1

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
idx = F.astype(np.uint16 if len(V) < 65536 else np.uint32)

out = os.path.join(os.path.dirname(__file__), '..', '..', 'assets', '3d', 'marke.bin')
os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, 'wb') as fh:
    fh.write(struct.pack('<IIffff', len(V), idx.size, scale, *ctr))
    fh.write(pos.tobytes()); fh.write(nrm.tobytes()); fh.write(vgrp.tobytes()); fh.write(idx.tobytes())
print('Knoten', len(V), 'Dreiecke', len(F), 'Flaechen', nfaces, 'Gruppen', len(roots),
      'Datei', os.path.getsize(out) // 1024, 'KB', 'BBox', lo.round(2), hi.round(2))
