#!/usr/bin/env python3
"""Raum-JSON (Typ "grundriss") -> wasserdichte 3DS-Szene für I-Simpa.

Die Raumhülle (Boden, Decke, Wände) ist ein geschlossenes Prisma über dem
Grundriss. Einbauten werden als eigene geschlossene Körper erzeugt, die um
GAP von Boden, Wänden und voneinander abgerückt sind. So entstehen keine sich
berührenden oder überlappenden Flächen, und TetGen (I-Simpas Vernetzer) kann
das Volumen ohne Reparatur vernetzen. Der Spalt (Standard 2 cm) ist akustisch
vernachlässigbar.

Mit --personen DICHTE werden stehende Gäste als einzelne Körper (Quader
0,45 x 0,28 x 1,70 m, Material "person_stehend") zufällig auf der freien
Bodenfläche verteilt, mit Abstand zu Wänden, Einbauten, Quelle und Empfängern.
Das bildet Abschattung und Absorption durch Menschen deutlich besser ab als ein
absorbierender Bodenbelag.

Jede Flächengruppe der 3DS-Datei ist eine Materialgruppe; die Zuordnung
Gruppe -> Material aus materials.json steht in <out>.groups.json.

    python tools/isimpa_geometrie.py rooms/paerchen_gastraum.json isimpa/paerchen/gastraum.3ds
    python tools/isimpa_geometrie.py ... --check      # zusätzlich mit tetgen.exe testen
"""
import argparse
import colorsys
import json
import os
import struct
import subprocess
import sys
import tempfile
from collections import OrderedDict
from pathlib import Path

import shapely
from shapely.geometry import Polygon, MultiPolygon
from shapely.geometry.polygon import orient

TETGEN = r"C:\Program Files\I-SIMPA\tetgen.exe"


def near_line(p, q, line, tol):
    (x0, y0), (x1, y1) = line
    dx, dy = x1 - x0, y1 - y0
    n = (dx * dx + dy * dy) ** 0.5
    nx, ny = -dy / n, dx / n
    return all(abs((v[0] - x0) * nx + (v[1] - y0) * ny) <= tol for v in (p, q))


class Mesh:
    def __init__(self):
        self.V, self.idx, self.T = [], {}, []  # T: (gruppe, (i, j, k))

    def v(self, p):
        key = tuple(round(c, 5) for c in p)
        if key not in self.idx:
            self.idx[key] = len(self.V)
            self.V.append(key)
        return self.idx[key]

    def tri(self, group, a, b, c):
        t = (self.v(a), self.v(b), self.v(c))
        if len(set(t)) == 3:
            self.T.append((group, t))

    def cap(self, group, poly, z, up):
        """Horizontale Fläche; Normale nach oben (up) oder unten."""
        for t in shapely.constrained_delaunay_triangles(poly).geoms:
            (x0, y0), (x1, y1), (x2, y2) = list(t.exterior.coords)[:3]
            ccw = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0) > 0
            if ccw != up:
                (x1, y1), (x2, y2) = (x2, y2), (x1, y1)
            self.tri(group, (x0, y0, z), (x1, y1, z), (x2, y2, z))

    def wall(self, group, p, q, z0, z1, normal_left):
        a, b, c, d = (*p, z0), (*q, z0), (*q, z1), (*p, z1)
        if normal_left:
            self.tri(group, a, c, b); self.tri(group, a, d, c)
        else:
            self.tri(group, a, b, c); self.tri(group, a, c, d)


def rings(poly):
    poly = orient(poly, 1.0)  # außen CCW, Löcher CW
    for ring in [poly.exterior, *poly.interiors]:
        c = list(ring.coords)
        yield from zip(c[:-1], c[1:])


def _on_segment(pt, line, tol):
    """Parameter (m) der Projektion von pt auf line, falls pt innerhalb tol auf der Strecke liegt."""
    (x0, y0), (x1, y1) = line
    dx, dy = x1 - x0, y1 - y0
    n = (dx * dx + dy * dy) ** 0.5
    t = ((pt[0] - x0) * dx + (pt[1] - y0) * dy) / n
    d = abs((pt[0] - x0) * dy - (pt[1] - y0) * dx) / n
    return t if d <= tol and -tol <= t <= n + tol else None


