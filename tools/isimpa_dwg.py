"""I-Simpa/SPPS-Modell des Gastraums aus dem DWG-Flächenmodell, Mittelung über 50 Quellen × 24 Empfänger.

Grundlage ist modelle/paerchen_gastraum/paerchen_gastraum.obj (aus 251116_PAR.dwg, tools/modell_aus_dwg.py
auf Zweig claude/hopeful-ramanujan-olpnyr): Raumhöhe 3,20 m, Glasfront 0,20–2,90 m, Windfang, Bühnenpodest
0,40 m mit Wandverkleidung, Tresen mit Platte, Rückbuffet, Bänke mit Lehne, Hochbank, Ablagen, Regalböden,
Lamellen als einzelne Latten. Das OBJ ist kein geschlossenes Volumen (offene Schalen, Einzelflächen); hier
wird daraus ein geschlossenes Modell für tetgen gebaut:

  Hülle      Grundriss = Projektion der Decke, Prisma 0–3,20 m. Wandflächen werden an den Höhen
             0,20/0,95/1,22/2,90 m und an den Rändern von Glas, Windfang, Türen und Bühnenverkleidung
             geteilt; ihr Material folgt der DWG-Fläche, die dort liegt (sonst Putz).
  Einbauten  je zusammenhängendem DWG-Bauteil geschlossene Prismen: massive Teile (Bänke, Tresen,
             Podest ...) als Höhenstufen ab Boden, Platten (Ablagen, Regalböden, Tresenplatte) zwischen
             Unter- und Oberseite, Lamellen als Latten. Abstand GAP zu Hülle und untereinander.
  Gäste      wie tools/isimpa_geometrie.py: stehend 0,45 × 0,28 × 1,70 m auf der freien Bodenfläche,
             sitzend 0,42 × 0,30 × 0,85 m auf den Sitzflächen.
  Vorhang    Filz vor dem größten Glasfeld (x 6,33–10,87 m) von 0,95 m bis Glasoberkante 2,90 m.

Einbauten und Gäste sind Löcher im Vernetzungsgebiet (nur die Luft wird vernetzt).

    python tools/isimpa_dwg.py modell                 # Modelle + Kennzahlen + Draufsicht
    python tools/isimpa_dwg.py positionen
    python tools/isimpa_dwg.py vorbereiten [--teilchen 250000] [--dauer 2]
    python tools/isimpa_dwg.py rechnen [--parallel 4]
    python tools/isimpa_dwg.py sichern                # fertige Läufe + Netze nach isimpa/paerchen_dwg/
    python tools/isimpa_dwg.py auswerten
    python tools/isimpa_dwg.py einzel                 # Bühnenquelle mit Schnitten für die Karten

Die Läufe liegen unter $ISIMPA_WS/dwg (Standard ~/isimpa-runs/dwg); SPPS/tetgen aus tools/isimpa_linux/bauen.sh.
Fertige Läufe aus isimpa/paerchen_dwg/laeufe/ werden nicht neu vorbereitet oder gerechnet, die Auswertung liest
sie mit. Weiterrechnen auf einem anderen Rechner (nimmt die Netze aus isimpa/paerchen_dwg/netze/):

    python tools/isimpa_dwg.py vorbereiten && python tools/isimpa_dwg.py rechnen
    python tools/isimpa_dwg.py sichern && python tools/isimpa_dwg.py auswerten
"""
import argparse
import gzip
import json
import math
import os
import random
import shutil
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import Point, Polygon, MultiPolygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union, nearest_points
from shapely import affinity

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "isimpa_linux"))
sys.path.insert(0, str(ROOT / "tools"))
import lauf  # noqa: E402
from isimpa_mehrquellen import kennwerte  # noqa: E402

OBJ = ROOT / "modelle" / "paerchen_gastraum" / "paerchen_gastraum.obj"
OUT = ROOT / "isimpa" / "paerchen_dwg"
WS = Path(os.environ.get("ISIMPA_WS", Path.home() / "isimpa-runs")) / "dwg"
ARCHIV = OUT / "laeufe"   # fertige Läufe im Repo: <szenario>/qNN.json.gz (= empfaenger.json)
NETZE = OUT / "netze"     # die 8 Netze der Läufe (mesh.cbin, tetramesh.mbin)
MATERIALS = json.loads((ROOT / "materials.json").read_text(encoding="utf-8"))

H = 3.20
GAP = 0.01
EBENEN = [0.0, 0.20, 0.95, 1.22, 2.90, H]
VORHANG = {"x": (6.33, 10.87), "y": 0.0, "z": (0.95, 2.90)}

# Wandflächen aus dem DWG, die auf der Hülle liegen -> Material
WANDGRUPPEN = {"FASSADE_GLAS": "fenster_glas", "WINDFANG": "holz_lackiert", "OEFFNUNG": "holz_lackiert",
               "WAND_BUEHNE": "holz_lackiert"}
