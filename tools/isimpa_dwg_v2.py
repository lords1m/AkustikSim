"""Neuberechnung Gastraum Pärchen, Modell v2 (docs/ARBEITSAUFTRAG_Neuberechnung_Paerchen.md).

Baut auf tools/isimpa_dwg.py auf (DWG-Geometrie, Hülle, Einbauten, Vernetzung, SPPS unter Linux); v1 und
isimpa/paerchen_dwg/ bleiben unverändert. Änderungen gegenüber v1:

  Bänke      Korpus und Lehne holz_moebel, nur die Sitz-Oberseiten polster_kunstleder (DIN 18041 G.2 Z. 3).
  Verdeckt   Flächen, die mit GAP an Wand, Boden oder einem anderen Körper anliegen, bleiben im Netz (tetgen
             braucht geschlossene Körper; Teilchen erreichen sie nur durch den 1-cm-Spalt), zählen in der
             Flächenbilanz aber nicht. Ebenso die von ihnen verdeckten Teile von Boden und Wand.
  Möbel      10 Bistrotische, 12 Stühle, 17 Barhocker (Zählung im Plan 251115_PAR_03_GR_BA_001 laut Auftrag).
             Positionen ANNAHME (Plan liegt nicht im Repo): Hocker an Tresen und Ablagen, Tische vor den Bänken,
             auf dem Podest und an der Fassade. Standardmaße ANNAHME: Tischplatte Ø 0,60 m auf 0,75 m,
             Stuhlsitz 0,42 × 0,42 m auf 0,47 m mit Lehne bis 0,90 m, Hockersitz Ø 0,36 m auf 0,76 m.
             Gestelle und Beine sind weggelassen (je Möbel < 0,3 m² Holz).
  Vorhang    Filz 1 cm, 4 × 2 m (8 m²), mittig vor dem größten Glasfeld, 0,90–2,90 m, filz_1cm_vor_glas
             (10 cm vor dem Glas, glatt; vom Nutzer am 18.12.2026 bestätigt).
  Decke      Deckenabsorber als Teilfläche der Decke (deckenabsorber_glaswolle_200, DIN 18041 G.1 Z. 37,
             ANNAHME bis Produktdaten vorliegen); Fläche mittig, Randstreifen frei. Höchstens 45 m² (Nutzer).
  Personen   Reihe nach Personenzahl N: erst Sitzplätze (24 Bank, 12 Stuhl, 17 Hocker) in zufälliger Reihenfolge,
             dann stehend. Personenzahlen sind Rechenannahmen, keine Aussage zur Belegung des Raums.
  Streuung   Tabellenwerte aus materials.json (die Anhebung bei Putz in v1 bildete die fehlenden Möbel ab).

    python tools/isimpa_dwg_v2.py modell                 # Netze, modell.json, Flächenbilanz, Draufsichten
    python tools/isimpa_dwg_v2.py positionen             # Quellen/Empfänger + Messpositionen
    python tools/isimpa_dwg_v2.py vorbereiten --stichprobe
    python tools/isimpa_dwg_v2.py vorbereiten [--varianten A0 A1 ...] [--zeitschritt 0.01] [--teilchen 250000]
    python tools/isimpa_dwg_v2.py rechnen [--parallel 4] [--muster 'A0/q*']
    python tools/isimpa_dwg_v2.py sichern
    python tools/isimpa_dwg_v2.py stichprobe             # Auswertung der Stichprobe
    python tools/isimpa_dwg_v2.py auswerten
    python tools/isimpa_dwg_v2.py abweichung_v1         # Erklärung ΣS·α gegen A(T30) im Modell v1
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
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union, nearest_points
from shapely import affinity

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "isimpa_linux"))
sys.path.insert(0, str(ROOT / "tools"))
import lauf  # noqa: E402
import isimpa_dwg as v1  # noqa: E402
from isimpa_dwg import lies_obj, bauteile, einbauten_platzieren, _punkt_auf_rand, _abstand_dreieck, H, GAP  # noqa
from isimpa_mehrquellen import kennwerte  # noqa: E402

OUT = ROOT / "isimpa" / "paerchen_dwg_v2"
WS = Path(os.environ.get("ISIMPA_WS", Path.home() / "isimpa-runs")) / "dwg_v2"
ARCHIV = OUT / "laeufe"
NETZE = OUT / "netze"
MATERIALS = json.loads((ROOT / "materials.json").read_text(encoding="utf-8"))
BANDS = v1.BANDS
C = 343.0
TOL = 2 * GAP   # Abstand anliegender Flächen: GAP zur Hülle + GAP/2 Schrumpfung (einbauten_platzieren)

EBENEN = [0.0, 0.20, 0.90, 0.95, 1.22, 2.90, H]
VORHANG = {"x": (6.60, 10.60), "y": 0.0, "z": (0.90, 2.90)}   # 4,00 × 2,00 m; Glasfeld x 6,33–10,87 m
WANDGRUPPEN = {"FASSADE_GLAS": "glas", "WINDFANG": "holz", "OEFFNUNG": "holz", "WAND_BUEHNE": "holz"}
MAT = {"boden": "parkett_aufgeklebt", "decke": "putz", "wand": "putz", "glas": "fenster_glas",
       "holz": "holz_moebel", "polster": "polster_kunstleder", "vorhang": "filz_1cm_vor_glas",
       "decke_abs": "deckenabsorber_glaswolle_200", "person": "person_stehend"}
QUELLEN = {  # je Material: Fundstelle (für modell.json und Bericht)
    "parkett_aufgeklebt": "DIN 18041:2016-03 Tab. G.1 Z. 11",
    "putz": "Bericht 16.12.2026; Größe bestätigt durch DIN 18041 G.1 Z. 3/4",
    "fenster_glas": "Bericht 16.12.2026 (Grundwerte Glas)",
    "fenster_isolierglas": "DIN 18041:2016-03 Tab. G.1 Z. 10",
    "holz_moebel": "DIN 18041:2016-03 Tab. G.1 Z. 20",
    "polster_kunstleder": "DIN 18041:2016-03 Tab. G.2 Z. 3 je Platz / 0,27 m² (eher Obergrenze)",
    "filz_1cm_vor_glas": "eigene Rechnung Miki, 30 kPa s/m², 10 cm Spalt, kombiniert mit Glas",
    "deckenabsorber_glaswolle_200": "DIN 18041:2016-03 Tab. G.1 Z. 37 (ANNAHME bis Produktdaten)",
    "person_stehend": "Quadermodell v1; A je Person wird aus der B-Reihe zurückgerechnet",
}
EINBAUTEN = {g: ("boden" if g == "PODEST_BUEHNE" else "holz") for g in v1.EINBAUTEN}
SITZHOEHEN = v1.SITZHOEHEN
# Sitzplätze auf den Bänken (Plan: Eingang 4,54 m, Bühne 5,15 m, Buddies 4,59 m; je Platz ca. 0,6 m)
BANKPLAETZE = {"Eingang": 8, "Buehne": 9, "Buddies": 7}

# Varianten: vorhang, decke (m² Absorber), glas, personen; Quellen je Variante
VARIANTEN = {
    "A0": {}, "A1": {"vorhang": True}, "A2": {"decke": 30.0}, "A2p": {"decke": 45.0},
    "A3": {"decke": 30.0, "vorhang": True}, "A0g": {"glas": "fenster_isolierglas"},
    # Empfindlichkeit Streugrad: Putz s = 0,10–0,30 wie v1 statt Tabellenwert 0,05
    "A0s": {"streuung_v1": True}, "A2s": {"decke": 30.0, "streuung_v1": True},
    **{f"B{n}": {"personen": n} for n in (10, 20, 30, 40, 50)},
    **{f"BM{n}": {"decke": 30.0, "vorhang": True, "personen": n} for n in (20, 40)},
}
N_QUELLEN = {v: (50 if v in ("A0", "A1", "A2", "A3") else 10) for v in VARIANTEN}
N_QUELLEN_MAX, N_EMPF = 50, 24
Z_QUELLE, Z_EMPF = 1.5, 1.2
# Stichprobe Rechenparameter: 6 Quellen × 24 Empfänger, leer (A0) und belegt (B30)
STICHPROBE = {"varianten": ["A0", "B30"], "quellen": 6,
              "einstellungen": {"dt10_n250k": (0.01, 250000), "dt1_n250k": (0.001, 250000),
                                "dt10_n1M": (0.01, 1000000)}}
DAUER = 2.0  # s; T30 braucht −35 dB, bei T ≤ 2 s nach ca. 1,2 s erreicht


# --- Hülle ------------------------------------------------------------------------------------
def huelle(V, G, vorhang, glas):
    """Grundriss und Wandfacetten ((p, q, za, zb), Material) wie v1, mit Vorhang 4 × 2 m."""
    fp = unary_union([Polygon(V[f][:, :2]) for f in G["DECKE"] if Polygon(V[f][:, :2]).area > 1e-8])
    fp = orient(Polygon(fp.buffer(0.001).buffer(-0.001).exterior).simplify(0.003), 1.0)
    ring = list(fp.exterior.coords)[:-1]
    tris = []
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
            return MAT["vorhang"]
        for g, T in tris:
            if _abstand_dreieck(m, T) < 0.08:
                return glas if WANDGRUPPEN[g] == "glas" else MAT[WANDGRUPPEN[g]]
        return MAT["wand"]
    waende = []
    for p, q in zip(ring, ring[1:] + ring[:1]):
        for za, zb in zip(EBENEN[:-1], EBENEN[1:]):
            waende.append(((p, q, za, zb), material(p, q, za, zb)))
    return fp, waende


def deckenflaeche(fp, ziel):
    """Absorberbereich mittig an der Decke: Grundriss um d nach innen versetzt, d so, dass die Fläche ziel ist."""
    lo, hi = 0.0, 3.0
    for _ in range(60):
        d = (lo + hi) / 2
        r = fp.buffer(-d, join_style="mitre", mitre_limit=2.0).simplify(0.01)
        teile = [p for p in getattr(r, "geoms", [r]) if p.geom_type == "Polygon" and p.area > 0.5]
        a = sum(p.area for p in teile)
        lo, hi = (d, hi) if a > ziel else (lo, d)
    teile = [orient(Polygon(p.exterior), 1.0) for p in teile]
    return teile, round(d, 3)


# --- Möbel (ANNAHME zu Lage und Maßen) ---------------------------------------------------------
def _scheibe(c, d, n=8):
    return Polygon([(c[0] + d / 2 * math.cos(2 * math.pi * (k + .5) / n),
                     c[1] + d / 2 * math.sin(2 * math.pi * (k + .5) / n)) for k in range(n)])


def _rechteck(c, richtung, breite, tiefe, versatz=0.0):
    """Rechteck mit Mitte c + versatz·richtung, tiefe entlang richtung, breite quer dazu."""
    u = np.array(richtung, float) / np.linalg.norm(richtung)
    v = np.array([-u[1], u[0]])
    m = np.array(c, float) + versatz * u
    return Polygon([tuple(m + s * tiefe / 2 * u + t * breite / 2 * v) for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


def _entlang(a, b, n, abstand, seite=1):
    """n Punkte gleichmäßig entlang a-b, um abstand senkrecht versetzt (seite +1: links von a->b)."""
    a, b = np.array(a, float), np.array(b, float)
    u = (b - a) / np.linalg.norm(b - a)
    nrm = seite * np.array([-u[1], u[0]])
    return [(tuple(a + (b - a) * (k + .5) / n + abstand * nrm), tuple(-nrm)) for k in range(n)]


def moebel_liste():
    """[(Art, Mitte, Blickrichtung zum Tisch/Tresen)] — Lage ANNAHME nach den Planbereichen."""
    hocker = []
    hocker += _entlang((3.20, 4.89), (6.14, 2.05), 7, 0.38, seite=-1)     # Tresen, Gastseite (Diagonale)
    hocker += _entlang((6.14, 2.05), (7.08, 2.06), 1, 0.38, seite=-1)    # Tresen, Unterkante
    hocker += _entlang((7.08, 2.06), (7.86, 2.84), 2, 0.38, seite=-1)    # Tresen, rechte Schräge
    hocker += _entlang((3.83, 0.48), (5.11, 0.48), 2, 0.38, seite=1)     # Fensterablage
    hocker += _entlang((1.26, 6.43), (2.51, 7.78), 3, 0.38, seite=-1)    # Ablage vor der Hochbank, Raumseite
    hocker += _entlang((3.57, 7.80), (3.37, 6.96), 2, 0.38, seite=-1)    # Ablage am Rückbuffet
    tische, stuehle = [], []

    def tisch(c, stuhl_richtungen):
        tische.append(c)
        for r in stuhl_richtungen:
            u = np.array(r, float) / np.linalg.norm(r)
            stuehle.append((tuple(np.array(c) + 0.62 * u), tuple(-u)))
    # Eingang: vor der Bank, je ein Stuhl gegenüber
    tisch((1.78, 1.85), [(1, 0)])
    tisch((1.80, 2.58), [(1, 0)])
    tisch((2.05, 1.00), [(0, -1)])
    # Podest: vor der Bühnenbank (Kante (10,06|4,62)–(11,49|1,63)), Stühle zur Raumseite
    a, b = np.array([10.06, 4.62]), np.array([11.49, 1.63])
    u = (b - a) / np.linalg.norm(b - a)
    n = np.array([u[1], -u[0]])   # zeigt nach unten links (Raumseite)
    for t in (1.0, 1.95, 2.85):
        tisch(tuple(a + t * u + 0.42 * n), [tuple(n)])
    tisch((9.68, 4.20), [(-0.7, -0.7)])
    # Fassade: freie Fläche vor dem großen Glasfeld
    tisch((6.75, 1.05), [(-1, 0), (0, -1)])
    tisch((7.85, 1.05), [(0, -1)])
    tisch((9.20, 1.05), [(-1, 0), (0, 1)])
    return tische, stuehle, hocker


def moebel_platzieren(fp, gesetzt):
    """Möbel als Körper [(Gruppe, Polygon, z0, z1, Material oben, Material sonst)] + Sitzplätze.

    Unterkante folgt dem Untergrund (Boden oder Podest 0,40 m). Sitzplätze: (Polygon Person, z0, Art)."""
    tische, stuehle, hocker = moebel_liste()
    podest = unary_union([q for g, q, z0, z1 in gesetzt if g == "PODEST_BUEHNE" and z1 > 0.3])

    def basis(poly):
        return 0.40 if podest.buffer(0.02).contains(poly) else 0.0
    koerper, sitze = [], []
    for c in tische:
        p = _scheibe(c, 0.60)
        z = basis(p)
        koerper.append(("TISCH", p, z + 0.72, z + 0.75, MAT["holz"], MAT["holz"]))
    for c, r in stuehle:
        z = basis(_scheibe(c, 0.6))
        sitz = _rechteck(c, r, 0.42, 0.42)
        lehne = _rechteck(c, r, 0.42, 0.03, versatz=-0.195)
        koerper.append(("STUHL", sitz, z + 0.42, z + 0.47, MAT["polster"], MAT["holz"]))
        koerper.append(("STUHL", lehne, z + 0.47 + GAP, z + 0.90, MAT["holz"], MAT["holz"]))
        sitze.append((_rechteck(c, r, 0.42, 0.30, versatz=0.04), z + 0.47 + GAP, "Stuhl"))
    for c, r in hocker:
        p = _scheibe(c, 0.36)
        koerper.append(("HOCKER", p, 0.72, 0.76, MAT["polster"], MAT["holz"]))
        sitze.append((_rechteck(c, r, 0.42, 0.30), 0.76 + GAP, "Hocker"))
    # Prüfung: im Raum, frei von Einbauten (Körper mit Höhenüberlappung) und voneinander
    fehler = []
    inner = fp.buffer(-0.05)
    for i, (g, p, z0, z1, *_x) in enumerate(koerper):
        if not inner.contains(p):
            fehler.append(f"{g} {i} außerhalb {p.centroid}")
        for g2, q, q0, q1 in gesetzt:
            if p.distance(q) < GAP and z0 < q1 + GAP and z1 > q0 - GAP:
                fehler.append(f"{g} {i} stößt an {g2} {p.centroid}")
        for j, (g2, q, q0, q1, *_y) in enumerate(koerper[:i]):
            if p.distance(q) < GAP and z0 < q1 + GAP and z1 > q0 - GAP and not (g == g2 == "STUHL" and j == i - 1):
                fehler.append(f"{g} {i} stößt an {g2} {j}")
    for s, z0, art in sitze:
        for g2, q, q0, q1, *_y in koerper:
            if s.intersects(q) and z0 < q1 and z0 + 0.85 > q0 and g2 not in ("STUHL", "HOCKER"):
                fehler.append(f"Person auf {art} stößt an {g2} {s.centroid}")
        for g2, q, q0, q1 in gesetzt:
            if s.distance(q) < GAP and z0 < q1 + GAP and z0 + 0.85 > q0 - GAP:
                fehler.append(f"Person auf {art} stößt an {g2} {s.centroid}")
    if fehler:
        raise SystemExit("Möbel kollidieren:\n  " + "\n  ".join(fehler))
    return koerper, sitze, {"tische": len(tische), "stuehle": len(stuehle), "hocker": len(hocker)}


def bank_sitzplaetze(gesetzt, alle_koerper, rng):
    """Personenquader auf den Bänken, ausgerichtet an den Kanten der Sitzfläche."""
    regionen = defaultdict(list)
    for g, q, z0, z1 in gesetzt:
        if g in SITZHOEHEN and any(lo <= z1 <= hi for lo, hi in SITZHOEHEN[g]) and q.area > 0.1:
            c = q.centroid
            bank = "Buddies" if g == "HOCHBANK" else ("Buehne" if c.x > 8 else "Eingang")
            regionen[bank].append((q, z1))
    plaetze = []
    for bank, regs in regionen.items():
        out = []
        for q, z1 in regs:
            sitz = q.buffer(-0.005)
            darueber = [r for _, r, r0, r1, *_x in alle_koerper if r0 < z1 + 0.85 + GAP and r1 > z1 + GAP]
            ring = list(q.exterior.coords)[:-1]
            kanten = sorted(zip(ring, ring[1:] + ring[:1]), key=lambda k: -math.dist(*k))
            # entlang jeder längeren Kante Plätze im Raster 0,6 m (0,44 m Mindestabstand), 0,16 m nach innen
            for a, b in kanten:
                L = math.dist(a, b)
                if L < 0.42:
                    continue
                u = (np.array(b) - np.array(a)) / L
                for nrm in (np.array([-u[1], u[0]]), np.array([u[1], -u[0]])):
                    for t in np.arange(0.22, L - 0.21, 0.02):
                        c = np.array(a) + t * u + 0.165 * nrm
                        p = _rechteck(c, nrm, 0.42, 0.30)
                        if sitz.contains(p) and all(p.distance(o) >= 0.16 for o, _ in out) \
                                and all(p.distance(r) >= GAP for r in darueber):
                            out.append((p, z1))
        if len(out) > BANKPLAETZE[bank]:
            out = out[:BANKPLAETZE[bank]]
        plaetze += [(b, z + GAP, f"Bank {bank}") for b, z in out]
    return plaetze


# --- Modellbau mit Flächenbuchhaltung ------------------------------------------------------------
class Buch:
    """Flächen je Bezeichnung (sichtbar) und verdeckte Flächen, die nicht in die Bilanz gehen."""

    def __init__(self):
        self.sichtbar, self.verdeckt = defaultdict(float), defaultdict(float)

    def add(self, name, mat, s, verdeckt=False):
        (self.verdeckt if verdeckt else self.sichtbar)[f"{name} ({mat})"] += s


def _seitenteil_verdeckt(a, b, z0, z1, fp, nachbarn):
    """Länge·Höhe des Seitenteils (a-b, z0-z1), das an Wand oder Nachbarkörper anliegt; Wandanteil getrennt."""
    seg = LineString([a, b])
    wand = seg.intersection(fp.exterior.buffer(TOL)).length * (z1 - z0)
    rest = 0.0
    for q, q0, q1 in nachbarn:
        dz = min(z1, q1 + GAP) - max(z0, q0 - GAP)
        if dz <= 0 or seg.distance(q) > TOL:
            continue
        rest = max(rest, seg.intersection(q.buffer(TOL)).length * min(dz, z1 - z0))
    return wand, rest


def koerper_bauen(plc, ids, buch, wandbuch, name, poly, z0, z1, mat_oben, mat_rest, fp, nachbarn, auflage):
    """Prisma mit eigenem Material oben; verdeckte Teile in der Buchhaltung getrennt."""
    poly = orient(Polygon(poly.exterior), 1.0)
    ring = list(poly.exterior.coords)[:-1]
    plc.facet([(x, y, z0) for x, y in ring[::-1]], ids[mat_rest])
    plc.facet([(x, y, z1) for x, y in ring], ids[mat_oben])
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        plc.facet([(x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1)], ids[mat_rest])
    rp = poly.representative_point()
    plc.holes.append((rp.x, rp.y, (z0 + z1) / 2))
    # Unterseite: auf Boden oder auf einem Körper aufliegend -> verdeckt
    auf = poly.area if z0 <= GAP + 0.004 else sum(poly.intersection(q).area for q, q1 in auflage
                                                   if abs(q1 + GAP - z0) < 0.004)
    buch.add(name, mat_rest, poly.area - auf)
    buch.add(name, mat_rest, auf, verdeckt=True)
    # Oberseite: von aufliegenden Körpern verdeckt
    bedeckt = sum(poly.intersection(q).area for q, q0 in [(n[0], n[1]) for n in nachbarn] if abs(q0 - GAP - z1) < 0.004)
    buch.add(f"{name} oben", mat_oben, poly.area - bedeckt)
    buch.add(f"{name} oben", mat_oben, bedeckt, verdeckt=True)
    for a, b in zip(ring, ring[1:] + ring[:1]):
        s = math.dist(a, b) * (z1 - z0)
        w, r = _seitenteil_verdeckt(a, b, z0, z1, fp, nachbarn)
        v = min(s, w + r)
        buch.add(name, mat_rest, s - v)
        buch.add(name, mat_rest, v, verdeckt=True)
        if w > 0:
            wandbuch.append(((a, b), z0, z1, w / (z1 - z0)))


def material_ids():
    namen = sorted(set(MAT.values()) | {"fenster_isolierglas"})
    return {n: 100 + i for i, n in enumerate(namen)}


def material_spektren(var=None):
    """{id: (α, s)}; Varianten mit "streuung_v1" nehmen für Putz den angehobenen Streugrad aus v1."""
    v1s = VARIANTEN.get(var, {}).get("streuung_v1")
    return {i: (MATERIALS[n]["absorption"], v1.STREUUNG[n] if v1s and n in v1.STREUUNG else MATERIALS[n]["scattering"])
            for n, i in material_ids().items()}


def variante_modell(var, V=None, G=None, frei_um=()):
    if V is None:
        V, G = lies_obj()
    cfg = VARIANTEN[var]
    glas = cfg.get("glas", MAT["glas"])
    fp, waende = huelle(V, G, cfg.get("vorhang", False), glas)
    gesetzt = einbauten_platzieren(fp, bauteile(V, G))
    moebel, sitze_moebel, zahl = moebel_platzieren(fp, gesetzt)
    # alle Körper: (Gruppe, Polygon, z0, z1, oben, sonst)
    koerper = []
    for g, q, z0, z1 in gesetzt:
        oben = MAT["polster"] if g in SITZHOEHEN and any(lo <= z1 <= hi for lo, hi in SITZHOEHEN[g]) \
            else MAT[EINBAUTEN[g]]
        koerper.append((g, q, z0, z1, oben, MAT[EINBAUTEN[g]]))
    koerper += moebel
    rng = random.Random(20261218)
    sitze = bank_sitzplaetze(gesetzt, koerper, rng) + sitze_moebel
    # Personen: zufällige Reihenfolge der Sitzplätze (fester Seed), Rest stehend
    N = cfg.get("personen", 0)
    sperre = unary_union([Point(p[:2]).buffer(0.45) for p in frei_um]) if frei_um else Polygon()
    reihe = [s for s in sitze if not s[0].intersects(sperre)]
    random.Random(7).shuffle(reihe)
    sitzend = [(b, z0, z0 + 0.85, art) for b, z0, art in reihe[:N]]
    stehend = []
    if N > len(sitzend):
        blockiert = unary_union([q for _, q, z0, *_x in koerper if z0 < 1.70])
        frei = fp.buffer(-0.08, join_style="mitre").difference(blockiert.buffer(0.05)).difference(sperre)
        frei = frei.difference(unary_union([b for b, *_x in sitzend]).buffer(0.05))
        stehend = [(b, GAP, 1.70, "stehend") for b in v1._streuen(frei, N - len(sitzend), (0.45, 0.28), 0.02, rng)]
    personen = sitzend + stehend
    ids = material_ids()
    plc = v1.PLC()
    buch = Buch()
    wandbuch = []
    ring = list(fp.exterior.coords)[:-1]
    # Boden
    plc.facet([(x, y, 0.0) for x, y in ring], ids[MAT["boden"]])
    am_boden = unary_union([q for _, q, z0, *_x in koerper if z0 <= GAP + 0.004]
                           + [b for b, z0, *_x in personen if z0 <= GAP + 0.004])
    buch.add("Boden", MAT["boden"], fp.area - am_boden.area)
    buch.add("Boden", MAT["boden"], am_boden.area, verdeckt=True)
    # Decke, ggf. mit Absorberfeld
    if cfg.get("decke"):
        felder, d_rand = deckenflaeche(fp, cfg["decke"])
        for f in felder:
            plc.facet([(x, y, H) for x, y in list(f.exterior.coords)[:-1][::-1]], ids[MAT["decke_abs"]])
            buch.add("Decke Absorber", MAT["decke_abs"], f.area)
        rest = fp.difference(unary_union(felder))
        for t in shapely.constrained_delaunay_triangles(rest).geoms:
            plc.facet([(x, y, H) for x, y in list(orient(t, 1.0).exterior.coords)[:-1][::-1]], ids[MAT["decke"]])
        buch.add("Decke", MAT["decke"], rest.area)
    else:
        plc.facet([(x, y, H) for x, y in ring[::-1]], ids[MAT["decke"]])
        buch.add("Decke", MAT["decke"], fp.area)
    # Körper
    alle = [(q, z0, z1) for _, q, z0, z1, *_x in koerper] + [(b, z0, z1) for b, z0, z1, _ in personen]
    vol_einbau = vol_pers = 0.0
    for i, (g, q, z0, z1, oben, sonst) in enumerate(koerper):
        nachbarn = [n for j, n in enumerate(alle) if j != i]
        auflage = [(n[0], n[2]) for n in nachbarn]
        koerper_bauen(plc, ids, buch, wandbuch, g, q, z0, z1, oben, sonst, fp, nachbarn, auflage)
        vol_einbau += q.area * (z1 - z0)
    for k, (b, z0, z1, art) in enumerate(personen):
        i = len(koerper) + k
        nachbarn = [n for j, n in enumerate(alle) if j != i]
        koerper_bauen(plc, ids, buch, wandbuch, "Personen", orient(b, 1.0), z0, z1, MAT["person"], MAT["person"], fp,
                      nachbarn, [(n[0], n[2]) for n in nachbarn])
        vol_pers += b.area * (z1 - z0)
    # Wände, abzüglich der von Körpern verdeckten Teile
    for (p, q, za, zb), m in waende:
        plc.facet([(*p, za), (*q, za), (*q, zb), (*p, zb)], ids[m])
        s = math.dist(p, q) * (zb - za)
        seg = LineString([p, q])
        v = 0.0
        for (a, b), z0, z1, laenge in wandbuch:
            if seg.distance(LineString([a, b])) < TOL + 0.002:
                v += laenge * max(0.0, min(zb, z1) - max(za, z0))
        v = min(v, s)
        name = "Wand Vorhang" if m == MAT["vorhang"] else "Wand"
        buch.add(name, m, s - v)
        buch.add(name, m, v, verdeckt=True)
    arten = defaultdict(int)
    for *_x, art in personen:
        arten[art.split()[0]] += 1
    info = {
        "variante": var, "konfiguration": cfg,
        "personen": N, "sitzend": len(sitzend), "stehend": len(stehend), "personen_je_art": dict(arten),
        "sitzplaetze": {"bank": sum(1 for s in sitze if s[2].startswith("Bank")),
                        "stuhl": sum(1 for s in sitze if s[2] == "Stuhl"),
                        "hocker": sum(1 for s in sitze if s[2] == "Hocker")},
        "moebel": zahl,
        "grundflaeche_m2": round(fp.area, 2), "V_brutto_m3": round(fp.area * H, 1),
        "V_netto_m3": round(fp.area * H - vol_einbau, 1),
        "V_luft_m3": round(fp.area * H - vol_einbau - vol_pers, 1),
        "flaechen_m2": {k: round(v, 3) for k, v in sorted(buch.sichtbar.items()) if v > 1e-4},
        "flaechen_verdeckt_m2": {k: round(v, 3) for k, v in sorted(buch.verdeckt.items()) if v > 1e-4},
    }
    if cfg.get("decke"):
        info["decke_absorber"] = {"material": MAT["decke_abs"], "flaeche_m2": round(sum(f.area for f in felder), 2),
                                  "randabstand_m": d_rand}
    geo = {"fp": fp, "koerper": koerper, "personen": personen, "sitze": sitze,
           "decke": felder if cfg.get("decke") else []}
    return plc, geo, info


# --- Schritte ---------------------------------------------------------------------------------
def flaechenbilanz_zeilen(info):
    """[(Bezeichnung, Material, S, α[6], S·α[6])]; Flächen nach Material gruppiert."""
    zeilen = []
    for k, S in info["flaechen_m2"].items():
        name, mat = k.rsplit(" (", 1)
        mat = mat.rstrip(")")
        a = MATERIALS[mat]["absorption"]
        zeilen.append((name, mat, S, a, [S * x for x in a]))
    return zeilen


def modell(a):
    V, G = lies_obj()
    OUT.mkdir(parents=True, exist_ok=True)
    alle, bilanz = {}, ["variante;flaeche;material;S_m2;" + ";".join(f"a{f.split()[0]}" for f in BANDS) + ";"
                        + ";".join(f"SA{f.split()[0]}" for f in BANDS)]
    for var in (a.varianten or VARIANTEN):
        t0 = time.time()
        plc, geo, info = variante_modell(var, V, G)
        d = WS / "_netze" / var
        meld = lauf.vernetzen_plc(plc.P, plc.F, plc.holes, d)
        vol = float(meld.split("Volumen")[1])
        info["netz"], info["V_netz_m3"] = meld, round(vol, 2)
        if abs(vol - info["V_luft_m3"]) > 0.5:
            sys.exit(f"{var}: Netzvolumen {vol:.2f} m³ ≠ Luftvolumen {info['V_luft_m3']} m³ (Loch falsch?)")
        alle[var] = info
        for name, mat, S, al, sa in flaechenbilanz_zeilen(info):
            bilanz.append(";".join([var, name, mat, f"{S:.3f}"] + [f"{x:.2f}" for x in al] + [f"{x:.3f}" for x in sa]))
        print(f"{var:5s} Personen {info['sitzend']}+{info['stehend']}  V_luft {info['V_luft_m3']} m³  {meld}  "
              f"{time.time() - t0:.0f} s", flush=True)
        if var in ("A0", "A3", "B50", "BM40"):
            zeichne_modell(geo, var, info)
    alt = OUT / "modell.json"
    if a.varianten and alt.exists():   # Teilmenge neu: übrige Varianten behalten
        alt = json.loads(alt.read_text(encoding="utf-8"))
        alt.update(alle)
        alle = alt
    alle["_materialien"] = {n: {"id": i, "alpha": MATERIALS[n]["absorption"], "s": MATERIALS[n]["scattering"],
                                "quelle": QUELLEN.get(n, "")} for n, i in material_ids().items()}
    alle["_annahmen"] = ANNAHMEN
    (OUT / "modell.json").write_text(json.dumps(alle, indent=1, ensure_ascii=False), encoding="utf-8")
    if not a.varianten:
        (OUT / "flaechenbilanz.csv").write_text("\n".join(bilanz) + "\n", encoding="utf-8")


ANNAHMEN = [
    "Vorhang: Filz 1 cm, glatt, 10 cm vor dem Glas (Nutzer, 18.12.2026); 4 × 2 m mittig vor dem Glasfeld "
    "x 6,33–10,87 m, Unterkante 0,90 m (Lage ANNAHME).",
    "Decke: höchstens 45 m² für Absorber frei (Nutzer, 18.12.2026). Absorberfeld mittig, Randstreifen frei (ANNAHME).",
    "Deckenabsorber: DIN 18041 G.1 Z. 37 als Fläche in Deckenebene, Abhängung 200 mm im α enthalten (ANNAHME bis "
    "Produktdaten).",
    "Möbel: 10 Tische, 12 Stühle, 17 Hocker nach Zählung im Plan; Lage ANNAHME (Plan nicht im Repo), Standardmaße "
    "ANNAHME, Gestelle weggelassen.",
    "Bänke: Kissen nur auf der Sitz-Oberseite; Sitzflächen aus der DWG (ANNAHME ohne Detailmaße).",
    "Barhocker: wie Stühle (Holz, Sitz Kunstlederpolster) bis zur Prüfung vor Ort (ANNAHME).",
    "Personen: Quadermodell (stehend 0,45 × 0,28 × 1,70 m, sitzend 0,42 × 0,30 × 0,85 m); erst Sitzplätze in "
    "zufälliger Reihenfolge, dann stehend. Personenzahlen sind Rechenannahmen.",
    "Streugrade: Tabellenwerte (keine Anhebung für Putz, da Möbel jetzt im Modell); Empfindlichkeit mit der "
    "Anhebung aus v1 (Putz s = 0,10–0,30) in A0s und A2s.",
]


def zeichne_modell(geo, var, info):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    farben = {"PODEST_BUEHNE": "#f2a93b", "TRESEN_KORPUS": "#e3d84a", "TRESEN_PLATTE": "#c2a12a",
              "RUECKBUFFET": "#a8a83a", "BANK": "#8b5a2b", "HOCHBANK": "#6b4423", "FENSTERBANK": "#999999",
              "ABLAGE": "#4aa3c4", "REGAL": "#9555b8", "LAMELLEN": "#5a3a1a", "TISCH": "#d4b483",
              "STUHL": "#2e8b57", "HOCKER": "#1d5c8a"}
    fp = geo["fp"]
    fig, ax = plt.subplots(figsize=(10, 7.5))
    ax.fill(*fp.exterior.xy, color="#efe6d6", zorder=0)
    for f in geo["decke"]:
        ax.fill(*f.exterior.xy, facecolor="none", edgecolor="#7a4fbf", hatch="///", lw=0.8, zorder=1)
    ax.plot(*fp.exterior.xy, color="k", lw=1.2, zorder=5)
    for g, q, z0, z1, oben, _ in sorted(geo["koerper"], key=lambda t: t[3]):
        ax.fill(*q.exterior.xy, color=farben[g], alpha=0.9, lw=0.3, ec="k", zorder=2 + z1)
        if oben == MAT["polster"] and g in ("BANK", "HOCHBANK"):
            ax.fill(*q.exterior.xy, facecolor="#c0392b", alpha=0.55, lw=0, zorder=2 + z1)
    for b, z0, z1, art in geo["personen"]:
        ax.fill(*b.exterior.xy, color="#444444", alpha=0.85, zorder=9)
    if info["konfiguration"].get("vorhang"):
        ax.plot(VORHANG["x"], [-0.06, -0.06], color="#c0392b", lw=4, zorder=6)
    hand = [Patch(color=c, label=g) for g, c in farben.items()]
    hand += [Patch(color="#c0392b", alpha=0.55, label="Kissen (polster_kunstleder)"),
             Patch(color="#444444", label="Personen")]
    if geo["decke"]:
        hand.append(Patch(facecolor="none", edgecolor="#7a4fbf", hatch="///",
                          label=f"Deckenabsorber {info['decke_absorber']['flaeche_m2']:.0f} m²"))
    if info["konfiguration"].get("vorhang"):
        hand.append(Patch(color="#c0392b", label="Filzvorhang 4 × 2 m"))
    ax.legend(handles=hand, fontsize=7, loc="upper right")
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.set_title(f"Rechenmodell v2, Variante {var}: {info['personen']} Personen (Rechenannahme), "
                 f"Möbellage Annahme (Draufsicht)", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / f"modell_{var}.png", dpi=150)
    plt.close(fig)


def positionen(_a):
    """Wie v1: 50 Quellen (1,5 m), 24 Empfänger (1,2 m), Farthest-Point im freien Grundriss (Wand 0,5 m,
    Körper bis 1,6 m + 0,3 m); die ersten 10 Quellen der Folge sind die gleichmäßig verteilte Teilmenge für
    die 10-Quellen-Varianten. Je Variante aus Personen (+0,15 m) auf den nächsten freien Punkt."""
    V, G = lies_obj()
    _, geo, _ = variante_modell("A0", V, G)
    fp = geo["fp"]
    # Körper bis über 1,0 m (Tresen, Ablagen, Lehnen, Lamellen) + 0,3 m; Tische, Stühle, Hocker und Sitzflächen
    # liegen unter den Punkten (1,2/1,5 m). Alle Sitzplätze + 0,15 m bleiben frei, damit das Raster in allen
    # Varianten gleich bleibt (Personen sitzen dort).
    blockiert = unary_union([q for _, q, z0, z1, *_x in geo["koerper"] if z0 < 1.6 and z1 > 1.0])
    sitze = unary_union([b for b, *_x in geo["sitze"]])
    frei = fp.buffer(-0.5, join_style="mitre").difference(blockiert.buffer(0.3)).difference(sitze.buffer(0.15))
    rng = random.Random(20261218)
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
    # 10er-Teilmenge zuerst (gleichmäßig), dann auf 50 auffüllen
    q10 = fps(10)
    q = np.vstack([q10, fps(N_QUELLEN_MAX - 10, weg=q10)])
    e = fps(N_EMPF, weg=q)
    res = {"_info": "Quellen auf %.1f m, Empfänger auf %.1f m, Farthest-Point im freien Grundriss: Grundriss − 0,5 m "
                    "Wandabstand − (Körper höher als 1,0 m + 0,3 m) − (Sitzplätze + 0,15 m), zulässig %.1f von %.1f m². Quellen 1–10 sind "
                    "unter sich gleichmäßig verteilt (Teilmenge für die 10-Quellen-Varianten). Je Variante werden "
                    "Punkte in Personen (+ 0,15 m) auf den nächsten freien Punkt verschoben."
                    % (Z_QUELLE, Z_EMPF, frei.area, fp.area), "varianten": {}}
    for var in VARIANTEN:
        _, g, _ = variante_modell(var, V, G)
        gb = unary_union([b for b, *_x in g["personen"]]) if g["personen"] else Polygon()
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
        res["varianten"][var] = out
        print(var, "verschoben:", out["verschoben"], "max", out["verschiebung_max_m"], "m", flush=True)
    res["messung"] = messpositionen(q, e, fp)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "positionen.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    zeichne_positionen(geo, frei, q, e, res["messung"])
    print(res["_info"])


def messpositionen(q, e, fp, n_q=2, n_e=6):
    """Kontrollmessung Nachhallzeit (DIN EN ISO 3382-2, Genauigkeitsstufe Standard: ≥ 2 Quell-, ≥ 6 Mikrofon-
    positionen bzw. ≥ 6 Kombinationen): Teilmenge des Simulationsrasters. Quellen weit auseinander, Mikrofone
    gleichmäßig und ≥ 2 m von den gewählten Quellen (d_min-Bereich der Rechnung), ≥ 2 m untereinander, wo möglich."""
    qi = [0]
    d = np.hypot(*(q[:10] - q[0]).T)
    qi.append(int(np.argmax(d)))
    ok = [j for j in range(len(e)) if min(np.hypot(*(e[j] - q[i])) for i in qi) >= 2.0]
    ei = [ok[0]]
    while len(ei) < n_e:
        rest = [j for j in ok if j not in ei]
        ei.append(max(rest, key=lambda j: min(np.hypot(*(e[j] - e[k])) for k in ei)))
    return {"_info": "Teilmenge des Rasters für die Messung im möblierten, leeren Raum ohne Vorhang (ISO 3382-2). "
                     "Quellhöhe 1,5 m, Mikrofonhöhe 1,2 m wie in der Rechnung. Vergleich je Oktave mit Lauf A0 an "
                     "denselben Paaren (Quelle qNN, Empfänger ENN).",
            "quellen": {f"q{i + 1:02d}": [round(float(q[i][0]), 2), round(float(q[i][1]), 2), Z_QUELLE] for i in qi},
            "empfaenger": {f"E{j + 1:02d}": [round(float(e[j][0]), 2), round(float(e[j][1]), 2), Z_EMPF] for j in ei}}


def zeichne_positionen(geo, frei, q, e, mess):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fp = geo["fp"]
    fig, ax = plt.subplots(figsize=(10, 7.5))
    ax.fill(*fp.exterior.xy, color="#eeeeee", zorder=0)
    for p in getattr(frei, "geoms", [frei]):
        if p.geom_type == "Polygon":
            ax.fill(*p.exterior.xy, color="#d8ecd8", zorder=1)
    for g, k, z0, z1, *_x in geo["koerper"]:
        if z0 < 1.6 and z1 > 1.0:
            ax.fill(*k.exterior.xy, color="#777777", alpha=0.7, zorder=2)
    ax.plot(*fp.exterior.xy, color="k", lw=1, zorder=3)
    ax.scatter(q[10:, 0], q[10:, 1], marker="*", s=50, c="#f4a3a3", label="Quellen 11–50 (1,5 m)", zorder=4)
    ax.scatter(q[:10, 0], q[:10, 1], marker="*", s=80, c="#d62728", label="Quellen 1–10 (alle Varianten)", zorder=4)
    ax.scatter(e[:, 0], e[:, 1], marker="o", s=28, c="#1f77b4", label="24 Empfänger (1,2 m)", zorder=4)
    for i, (x, y) in enumerate(q[:10], 1):
        ax.annotate(f"q{i:02d}", (x, y), fontsize=6, xytext=(3, 3), textcoords="offset points", zorder=6)
    mq, me = np.array(list(mess["quellen"].values())), np.array(list(mess["empfaenger"].values()))
    ax.scatter(mq[:, 0], mq[:, 1], s=260, facecolors="none", edgecolors="k", lw=1.5, zorder=5,
               label="Messung: Quellpositionen")
    ax.scatter(me[:, 0], me[:, 1], s=160, facecolors="none", edgecolors="#ff7f0e", lw=1.8, zorder=5,
               label="Messung: Mikrofonpositionen")
    for n, (x, y, _) in list(mess["quellen"].items()) + list(mess["empfaenger"].items()):
        ax.annotate(n, (x, y), fontsize=7, xytext=(5, -10), textcoords="offset points", zorder=6, weight="bold")
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.legend(loc="upper right", fontsize=7)
    ax.set_title("Modell v2: Quell- und Empfängerraster, Messpositionen (Teilmenge) · grün = zulässig", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "positionen.png", dpi=150)
    plt.close(fig)


# --- Läufe ------------------------------------------------------------------------------------
def _archiv(name, k):
    return ARCHIV / name / f"q{k:02d}.json.gz"


def _lauf_ordner(var, k, einstellung=None):
    return (WS / "stichprobe" / f"{var}_{einstellung}" if einstellung else WS / var) / f"q{k:02d}"


def _netz(var):
    netz = WS / "_netze" / var
    return netz if (netz / "tetramesh.mbin").exists() else NETZE / var


def _anlegen(d, var, k, pos, mats, zeitschritt, teilchen):
    pv = pos["varianten"][var]
    emp = [(f"E{j:02d}", p) for j, p in enumerate(pv["empfaenger"], 1)]
    d.mkdir(parents=True, exist_ok=True)
    for f in ("mesh.cbin", "tetramesh.mbin"):
        if (d / f).exists():
            (d / f).unlink()
        try:
            os.link(_netz(var) / f, d / f)
        except OSError:
            shutil.copyfile(_netz(var) / f, d / f)
    lauf.config_schreiben(d, material_spektren(var), pv["quellen"][k - 1], emp, seed=k, teilchen=teilchen, dauer=DAUER,
                          zeitschritt=zeitschritt)
    (d / "parameter.json").write_text(json.dumps({"zeitschritt": zeitschritt, "teilchen": teilchen, "dauer": DAUER}))


def vorbereiten(a):
    pos = json.loads((OUT / "positionen.json").read_text(encoding="utf-8"))
    mats = material_spektren()
    n = 0
    if a.stichprobe:
        for var in STICHPROBE["varianten"]:
            for name, (dt, teil) in STICHPROBE["einstellungen"].items():
                for k in range(1, STICHPROBE["quellen"] + 1):
                    d = _lauf_ordner(var, k, name)
                    if (d / "config.xml").exists():
                        continue
                    _anlegen(d, var, k, pos, mats, dt, teil)
                    n += 1
    for var in (a.varianten or ([] if a.stichprobe else VARIANTEN)):
        for k in range(1, N_QUELLEN[var] + 1):
            d = _lauf_ordner(var, k)
            if (d / "config.xml").exists() or _archiv(var, k).exists():
                continue
            _anlegen(d, var, k, pos, mats, a.zeitschritt, a.teilchen)
            n += 1
    print("vorbereitet:", n, "neu", flush=True)


def _rechne(d):
    t0 = time.time()
    ok = lauf.rechnen(d)
    if ok:
        rec = lauf.empfaenger_lesen(d)
        rec["_dt"] = json.loads((d / "parameter.json").read_text())["zeitschritt"]
        rec["_parameter"] = json.loads((d / "parameter.json").read_text())
        (d / "empfaenger.json").write_text(json.dumps(rec))
        for sub in ("Punctual receivers", "Surface receiver", "Intensity animation"):
            shutil.rmtree(d / sub, ignore_errors=True)
    return d, ok, time.time() - t0


def rechnen(a):
    offen = []
    for muster in a.muster:
        offen += [c.parent for c in WS.glob(muster + "/config.xml") if not (c.parent / "empfaenger.json").exists()]
    offen = [d for d in dict.fromkeys(offen) if d.parent.parent != WS or not _archiv(d.parent.name, int(d.name[1:])).exists()]
    # Stichprobe zuerst, dann reihum über die Varianten (Quellen 1–10 zuerst)
    offen.sort(key=lambda d: (d.parent.parent.name != "stichprobe", d.name, d.parent.name))
    print(len(offen), "Läufe offen", flush=True)
    with ThreadPoolExecutor(a.parallel) as ex:
        for i, (d, ok, s) in enumerate(ex.map(_rechne, offen), 1):
            print(f"{i}/{len(offen)} {d.parent.name}/{d.name} {s:.0f} s ok={ok}", flush=True)


FEIN_S, GROB_S = 0.3, 0.01   # Archiv: erste 0,3 s im Rechenzeitschritt, danach auf 10 ms zusammengefasst


def kompakt(rec):
    """empfaenger.json -> Archivform: je Band die ersten FEIN_S im Zeitschritt dt, den Rest als Summen über GROB_S.
    C50/C80/D50 (Fenster bis 80 ms ab Beginn < 0,1 s) bleiben exakt; T30/EDT ändern sich nur im Rahmen von 10 ms."""
    dt = rec["_dt"]
    nf, k = int(round(FEIN_S / dt)), max(1, int(round(GROB_S / dt)))
    out = {"_dt": dt, "_fein_s": FEIN_S, "_grob_s": GROB_S, "_parameter": rec.get("_parameter")}
    for name, bands in rec.items():
        if name.startswith("_"):
            continue
        out[name] = {}
        for b, e in bands.items():
            e = np.asarray(e, float)
            rest = e[nf:]
            rest = np.pad(rest, (0, (-len(rest)) % k)).reshape(-1, k).sum(1)
            out[name][b] = {"fein": [float(f"{x:.5g}") for x in e[:nf]], "grob": [float(f"{x:.5g}") for x in rest]}
    return out


def expandieren(rec):
    """Archivform -> Energie je Zeitschritt dt (Summen der groben Abschnitte gleich verteilt)."""
    if "_fein_s" not in rec:
        return rec
    dt = rec["_dt"]
    k = max(1, int(round(rec["_grob_s"] / dt)))
    out = {"_dt": dt, "_parameter": rec.get("_parameter")}
    for name, bands in rec.items():
        if name.startswith("_"):
            continue
        out[name] = {b: list(np.concatenate([np.asarray(v["fein"], float), np.repeat(np.asarray(v["grob"], float) / k, k)]))
                     for b, v in bands.items()}
    return out


def sichern(_a):
    n = 0
    for f in sorted(WS.glob("*/q*/empfaenger.json")) + sorted(WS.glob("stichprobe/*/q*/empfaenger.json")):
        var = f.parent.parent.name
        if f.parent.parent.parent.name == "stichprobe":
            g = ARCHIV / "stichprobe" / var / f"{f.parent.name}.json.gz"
        else:
            g = _archiv(var, int(f.parent.name[1:]))
        if g.exists():
            continue
        g.parent.mkdir(parents=True, exist_ok=True)
        with open(g, "wb") as roh, gzip.GzipFile(fileobj=roh, mode="wb", compresslevel=9, mtime=0) as gz:
            gz.write(json.dumps(kompakt(json.loads(f.read_text()))).encode())
        n += 1
    for var in VARIANTEN:
        netz = WS / "_netze" / var
        if (netz / "tetramesh.mbin").exists():
            (NETZE / var).mkdir(parents=True, exist_ok=True)
            for datei in ("mesh.cbin", "tetramesh.mbin"):
                shutil.copyfile(netz / datei, NETZE / var / datei)
    fertig = {v: len(list((ARCHIV / v).glob("q*.json.gz"))) for v in VARIANTEN}
    print("gesichert:", n, "neu;", fertig, flush=True)


def _ergebnis(var, k, einstellung=None):
    f = _lauf_ordner(var, k, einstellung) / "empfaenger.json"
    if f.exists():
        return json.loads(f.read_text())
    g = (ARCHIV / "stichprobe" / f"{var}_{einstellung}" / f"q{k:02d}.json.gz") if einstellung else _archiv(var, k)
    if g.exists():
        with gzip.open(g, "rt") as fh:
            return expandieren(json.load(fh))
    return None


def _paare(var, quellen, pos, einstellung=None):
    """[{q, e, r, band, EDT, T30, C50, C80, D50, L}] mit Fenster ab Direktschall (ISO 3382-1, −20 dB-Regel)."""
    Q, E = np.array(pos["varianten"][var]["quellen"]), np.array(pos["varianten"][var]["empfaenger"])
    roh = []
    for k in quellen:
        rec = _ergebnis(var, k, einstellung)
        if rec is None:
            continue
        dt = rec.pop("_dt", 0.01)
        rec.pop("_parameter", None)
        for name, bands in rec.items():
            j = int(name[1:]) - 1
            r = float(np.linalg.norm(Q[k - 1] - E[j]))
            for b in BANDS:
                kw = kennwerte(bands[b], dt, beginn_db=20)
                if kw:
                    roh.append({"q": k, "e": j + 1, "r": round(r, 2), "band": b,
                                **{p: round(float(v), 4) for p, v in kw.items()}})
    return roh


def _statistik(werte):
    v = np.array(werte, float)
    v = v[np.isfinite(v)]
    if len(v) < 2:
        return None
    return {"mittel": round(float(v.mean()), 3), "std": round(float(v.std(ddof=1)), 3),
            "median": round(float(np.median(v)), 3), "q10": round(float(np.quantile(v, .1)), 3),
            "q90": round(float(np.quantile(v, .9)), 3), "n": int(len(v))}


def stichprobe(_a):
    """Vergleich der Einstellungen an denselben Paaren (6 Quellen × 24 Empfänger) gegen die Abnahmeschwellen."""
    pos = json.loads((OUT / "positionen.json").read_text(encoding="utf-8"))
    info = json.loads((OUT / "modell.json").read_text(encoding="utf-8"))
    schwelle = {"T30": 0.02, "EDT": 0.02, "C50": 0.5, "C80": 0.5, "D50": 2.0}
    res = {"_info": "Stichprobe Rechenparameter: Mittel über die Paare r ≥ d_min je Band; Abweichung gegen die "
                    "Grundeinstellung dt10_n250k. Schwellen (etwa halbe Unterschiedsschwelle ISO 3382-1): T30/EDT "
                    "0,02 s, C50/C80 0,5 dB, D50 2 Prozentpunkte.", "schwellen": schwelle,
           "empfaenger_radius_m": 0.31, "quellen": STICHPROBE["quellen"], "empfaenger": N_EMPF}
    ks = range(1, STICHPROBE["quellen"] + 1)
    for var in STICHPROBE["varianten"]:
        V = info[var]["V_netz_m3"]
        sets = {name: _paare(var, ks, pos, name) for name in STICHPROBE["einstellungen"]}
        basis = sets["dt10_n250k"]
        t_est = np.nanmedian([x["T30"] for x in basis if x["band"] == "1000 Hz"])
        dmin = 2 * math.sqrt(V / (C * t_est))
        res[var] = {"d_min_m": round(dmin, 2)}
        for name, roh in sets.items():
            if not roh:
                continue
            res[var][name] = {b: {p: _statistik([x[p] for x in roh if x["band"] == b and x["r"] >= dmin])["mittel"]
                                  for p in schwelle} for b in BANDS}
        for name in sets:
            if name == "dt10_n250k" or name not in res[var]:
                continue
            dif = {b: {p: round(res[var][name][b][p] - res[var]["dt10_n250k"][b][p], 3) for p in schwelle}
                   for b in BANDS}
            res[var][f"diff_{name}"] = dif
            res[var][f"ok_{name}"] = all(abs(dif[b][p]) <= schwelle[p] for b in BANDS for p in schwelle)
    (OUT / "stichprobe.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    for var in STICHPROBE["varianten"]:
        for k, v in res[var].items():
            if k.startswith("diff_"):
                print(var, k, "ok" if res[var]["ok_" + k[5:]] else "ÜBER SCHWELLE")
                for b in BANDS:
                    print("   ", b, v[b])


def auswerten(_a):
    pos = json.loads((OUT / "positionen.json").read_text(encoding="utf-8"))
    info = json.loads((OUT / "modell.json").read_text(encoding="utf-8"))
    ergebnis = {"_info": {"quellen": N_QUELLEN, "empfaenger": N_EMPF,
                          "fenster": "C50/C80/D50 ab Beginn nach ISO 3382-1 (erster Zeitschritt ≤ 20 dB unter Maximum)",
                          "gespraech": "Paare 0,8–1,5 m getrennt, unter d_min"}}
    paare_roh, zeilen = {}, ["variante;band_hz;kennwert;mittel;median;q10;q90;std;n"]
    for var in VARIANTEN:
        if var not in info:
            continue
        roh = _paare(var, range(1, N_QUELLEN[var] + 1), pos)
        if not roh:
            continue
        V = info[var]["V_netz_m3"]
        t_est = np.nanmedian([x["T30"] for x in roh if x["band"] == "1000 Hz"])
        dmin = 2 * math.sqrt(V / (C * t_est))
        gueltig = [x for x in roh if x["r"] >= dmin]
        nah = [x for x in roh if 0.8 <= x["r"] <= 1.5]
        stat, stat_nah = {}, {}
        for b in BANDS:
            stat[b] = {p: _statistik([x[p] for x in gueltig if x["band"] == b])
                       for p in ("EDT", "T30", "C50", "C80", "D50")}
            stat_nah[b] = {p: _statistik([x[p] for x in nah if x["band"] == b]) for p in ("C50", "C80", "D50")}
            for kw, x in stat[b].items():
                if x:
                    zeilen.append(";".join(str(v) for v in (var, b.split()[0], kw, x["mittel"], x["median"],
                                                            x["q10"], x["q90"], x["std"], x["n"])))
        ergebnis[var] = {"V_m3": V, "personen": info[var]["personen"], "d_min_m": round(dmin, 2),
                         "laeufe": len({x["q"] for x in roh}), "paare": len(gueltig) // len(BANDS),
                         "paare_verworfen": (len(roh) - len(gueltig)) // len(BANDS),
                         "gespraechspaare": len(nah) // len(BANDS), "kennwerte": stat, "gespraech_0p8_1p5m": stat_nah}
        paare_roh[var] = roh
        k = stat["1000 Hz"]
        print(f"{var:5s} {ergebnis[var]['laeufe']:2d} Läufe d_min {dmin:.2f} m {ergebnis[var]['paare']} Paare | "
              f"T30 {k['T30']['mittel']:.2f} s EDT {k['EDT']['mittel']:.2f} C50 {k['C50']['median']:.1f} dB "
              f"D50 {k['D50']['median']:.0f} %", flush=True)
    (OUT / "mittelwerte.json").write_text(json.dumps(ergebnis, indent=1, ensure_ascii=False), encoding="utf-8")
    # Vorhersage für die Kontrollmessung: A0 an den Messpaaren (Quellen × Mikrofone aus positionen.json)
    if "A0" in paare_roh and "messung" in pos:
        mq = [int(k[1:]) for k in pos["messung"]["quellen"]]
        me = [int(k[1:]) for k in pos["messung"]["empfaenger"]]
        z = ["band_hz;kennwert;mittel;min;max;n_paare"]
        for b in BANDS:
            for kw in ("T30", "EDT"):
                w = [x[kw] for x in paare_roh["A0"] if x["band"] == b and x["q"] in mq and x["e"] in me]
                z.append(f"{b.split()[0]};{kw};{np.mean(w):.3f};{np.min(w):.3f};{np.max(w):.3f};{len(w)}")
        (OUT / "messung_vorhersage_A0.csv").write_text("\n".join(z) + "\n", encoding="utf-8")
    (OUT / "spektrum.csv").write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    np.savez_compressed(OUT / "paare.npz", **{v: np.array([[x["q"], x["e"], x["r"], BANDS.index(x["band"]),
                                                             x["EDT"], x["T30"], x["C50"], x["C80"], x["D50"], x["L"]]
                                                            for x in roh], np.float32)
                                              for v, roh in paare_roh.items()},
                        spalten=np.array(["q", "e", "r", "band", "EDT", "T30", "C50", "C80", "D50", "L"]))


def abweichung_v1(_a):
    """Erklärung der Abweichung ΣS·α gegen A(T30) in v1: v1-Geometrie und -Materialien (Szenario leer) mit der
    Flächenbuchhaltung von v2 in sichtbare und verdeckte Flächen geteilt."""
    V, G = lies_obj()
    fp, waende = v1.huelle(V, G, False)
    gesetzt = einbauten_platzieren(fp, bauteile(V, G))
    buch, wandbuch = Buch(), []
    ids = defaultdict(lambda: 0)
    plc = v1.PLC()
    alle = [(q, z0, z1) for _, q, z0, z1 in gesetzt]
    for i, (g, q, z0, z1) in enumerate(gesetzt):
        m = v1.EINBAUTEN[g][1]
        nachbarn = [n for j, n in enumerate(alle) if j != i]
        koerper_bauen(plc, ids, buch, wandbuch, g, q, z0, z1, m, m, fp, nachbarn, [(n[0], n[2]) for n in nachbarn])
    am_boden = unary_union([q for _, q, z0, _ in gesetzt if z0 <= GAP + 0.004])
    buch.add("Boden", "holz_parkett", fp.area - am_boden.area)
    buch.add("Boden", "holz_parkett", am_boden.area, verdeckt=True)
    buch.add("Decke", "putz", fp.area)
    for (p, q, za, zb), m in waende:
        s = math.dist(p, q) * (zb - za)
        seg = LineString([p, q])
        v = min(s, sum(laenge * max(0.0, min(zb, z1) - max(za, z0)) for (a, b), z0, z1, laenge in wandbuch
                       if seg.distance(LineString([a, b])) < TOL + 0.002))
        buch.add("Wand", m, s - v)
        buch.add("Wand", m, v, verdeckt=True)

    def summe(fl):
        tot = [0.0] * 6
        for k, S in fl.items():
            a = MATERIALS[k.rsplit(" (", 1)[1].rstrip(")")]["absorption"]
            tot = [t + S * x for t, x in zip(tot, a)]
        return tot
    info = json.loads((v1.OUT / "modell.json").read_text(encoding="utf-8"))["leer"]
    t30 = {}
    for zeile in (v1.OUT / "spektrum.csv").read_text(encoding="utf-8").splitlines()[1:]:
        w = zeile.split(";")
        if w[0] == "leer" and w[2] == "T30":
            t30[int(w[1])] = float(w[3])
    import raumakustik_bewertung as rb
    A = [rb.sabine_A(info["V_luft_m3"], t30[f]) - 4 * rb.luft_m(f) * info["V_luft_m3"] for f in rb.BANDS]
    sicht, verd = summe(buch.sichtbar), summe(buch.verdeckt)
    polster_v = sum(S for k, S in buch.verdeckt.items() if "sitzbank_gepolstert" in k)
    polster_s = sum(S for k, S in buch.sichtbar.items() if "sitzbank_gepolstert" in k)
    res = {"_info": "v1 (isimpa/paerchen_dwg, leer): ΣS·α aller Flächen = sichtbar + verdeckt (an Wand, Boden oder "
                    "Nachbarkörper, nur durch den 1-cm-Spalt erreichbar). A_wand = 0,163 V/T30 − 4mV.",
           "baender_hz": list(rb.BANDS), "sum_S_alpha_alle": [round(a + b, 2) for a, b in zip(sicht, verd)],
           "sum_S_alpha_sichtbar": [round(x, 2) for x in sicht], "sum_S_alpha_verdeckt": [round(x, 2) for x in verd],
           "A_wand_aus_T30": [round(x, 2) for x in A],
           "anteil_alle": [round(a / (s + v), 2) for a, s, v in zip(A, sicht, verd)],
           "anteil_sichtbar": [round(a / s, 2) for a, s in zip(A, sicht)],
           "sitzbank_gepolstert_m2": {"sichtbar": round(polster_s, 1), "verdeckt": round(polster_v, 1)}}
    (OUT / "abweichung_v1.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    for k, v in res.items():
        print(k, v)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("modell")
    p.add_argument("--varianten", nargs="*")
    sp.add_parser("positionen")
    p = sp.add_parser("vorbereiten")
    p.add_argument("--varianten", nargs="*")
    p.add_argument("--stichprobe", action="store_true")
    p.add_argument("--teilchen", type=int, default=250000)
    p.add_argument("--zeitschritt", type=float, default=0.01)
    p = sp.add_parser("rechnen")
    p.add_argument("--parallel", type=int, default=os.cpu_count())
    p.add_argument("--muster", nargs="*", default=["[!_]*/q*", "stichprobe/*/q*"])
    sp.add_parser("sichern")
    sp.add_parser("stichprobe")
    sp.add_parser("auswerten")
    sp.add_parser("abweichung_v1")
    a = ap.parse_args()
    {"modell": modell, "positionen": positionen, "vorbereiten": vorbereiten, "rechnen": rechnen, "sichern": sichern,
     "stichprobe": stichprobe, "auswerten": auswerten, "abweichung_v1": abweichung_v1}[a.cmd](a)


if __name__ == "__main__":
    main()
