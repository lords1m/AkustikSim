#!/usr/bin/env python3
"""3D-Modell des Gastraums aus der Vectorworks-DWG -> Flächenmodell für Raumakustik-Software.

Speziell für "251116_PAR.dwg" (Pärchen, Zionskirchstraße 40). Die DWG enthält das
Modell als ACIS-Volumenkörper (3DSOLID), die Akustikprogramme wie CadnaR, ODEON,
CATT oder EASE nicht importieren. Dieses Skript

  1. liest die Volumenkörper direkt aus dem Datenabschnitt der DWG,
  2. reduziert sie auf ein Höhenmodell über dem Grundriss (Boden-Körper = Raumkontur;
     alles, was bis zur Decke reicht, wird zur Wand; Einbauten werden Blöcke),
  3. schreibt ein geschlossenes, nach innen orientiertes Flächenmodell mit einem
     Layer je Oberfläche/Material:

       <name>_3dface.dxf     3DFACE-Netz (Dreiecke/Vierecke), Einheit Meter
       <name>_extrusion.dxf  dieselbe Geometrie als geschlossene 2D-Polylinien mit
                             Erhebung + Objekthöhe (Raum + Einbauten als Prismen)
       <name>_ease5.dwg      für EASE 5: geschlossene, ebene 3D-Polylinien (keine Dreiecke),
                             Eckpunkte von der Raumseite aus im Uhrzeigersinn
       <name>_cadnar.ifc     für CadnaR: IFC4, ein Bauteil je Layer, ohne Boden/Decke
                             (die stellt der CadnaR-Grundraum), dazu _cadnar_einstellungen.txt
       <name>.obj / .mtl     zur Sichtkontrolle in beliebigen 3D-Viewern
       <name>_flaechen.csv   Flächen je Layer, Volumen
       <name>_*.png          Kontrollbilder

Aufruf:
    python tools/modell_aus_dwg.py 251116_PAR.dwg modelle/paerchen_gastraum
"""

from __future__ import annotations

import csv
import math
import re
import struct
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import ezdwg
import ezdwg.raw
import ezdxf
import numpy as np
import shapely
from ezdxf.acis import api as acis
from ezdxf.math import OCS
from shapely.geometry import LineString, MultiLineString, Point, Polygon
from shapely.ops import polygonize, split, unary_union
from shapely.strtree import STRtree

NAME = "paerchen_gastraum"
GRID = 0.002          # Koordinatenraster [m]
FASSADE_VERSATZ = 0.0045  # s. build(): Bodenkante an der Fassade begradigen [m]
TRESEN_HOEHE = 1.11   # Korpus wird bis Unterkante Tresenplatte geschlossen
PODEST_HOEHE = 0.40    # Bühnenpodest laut Bauherr (DWG: 0,32 m); Vorstufe und Bank darauf anteilig
GLAS_OBERKANTE = 2.90  # Glasfront 2,70 m hoch ab Fensterbank (0,20 m), darüber Sturz (Angabe Bauherr)

# --- Zuordnung der Volumenkörper (Handle) zu Akustik-Layern ---------------------------
LAYER_BY_DWG_LAYER = {
    "Gebäude-Wände": "WAND",
    "Ausbau-Wand-Podest": "WAND_BUEHNE",
    "Ausbau-Tresen-Variante02-Korpus": "TRESEN_KORPUS",
    "Ausbau-Tresen-Variante02-Korpus_Rückbuffett": "RUECKBUFFET",
    "Ausbau-Tresen-Variante02-Brett 4": "TRESEN_PLATTE",
    "Ausbau-Tresen-Variante02-Hocker": "ABLAGE",
}
PODEST_LAYER_BY_HANDLE = [  # DWG-Layer "Ausbau-Podest" enthält verschiedene Bauteile
    ((55986, 55986), "BANK"),
    ((55987, 55988), "PODEST_BUEHNE"),
    ((55996, 55996), "WINDFANG"),
    ((55997, 55999), "FENSTERBANK"),
    ((56000, 56034), "BANK"),
    ((56038, 56063), "LAMELLEN"),
    ((56069, 56071), "BANK"),
    ((56072, 56079), "LAMELLEN"),
    ((56081, 56081), "ABLAGE"),
    ((56084, 56085), "HOCHBANK"),
    ((56086, 56086), "ABLAGE"),
    ((56091, 56097), "REGAL"),
]
COLORS = {  # AutoCAD-Farbindex, RGB für OBJ/Bilder
    "BODEN": (30, (0.72, 0.55, 0.35)), "DECKE": (254, (0.92, 0.92, 0.92)),
    "WAND": (8, (0.75, 0.75, 0.72)), "FASSADE_GLAS": (4, (0.45, 0.80, 0.95)),
    "OEFFNUNG": (6, (0.85, 0.35, 0.85)), "WAND_BUEHNE": (1, (0.80, 0.25, 0.20)),
    "PODEST_BUEHNE": (40, (0.95, 0.65, 0.20)), "BANK": (3, (0.25, 0.65, 0.30)),
    "HOCHBANK": (96, (0.10, 0.45, 0.25)), "LAMELLEN": (32, (0.55, 0.35, 0.15)),
    "WINDFANG": (5, (0.25, 0.35, 0.85)), "FENSTERBANK": (9, (0.60, 0.60, 0.60)),
    "TRESEN_KORPUS": (2, (0.90, 0.85, 0.25)), "TRESEN_PLATTE": (42, (0.75, 0.60, 0.10)),
    "RUECKBUFFET": (52, (0.65, 0.65, 0.20)), "ABLAGE": (140, (0.30, 0.65, 0.75)),
    "REGAL": (200, (0.60, 0.35, 0.75)),
}