# Einbauten: Gruppe -> (Art, Material)
EINBAUTEN = {
    "PODEST_BUEHNE": ("massiv", "holz_parkett"),
    "TRESEN_KORPUS": ("massiv", "holz_lackiert"),
    "RUECKBUFFET": ("massiv", "holz_lackiert"),
    "BANK": ("massiv", "sitzbank_gepolstert"),
    "HOCHBANK": ("massiv", "sitzbank_gepolstert"),
    "FENSTERBANK": ("massiv", "holz_lackiert"),
    "TRESEN_PLATTE": ("platte", "holz_lackiert"),
    "ABLAGE": ("platte", "holz_lackiert"),
    "REGAL": ("platte", "holz_lackiert"),
    "LAMELLEN": ("latten", "holz_lackiert"),
}
SITZHOEHEN = {"BANK": [(0.40, 0.50), (0.80, 0.90)], "HOCHBANK": [(0.70, 0.85)]}  # Sitzflächen-Oberkanten
# (Bank auf dem Podest: 0,40 + 0,45 m)
# Wie in isimpa/paerchen/phase4.py: Putz streut in der möblierten Gaststube stärker als s = 0,05
STREUUNG = {"putz": [0.10, 0.15, 0.20, 0.25, 0.30, 0.30]}

SZENARIEN = {  # Name -> (stehend P/m² freie Bodenfläche, Belegung Sitzplätze 0..1, Vorhang)
    "leer": (0.0, 0.0, False), "halb": (0.5, 0.5, False), "voll": (1.0, 1.0, False),
    "gedraenge": (2.0, 1.0, False),
    "leer_vorhang": (0.0, 0.0, True), "halb_vorhang": (0.5, 0.5, True), "voll_vorhang": (1.0, 1.0, True),
    "gedraenge_vorhang": (2.0, 1.0, True),
}
# Einzelquelle für Karten und Echogramme, Positionen wie im bisherigen Bericht (Quelle Bühne, R1-R4)
EINZEL_QUELLE = (9.74, 3.24, 1.7)
EINZEL_EMPF = [("Receiver 1", (4.74, 3.09, 1.2)), ("Receiver 2", (2.11, 2.14, 1.2)), ("Receiver 3", (2.71, 7.15, 1.6)),
               ("Receiver 4", (6.89, 1.19, 1.6))]  # Namen wie in I-Simpa (Diagramm-Werkzeuge)
EINZEL_NAMEN = ["bar_hocker", "bank_links", "fluegel_hinten", "raummitte_fenster"]
SCHNITTE = [("Grundriss_z120", (12.5, 0, 1.2), (0, 0, 1.2), (0, 9.0, 1.2), 0.2),
            ("Laengsschnitt_y324", (12.5, 3.24, 0), (0, 3.24, 0), (0, 3.24, H), 0.1)]
BANDS = ["125 Hz", "250 Hz", "500 Hz", "1000 Hz", "2000 Hz", "4000 Hz"]
Z_QUELLE, Z_EMPF = 1.5, 1.2
N_QUELLEN, N_EMPF = 50, 24
C = 343.0


# --- DWG lesen --------------------------------------------------------------------------------
def lies_obj(path=OBJ):
    V, G, g = [], defaultdict(list), None
    for line in open(path, encoding="utf-8"):
        w = line.split()
        if not w:
            continue
        if w[0] == "v":
            V.append(tuple(map(float, w[1:4])))
        elif w[0] in ("g", "o", "usemtl"):
            g = w[1]
        elif w[0] == "f":
            G[g].append([int(x.split("/")[0]) - 1 for x in w[1:]])
    return np.array(V), dict(G)


def komponenten(faces):
    par = {}

    def f(a):
        while par.setdefault(a, a) != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for fc in faces:
        for x in fc[1:]:
            par[f(x)] = f(fc[0])
    out = defaultdict(list)
    for fc in faces:
        out[f(fc[0])].append(fc)
    return list(out.values())


def horizontale(V, faces):
    """{Höhe: Polygon-Vereinigung} der waagrechten Flächen."""
    hz = defaultdict(list)
    for fc in faces:
        P = V[fc]
        n = np.cross(P[1] - P[0], P[2] - P[0])
        if np.linalg.norm(n) < 1e-9 or abs(n[2]) / np.linalg.norm(n) < 0.99:
            continue
        p = Polygon(P[:, :2])
        if p.is_valid and p.area > 1e-6:
            hz[round(float(P[:, 2].mean()), 3)].append(p)
    return {h: unary_union(ps).buffer(0.002).buffer(-0.002) for h, ps in hz.items()}


def bauteile(V, G):
    """Liste (Gruppe, Polygon, z0, z1) der DWG-Einbauten als Prismen."""
    out = []
    for gruppe, (art, _) in EINBAUTEN.items():
        for comp in komponenten(G.get(gruppe, [])):
            P = V[[i for f in comp for i in f]]
            zmin, zmax = float(P[:, 2].min()), float(P[:, 2].max())
            if art == "latten":
                out.append((gruppe, shapely.MultiPoint(P[:, :2]).convex_hull, zmin, zmax))
                continue
            hz = horizontale(V, comp)
            if art == "platte":
                fp = unary_union(list(hz.values()))
                out.append((gruppe, fp, zmin, zmax))
                continue
            bedeckt = Polygon()
            for h in sorted(hz, reverse=True):  # massiv: Höhenstufen von oben
                reg = hz[h].difference(bedeckt)
                if reg.area > 1e-3:
                    out.append((gruppe, reg, zmin, h))
                bedeckt = bedeckt.union(hz[h])
    return out