def _insert_panel_vertices(coords, panels):
    """Teilt Grundriss-Kanten an den Enden der Wandfelder, damit Boden, Decke und Wand an
    derselben Stelle einen Punkt haben (sonst T-Stöße, die TetGen nicht vernetzt)."""
    pts = [tuple(c) for c in coords]
    for pan in panels:
        for e in pan["line"]:
            n = len(pts)
            for i in range(n):
                a, b = pts[i], pts[(i + 1) % n]
                t = _on_segment(e, (a, b), pan.get("tolerance", 0.1))
                L = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
                if t is not None and 0.05 < t < L - 0.05:
                    x, y = a[0] + (b[0] - a[0]) * t / L, a[1] + (b[1] - a[1]) * t / L
                    # 2 mm in den Raum versetzen: ein exakt kollinearer Punkt wird von der
                    # Boden-/Deckentriangulierung übergangen und hinterlässt offene Kanten.
                    nx, ny = -(b[1] - a[1]) / L * 0.002, (b[0] - a[0]) / L * 0.002
                    poly = Polygon(pts)
                    if not poly.contains(shapely.geometry.Point(x + nx, y + ny)):
                        nx, ny = -nx, -ny
                    pts.insert(i + 1, (x + nx, y + ny))
                    break
    return pts


def build(room, gap, panels=()):
    """panels: Wandfelder [{name, material, line: [[x,y],[x,y]], z: [z0, z1]}], z. B. ein Vorhang
    vor einem Teil der Fassade. Kanten, die ganz im Feld liegen, werden zwischen z0 und z1 mit
    dem Feldmaterial belegt, darunter/darüber bleibt das Wandmaterial."""
    H = float(room["height"])
    coords = _insert_panel_vertices(room["footprint"], panels) if panels else room["footprint"]
    fp = orient(Polygon(coords), 1.0)
    if not fp.is_valid:
        sys.exit("Grundriss ungültig")
    mats = room["materials"]
    groups = OrderedDict()  # 3DS-Gruppe -> Material
    m = Mesh()

    def grp(name, material):
        name = name.upper()[:10]
        if groups.setdefault(name, material) != material:
            sys.exit(f"Gruppe {name} mit zwei Materialien")
        return name

    # Raumhülle: Normalen zeigen in den Raum
    levels = sorted({0.0, H} | {min(H, max(0.0, float(z))) for pn in panels for z in pn["z"]})
    m.cap(grp("BODEN", mats["boden"]), fp, 0.0, up=True)
    m.cap(grp("DECKE", mats["decke"]), fp, H, up=False)
    for p, q in rings(fp):
        g = grp("WAENDE", mats["waende"])
        for rule in room.get("wall_rules", []):
            if near_line(p, q, rule["near_line"], rule.get("tolerance", 0.1)):
                g = grp(rule["name"], rule["material"])
                break
        pan = next((pn for pn in panels
                    if _on_segment(p, pn["line"], pn.get("tolerance", 0.1)) is not None
                    and _on_segment(q, pn["line"], pn.get("tolerance", 0.1)) is not None), None)
        # Alle Wände an denselben Höhen teilen, sonst T-Stöße an den senkrechten Nähten
        for za, zb in zip(levels[:-1], levels[1:]):
            gg = g
            if pan is not None and pan["z"][0] - 1e-6 <= za and zb <= pan["z"][1] + 1e-6:
                gg = grp(pan["name"], pan["material"])
            m.wall(gg, p, q, za, zb, normal_left=True)

    # Einbauten: schrumpfen, gegen Hülle und bereits gesetzte Einbauten freistellen
    inner = fp.buffer(-gap, join_style="mitre")
    placed = []
    seats = []  # (Polygon, Sitzhöhe) der Bänke für sitzende Gäste
    report = []
    for ob in room.get("obstacles", []):
        poly = Polygon(ob["footprint"]).buffer(0)
        poly = poly.intersection(inner).buffer(-gap / 2, join_style="mitre")
        for other in placed:
            poly = poly.difference(other.buffer(gap, join_style="mitre"))
        poly = poly.buffer(0).simplify(0.005)
        parts = [g for g in (poly.geoms if isinstance(poly, MultiPolygon) else [poly])
                 if g.area > 0.01]
        h = float(ob["height"])
        g = grp(ob.get("group", ob["name"]), ob["material"])
        for part in parts:
            part = orient(part, 1.0)
            m.cap(g, part, gap, up=False)      # Unterseite (schwebt GAP über dem Boden)
            m.cap(g, part, h, up=True)         # Oberseite
            for p, q in rings(part):
                m.wall(g, p, q, gap, h, normal_left=False)
            placed.append(part)
            if ob["material"] == "sitzbank_gepolstert":
                seats.append((part, h))
        report.append((ob["name"], round(sum(p.area for p in parts), 2), len(parts)))
    return m, groups, report, placed, seats