# ======================================================================================
# 1. DWG lesen
# ======================================================================================
def read_solids(dwg: str):
    """ACIS-Körper aus dem Abschnitt AcDb:AcDsPrototype_1b -> {handle: [Flächen-Schleifen]}."""
    idx = next(i for i, s in enumerate(ezdwg.raw.list_section_locators(dwg))
               if s[0] == "AcDb:AcDsPrototype_1b")
    blob = bytes(ezdwg.raw.read_section_bytes(dwg, idx))
    starts = [m.start() for m in re.finditer(rb"ASM BinaryFile", blob)]
    recs = re.finditer(rb"(?s)....\x14\x00\x00\x00\x01\x00\x00\x00(.{8})", blob[:starts[0]])
    handles = [struct.unpack("<Q", m.group(1))[0] for m in recs]
    assert len(handles) == len(starts), "Handle-Tabelle passt nicht zu den ACIS-Körpern"

    solids = {}
    for handle, s in zip(handles, starts):
        n = struct.unpack_from("<I", blob, s - 4)[0]
        faces = []
        for body in acis.load(blob[s:s + n]):
            m = None if body.transform.is_none else body.transform.matrix
            lump = body.lump
            while not lump.is_none:
                shell = lump.shell
                while not shell.is_none:
                    face = shell.face
                    while not face.is_none:
                        loops, loop = [], face.loop
                        while not loop.is_none:
                            pts, first, ce = [], loop.coedge, loop.coedge
                            while not ce.is_none:
                                v = ce.edge.end_vertex if ce.sense else ce.edge.start_vertex
                                p = v.point.location if m is None else m.transform(v.point.location)
                                pts.append((p.x, p.y, p.z))
                                ce = ce.next_coedge
                                if ce is first or len(pts) > 10000:
                                    break
                            if len(pts) >= 3:
                                loops.append(np.array(pts))
                            loop = loop.next_loop
                        if loops:
                            faces.append(loops)
                        face = face.next_face
                    shell = shell.next_shell
                lump = lump.next_lump
        solids[handle] = faces
    return solids


def projected_polys(faces, zstep=0.01):
    """Nicht senkrechte Flächen -> [(Grundriss-Polygon, z_max)]. Geneigte Flächen (Sitz,
    Lehne) werden so zu waagerechten Stufen auf ihrer Oberkante. faces: Schleifen-Listen (Nx3)."""
    out = []
    for loops in faces:
        rings = sorted((Polygon(lp[:, :2]).buffer(0) for lp in loops), key=lambda p: -p.area)
        poly = rings[0]
        for r in rings[1:]:
            poly = poly.difference(r)
        if poly.area > 1e-4:
            z = max(lp[:, 2].max() for lp in loops)
            out.append((poly, round(float(z) / zstep) * zstep))
    return out


def collect_items(dwg: str):
    """-> (items [(Polygon, z_top, Layer)], platten [(Polygon, z0, z1, Layer)], Bodenpolygon)."""
    doc = ezdwg.read(dwg)
    dwg_layer = {l.handle: l.name for l in doc.layers}
    solids = read_solids(dwg)
    items, plates, floor, brett = [], [], None, []

    for e in doc.modelspace().query("3DSOLID"):
        lay, faces = dwg_layer[e.dxf["layer_handle"]], solids[e.handle]
        allz = np.concatenate([lp[:, 2] for loops in faces for lp in loops])
        zmin, zmax = float(allz.min()), float(allz.max())
        hp = projected_polys(faces)
        if lay == "Boden":
            floor = max((p for p, z in hp if abs(z - zmax) < 1e-3), key=lambda p: p.area)
            continue
        if lay == "Ausbau-Podest":
            layer = next(n for (a, b), n in PODEST_LAYER_BY_HANDLE if a <= e.handle <= b)
        else:
            layer = LAYER_BY_DWG_LAYER[lay]
        if layer == "TRESEN_PLATTE":           # Einzelflächen der Platte, s. u.
            brett += [p for p, _ in hp]
            continue
        if zmin > 1.0 and zmax - zmin <= 0.05:  # frei auskragende Platte (Regal, Ablage)
            plates.append((unary_union([p for p, _ in hp]), zmin, zmax, layer))
            continue
        for p, z in hp:
            if z > zmin + 0.005:
                if layer == "TRESEN_KORPUS":
                    z = TRESEN_HOEHE
                items.append((p, z, layer))

    # Tresenplatte: Umriss aus den Körpern, Höhe aus dem 3DFACE-Netz der Platte
    zs = [p[2] for e in doc.modelspace().query("3DFACE")
          if dwg_layer[e.dxf["layer_handle"]].startswith("Ausbau-Tresen-Variante02-Brett")
          for p in e.dxf["points"]]
    plates.append((unary_union(brett), min(zs), max(zs), "TRESEN_PLATTE"))

    # 3DFACE-Netz auf dem Podest-Layer (Bankelement Eingang) und Bank-Blöcke an der Bühne
    mesh = [np.array(e.dxf["points"], float)[:3] for e in doc.modelspace().query("3DFACE")
            if dwg_layer[e.dxf["layer_handle"]] == "Ausbau-Podest"]
    with tempfile.TemporaryDirectory() as tmp:
        dxf = str(Path(tmp) / "tmp.dxf")
        doc.export_dxf(dxf)
        block = [np.array([f.dxf.vtx0, f.dxf.vtx1, f.dxf.vtx2, f.dxf.vtx3], float)
                 for f in ezdxf.readfile(dxf).blocks["bank_2"] if f.dxftype() == "3DFACE"]
    for e in doc.modelspace().query("INSERT"):
        if e.dxf["name"] != "bank_2":
            continue
        ocs, ins = OCS(e.dxf["extrusion"]), np.array(e.dxf["insert"])
        for f in block:
            mesh.append(np.array([tuple(ocs.to_wcs(tuple(p + ins))) for p in f]))
    tops = defaultdict(list)
    zmin = min(f[:, 2].min() for f in mesh)
    for p, z in projected_polys([[f] for f in mesh]):
        if z > zmin + 0.005:
            tops[round(z, 3)].append(p.buffer(0.001))
    items += [(unary_union(ps).buffer(-0.001), z, "BANK") for z, ps in tops.items()]

    # Podest auf PODEST_HOEHE anheben: Stufen im Verhältnis, Aufbauten darauf um die Differenz
    z_dwg = max(z for _, z, l in items if l == "PODEST_BUEHNE")
    podest = unary_union([p for p, _, l in items if l == "PODEST_BUEHNE"]).buffer(0.01)
    lifted = []
    for p, z, l in items:
        if l in ("PODEST_BUEHNE", "BANK") and p.representative_point().within(podest):
            z = z * PODEST_HOEHE / z_dwg if z <= z_dwg + 1e-3 else z + PODEST_HOEHE - z_dwg
        lifted.append((p, z, l))
    return lifted, plates, floor