# --- geschlossenes Modell ---------------------------------------------------------------------
class PLC:
    def __init__(self):
        self.P, self.idx, self.F, self.holes = [], {}, [], []

    def p(self, xyz):
        k = tuple(round(c, 5) for c in xyz)
        if k not in self.idx:
            self.idx[k] = len(self.P)
            self.P.append(k)
        return self.idx[k]

    def facet(self, pts, mat):
        ids = [self.p(q) for q in pts]
        ids = [a for i, a in enumerate(ids) if a != ids[i - 1]]
        if len(set(ids)) >= 3:
            self.F.append((ids, mat))

    def prisma(self, poly, z0, z1, mat):
        poly = orient(Polygon(poly.exterior), 1.0)
        ring = list(poly.exterior.coords)[:-1]
        self.facet([(x, y, z0) for x, y in ring[::-1]], mat)
        self.facet([(x, y, z1) for x, y in ring], mat)
        for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
            self.facet([(x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1)], mat)
        rp = poly.representative_point()
        self.holes.append((rp.x, rp.y, (z0 + z1) / 2))


def _punkt_auf_rand(ring, q, tol):
    """Fügt q (auf dem Rand, Abstand < tol) als Eckpunkt in den Ring ein."""
    best = None
    for i in range(len(ring)):
        a, b = np.array(ring[i]), np.array(ring[(i + 1) % len(ring)])
        ab = b - a
        L = np.linalg.norm(ab)
        t = float(np.dot(np.array(q) - a, ab) / L)
        w = np.array(q) - a
        d = abs(float(ab[0] * w[1] - ab[1] * w[0]) / L)
        if 0.03 < t < L - 0.03 and d < tol and (best is None or d < best[0]):
            best = (d, i, tuple(a + ab * t / L))
    if best:
        ring.insert(best[1] + 1, best[2])


def huelle(V, G, vorhang):
    """Grundriss, Wandfacetten mit Material."""
    fp = unary_union([Polygon(V[f][:, :2]) for f in G["DECKE"] if Polygon(V[f][:, :2]).area > 1e-8])
    fp = orient(Polygon(fp.buffer(0.001).buffer(-0.001).exterior).simplify(0.003), 1.0)
    ring = list(fp.exterior.coords)[:-1]
    tris = []  # (Gruppe, Dreieck) der Wandgruppen
    for g in WANDGRUPPEN:
        for f in G.get(g, []):
            P = V[f]
            for q in P[:, :2]:
                if fp.exterior.distance(Point(q)) < 0.08:
                    _punkt_auf_rand(ring, tuple(q), 0.08)
            for k in range(1, len(f) - 1):
                tris.append((g, V[[f[0], f[k], f[k + 1]]]))
    for x in VORHANG["x"]:
        _punkt_auf_rand(ring, (x, VORHANG["y"]), 0.05)
    fp = orient(Polygon(ring), 1.0)
    ring = list(fp.exterior.coords)[:-1]

    def material(p, q, za, zb):
        m = np.array([(p[0] + q[0]) / 2, (p[1] + q[1]) / 2, (za + zb) / 2])
        if vorhang and abs(m[1] - VORHANG["y"]) < 0.05 and VORHANG["x"][0] < m[0] < VORHANG["x"][1] \
                and VORHANG["z"][0] - 1e-6 <= za and zb <= VORHANG["z"][1] + 1e-6:
            return "filzvorhang_vor_glas"
        for g, T in tris:
            if _abstand_dreieck(m, T) < 0.08:
                return WANDGRUPPEN[g]
        return "putz"

    waende = []
    for p, q in zip(ring, ring[1:] + ring[:1]):
        for za, zb in zip(EBENEN[:-1], EBENEN[1:]):
            waende.append(((p, q, za, zb), material(p, q, za, zb)))
    return fp, waende


def _abstand_dreieck(p, T):
    a, b, c = T
    n = np.cross(b - a, c - a)
    nn = np.linalg.norm(n)
    if nn < 1e-12:
        return 1e9
    n = n / nn
    d = float(np.dot(p - a, n))
    q = p - d * n
    # baryzentrisch
    v0, v1, v2 = c - a, b - a, q - a
    d00, d01, d11, d02, d12 = v0 @ v0, v0 @ v1, v1 @ v1, v0 @ v2, v1 @ v2
    den = d00 * d11 - d01 * d01
    u = (d11 * d02 - d01 * d12) / den
    v = (d00 * d12 - d01 * d02) / den
    if u >= -0.01 and v >= -0.01 and u + v <= 1.01:
        return abs(d)
    return 1e9


def einbauten_platzieren(fp, teile):
    """Prismen freistellen: GAP zur Hülle, liegende Teile GAP über dem Untergrund, sonst seitlich GAP."""
    inner = fp.buffer(-GAP, join_style="mitre")
    gesetzt = []  # (Gruppe, Polygon, z0, z1)
    # erst massive Teile, dann Platten, dann Latten
    reihenfolge = sorted(teile, key=lambda t: ["massiv", "platte", "latten"].index(EINBAUTEN[t[0]][0]))
    for gruppe, poly, z0, z1 in reihenfolge:
        poly = poly.buffer(0).intersection(inner).buffer(-GAP / 2, join_style="mitre")
        z0, z1 = max(z0, GAP), min(z1, H - GAP)
        for _, q, q0, q1 in gesetzt:
            if poly.is_empty or not poly.intersects(q.buffer(GAP)):
                continue
            if z0 >= q1 - 0.005:
                z0 = max(z0, q1 + GAP)
            elif z1 <= q0 + 0.005:
                z1 = min(z1, q0 - GAP)
            else:
                poly = poly.difference(q.buffer(GAP, join_style="mitre"))
        if z1 - z0 < 0.005 or poly.is_empty:
            continue
        poly = poly.buffer(0).simplify(0.002)
        for part in getattr(poly, "geoms", [poly]):
            if part.geom_type == "Polygon" and part.area > 2e-4:
                gesetzt.append((gruppe, orient(Polygon(part.exterior), 1.0), z0, z1))
    return gesetzt


