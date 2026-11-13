#!/usr/bin/env python3
"""Grundriss-Import: Vektor-PDF (Vectorworks-Export, 1:50) -> Raum-JSON für simulate.py.

Speziell für den Plan "Pärchen, Zionskirchstraße 40 – Grundriss EG, Bank"
(251115_PAR_03_GR_BA_001). Die Linien des PDFs werden zu Flächen polygonisiert;
die Raumkontur ergibt sich aus allen Flächen, die mit der freien Bodenfläche
zusammenhängen (ohne die Wand-Schraffuren). Möblierung wird über die
Flächen-Indizes den Gruppen (Theke, Bänke, ...) zugeordnet – diese Indizes
gelten nur für genau diesen Plan.

Aufruf:
    python tools/grundriss_aus_pdf.py plan.pdf rooms/paerchen_gastraum.json
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pymupdf
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import polygonize, unary_union

PT_TO_M = 50 * 25.4 / 72 / 1000  # Maßstab 1:50, 1 pt = 1/72 inch

# --- Zuordnung der polygonisierten Flächen (nach Fläche absteigend sortiert) ---
FREE_FLOOR = 0
WALLS = {2, 3, 4, 5, 38}
GROUPS = {
    # name: (Indizes, Höhe [m], Material)
    "theke":        ([45, 13, 22, 12, 21, 6, 43, 61, 17, 33, 28, 34, 40, 68], 1.10, "holz_lackiert"),
    "rueckbuffet":  ([39, 15, 44, 51], 0.95, "holz_lackiert"),
    "stehtresen":   ([7, 18], 1.10, "holz_lackiert"),
    "wandtresen_links": ([9, 14, 37, 24], 1.10, "holz_lackiert"),
    "schrank_buehne":   ([16, 41], 1.00, "holz_lackiert"),
    "schrank_fassade":  ([11], 1.00, "holz_lackiert"),
    "buehne":       ([1, 8], 0.20, "holz_parkett"),
    "bank_links":   ([73, 36, 59, 84, 63, 23, 48, 85, 74, 35, 57, 72, 81, 88, 80, 20, 47, 83, 79, 58],
                     0.45, "sitzbank_gepolstert"),
    # bank_rechts: alle übrigen Flächen rechts der Bühne (siehe unten)
}
BANK_RECHTS_MIN_X_PT = 870.0


def extract_lines(pdf: Path):
    page = pymupdf.open(pdf)[0]
    lines = []
    for d in page.get_drawings():
        col, w = d.get("color"), d.get("width") or 0
        if col is None or max(col) > 0.01 or abs(w - 0.14) > 0.01:
            continue  # nur schwarze 0.14-pt-Linien (Grundriss), keine Stühle/Tische/Bemaßung
        for it in d["items"]:
            if it[0] != "l":
                continue
            x0, y0, x1, y1 = it[1].x, it[1].y, it[2].x, it[2].y
            if not (200 < x0 < 1100 and 40 < y0 < 660) or math.hypot(x1 - x0, y1 - y0) < 0.5:
                continue
            lines.append(LineString([(round(x0, 2), round(y0, 2)), (round(x1, 2), round(y1, 2))]))
    return lines


def connected_faces(polys, start, excluded):
    inside, frontier = {start}, [start]
    cand = [i for i in range(len(polys)) if i not in excluded]
    while frontier:
        pj = polys[frontier.pop()].buffer(0.05)
        for i in cand:
            if i in inside:
                continue
            inter = pj.intersection(polys[i])
            if inter.area > 1e-4 or inter.length > 0.5:
                inside.add(i)
                frontier.append(i)
    return inside


def main():
    pdf, out = Path(sys.argv[1]), Path(sys.argv[2])
    lines = extract_lines(pdf)
    polys = sorted(polygonize(unary_union(lines)), key=lambda p: -p.area)
    inside = connected_faces(polys, FREE_FLOOR, WALLS)

    fp = unary_union([polys[i].buffer(0.01) for i in inside]).buffer(-0.01)
    fp = fp.buffer(-1.5).buffer(1.5)  # Splitter < 5 cm entfernen
    if fp.geom_type != "Polygon":
        fp = max(fp.geoms, key=lambda g: g.area)
    fp = orient(fp.simplify(0.5), 1.0)

    # Koordinaten: Ursprung links an der Straßenfassade, y zeigt in den Raum
    x0, _, _, y_max = fp.bounds

    def to_m(geom):
        return shapely.transform(geom, lambda c: (c - [x0, y_max]) * [PT_TO_M, -PT_TO_M])

    def ring(poly):
        poly = orient(poly, 1.0)
        return [[round(x, 3), round(y, 3)] for x, y in list(poly.exterior.coords)[:-1]]

    groups = {k: list(v[0]) for k, v in GROUPS.items()}
    used = set().union(*groups.values()) | {FREE_FLOOR}
    groups["bank_rechts"] = [i for i in inside if i not in used and i not in {1, 8}
                             and polys[i].representative_point().x > BANK_RECHTS_MIN_X_PT
                             and polys[i].area * PT_TO_M**2 > 0.005]
    specs = dict(GROUPS, bank_rechts=(None, 0.45, "sitzbank_gepolstert"))

    clip = fp.buffer(-0.6)  # ca. 1 cm Abstand zu den Wänden
    obstacles = []
    for name, idx in groups.items():
        g = unary_union([polys[i].buffer(0.3) for i in idx]).buffer(-0.3).intersection(clip)
        parts = [g] if g.geom_type == "Polygon" else [p for p in g.geoms if p.geom_type == "Polygon"]
        for k, part in enumerate(sorted(parts, key=lambda p: -p.area)):
            if part.area * PT_TO_M**2 < 0.02:
                continue
            obstacles.append({
                "name": name if k == 0 else f"{name}_{k + 1}",
                "group": name,
                "height": specs[name][1],
                "material": specs[name][2],
                "footprint": ring(to_m(part.simplify(0.5))),
            })

    fp_m = to_m(fp)
    width = fp_m.bounds[2]

    def pt(x, y):  # Plan-Koordinaten (pt) -> m
        p = to_m(Point(x, y))
        return [round(p.x, 2), round(p.y, 2)]

    stage = to_m(polys[1].representative_point())
    cfg = {
        "name": "paerchen_gastraum",
        "_info": [
            "Gastraum 'Pärchen', Zionskirchstraße 40, Berlin – importiert aus 251115_PAR_03_GR_BA_001 (1:50).",
            "Koordinaten in m: Ursprung links an der Straßenfassade, x entlang der Fassade, y in den Raum.",
            "ANNAHMEN (nicht im Plan): Raumhöhe, Materialien, Möbelhöhen. Bei Bedarf hier anpassen.",
        ],
        "room": {
            "type": "grundriss",
            "height": 3.5,
            "footprint": ring(fp_m),
            "materials": {"boden": "holz_parkett", "decke": "putz", "waende": "putz"},
            "wall_rules": [
                {"name": "fassade", "material": "fenster_glas",
                 "near_line": [[0.0, 0.0], [round(width, 2), 0.0]], "tolerance": 0.10},
            ],
            "obstacles": obstacles,
        },
        "source": {"name": "buehne", "position": [round(stage.x, 2), round(stage.y, 2), 1.7], "radius": 0.1},
        "receivers": [
            {"name": "bar_hocker",     "position": pt(598, 457) + [1.2]},
            {"name": "bank_links",     "position": pt(449, 511) + [1.2]},
            {"name": "fluegel_hinten", "position": pt(483, 227) + [1.6]},
            {"name": "raummitte_fenster", "position": pt(720, 565) + [1.6]},
        ],
        "scenarios": {
            "leer": {},
            "besetzt": {"boden": "publikum_stehend"},
        },
        "simulation": {
            "frequencies": [125, 250, 500, 1000, 2000, 4000],
            "spp": 262144,
            "max_time": "auto",
            "sampling_rate": 10000,
            "speed_of_sound": 343.0,
            "max_energy_loss": 80,
            "air_absorption": True,
        },
    }
    out.write_text(json.dumps(cfg, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Grundfläche {fp_m.area:.1f} m², {len(fp_m.exterior.coords) - 1} Eckpunkte, "
          f"{len(obstacles)} Einbauten -> {out}")


if __name__ == "__main__":
    main()