# ======================================================================================
# 2. Höhenmodell über dem Grundriss
# ======================================================================================
def snap(g):
    return shapely.set_precision(g, GRID)


def polys_of(g):
    if g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon" and p.area > 0]


def partition(floor, items, height):
    """Zerlegt den Boden in Regionen gleichen Aufbaus. -> [(Polygon, stack)],
    stack = aufsteigende Liste (z_top, Layer); leer = freier Boden."""
    items = [(snap(p.intersection(floor)), z, l) for p, z, l in items]
    items = [(p, z, l) for p, z, l in items if not p.is_empty and p.area > 1e-5]
    lines = [floor.boundary] + [p.boundary for p, _, _ in items]
    noded = shapely.union_all(lines, grid_size=GRID)     # Verschneiden auf festem Raster
    cells = [c for c in polygonize(noded) if c.representative_point().within(floor)]
    assert abs(sum(c.area for c in cells) - floor.area) < 0.01, "Grundriss nicht vollständig zerlegt"
    tree = STRtree([p for p, _, _ in items])

    def stack_at(pt):
        st = sorted({(min(round(items[i][1], 3), height), items[i][2])
                     for i in tree.query(pt, predicate="within")})
        out = []
        for z, l in st:
            if out and (out[-1][1] == l or z - out[-1][0] < 0.004):
                out[-1] = (z, l)
            else:
                out.append((z, l))
            if z >= height:
                break
        return tuple(out)

    keys = [stack_at(c.representative_point()) for c in cells]
    # Splitterflächen dem Nachbarn mit der längsten gemeinsamen Kante zuschlagen
    ctree = STRtree(cells)
    for i in sorted(range(len(cells)), key=lambda i: cells[i].area):
        c = cells[i]
        if c.area > 5e-4 and 2 * c.area / c.length > 0.004:
            continue
        best = max((j for j in ctree.query(c.buffer(GRID)) if j != i),
                   key=lambda j: c.boundary.intersection(cells[j].boundary).length, default=None)
        if best is not None:
            keys[i] = keys[best]
    groups = defaultdict(list)
    for c, k in zip(cells, keys):
        groups[k].append(c)
    regions = []
    for k, cs in groups.items():
        regions += [(p, k) for p in polys_of(unary_union(cs))]
    return regions


def top_of(stack):
    return stack[-1] if stack else (0.0, "BODEN")