def _streuen(region, n, size, gap, rng, andere=()):
    w, d = size
    minx, miny, maxx, maxy = region.bounds
    out, tries = [], 0
    while len(out) < n and tries < 300000:
        tries += 1
        c = (rng.uniform(minx, maxx), rng.uniform(miny, maxy))
        b = affinity.rotate(box(c[0] - w / 2, c[1] - d / 2, c[0] + w / 2, c[1] + d / 2), rng.uniform(0, 180), origin=c)
        if region.contains(b) and all(b.distance(o) >= gap for o in out) and all(not b.intersects(o) for o in andere):
            out.append(b)
    return out


def gaeste(fp, gesetzt, dichte, belegung, seed=1, frei_um=()):
    """(stehend, sitzend) als Liste (Polygon, z0, z1); Rechenweg wie tools/isimpa_geometrie.py.
    frei_um: Punkte, um die 0,45 m frei bleiben (Quelle/Empfänger der Einzelquellen-Läufe)."""
    rng = random.Random(seed)
    blockiert = unary_union([q for _, q, z0, _ in gesetzt if z0 < 1.70])
    frei = fp.buffer(-0.08, join_style="mitre").difference(blockiert.buffer(0.05))
    sperre = unary_union([Point(p[:2]).buffer(0.45) for p in frei_um]) if frei_um else Polygon()
    frei = frei.difference(sperre)
    n_st = int(round(dichte * frei.area))
    stehend = [(b, GAP, 1.70) for b in _streuen(frei, n_st, (0.45, 0.28), 0.02, rng)]
    sitzend, ziel_si = [], 0
    if belegung > 0:
        for gruppe, q, z0, z1 in gesetzt:
            if not any(lo <= z1 <= hi for lo, hi in SITZHOEHEN.get(gruppe, [])):
                continue
            # nichts darf über der Sitzfläche bis Kopfhöhe im Weg sein
            darueber = [r for _, r, r0, r1 in gesetzt if r0 < z1 + 0.85 + GAP and r1 > z1 + GAP and r.intersects(q.buffer(0.3))]
            n = int(round(belegung * q.buffer(-0.01).area * 3.3))
            ziel_si += n
            sitz = q.buffer(-0.01).difference(sperre)
            sitzend += [(b, z1 + GAP, z1 + 0.85) for b in _streuen(sitz, n, (0.42, 0.30), 0.02, rng, darueber)]
    return stehend, sitzend, {"stehend": len(stehend), "stehend_ziel": n_st, "frei_m2": round(frei.area, 1),
                              "sitzend": len(sitzend), "sitzend_ziel": ziel_si}


def material_ids():
    namen = sorted({m for _, m in EINBAUTEN.values()} | set(WANDGRUPPEN.values())
                   | {"putz", "holz_parkett", "filzvorhang_vor_glas", "person_stehend"})
    return {n: 100 + i for i, n in enumerate(namen)}


def material_spektren():
    out = {}
    for n, i in material_ids().items():
        out[i] = (MATERIALS[n]["absorption"], STREUUNG.get(n, MATERIALS[n]["scattering"]))
    return out


def szenario_modell(name, V=None, G=None, frei_um=()):
    if V is None:
        V, G = lies_obj()
    dichte, belegung, vorhang = SZENARIEN[name]
    fp, waende = huelle(V, G, vorhang)
    gesetzt = einbauten_platzieren(fp, bauteile(V, G))
    stehend, sitzend, info = gaeste(fp, gesetzt, dichte, belegung, frei_um=frei_um)
    ids = material_ids()
    plc = PLC()
    ring = list(fp.exterior.coords)[:-1]
    plc.facet([(x, y, 0.0) for x, y in ring], ids["holz_parkett"])
    plc.facet([(x, y, H) for x, y in ring[::-1]], ids["putz"])
    flaechen = defaultdict(float)
    flaechen["Boden (holz_parkett)"] += fp.area
    flaechen["Decke (putz)"] += fp.area
    for (p, q, za, zb), m in waende:
        plc.facet([(*p, za), (*q, za), (*q, zb), (*p, zb)], ids[m])
        flaechen[f"Wand ({m})"] += math.dist(p, q) * (zb - za)
    vol_einbau = 0.0
    for gruppe, q, z0, z1 in gesetzt:
        plc.prisma(q, z0, z1, ids[EINBAUTEN[gruppe][1]])
        flaechen[f"{gruppe} ({EINBAUTEN[gruppe][1]})"] += 2 * q.area + q.exterior.length * (z1 - z0)
        vol_einbau += q.area * (z1 - z0)
    vol_gaeste = 0.0
    for b, z0, z1 in stehend + sitzend:
        plc.prisma(orient(b, 1.0), z0, z1, ids["person_stehend"])
        flaechen["Gäste (person_stehend)"] += 2 * b.area + b.exterior.length * (z1 - z0)
        vol_gaeste += b.area * (z1 - z0)
    info.update({"grundflaeche_m2": round(fp.area, 2), "V_brutto_m3": round(fp.area * H, 1),
                 "V_luft_m3": round(fp.area * H - vol_einbau - vol_gaeste, 1),
                 "flaechen_m2": {k: round(v, 2) for k, v in sorted(flaechen.items())}})
    return plc, fp, gesetzt, stehend + sitzend, info