def _scatter(region, n_target, size, gap, rng, others):
    """Bis zu n_target gedrehte Rechtecke (size = Breite, Tiefe) überlappungsfrei in region."""
    from shapely.geometry import box
    from shapely import affinity
    w, d = size
    minx, miny, maxx, maxy = region.bounds
    out, tries = [], 0
    while len(out) < n_target and tries < 300000:
        tries += 1
        c = (rng.uniform(minx, maxx), rng.uniform(miny, maxy))
        body = affinity.rotate(box(c[0] - w / 2, c[1] - d / 2, c[0] + w / 2, c[1] + d / 2),
                               rng.uniform(0, 180), origin=c)
        if region.contains(body) and all(body.distance(o) >= gap for o in out + others):
            out.append(body)
    return out


def place_people(m, groups, room, placed, seats, density, seated, seed, gap,
                 stand=(0.45, 0.28, 1.70), sit=(0.42, 0.30, 0.85),
                 wall_clear=0.08, furn_clear=0.05, keep_clear=0.45):
    """Gäste als einzelne Körper, Material "person_stehend".

    Stehend: Quader 0,45 x 0,28 x 1,70 m auf der freien Bodenfläche (Grundriss minus
    Wand-/Möbelabstand minus keep_clear um Quelle und Empfänger), density P/m².
    Sitzend: Oberkörper-Quader 0,42 x 0,30 x 0,85 m auf den Sitzbänken; seated ist
    der Belegungsgrad (1 = ein Gast je 0,6 m Banklänge, etwa 3 P/m² Sitzfläche).
    """
    import random
    from shapely.geometry import Point
    from shapely.ops import unary_union

    rng = random.Random(seed)
    fp = orient(Polygon(room["room"]["footprint"]), 1.0)
    free = fp.buffer(-wall_clear, join_style="mitre")
    if placed:
        free = free.difference(unary_union(placed).buffer(furn_clear))
    for x, y, _ in [room["source"]["position"]] + [r["position"] for r in room.get("receivers", [])]:
        free = free.difference(Point(x, y).buffer(keep_clear))
    n_stand = int(round(density * free.area))
    standing = _scatter(free, n_stand, stand[:2], gap, rng, [])

    sitting = []  # (Polygon, z0)
    n_sit_target = 0
    if seated > 0:
        for poly, h in seats:
            top = poly.buffer(-0.01)
            n = int(round(seated * top.area * 3.3))
            n_sit_target += n
            sitting += [(b, h) for b in _scatter(top, n, sit[:2], gap, rng, [])]

    g = "PERSONEN"
    groups[g] = "person_stehend"
    for body, z0, z1 in ([(b, gap, stand[2]) for b in standing]
                         + [(b, h + gap, h + sit[2]) for b, h in sitting]):
        body = orient(body, 1.0)
        m.cap(g, body, z0, up=False)
        m.cap(g, body, z1, up=True)
        for p, q in rings(body):
            m.wall(g, p, q, z0, z1, normal_left=False)
    return {"stehend": len(standing), "stehend_ziel": n_stand, "freie_flaeche_m2": round(free.area, 1),
            "sitzend": len(sitting), "sitzend_ziel": n_sit_target}


def write_3ds(m, groups, path):
    def ch(cid, payload, subs=b""):
        return struct.pack("<HI", cid, 6 + len(payload) + len(subs)) + payload + subs

    def cstr(s):
        return s.encode("ascii") + b"\0"

    mats, objs = b"", b""
    for k, name in enumerate(groups):
        r, g, b = [int(255 * c) for c in colorsys.hsv_to_rgb(k / len(groups), 0.6, 0.9)]
        mats += ch(0xAFFF, b"", ch(0xA000, cstr(name)) + ch(0xA020, b"", ch(0x0011, bytes([r, g, b]))))
        loc, vl, tris = {}, [], []
        for gname, t in m.T:
            if gname != name:
                continue
            q = []
            for i in t:
                if i not in loc:
                    loc[i] = len(vl); vl.append(m.V[i])
                q.append(loc[i])
            tris.append(q)
        assert len(vl) < 65535 and len(tris) < 65535
        vb = struct.pack("<H", len(vl)) + b"".join(struct.pack("<3f", *v) for v in vl)
        fb = struct.pack("<H", len(tris)) + b"".join(struct.pack("<4H", *t, 0) for t in tris)
        mg = ch(0x4130, cstr(name) + struct.pack("<H", len(tris))
                + b"".join(struct.pack("<H", i) for i in range(len(tris))))
        objs += ch(0x4000, cstr(name), ch(0x4100, b"", ch(0x4110, vb) + ch(0x4120, fb, mg)))
    data = ch(0x4D4D, b"", ch(0x0002, struct.pack("<I", 3))
              + ch(0x3D3D, b"", ch(0x3D3E, struct.pack("<I", 3)) + mats + objs))
    Path(path).write_bytes(data)