# ======================================================================================
# 3. Flächenmodell
# ======================================================================================
def build(dwg: str):
    items, plates, floor = collect_items(dwg)
    # Die Bodenkante an der Fassade läuft 0-4 mm vor den Wand-/Fensterbankkörpern;
    # den Boden dort gerade abschneiden, damit kein Keil vor der Fassade stehen bleibt.
    x0, y0, x1, y1 = floor.bounds
    y_fassade = y0 + FASSADE_VERSATZ
    floor = snap(floor.intersection(shapely.box(x0, y_fassade, x1, y1)))
    height = round(max(z for _, z, l in items if l == "WAND"), 3)
    wall_fp = unary_union([p for p, z, l in items if l == "WAND"])

    regions = partition(floor, items, height)
    # aufliegende Plattenteile (z. B. Tresenplatte über dem Korpus) ins Höhenmodell übernehmen
    free_plates = []
    for poly, z0, z1, layer in plates:
        support = unary_union([p for p, st in regions if z0 - 0.25 <= top_of(st)[0] <= z1])
        blocked = unary_union([p for p, st in regions if top_of(st)[0] >= z0 - 0.25])
        sup = poly.intersection(support)
        if sup.area > 1e-4:
            items.append((sup, z1, layer))
        free_plates.append((poly.difference(blocked), z0, z1, layer))
    # schmale Luftspalte (< 3 cm, z. B. zwischen Bodenkante und Wandkörper) schließen
    air = unary_union([p for p, st in partition(floor, items, height) if top_of(st)[0] < height])
    opened = air.buffer(-0.015, join_style="mitre").buffer(0.015, join_style="mitre")
    lamellen = unary_union([p for p, _, l in items if l == "LAMELLEN"]).buffer(0.02)
    items += [(p, height, "WAND") for p in polys_of(air.difference(opened))
              if p.area > 1e-5 and not p.intersects(lamellen)]   # Fugen der Lamellen bleiben offen
    regions = partition(floor, items, height)

    # Gastraum = größte zusammenhängende Fläche unterhalb der Decke
    air = unary_union([p for p, st in regions if top_of(st)[0] < height])
    room = max(polys_of(air), key=lambda p: p.area)
    in_room = [top_of(st)[0] < height and p.representative_point().within(room) for p, st in regions]
    rtree = STRtree([p for p, _ in regions])

    def lookup(pt):
        for i in rtree.query(pt, predicate="within"):
            return int(i)
        return None

    faces = []   # (Layer, Außenring Nx3, [Lochringe]) – Normale zeigt in den Raum
    areas = defaultdict(float)

    def add_h(poly, z, layer, up=True):
        for p in polys_of(poly):
            p = shapely.geometry.polygon.orient(p, 1.0 if up else -1.0)
            ring = lambda r: np.array([(x, y, z) for x, y in r.coords[:-1]])
            faces.append((layer, ring(p.exterior), [ring(r) for r in p.interiors]))
            areas[layer] += p.area

    # waagerechte Flächen: Boden/Oberseiten und Decke
    for (p, st), ok in zip(regions, in_room):
        if ok:
            add_h(p, *top_of(st))
    add_h(room, height, "DECKE", up=False)

    # senkrechte Flächen entlang aller Regionsgrenzen
    def side(i):
        """-> (Höhe, stack) der Nachbarfläche; außerhalb/Wand: Höhe = Raumhöhe."""
        if i is not None and in_room[i]:
            return top_of(regions[i][1])[0], regions[i][1]
        if i is not None and top_of(regions[i][1])[0] >= height:
            return height, regions[i][1]
        return height, None

    def outer_layer(mid):
        if abs(mid.y - y_fassade) < 0.03:
            return "FASSADE_GLAS"
        return "WAND" if mid.distance(wall_fp) < 0.30 else "OEFFNUNG"

    noded = unary_union([p.boundary for (p, _), ok in zip(regions, in_room) if ok])
    groups = defaultdict(list)
    for line in getattr(noded, "geoms", [noded]):
        c = np.array(line.coords)
        for a, b in zip(c[:-1], c[1:]):
            d = b - a
            if np.hypot(*d) < 1e-9:
                continue
            n = np.array([-d[1], d[0]]) / np.hypot(*d) * 2e-5
            mid = (a + b) / 2
            il, ir = lookup(Point(mid + n)), lookup(Point(mid - n))
            (hl, sl), (hr, sr) = side(il), side(ir)
            if abs(hl - hr) < 1e-6:
                continue
            if hl > hr:                      # niedrige Seite nach links drehen
                a, b, hl, hr, sl, sr, il, ir = b, a, hr, hl, sr, sl, ir, il
            stack = sr if sr is not None else ((height, outer_layer(Point(mid))),)
            if stack[-1][1] == "FASSADE_GLAS":       # Glas nur bis Oberkante, darüber Sturz
                stack = ((GLAS_OBERKANTE, "FASSADE_GLAS"), (height, "WAND"))
            prev = hl
            for z, lay in stack:
                z = min(z, hr)
                if z <= prev + 1e-6:
                    continue
                groups[(il, lay, round(prev, 3), round(z, 3))].append((tuple(a), tuple(b)))
                prev = z
    for (_, lay, z0, z1), segs in groups.items():
        merged = shapely.line_merge(MultiLineString(segs), directed=True)
        for line in getattr(merged, "geoms", [merged]):
            c = np.array(line.simplify(0.0005).coords)
            for a, b in zip(c[:-1], c[1:]):
                faces.append((lay, np.array([(*b, z0), (*a, z0), (*a, z1), (*b, z1)]), []))
                areas[lay] += np.hypot(*(b - a)) * (z1 - z0)

    # frei auskragende Platten (Ober-, Unterseite, Kanten)
    plate_vol, plate_out = 0.0, []
    for poly, z0, z1, layer in free_plates:
        for p in polys_of(snap(poly.intersection(room))):
            if p.area < 1e-3:
                continue
            p = shapely.geometry.polygon.orient(p.simplify(0.001), 1.0)
            add_h(p, z1, layer, up=True)
            add_h(p, z0, layer, up=False)
            for r in [p.exterior, *p.interiors]:
                c = np.array(r.coords)
                for a, b in zip(c[:-1], c[1:]):
                    faces.append((layer, np.array([(*a, z0), (*b, z0), (*b, z1), (*a, z1)]), []))
                    areas[layer] += np.hypot(*(b - a)) * (z1 - z0)
            plate_vol += p.area * (z1 - z0)
            plate_out.append((p, z0, z1, layer))

    volume = sum(p.area * (height - top_of(st)[0])
                 for (p, st), ok in zip(regions, in_room) if ok) - plate_vol
    blocks = [(p, top_of(st)[0], top_of(st)[1]) for (p, st), ok in zip(regions, in_room)
              if ok and top_of(st)[0] > 0]
    origin = np.array([room.bounds[0], room.bounds[1], 0.0])
    return dict(faces=faces, areas=dict(areas), volume=volume, height=height, room=room,
                blocks=blocks, plates=plate_out, origin=origin)