# --- Schritte ---------------------------------------------------------------------------------
def modell(a):
    V, G = lies_obj()
    OUT.mkdir(parents=True, exist_ok=True)
    WS.mkdir(parents=True, exist_ok=True)
    alle = {}
    for name in SZENARIEN:
        t0 = time.time()
        plc, fp, gesetzt, gast, info = szenario_modell(name, V, G)
        d = WS / "_netze" / name
        meld = lauf.vernetzen_plc(plc.P, plc.F, plc.holes, d, qualitaet=a.qualitaet, max_volumen=a.max_volumen)
        info["netz"] = meld
        vol = float(meld.split("Volumen")[1])
        info["V_netz_m3"] = round(vol, 2)
        if abs(vol - info["V_luft_m3"]) > 0.5:
            sys.exit(f"{name}: Netzvolumen {vol:.2f} m³ ≠ Luftvolumen {info['V_luft_m3']} m³ (Loch falsch?)")
        alle[name] = info
        print(f"{name:18s} Gäste {info['stehend']}+{info['sitzend']}  V_luft {info['V_luft_m3']} m³  {meld}  "
              f"{time.time() - t0:.0f} s", flush=True)
        if name in ("leer", "voll_vorhang"):
            zeichne_modell(fp, gesetzt, gast, name)
    alle["_materialien"] = {n: {"id": i, "alpha": MATERIALS[n]["absorption"],
                                "s": STREUUNG.get(n, MATERIALS[n]["scattering"])} for n, i in material_ids().items()}
    (OUT / "modell.json").write_text(json.dumps(alle, indent=1, ensure_ascii=False), encoding="utf-8")


def zeichne_modell(fp, gesetzt, gast, name):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    farben = {"PODEST_BUEHNE": "#f2a93b", "TRESEN_KORPUS": "#e3d84a", "TRESEN_PLATTE": "#c2a12a",
              "RUECKBUFFET": "#a8a83a", "BANK": "#3aa64f", "HOCHBANK": "#1d7a43", "FENSTERBANK": "#999999",
              "ABLAGE": "#4aa3c4", "REGAL": "#9555b8", "LAMELLEN": "#5a3a1a"}
    fig, ax = plt.subplots(figsize=(10, 7.5))
    ax.fill(*fp.exterior.xy, color="#efe6d6", zorder=0)
    ax.plot(*fp.exterior.xy, color="k", lw=1.2, zorder=5)
    for g, q, z0, z1 in sorted(gesetzt, key=lambda t: t[2]):
        ax.fill(*q.exterior.xy, color=farben[g], alpha=0.85, lw=0.3, ec="k", zorder=2 + z0)
    for b, z0, z1 in gast:
        ax.fill(*b.exterior.xy, color="#666666", alpha=0.8, zorder=8)
    ax.plot([VORHANG["x"][0], VORHANG["x"][1]], [-0.05, -0.05], color="#c0392b", lw=4 if "vorhang" in name else 0)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=c, label=g) for g, c in farben.items()] + [Patch(color="#666666", label="Gäste")],
              fontsize=7, loc="upper right")
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.set_title(f"Rechenmodell aus der DWG, Szenario „{name}“ (Draufsicht)")
    fig.tight_layout()
    fig.savefig(OUT / f"modell_{name}.png", dpi=150)
    plt.close(fig)


