#!/usr/bin/env python3
"""Raum-JSON (Typ "grundriss") -> wasserdichte 3DS-Szene für I-Simpa.

Die Raumhülle (Boden, Decke, Wände) ist ein geschlossenes Prisma über dem
Grundriss. Einbauten werden als eigene geschlossene Körper erzeugt, die um
GAP von Boden, Wänden und voneinander abgerückt sind. So entstehen keine sich
berührenden oder überlappenden Flächen, und TetGen (I-Simpas Vernetzer) kann
das Volumen ohne Reparatur vernetzen. Der Spalt (Standard 2 cm) ist akustisch
vernachlässigbar.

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


def build(room, gap):
    H = float(room["height"])
    fp = orient(Polygon(room["footprint"]), 1.0)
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
    m.cap(grp("BODEN", mats["boden"]), fp, 0.0, up=True)
    m.cap(grp("DECKE", mats["decke"]), fp, H, up=False)
    for p, q in rings(fp):
        g = grp("WAENDE", mats["waende"])
        for rule in room.get("wall_rules", []):
            if near_line(p, q, rule["near_line"], rule.get("tolerance", 0.1)):
                g = grp(rule["name"], rule["material"])
                break
        m.wall(g, p, q, 0.0, H, normal_left=True)

    # Einbauten: schrumpfen, gegen Hülle und bereits gesetzte Einbauten freistellen
    inner = fp.buffer(-gap, join_style="mitre")
    placed = []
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
        report.append((ob["name"], round(sum(p.area for p in parts), 2), len(parts)))
    return m, groups, report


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
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    room = json.loads(Path(a.room_json).read_text(encoding="utf-8"))["room"]
    m, groups, report = build(room, a.gap)
    for name, area, n in report:
        print(f"  Einbau {name:20s} {area:6.2f} m² Grundfläche, {n} Teil(e)")
    write_3ds(m, groups, a.out_3ds)
    Path(a.out_3ds).with_suffix(".groups.json").write_text(
        json.dumps(groups, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{a.out_3ds}: {len(groups)} Gruppen, {len(m.V)} Punkte, {len(m.T)} Dreiecke")
    print("Gruppen:", dict(groups))
    if a.check and not check_tetgen(m):
        sys.exit("TetGen-Prüfung fehlgeschlagen")


if __name__ == "__main__":
    main()