def triangulate(outer, holes):
    """Ebene waagerechte Fläche (ggf. mit Löchern) -> Dreiecke mit gleicher Orientierung."""
    z = outer[0, 2]
    poly = Polygon(outer[:, :2], [h[:, :2] for h in holes])
    ccw = poly.exterior.is_ccw
    tris = []
    for t in shapely.constrained_delaunay_triangles(poly).geoms:
        t = shapely.geometry.polygon.orient(t, 1.0 if ccw else -1.0)
        tris.append(np.array([(x, y, z) for x, y in t.exterior.coords[:-1]]))
    return tris


def mesh_faces(model):
    """-> [(Layer, Nx3)] mit N = 3 oder 4, um den Ursprung verschoben."""
    out = []
    for layer, outer, holes in model["faces"]:
        if len(outer) <= 4 and not holes:
            out.append((layer, outer - model["origin"]))
        else:
            out += [(layer, t - model["origin"]) for t in triangulate(outer, holes)]
    return out


def split_holes(poly):
    """Polygon mit Löchern -> lochfreie Teilpolygone (Schnitt quer durch jedes Loch)."""
    if not poly.interiors:
        return [poly]
    c = poly.interiors[0].centroid
    x0, y0, x1, y1 = poly.bounds
    cut = LineString([(c.x, y0 - 1), (c.x, y1 + 1)])
    return [q for part in polys_of(split(poly, cut)) for q in split_holes(part)]


def ease_faces(model):
    """Flächen für EASE 5: ebene, lochfreie Polygone statt Dreiecke; von der Raumseite
    (akustisch wirksame Seite) aus gesehen laufen die Eckpunkte im Uhrzeigersinn. -> [(Layer, Nx3)]"""
    out = []
    for layer, outer, holes in model["faces"]:
        if np.ptp(outer[:, 2]) > 1e-9:                       # senkrechtes Viereck
            out.append((layer, outer[::-1] - model["origin"]))
            continue
        z = outer[0, 2]
        poly = Polygon(outer[:, :2], [h[:, :2] for h in holes])
        up = poly.exterior.is_ccw                            # Normale nach oben = Boden/Oberseite
        for part in split_holes(poly):
            part = shapely.geometry.polygon.orient(part.simplify(1e-6), -1.0 if up else 1.0)
            if part.area > 1e-7:
                ring = np.array([(x, y, z) for x, y in part.exterior.coords[:-1]])
                out.append((layer, ring - model["origin"]))
    return out


def polygon_volume(faces):
    """Volumen aus ebenen Polygonen mit nach außen zeigender Normale (Newell)."""
    v = 0.0
    for _, f in faces:
        n = sum(np.cross(f[i], f[(i + 1) % len(f)]) for i in range(len(f))) / 2
        v += np.dot(f[0], n) / 3
    return v


def write_ease_dwg(faces, path):
    """DWG (AutoCAD 2000) mit geschlossenen 3D-Polylinien, ein Layer je Oberfläche, Einheit Meter."""
    doc = ezdwg.new("AC1015")
    doc.header["insunits"] = 6
    for layer in sorted({l for l, _ in faces}):
        doc.layers[layer] = {"color_index": COLORS[layer][0]}
    msp = doc.modelspace()
    for layer, f in faces:
        msp.add_polyline3d([tuple(map(float, p)) for p in f], layer=layer, closed=True)
    res = doc.save(str(path))
    assert res.written_entities == len(faces) and not res.skipped_entities, res


# --- CadnaR (IFC4) ----------------------------------------------------------------------
CADNAR_RAND = 0.5   # Abstand des Modells zu den Wänden des CadnaR-Grundraums [m]
# Layer -> (IFC-Klasse, PredefinedType). Nur Klassen aus dem Standard-Preset "M" des
# CadnaR-IFC-Imports (Wall, Window, Slab, Roof, Plate, Covering, CurtainWall, ...).
CADNAR_IFC = {
    "WAND": ("IfcWall", "SOLIDWALL"), "WAND_BUEHNE": ("IfcWall", "SOLIDWALL"),
    "WINDFANG": ("IfcWall", "PARTITIONING"), "OEFFNUNG": ("IfcWall", "NOTDEFINED"),
    "FASSADE_GLAS": ("IfcCurtainWall", "NOTDEFINED"),
    "LAMELLEN": ("IfcCovering", "CLADDING"), "FENSTERBANK": ("IfcCovering", "NOTDEFINED"),
    "PODEST_BUEHNE": ("IfcSlab", "FLOOR"),
    "TRESEN_PLATTE": ("IfcSlab", "NOTDEFINED"), "ABLAGE": ("IfcSlab", "NOTDEFINED"),
    "REGAL": ("IfcSlab", "NOTDEFINED"),
    "BANK": ("IfcCovering", "NOTDEFINED"), "HOCHBANK": ("IfcCovering", "NOTDEFINED"),
    "TRESEN_KORPUS": ("IfcCovering", "NOTDEFINED"), "RUECKBUFFET": ("IfcCovering", "NOTDEFINED"),
}