def positionen(_a):
    """50 Quellen (1,5 m) und 24 Empfänger (1,2 m), Farthest-Point im freien Grundriss (Wand 0,5 m,
    Einbauten bis 1,6 m Höhe + 0,3 m); je Szenario aus Gästen (+0,15 m) auf den nächsten freien Punkt."""
    V, G = lies_obj()
    fp, _ = huelle(V, G, False)
    gesetzt = einbauten_platzieren(fp, bauteile(V, G))
    blockiert = unary_union([q for _, q, z0, _ in gesetzt if z0 < 1.6])
    frei = fp.buffer(-0.5, join_style="mitre").difference(blockiert.buffer(0.3))
    rng = random.Random(20261216)
    minx, miny, maxx, maxy = frei.bounds
    kand = []
    while len(kand) < 20000:
        p = (rng.uniform(minx, maxx), rng.uniform(miny, maxy))
        if frei.contains(Point(p)):
            kand.append(p)
    kand = np.array(kand)

    def fps(n, weg=None):
        d = np.full(len(kand), np.inf)
        for q in (weg if weg is not None else []):
            d = np.minimum(d, np.hypot(*(kand - q).T))
        wahl = [0 if weg is None else int(np.argmax(d))]
        for _ in range(n - 1):
            d = np.minimum(d, np.hypot(*(kand - kand[wahl[-1]]).T))
            wahl.append(int(np.argmax(d)))
        return kand[wahl]
    q = fps(N_QUELLEN)
    e = fps(N_EMPF, weg=q)
    res = {"_info": "Quellen auf %.1f m, Empfänger auf %.1f m, gleichmäßig (Farthest-Point) im freien Grundriss: "
                    "Grundriss − 0,5 m Wandabstand − (Einbauten + 0,3 m), zulässig %.1f von %.1f m². Je Szenario "
                    "werden Punkte in Gästen (+ 0,15 m) auf den nächsten freien Punkt verschoben."
                    % (Z_QUELLE, Z_EMPF, frei.area, fp.area), "szenarien": {}}
    for name in SZENARIEN:
        _, _, _, gast, _ = szenario_modell(name, V, G)
        gb = unary_union([b for b, _, _ in gast]) if gast else Polygon()
        frei_s = frei.difference(gb.buffer(0.15)) if not gb.is_empty else frei
        out, shift = {}, []
        for key, pts, z in (("quellen", q, Z_QUELLE), ("empfaenger", e, Z_EMPF)):
            lst = []
            for x, y in pts:
                pt = Point(x, y)
                if not frei_s.contains(pt):
                    pt = nearest_points(frei_s.buffer(-0.01), pt)[0]
                shift.append(math.hypot(pt.x - x, pt.y - y))
                lst.append([round(pt.x, 3), round(pt.y, 3), z])
            out[key] = lst
        out["verschiebung_max_m"] = round(max(shift), 2)
        out["verschoben"] = int(sum(s > 1e-3 for s in shift))
        res["szenarien"][name] = out
        print(name, "verschoben:", out["verschoben"], "max", out["verschiebung_max_m"], "m")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "positionen.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    zeichne_positionen(fp, blockiert, frei, q, e, res["szenarien"]["voll"])
    print(res["_info"])


def zeichne_positionen(fp, blockiert, frei, q, e, voll):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 7))

    def fl(g, **kw):
        for p in getattr(g, "geoms", [g]):
            if p.geom_type == "Polygon":
                ax.fill(*p.exterior.xy, **kw)
    fl(fp, color="#eeeeee", zorder=0)
    fl(frei, color="#d8ecd8", zorder=1)
    fl(blockiert, color="#777777", alpha=0.7, zorder=2)
    vq, ve = np.array(voll["quellen"])[:, :2], np.array(voll["empfaenger"])[:, :2]
    for a_, b_ in list(zip(q, vq)) + list(zip(e, ve)):
        if np.hypot(*(a_ - b_)) > 1e-3:
            ax.annotate("", b_, a_, arrowprops=dict(arrowstyle="->", color="k", lw=.6), zorder=5)
    ax.plot(*fp.exterior.xy, color="k", lw=1, zorder=3)
    ax.scatter(q[:, 0], q[:, 1], marker="*", s=70, c="#d62728", label=f"{len(q)} Quellen (1,5 m)", zorder=4)
    ax.scatter(e[:, 0], e[:, 1], marker="o", s=28, c="#1f77b4", label=f"{len(e)} Empfänger (1,2 m)", zorder=4)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.legend(loc="upper right", fontsize=8)
    ax.set_title("Quell- und Empfängerpositionen (DWG-Modell) · grün = zulässig, grau = Einbauten,\n"
                 "Pfeile = Verschiebung aus Gästen im Szenario „voll“", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "positionen.png", dpi=150)
    plt.close(fig)


def _archiv(name, k):
    return ARCHIV / name / f"q{k:02d}.json.gz"


def _ergebnis(name, k):
    """empfaenger.json eines Laufs aus dem Arbeitsordner, sonst aus dem Archiv im Repo."""
    f = WS / name / f"q{k:02d}" / "empfaenger.json"
    if f.exists():
        return json.loads(f.read_text())
    g = _archiv(name, k)
    if g.exists():
        with gzip.open(g, "rt") as fh:
            return json.load(fh)
    return None


def sichern(_a):
    """Fertige Läufe und Netze aus dem Arbeitsordner ins Repo kopieren."""
    n = 0
    for name in SZENARIEN:
        for f in sorted(WS.glob(f"{name}/q*/empfaenger.json")):
            g = _archiv(name, int(f.parent.name[1:]))
            if g.exists():
                continue
            g.parent.mkdir(parents=True, exist_ok=True)
            with open(g, "wb") as roh, gzip.GzipFile(fileobj=roh, mode="wb", compresslevel=9, mtime=0) as gz:
                gz.write(f.read_bytes())
            n += 1
        netz = WS / "_netze" / name
        if (netz / "tetramesh.mbin").exists():
            (NETZE / name).mkdir(parents=True, exist_ok=True)
            for datei in ("mesh.cbin", "tetramesh.mbin"):
                shutil.copyfile(netz / datei, NETZE / name / datei)
    fertig = {name: len(list((ARCHIV / name).glob("q*.json.gz"))) for name in SZENARIEN}
    print("gesichert:", n, "neu;", fertig, "von je", N_QUELLEN)