def check_tetgen(m):
    """Geschlossenheit prüfen und mit tetgen.exe vernetzen; Luftvolumen zurückgeben."""
    from collections import Counter
    E = Counter()
    for _, t in m.T:
        for i in range(3):
            E[frozenset((t[i], t[(i + 1) % 3]))] += 1
    bad = sum(1 for c in E.values() if c != 2)
    print(f"Kanten: {len(E)}, nicht-mannigfaltig/offen: {bad}")
    with tempfile.TemporaryDirectory() as w:
        L = [f"{len(m.V)} 3 0 0"] + [f"{i + 1} {x} {y} {z}" for i, (x, y, z) in enumerate(m.V)]
        L += [f"{len(m.T)} 0"]
        for _, (a, b, c) in m.T:
            L += ["1", f"3 {a + 1} {b + 1} {c + 1}"]
        L += ["0", "0"]
        p = os.path.join(w, "m.poly")
        Path(p).write_text("\n".join(L) + "\n")
        r = subprocess.run([TETGEN, "-d", p], capture_output=True, text=True, cwd=w)
        inter = [ln for ln in r.stdout.splitlines() if "intersect" in ln.lower()]
        print("tetgen -d:", "keine Selbstüberschneidung" if not inter else inter[:5])
        r = subprocess.run([TETGEN, "-pq1.414AY", p], capture_output=True, text=True, cwd=w)
        lines = [ln.strip() for ln in r.stdout.splitlines() if "Mesh tetrahedra" in ln or "rror" in ln]
        print("tetgen -pq1.414AY:", lines or r.stdout[-500:])
        return bad == 0 and not inter and any("Mesh tetrahedra" in ln for ln in lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("room_json")
    ap.add_argument("out_3ds")
    ap.add_argument("--gap", type=float, default=0.02, help="Luftspalt der Einbauten [m]")
    ap.add_argument("--personen", type=float, default=0.0, metavar="DICHTE",
                    help="stehende Gäste je m² freier Bodenfläche (0 = leer)")
    ap.add_argument("--sitzend", type=float, default=0.0, metavar="BELEGUNG",
                    help="Belegung der Sitzbänke, 0..1 (1 = ein Gast je 0,6 m Bank)")
    ap.add_argument("--seed", type=int, default=1, help="Zufallsstart für die Verteilung der Gäste")
    ap.add_argument("--variante", action="append", default=[], metavar="NAME",
                    help="Wandfelder aus room.wall_panels mit dieser Variante einbauen (z. B. vorhang)")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    full = json.loads(Path(a.room_json).read_text(encoding="utf-8"))
    room = full["room"]
    panels = [pn for pn in room.get("wall_panels", []) if pn.get("variante") in a.variante]
    if a.variante and not panels:
        sys.exit("Keine wall_panels für Variante %s" % a.variante)
    m, groups, report, placed, seats = build(room, a.gap, panels)
    for pn in panels:
        print(f"  Wandfeld {pn['name']}: {pn['material']} auf {pn['line']} z = {pn['z']}")
    for name, area, n in report:
        print(f"  Einbau {name:20s} {area:6.2f} m² Grundfläche, {n} Teil(e)")
    if a.personen > 0 or a.sitzend > 0:
        r = place_people(m, groups, full, placed, seats, a.personen, a.sitzend, a.seed, a.gap)
        print(f"  Gäste stehend: {r['stehend']} von {r['stehend_ziel']} auf {r['freie_flaeche_m2']} m² "
              f"freier Fläche, sitzend: {r['sitzend']} von {r['sitzend_ziel']}")
        if r["stehend"] < r["stehend_ziel"] or r["sitzend"] < r["sitzend_ziel"]:
            print("  WARNUNG: nicht alle Gäste passten")
    write_3ds(m, groups, a.out_3ds)
    Path(a.out_3ds).with_suffix(".groups.json").write_text(
        json.dumps(groups, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{a.out_3ds}: {len(groups)} Gruppen, {len(m.V)} Punkte, {len(m.T)} Dreiecke")
    print("Gruppen:", dict(groups))
    if a.check and not check_tetgen(m):
        sys.exit("TetGen-Prüfung fehlgeschlagen")


if __name__ == "__main__":
    main()