def cadnar_faces(model):
    """Flächen für CadnaR: wie für EASE (ebene, lochfreie Polygone), aber ohne Boden und
    Decke – die liefert der Quader des CadnaR-Grundraums – und um CADNAR_RAND verschoben.
    Normalen zeigen in den Raum. -> ([(Layer, Nx3)], (Länge, Breite, Höhe) des Grundraums)"""
    shift = np.array([CADNAR_RAND, CADNAR_RAND, 0.0])
    faces = [(l, f[::-1] + shift) for l, f in ease_faces(model) if l not in ("BODEN", "DECKE")]
    pts = np.concatenate([f for _, f in faces])
    size = (round(pts[:, 0].max() + CADNAR_RAND, 2), round(pts[:, 1].max() + CADNAR_RAND, 2),
            model["height"])
    return faces, size


def write_cadnar_ifc(faces, path):
    """IFC4 mit einem Bauteil je Layer (Name = Layer), Geometrie als IfcShellBasedSurfaceModel."""
    import ifcopenshell
    import ifcopenshell.api
    import ifcopenshell.guid

    f = ifcopenshell.api.run("project.create_file", version="IFC4")
    api = lambda cmd, **kw: ifcopenshell.api.run(cmd, f, **kw)
    project = api("root.create_entity", ifc_class="IfcProject", name="Pärchen Gastraum (CadnaR)")
    api("unit.assign_unit", length={"is_metric": True, "raw": "METERS"})
    ctx = api("context.add_context", context_type="Model")
    body = api("context.add_context", context_type="Model", context_identifier="Body",
               target_view="MODEL_VIEW", parent=ctx)
    site = api("root.create_entity", ifc_class="IfcSite", name="Zionskirchstraße 40")
    building = api("root.create_entity", ifc_class="IfcBuilding", name="Pärchen")
    storey = api("root.create_entity", ifc_class="IfcBuildingStorey", name="EG")
    api("aggregate.assign_object", products=[site], relating_object=project)
    api("aggregate.assign_object", products=[building], relating_object=site)
    api("aggregate.assign_object", products=[storey], relating_object=building)
    origin = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)))
    for el in (site, building, storey):
        el.ObjectPlacement = f.createIfcLocalPlacement(None, origin)

    by_layer = defaultdict(list)
    for layer, poly in faces:
        by_layer[layer].append(poly)
    order = sorted(by_layer, key=lambda l: (CADNAR_IFC[l][0], l))
    elements = []
    for layer in order:
        ifc_class, ptype = CADNAR_IFC[layer]
        ifc_faces = []
        for poly in by_layer[layer]:
            loop = f.createIfcPolyLoop([f.createIfcCartesianPoint(tuple(map(float, p))) for p in poly])
            ifc_faces.append(f.createIfcFace([f.createIfcFaceOuterBound(loop, True)]))
        shell = f.createIfcOpenShell(ifc_faces)
        rep = f.createIfcShapeRepresentation(body, "Body", "SurfaceModel",
                                             [f.createIfcShellBasedSurfaceModel([shell])])
        el = api("root.create_entity", ifc_class=ifc_class, name=layer, predefined_type=ptype)
        el.ObjectType = "Akustikmodell"
        el.ObjectPlacement = f.createIfcLocalPlacement(storey.ObjectPlacement, origin)
        el.Representation = f.createIfcProductDefinitionShape(None, None, [rep])
        elements.append(el)
    api("spatial.assign_container", products=elements, relating_structure=storey)
    f.write(str(path))
    return [(el.is_a(), el.Name) for el in elements]


def check_ifc(path):
    """IFC wie ein fremdes Programm einlesen und triangulieren -> {Layer: [Dreiecke Nx3x3]}."""
    import ifcopenshell
    import ifcopenshell.geom

    f = ifcopenshell.open(str(path))
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    out = {}
    for el in f.by_type("IfcProduct"):
        if not el.Representation:
            continue
        g = ifcopenshell.geom.create_shape(settings, el).geometry
        v = np.array(g.verts).reshape(-1, 3)
        out[el.Name] = v[np.array(g.faces).reshape(-1, 3)]
    return out