def vorbereiten(a):
    pos = json.loads((OUT / "positionen.json").read_text(encoding="utf-8"))
    mats = material_spektren()
    n = 0
    for name in SZENARIEN:
        netz = WS / "_netze" / name
        if not (netz / "tetramesh.mbin").exists():
            netz = NETZE / name  # Netze der bisherigen Läufe aus dem Repo
        pv = pos["szenarien"][name]
        emp = [(f"E{j:02d}", p) for j, p in enumerate(pv["empfaenger"], 1)]
        for k, qp in enumerate(pv["quellen"], 1):
            d = WS / name / f"q{k:02d}"
            if (d / "config.xml").exists() or _archiv(name, k).exists():
                continue
            d.mkdir(parents=True, exist_ok=True)
            for f in ("mesh.cbin", "tetramesh.mbin"):
                if (d / f).exists():
                    (d / f).unlink()
                try:
                    os.link(netz / f, d / f)
                except OSError:
                    shutil.copyfile(netz / f, d / f)
            lauf.config_schreiben(d, mats, qp, emp, seed=k, teilchen=a.teilchen, dauer=a.dauer)
            n += 1
    print("vorbereitet:", n, "neu,", sum(1 for _ in WS.glob("*/q*/config.xml")), "insgesamt")


def _rechne(d):
    t0 = time.time()
    ok = lauf.rechnen(d)
    if ok:
        rec = lauf.empfaenger_lesen(d)
        rec["_dt"] = 0.01
        (d / "empfaenger.json").write_text(json.dumps(rec))
        for sub in ("Punctual receivers", "Surface receiver", "Intensity animation"):
            shutil.rmtree(d / sub, ignore_errors=True)
    return d, ok, time.time() - t0


def rechnen(a):
    offen = sorted(d.parent for d in WS.glob(a.muster + "/config.xml") if not (d.parent / "empfaenger.json").exists()
                   and not _archiv(d.parent.parent.name, int(d.parent.name[1:])).exists())
    # Quellen reihum über die Szenarien, damit Zwischenstände in allen Szenarien wachsen
    offen.sort(key=lambda d: (d.name, d.parent.name))
    print(len(offen), "Läufe offen", flush=True)
    with ThreadPoolExecutor(a.parallel) as ex:
        for i, (d, ok, s) in enumerate(ex.map(_rechne, offen), 1):
            print(f"{i}/{len(offen)} {d.parent.name}/{d.name} {s:.0f} s ok={ok}", flush=True)


def auswerten(_a):
    pos = json.loads((OUT / "positionen.json").read_text(encoding="utf-8"))
    info = json.loads((OUT / "modell.json").read_text(encoding="utf-8"))
    ergebnis = {"_info": {"quellen": N_QUELLEN, "empfaenger": N_EMPF}}
    paare_roh = {}
    for var in SZENARIEN:
        V = info[var]["V_netz_m3"]
        Q, E = np.array(pos["szenarien"][var]["quellen"]), np.array(pos["szenarien"][var]["empfaenger"])
        roh = []
        for k in range(1, len(Q) + 1):
            rec = _ergebnis(var, k)
            if rec is None:
                continue
            dt = rec.pop("_dt", 0.01)
            for name, bands in rec.items():
                j = int(name[1:]) - 1
                r = float(np.linalg.norm(Q[k - 1] - E[j]))
                for b in BANDS:
                    kw = kennwerte(bands[b], dt)
                    if kw:
                        roh.append({"q": k, "e": j + 1, "r": round(r, 2), "band": b,
                                    **{p: round(float(v), 3) for p, v in kw.items()}})
        if not roh:
            continue
        t_est = np.nanmedian([x["T30"] for x in roh if x["band"] == "1000 Hz"])
        dmin = 2 * math.sqrt(V / (C * t_est))
        gueltig = [x for x in roh if x["r"] >= dmin]
        stat = {}
        for b in BANDS:
            stat[b] = {}
            for p in ("EDT", "T30", "C50", "C80", "D50"):
                v = np.array([x[p] for x in gueltig if x["band"] == b], float)
                v = v[np.isfinite(v)]
                stat[b][p] = {"mittel": round(float(v.mean()), 3), "std": round(float(v.std(ddof=1)), 3),
                              "median": round(float(np.median(v)), 3), "q10": round(float(np.quantile(v, .1)), 3),
                              "q90": round(float(np.quantile(v, .9)), 3), "n": int(len(v))}
        ergebnis[var] = {"V_m3": V, "d_min_m": round(dmin, 2), "laeufe": len({x["q"] for x in roh}),
                         "paare": len(gueltig) // len(BANDS),
                         "paare_verworfen": (len(roh) - len(gueltig)) // len(BANDS), "kennwerte": stat}
        paare_roh[var] = roh
    (OUT / "mittelwerte.json").write_text(json.dumps(ergebnis, indent=1, ensure_ascii=False), encoding="utf-8")
    zeilen = ["variante;band_hz;kennwert;mittel;median;q10;q90;std;n"]
    for var, r in ergebnis.items():
        if var.startswith("_"):
            continue
        for b in BANDS:
            for kw, x in r["kennwerte"][b].items():
                zeilen.append(";".join(str(v) for v in (var, b.split()[0], kw, x["mittel"], x["median"],
                                                        x["q10"], x["q90"], x["std"], x["n"])))
    (OUT / "spektrum.csv").write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    np.savez_compressed(OUT / "paare.npz", **{v: np.array([[x["q"], x["e"], x["r"], BANDS.index(x["band"]),
                                                             x["EDT"], x["T30"], x["C50"], x["C80"], x["D50"], x["L"]]
                                                            for x in roh], np.float32)
                                              for v, roh in paare_roh.items()},
                        spalten=np.array(["q", "e", "r", "band", "EDT", "T30", "C50", "C80", "D50", "L"]))
    import isimpa_mehrquellen as mq
    mq.OUT = OUT
    mq.zeichne_ergebnis(ergebnis, paare_roh)
    for var, r in ergebnis.items():
        if var.startswith("_"):
            continue
        k = r["kennwerte"]["1000 Hz"]
        print(f"{var:18s} {r['laeufe']} Läufe, d_min {r['d_min_m']} m, {r['paare']} Paare | T30 {k['T30']['mittel']:.2f}"
              f"±{k['T30']['std']:.2f} s | EDT {k['EDT']['mittel']:.2f} | C50 {k['C50']['median']:.1f} dB"
              f" | C80 {k['C80']['median']:.1f} dB | D50 {k['D50']['median']:.0f} %")


def einzel(a):
    """Je Szenario ein Lauf mit der Bühnenquelle, R1-R4 und Schnittebenen (z = 1,2 m, y = 3,24 m),
    Gäste mit 0,45 m Abstand zu Quelle und Empfängern. Export für isimpa_karten/kennwerte/vergleich."""
    V, G = lies_obj()
    mats = material_spektren()
    basis = WS / "einzel"
    laeufe = []
    for name in SZENARIEN:
        d = basis / name
        if (d / "fertig").exists():
            continue
        plc, fp, gesetzt, gast, info = szenario_modell(name, V, G, frei_um=[EINZEL_QUELLE] + [p for _, p in EINZEL_EMPF])
        print(name, lauf.vernetzen_plc(plc.P, plc.F, plc.holes, d), "Gäste", info["stehend"], "+", info["sitzend"],
              flush=True)
        lauf.config_schreiben(d, mats, EINZEL_QUELLE, EINZEL_EMPF, seed=1, teilchen=a.teilchen, dauer=3.0,
                              schnitte=SCHNITTE)
        laeufe.append(d)

    def run(d):
        t0 = time.time()
        ok = lauf.rechnen(d)
        if ok:
            rec = lauf.empfaenger_lesen(d)
            rec["_dt"] = 0.01
            for b in BANDS:
                z = basis / "_export" / d.name / b
                lauf.schnitte_exportieren(d, z, b)
                (z / "empfaenger.json").write_text(json.dumps(rec))
            (d / "fertig").write_text("ok")
            for sub in ("Surface receiver", "Punctual receivers", "Intensity animation"):
                shutil.rmtree(d / sub, ignore_errors=True)
        return d, ok, time.time() - t0
    with ThreadPoolExecutor(a.parallel) as ex:
        for d, ok, s in ex.map(run, laeufe):
            print(d.name, "ok" if ok else "FEHLER", f"{s:.0f} s", flush=True)
    # Raum-JSON für die Diagramm-Werkzeuge
    fp, _ = huelle(V, G, False)
    gesetzt = einbauten_platzieren(fp, bauteile(V, G))
    raum = {"_info": "Rechenmodell aus der DWG (tools/isimpa_dwg.py), nur für Diagramme",
            "room": {"type": "grundriss", "height": H, "footprint": [list(map(lambda c: round(c, 3), p))
                                                                     for p in list(fp.exterior.coords)[:-1]],
                     "obstacles": [{"name": g, "footprint": [[round(x, 3), round(y, 3)] for x, y in
                                                             list(q.exterior.coords)[:-1]]}
                                   for g, q, z0, z1 in gesetzt if z0 < 1.0 and q.area > 0.05],
                     "wall_panels": [{"name": "vorhang", "line": [[VORHANG["x"][0], 0.0], [VORHANG["x"][1], 0.0]],
                                      "z": list(VORHANG["z"])}]},
            "source": {"name": "buehne", "position": list(EINZEL_QUELLE)},
            "receivers": [{"name": n, "position": list(p)} for n, (_, p) in zip(EINZEL_NAMEN, EINZEL_EMPF)]}
    (OUT / "raum_diagramme.json").write_text(json.dumps(raum, indent=1, ensure_ascii=False), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("modell")
    p.add_argument("--qualitaet", type=float, default=None, help="tetgen -q (Standard: ohne)")
    p.add_argument("--max-volumen", type=float, default=None)
    sp.add_parser("positionen")
    p = sp.add_parser("vorbereiten")
    p.add_argument("--teilchen", type=int, default=250000)
    p.add_argument("--dauer", type=float, default=3.0)
    p = sp.add_parser("rechnen")
    p.add_argument("--parallel", type=int, default=os.cpu_count())
    p.add_argument("--muster", default="[!_]*/q*")
    sp.add_parser("auswerten")
    sp.add_parser("sichern")
    p = sp.add_parser("einzel")
    p.add_argument("--teilchen", type=int, default=1000000)
    p.add_argument("--parallel", type=int, default=os.cpu_count())
    a = ap.parse_args()
    {"einzel": einzel, "modell": modell, "positionen": positionen, "vorbereiten": vorbereiten, "rechnen": rechnen,
     "auswerten": auswerten, "sichern": sichern}[a.cmd](a)


if __name__ == "__main__":
    main()