def write_cadnar_info(size, elements, model, path):
    lines = [
        "Gastraum Pärchen – Einstellungen für CadnaR",
        "",
        f"Grundraum (Raum-Dialog): Länge x = {size[0]:.2f} m, Breite y = {size[1]:.2f} m, "
        f"Höhe z = {size[2]:.2f} m",
        f"Boden (z = 0) und Decke (z = {size[2]:.2f}) des Grundraums sind Boden und Decke des Gastraums.",
        f"Gastraum: Grundfläche {model['room'].area:.1f} m², Netto-Volumen {model['volume']:.1f} m³ "
        "(CadnaR zeigt das Brutto-Volumen des Grundraums an).",
        "",
        "Import: Datei > Import > IFC4 STEP (*.ifc), Typ-Preset M (Standard),",
        "Optionen 'Connect faces' und 'Create boxes if possible' einschalten, Skalierung 1.",
        "",
        "Bauteile (IFC-Klasse, Name = Layer; der Name steht nach dem Import im Memo als ifc_name):",
    ]
    lines += [f"  {cls:15s} {name:15s} {model['areas'].get(name, 0):7.2f} m²" for cls, name in elements]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def mesh_volume(mesh):
    v = 0.0
    for _, f in mesh:
        for k in range(1, len(f) - 1):
            v += np.dot(f[0], np.cross(f[k], f[k + 1])) / 6
    return -v   # Normalen zeigen in den Raum


# ======================================================================================
# 4. Export
# ======================================================================================
def new_doc(layers):
    doc = ezdxf.new("R2000")
    doc.header["$INSUNITS"] = 6      # Meter
    doc.header["$MEASUREMENT"] = 1
    for l in layers:
        doc.layers.add(l, color=COLORS[l][0])
    return doc


def write_3dface(model, mesh, path):
    doc = new_doc(sorted({l for l, _ in mesh}))
    msp = doc.modelspace()
    for layer, f in mesh:
        pts = [tuple(map(float, p)) for p in f]
        msp.add_3dface(pts if len(pts) == 4 else pts + [pts[-1]], dxfattribs={"layer": layer})
    doc.saveas(path)


def write_extrusion(model, path):
    o = model["origin"][:2]
    layers = {"RAUM"} | {l for _, _, l in model["blocks"]} | {l for *_, l in model["plates"]}
    doc = ezdxf.new("R2000")
    doc.header["$INSUNITS"] = 6
    doc.layers.add("RAUM", color=7)
    for l in sorted(layers - {"RAUM"}):
        doc.layers.add(l, color=COLORS[l][0])
    msp = doc.modelspace()

    def add(poly, z0, h, layer):
        pts = [tuple(np.array(c) - o) for c in poly.exterior.coords[:-1]]
        msp.add_lwpolyline(pts, close=True,
                           dxfattribs={"layer": layer, "elevation": z0, "thickness": h})

    add(model["room"], 0.0, model["height"], "RAUM")
    for p, h, l in model["blocks"]:
        add(p, 0.0, h, l)
    for p, z0, z1, l in model["plates"]:
        add(p, z0, z1 - z0, l)
    doc.saveas(path)


def write_obj(mesh, path):
    verts, index, groups = [], {}, defaultdict(list)
    for layer, f in mesh:
        ids = []
        for p in f:
            key = tuple(np.round(p, 4))
            if key not in index:
                verts.append(key)
                index[key] = len(verts)
            ids.append(index[key])
        groups[layer].append(ids)
    mtl = path.with_suffix(".mtl")
    with open(path, "w") as fh:
        fh.write(f"# {NAME} – Einheit Meter, Z oben, Normalen zeigen in den Raum\nmtllib {mtl.name}\n")
        fh.writelines(f"v {x:.4f} {y:.4f} {z:.4f}\n" for x, y, z in verts)
        for layer, fs in sorted(groups.items()):
            fh.write(f"g {layer}\nusemtl {layer}\n")
            fh.writelines("f " + " ".join(map(str, ids)) + "\n" for ids in fs)
    with open(mtl, "w") as fh:
        for layer in sorted(groups):
            r, g, b = COLORS[layer][1]
            fh.write(f"newmtl {layer}\nKd {r:.2f} {g:.2f} {b:.2f}\n\n")


def write_csv(model, mesh, path):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["Layer", "Flaeche_m2", "Anzahl_Flaechen"])
        count = defaultdict(int)
        for l, _ in mesh:
            count[l] += 1
        for l, a in sorted(model["areas"].items()):
            w.writerow([l, f"{a:.2f}", count[l]])
        w.writerow(["SUMME", f"{sum(model['areas'].values()):.2f}", len(mesh)])
        w.writerow(["Volumen_m3", f"{model['volume']:.2f}", ""])
        w.writerow(["Raumhoehe_m", f"{model['height']:.2f}", ""])
        w.writerow(["Grundflaeche_m2", f"{model['room'].area:.2f}", ""])


def write_previews(mesh, out: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    layers = sorted({l for l, _ in mesh})
    legend = [Patch(color=COLORS[l][1], label=l) for l in layers]

    fig, ax = plt.subplots(figsize=(13, 10))
    for layer, f in sorted(mesh, key=lambda m: m[1][:, 2].max()):
        n = np.cross(f[1] - f[0], f[2] - f[0])
        if n[2] > 1e-9:          # nach oben zeigende Flächen = Draufsicht ohne Decke
            ax.fill(f[:, 0], f[:, 1], color=COLORS[layer][1], lw=0)
    for layer, f in mesh:
        if layer in ("WAND", "FASSADE_GLAS", "OEFFNUNG", "WAND_BUEHNE", "WINDFANG", "LAMELLEN") \
                and abs(np.cross(f[1] - f[0], f[2] - f[0])[2]) < 1e-9:
            ax.plot(f[:2, 0], f[:2, 1], color=np.array(COLORS[layer][1]) * 0.6, lw=2.5)
    ax.set_aspect("equal")
    ax.set_xlabel("x [m]")
    ax.set_ylabel("y [m]")
    ax.grid(lw=0.3)
    ax.legend(handles=legend, loc="upper right", fontsize=8)
    ax.set_title("Gastraum Pärchen – Draufsicht des Akustikmodells (Decke ausgeblendet)")
    fig.savefig(out / f"{NAME}_draufsicht.png", dpi=110, bbox_inches="tight")

    for name, elev, azim in (("ansicht_sued", 38, -70), ("ansicht_nord", 38, 115)):
        fig = plt.figure(figsize=(14, 10))
        ax = fig.add_subplot(projection="3d")
        view = np.array([math.cos(math.radians(elev)) * math.cos(math.radians(azim)),
                         math.cos(math.radians(elev)) * math.sin(math.radians(azim)),
                         math.sin(math.radians(elev))])
        polys, cols = [], []
        for layer, f in mesh:
            n = np.cross(f[1] - f[0], f[2] - f[0])
            if layer == "DECKE" or np.dot(n, view) <= 0:   # Rückseiten weglassen -> Einblick
                continue
            shade = 0.65 + 0.35 * abs(np.dot(n / np.linalg.norm(n), [0.3, -0.5, 0.8]))
            polys.append(f)
            cols.append(np.clip(np.array(COLORS[layer][1]) * shade, 0, 1))
        ax.add_collection3d(Poly3DCollection(polys, facecolors=cols, edgecolors=(0, 0, 0, 0.15), lw=0.2))
        allp = np.concatenate([f for _, f in mesh])
        ax.set_xlim(allp[:, 0].min(), allp[:, 0].max())
        ax.set_ylim(allp[:, 1].min(), allp[:, 1].max())
        ax.set_zlim(0, allp[:, 2].max())
        ax.set_box_aspect(np.ptp(allp, axis=0))
        ax.view_init(elev, azim)
        ax.set_axis_off()
        ax.legend(handles=legend, loc="upper left", fontsize=8)
        fig.savefig(out / f"{NAME}_{name}.png", dpi=110, bbox_inches="tight")


def main():
    dwg, out = sys.argv[1], Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    model = build(dwg)
    mesh = mesh_faces(model)
    write_3dface(model, mesh, out / f"{NAME}_3dface.dxf")
    write_extrusion(model, out / f"{NAME}_extrusion.dxf")
    write_obj(mesh, out / f"{NAME}.obj")
    ease = ease_faces(model)
    write_ease_dwg(ease, out / f"{NAME}_ease5.dwg")
    cad_faces, cad_size = cadnar_faces(model)
    cad_elements = write_cadnar_ifc(cad_faces, out / f"{NAME}_cadnar.ifc")
    write_cadnar_info(cad_size, cad_elements, model, out / f"{NAME}_cadnar_einstellungen.txt")
    write_csv(model, mesh, out / f"{NAME}_flaechen.csv")
    write_previews(mesh, out)

    vol = mesh_volume(mesh)
    print(f"Grundfläche {model['room'].area:.1f} m², Raumhöhe {model['height']:.2f} m, "
          f"Volumen {model['volume']:.1f} m³ (aus dem Netz: {vol:.1f} m³)")
    print(f"{len(mesh)} Flächen auf {len(model['areas'])} Layern -> {out}/")
    for l, a in sorted(model["areas"].items()):
        print(f"  {l:15s} {a:7.2f} m²")
    small = sum(1 for _, f in mesh if np.linalg.norm(np.cross(f[1] - f[0], f[2] - f[0])) < 2e-4)
    print(f"  ({small} Flächen kleiner als ca. 1 cm²)")
    print(f"EASE 5: {len(ease)} ebene Polygone, Volumen daraus {polygon_volume(ease):.1f} m³")
    if abs(polygon_volume(ease) - model["volume"]) > 0.001 * model["volume"]:
        sys.exit("FEHLER: EASE-Modell ist nicht geschlossen oder falsch orientiert")
    # IFC zurücklesen; mit Boden und Decke des Grundraums muss es den Raum schließen
    tris = check_ifc(out / f"{NAME}_cadnar.ifc")
    shift = np.array([CADNAR_RAND, CADNAR_RAND, 0.0])
    closing = [(l, f[::-1] + shift) for l, f in ease_faces(model) if l in ("BODEN", "DECKE")]
    # Normalen zeigen in den Raum -> negatives Vorzeichen
    ifc_vol = -polygon_volume([(l, t) for l, ts in tris.items() for t in ts] + closing)
    print(f"CadnaR: Grundraum {cad_size[0]} x {cad_size[1]} x {cad_size[2]} m, "
          f"{len(cad_faces)} Flächen in {len(tris)} IFC-Bauteilen, Volumen aus IFC {ifc_vol:.1f} m³")
    if abs(ifc_vol - model["volume"]) > 0.001 * model["volume"]:
        sys.exit("FEHLER: IFC-Modell schließt den Raum nicht")
    if abs(vol - model["volume"]) > 0.001 * model["volume"]:
        sys.exit("FEHLER: Netz ist nicht geschlossen oder falsch orientiert")


if __name__ == "__main__":
    main()
