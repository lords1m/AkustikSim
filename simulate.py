#!/usr/bin/env python3
"""Raumakustik-Simulation mit misuka.

Raumtypen:
  * Quader       – "room": {"dimensions": [L, B, H], "surfaces": {...}}
  * Grundriss    – "room": {"type": "grundriss", "footprint": [[x, y], ...], "height": H, ...}
                   beliebiges Polygon, senkrecht extrudiert, mit Einbauten (Theke, Bänke, ...)

Aufruf:
    python simulate.py rooms/beispiel_buero.json
    python simulate.py rooms/paerchen_gastraum.json --spp 262144   # schneller, mehr Rauschen

Ergebnisse (Plots + JSON + Energie-Zeit-Kurven als CSV) landen in results/<name>/.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent

# A-Bewertung (IEC 61672-1) für Oktavband-Mittenfrequenzen, in dB.
A_WEIGHTING_DB = {63: -26.2, 125: -16.1, 250: -8.6, 500: -3.2, 1000: 0.0, 2000: 1.2, 4000: 1.0, 8000: -1.1}
MAX_SPP_PER_PASS = 2 ** 22


# --------------------------------------------------------------------------- #
# Materialien
# --------------------------------------------------------------------------- #
def load_materials(path: Path) -> tuple[list[float], dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    bands = data.pop("_bands")
    return bands, {k: v for k, v in data.items() if not k.startswith("_")}


def resolve_material(spec, bands, library) -> dict:
    """Name aus materials.json oder Inline-Objekt {"absorption": [...], "scattering": [...]}."""
    if isinstance(spec, str):
        if spec not in library:
            sys.exit(f"Unbekanntes Material '{spec}'. Verfügbar: {', '.join(sorted(library))}")
        mat = dict(library[spec], name=spec)
    else:
        mat = dict(spec, name=spec.get("name", "inline"))
    mat.setdefault("bands", bands)
    for key in ("absorption", "scattering"):
        if len(mat[key]) != len(mat["bands"]):
            sys.exit(f"Material '{mat['name']}': '{key}' braucht {len(mat['bands'])} Werte.")
        if not all(0.0 <= float(v) <= 1.0 for v in mat[key]):
            sys.exit(f"Material '{mat['name']}': '{key}' muss zwischen 0 und 1 liegen.")
    return mat


def to_spectrum(bands, values) -> list[tuple[float, float]]:
    """Stützstellen für misuka; Spektren sind außerhalb ihres Bereichs 0, daher
    werden die Randwerte bis 10 Hz / 24 kHz fortgesetzt."""
    # misuka bricht ab, wenn ein Spektrum überall 0 ist ("no probability mass found"),
    # z. B. Streugrad 0 für rein spiegelnde Flächen. 1e-6 ist akustisch dasselbe.
    pts = [(float(f), max(float(v), 1e-6)) for f, v in zip(bands, values)]
    if pts[0][0] > 10:
        pts.insert(0, (10.0, pts[0][1]))
    if pts[-1][0] < 24000:
        pts.append((24000.0, pts[-1][1]))
    return pts


def interp_logf(bands, values, freqs) -> np.ndarray:
    return np.interp(np.log(freqs), np.log(np.asarray(bands, float)), np.asarray(values, float))


def air_absorption_db_per_km(f, temperature_c=20.0, humidity_pct=50.0, pressure_kpa=101.325) -> float:
    """Luftabsorption für reine Töne nach ISO 9613-1:1993, Gl. (3)-(5) und Anhang B."""
    T, T0, T01, pr = temperature_c + 273.15, 293.15, 273.16, 101.325
    psat = pr * 10 ** (-6.8346 * (T01 / T) ** 1.261 + 4.6151)
    h = humidity_pct * (psat / pr) / (pressure_kpa / pr)
    fr_o = (pressure_kpa / pr) * (24 + 4.04e4 * h * (0.02 + h) / (0.391 + h))
    fr_n = (pressure_kpa / pr) * (T / T0) ** -0.5 * (9 + 280 * h * math.exp(-4.170 * ((T / T0) ** (-1 / 3) - 1)))
    a = 8.686 * f ** 2 * (1.84e-11 * (pr / pressure_kpa) * (T / T0) ** 0.5 + (T / T0) ** -2.5 * (
        0.01275 * math.exp(-2239.1 / T) / (fr_o + f ** 2 / fr_o)
        + 0.1068 * math.exp(-3352.0 / T) / (fr_n + f ** 2 / fr_n)))
    return a * 1000.0


def air_absorption_m(freqs, temperature_c=20.0, humidity_pct=50.0) -> np.ndarray:
    """Energie-Dämpfungskonstante m in 1/m (E ~ exp(-m * x))."""
    db_km = np.array([air_absorption_db_per_km(float(f), temperature_c, humidity_pct) for f in freqs])
    return db_km / 1000.0 / (10.0 * math.log10(math.e))


# --------------------------------------------------------------------------- #
# Geometrie: alle Flächen als Dreiecke, Normalen zeigen in die Luft
# --------------------------------------------------------------------------- #
class Surface:
    def __init__(self, name: str, material_key: str, tris: np.ndarray):
        self.name, self.material_key, self.tris = name, material_key, np.asarray(tris, float)

    @property
    def area(self) -> float:
        a, b, c = self.tris[:, 0], self.tris[:, 1], self.tris[:, 2]
        return float(0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1).sum())

    @property
    def signed_volume(self) -> float:
        a, b, c = self.tris[:, 0], self.tris[:, 1], self.tris[:, 2]
        return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def _triangulate(poly, z: float, up: bool) -> np.ndarray:
    import shapely
    tris = []
    if poly.is_empty:
        return np.zeros((0, 3, 3))
    for t in shapely.constrained_delaunay_triangles(poly).geoms:
        (x0, y0), (x1, y1), (x2, y2) = list(t.exterior.coords)[:3]
        ccw = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0) > 0
        if ccw != up:
            (x1, y1), (x2, y2) = (x2, y2), (x1, y1)
        tris.append([[x0, y0, z], [x1, y1, z], [x2, y2, z]])
    return np.array(tris)


def _ring_edges(poly):
    """Kanten aller Ringe; Außenring CCW, Löcher CW (shapely.orient)."""
    from shapely.geometry.polygon import orient
    poly = orient(poly, 1.0)
    for ring in [poly.exterior, *poly.interiors]:
        c = list(ring.coords)
        for p, q in zip(c[:-1], c[1:]):
            yield np.array(p), np.array(q)


def _wall_quad(p, q, z0, z1, into_left: bool):
    a, b = [*p, z0], [*q, z0]
    c, d = [*q, z1], [*p, z1]
    # (a,b,c) hat die Normale rechts der Kante p->q
    return [[a, c, b], [a, d, c]] if into_left else [[a, b, c], [a, c, d]]


def _near_line(p, q, line, tol):
    (x0, y0), (x1, y1) = line
    d = np.array([x1 - x0, y1 - y0], float)
    d /= np.linalg.norm(d)
    n = np.array([-d[1], d[0]])
    return all(abs(np.dot(np.asarray(v) - [x0, y0], n)) <= tol for v in (p, q))


def build_grundriss(room) -> tuple[list[Surface], dict]:
    from shapely.geometry import Polygon
    H = float(room["height"])
    fp = Polygon(room["footprint"])
    if not fp.is_valid:
        sys.exit("Grundriss-Polygon ist ungültig (Selbstüberschneidung?).")
    mats = room["materials"]
    # Boden und Decke ohne die Flächen, auf denen Einbauten stehen bzw. an die sie anschließen:
    # verdeckte Flächen würden sonst in Sabine/Eyring als Oberfläche mitzählen.
    from shapely.ops import unary_union
    obs = [(Polygon(ob["footprint"]), float(ob.get("z0", 0.0)), float(ob["height"])) for ob in room.get("obstacles", [])]
    on_floor = unary_union([p for p, z0, h in obs if z0 <= 0.0])
    at_ceiling = unary_union([p for p, z0, h in obs if h >= H])
    surfs = [Surface("boden", mats["boden"], _triangulate(fp.difference(on_floor), 0.0, up=True)),
             Surface("decke", mats["decke"], _triangulate(fp.difference(at_ceiling), H, up=False))]

    walls: dict[str, list] = {}
    keys = {"waende": mats["waende"]}
    for p, q in _ring_edges(fp):
        name = "waende"
        for rule in room.get("wall_rules", []):
            if _near_line(p, q, rule["near_line"], rule.get("tolerance", 0.1)):
                name = rule["name"]
                keys[name] = rule["material"]
                break
        walls.setdefault(name, []).extend(_wall_quad(p, q, 0.0, H, into_left=True))
    surfs += [Surface(n, keys[n], t) for n, t in walls.items()]

    obstacles = []
    for ob in room.get("obstacles", []):
        # "height" = Oberkante, optional "z0" = Unterkante (z. B. Deckensegel, Wandöffnungen)
        poly, h, z0 = Polygon(ob["footprint"]), float(ob["height"]), float(ob.get("z0", 0.0))
        if not 0.0 <= z0 < h <= H:
            sys.exit(f"Einbau '{ob['name']}': es muss 0 <= z0 < height <= Raumhöhe gelten.")
        tris = list(_triangulate(poly, h, up=True)) if h < H else []
        if z0 > 0.0:
            tris += list(_triangulate(poly, z0, up=False))
        for p, q in _ring_edges(poly):
            tris += _wall_quad(p, q, z0, h, into_left=False)
        # Material über den Gruppennamen überschreibbar (Szenarien)
        surfs.append(Surface(ob.get("group", ob["name"]), ob["material"], tris))
        obstacles.append((poly, z0, h))
    return surfs, {"footprint": fp, "height": H, "obstacles": obstacles}


def build_shoebox(room) -> tuple[list[Surface], dict]:
    from shapely.geometry import box
    lx, ly, lz = (float(v) for v in room["dimensions"])
    s = room["surfaces"]
    g = build_grundriss({
        "height": lz,
        "footprint": [[0, 0], [lx, 0], [lx, ly], [0, ly]],
        "materials": {"boden": s["floor"], "decke": s["ceiling"], "waende": s["x0"]},
        "wall_rules": [
            {"name": "x0", "material": s["x0"], "near_line": [[0, 0], [0, 1]], "tolerance": 1e-6},
            {"name": "x1", "material": s["x1"], "near_line": [[lx, 0], [lx, 1]], "tolerance": 1e-6},
            {"name": "y0", "material": s["y0"], "near_line": [[0, 0], [1, 0]], "tolerance": 1e-6},
            {"name": "y1", "material": s["y1"], "near_line": [[0, ly], [1, ly]], "tolerance": 1e-6},
        ],
    })
    for surf in g[0]:
        surf.name = {"boden": "floor", "decke": "ceiling"}.get(surf.name, surf.name)
    g[1]["footprint"] = box(0, 0, lx, ly)
    return g


def check_position(label, pos, geo):
    from shapely.geometry import Point
    x, y, z = pos
    pt = Point(x, y)
    if not geo["footprint"].contains(pt) or not 0 < z < geo["height"]:
        sys.exit(f"{label} {list(pos)} liegt nicht im Raum.")
    for poly, z0, h in geo["obstacles"]:
        if poly.contains(pt) and z0 <= z <= h:
            sys.exit(f"{label} {list(pos)} liegt in einem Einbau ({z0} bis {h} m).")


def write_obj(path: Path, tris: np.ndarray):
    with path.open("w") as f:
        for t in tris:
            for v in t:
                f.write(f"v {v[0]:.5f} {v[1]:.5f} {v[2]:.5f}\n")
        for i in range(len(tris)):
            f.write(f"f {3 * i + 1} {3 * i + 2} {3 * i + 3}\n")


def build_scene(mi, surfaces, materials, src_pos, src_radius, lobe_width, mesh_dir: Path):
    mesh_dir.mkdir(parents=True, exist_ok=True)
    scene = {
        "type": "scene",
        "source": {
            "type": "sphere", "radius": src_radius, "center": list(src_pos),
            "emitter": {"type": "area", "radiance": {"type": "uniform", "value": 1.0}},
        },
    }
    for key, mat in materials.items():
        scene[f"bsdf_{key}"] = {
            "type": "acousticbsdf",
            "absorption": {"type": "spectrum", "value": to_spectrum(mat["bands"], mat["absorption"])},
            "scattering": {"type": "spectrum", "value": to_spectrum(mat["bands"], mat["scattering"])},
            "specular_lobe_width": lobe_width,
        }
    for i, s in enumerate(surfaces):
        path = mesh_dir / f"{i:02d}_{s.name}.obj"
        write_obj(path, s.tris)
        scene[f"mesh_{i:02d}_{s.name}"] = {
            "type": "obj", "filename": str(path), "face_normals": True,
            "bsdf": {"type": "ref", "id": f"bsdf_{s.material_key}"},
        }
    return mi.load_dict(scene)


# --------------------------------------------------------------------------- #
# Auswertung
# --------------------------------------------------------------------------- #
def statistical_rt(surfaces, materials, freqs, m_air, c=343.0):
    """Nachhallzeit nach Sabine und Eyring (inkl. Luftabsorption)."""
    k = 24.0 * math.log(10.0) / c
    V = -sum(s.signed_volume for s in surfaces)  # alle Normalen zeigen in die Luft
    S = sum(s.area for s in surfaces)
    A = sum(s.area * interp_logf(materials[s.material_key]["bands"],
                                 materials[s.material_key]["absorption"], freqs) for s in surfaces)
    alpha_mean = A / S
    air = 4.0 * m_air * V
    sabine = k * V / (A + air)
    eyring = k * V / (-S * np.log(1.0 - np.clip(alpha_mean, 0, 0.999)) + air)
    return V, S, alpha_mean, sabine, eyring


def schroeder_edc_db(etc_band):
    edc = np.cumsum(etc_band[::-1])[::-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        return 10.0 * np.log10(edc / edc[0])


def decay_time(t, edc_db, start, stop):
    """Lineare Regression des EDC zwischen start und stop dB, extrapoliert auf -60 dB."""
    mask = (edc_db <= start) & (edc_db >= stop)
    if mask.sum() < 5 or np.nanmin(edc_db) > stop:
        return float("nan")
    slope, _ = np.polyfit(t[mask], edc_db[mask], 1)
    return float(-60.0 / slope) if slope < 0 else float("nan")


def metrics(etc, freqs, dt, t_direct):
    """Kennwerte nach ISO 3382-1; Zeitnullpunkt ist das Eintreffen des Direktschalls.

    t_direct: frühestes Eintreffen des Direktschalls (Quellen*oberfläche* -> Empfänger).
    """
    i0 = max(int(t_direct / dt) - 1, 0)
    etc = etc[i0:]
    t = (np.arange(etc.shape[0]) + 0.5) * dt
    n50, n80 = int(round(0.050 / dt)), int(round(0.080 / dt))
    out = []
    for k, f in enumerate(freqs):
        e = etc[:, k]
        edc = schroeder_edc_db(e)
        ea = e
        early80, late80 = ea[:n80].sum(), ea[n80:].sum()
        out.append({
            "frequency_hz": f,
            "EDT_s": decay_time(t, edc, 0.0, -10.0),
            "T20_s": decay_time(t, edc, -5.0, -25.0),
            "T30_s": decay_time(t, edc, -5.0, -35.0),
            "C80_dB": float(10 * np.log10(early80 / late80)) if late80 > 0 else float("nan"),
            "D50_pct": float(100 * ea[:n50].sum() / ea.sum()) if ea.sum() > 0 else float("nan"),
            "t_minus35_fraction": float(t[np.argmax(edc <= -35.0)] / t[-1]) if (edc <= -35.0).any() else float("nan"),
        })
    return t, out


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def plot_decay(path, title, t, etc, freqs, results):
    plt = _plt()
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)
    peak = etc.max()
    for k, f in enumerate(freqs):
        with np.errstate(divide="ignore"):
            ax1.plot(t, 10 * np.log10(etc[:, k] / peak), lw=0.7, label=f"{f:g} Hz")
        ax2.plot(t, schroeder_edc_db(etc[:, k]), lw=1.2,
                 label=f"{f:g} Hz  (T30 = {results[k]['T30_s']:.2f} s)")
    ax1.set(ylim=(-80, 3), ylabel="Energie-Zeit-Kurve [dB]", title=title)
    ax1.legend(ncol=3, fontsize=8)
    ax1.grid(alpha=0.3)
    ax2.set(ylim=(-70, 3), xlim=(0, t[-1]), xlabel="Zeit [s]", ylabel="Abklingkurve (Schroeder) [dB]")
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_plan(path, title, geo, room, src, receivers):
    plt = _plt()
    fig, ax = plt.subplots(figsize=(10, 8))
    fp = geo["footprint"]
    ax.fill(*fp.exterior.xy, color="#eef2f6", ec="k", lw=1.5)
    for rule in room.get("wall_rules", []):
        (x0, y0), (x1, y1) = rule["near_line"]
        ax.plot([x0, x1], [y0, y1], color="#3b82f6", lw=4, alpha=0.5, label=f"{rule['name']} ({rule['material']})")
    colors = {}
    cmap = plt.get_cmap("tab10")
    for ob in room.get("obstacles", []):
        g = ob.get("group", ob["name"])
        lab = None
        if g not in colors:
            colors[g] = cmap(len(colors) % 10)
            lab = f"{g} ({ob['height']:.2f} m, {ob['material']})"
        xs, ys = zip(*ob["footprint"])
        ax.fill(xs, ys, color=colors[g], alpha=0.55, ec="k", lw=0.5, label=lab)
    ax.plot(src[0], src[1], "r*", ms=18, label="Quelle")
    for r in receivers:
        ax.plot(r["position"][0], r["position"][1], "kv", ms=10)
        ax.annotate(r["name"], r["position"][:2], xytext=(6, 6), textcoords="offset points", fontsize=9)
    ax.set_aspect("equal")
    ax.set(xlabel="x [m]", ylabel="y [m]", title=title)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7, loc="upper right", framealpha=0.9)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_summary(path, title, freqs, summary):
    plt = _plt()
    fig, ax = plt.subplots(figsize=(9, 5))
    for i, (scen, d) in enumerate(summary.items()):
        c = f"C{i}"
        ax.plot(freqs, d["T30_mean"], "o-", color=c, lw=2, label=f"{scen}: T30 Simulation (Mittel)")
        ax.fill_between(freqs, d["T30_min"], d["T30_max"], color=c, alpha=0.15)
        ax.plot(freqs, d["T_eyring"], "--", color=c, lw=1, label=f"{scen}: Eyring")
    ax.set_xscale("log")
    ax.set_xticks(freqs, [f"{f:g}" for f in freqs])
    ax.xaxis.set_minor_formatter(plt.NullFormatter())
    ax.set(xlabel="Frequenz [Hz]", ylabel="Nachhallzeit [s]", title=title, ylim=(0, None))
    ax.grid(alpha=0.3, which="both")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description="Raumakustik-Simulation mit misuka")
    ap.add_argument("config", type=Path, help="Raum-Konfiguration (JSON)")
    ap.add_argument("--spp", type=int, help="Strahlen pro Frequenz (überschreibt Konfiguration)")
    ap.add_argument("--scenario", action="append", help="nur dieses Szenario rechnen (mehrfach möglich)")
    ap.add_argument("--variant", default=None,
                    help="misuka-Variante, z. B. llvm_ad_acoustic (CPU), cuda_ad_acoustic (NVIDIA-GPU)")
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    args = ap.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    sim = cfg.get("simulation", {})
    room = cfg["room"]
    bands, library = load_materials(ROOT / cfg.get("materials_file", "materials.json"))

    surfaces, geo = build_grundriss(room) if room.get("type") == "grundriss" else build_shoebox(room)
    src = np.array(cfg["source"]["position"], float)
    receivers = cfg.get("receivers") or [{"name": "empfaenger", **cfg["receiver"]}]
    check_position("Quelle", src, geo)
    for r in receivers:
        check_position(f"Empfänger '{r['name']}'", r["position"], geo)

    freqs = [float(f) for f in sim.get("frequencies", bands)]
    c = float(sim.get("speed_of_sound", 343.0))
    fs = float(sim.get("sampling_rate", 10000))
    spp = int(args.spp or sim.get("spp", 2**20))
    use_air = bool(sim.get("air_absorption", True))
    m_air = (air_absorption_m(freqs, float(sim.get("temperature_c", 20.0)), float(sim.get("relative_humidity_pct", 50.0)))
             if use_air else np.zeros(len(freqs)))
    # Schallleistungspegel der Quelle je Frequenzband (Zahl oder Liste) -> Schalldruckpegel als Ergebnis
    lw = cfg["source"].get("power_level_db")
    if lw is not None:
        lw = np.broadcast_to(np.asarray(lw, float), (len(freqs),)).copy()
    a_weight = interp_logf(sorted(A_WEIGHTING_DB), [A_WEIGHTING_DB[k] for k in sorted(A_WEIGHTING_DB)], freqs)
    scenarios = cfg.get("scenarios", {"standard": {}})
    if args.scenario:
        scenarios = {k: v for k, v in scenarios.items() if k in args.scenario}

    import misuka as mi
    for v in ([args.variant] if args.variant else ["cuda_ad_acoustic", "llvm_ad_acoustic", "scalar_acoustic"]):
        try:
            mi.set_variant(v)
            break
        except Exception:
            continue
    else:
        sys.exit("Keine misuka-Variante verfügbar.")

    name = cfg.get("name", args.config.stem)
    out_root = args.out / name
    out_root.mkdir(parents=True, exist_ok=True)
    plot_plan(out_root / "grundriss.png", f"{name}: Modell (Höhe {geo['height']:.2f} m)",
              geo, room, src, receivers)

    print(f"misuka-Variante : {mi.variant()}")
    summary, all_results = {}, {}
    def as_key(spec, fallback):
        """Inline-Materialien unter einem Namen in die Bibliothek eintragen."""
        if isinstance(spec, str):
            return spec
        key = spec.get("name", f"inline_{fallback}")
        library[key] = spec
        return key

    for s in surfaces:
        s.material_key = as_key(s.material_key, s.name)
    base_keys = {s.name: s.material_key for s in surfaces}

    for scen, overrides in scenarios.items():
        keys = {n: as_key(overrides.get(n, k), n) for n, k in base_keys.items()}
        for s in surfaces:
            s.material_key = keys[s.name]
        materials = {k: resolve_material(k, bands, library) for k in set(keys.values())}
        V, S, alpha_mean, rt_sabine, rt_eyring = statistical_rt(surfaces, materials, freqs, m_air, c)
        max_time = sim.get("max_time", "auto")
        if max_time == "auto":
            max_time = float(np.clip(2.5 * np.nanmax(rt_sabine), 0.5, 10.0))
        max_time = float(max_time)
        time_bins = int(round(max_time * fs))

        print(f"\n=== Szenario '{scen}' ===")
        print(f"Raum            : V = {V:.1f} m³ (Luftvolumen), S = {S:.1f} m², "
              f"mittl. Absorptionsgrad 1 kHz = {np.interp(1000, freqs, alpha_mean):.2f}")
        print(f"Simulation      : {max_time:.2f} s, {spp} Strahlen je Frequenz, {len(receivers)} Empfänger")

        out_dir = out_root / scen
        scene = build_scene(mi, surfaces, materials, src, float(cfg["source"].get("radius", 0.1)),
                            float(sim.get("specular_lobe_width", 0.001)), out_dir / "geometrie")
        integrator = mi.load_dict({
            "type": "acoustic_path", "speed_of_sound": c, "max_depth": int(sim.get("max_depth", -1)),
            "max_time": max_time, "max_energy_loss": float(sim.get("max_energy_loss", 80)),
        })

        scen_res, levels = {}, {}
        for r in receivers:
            rcv = np.array(r["position"], float)
            mic = mi.load_dict({
                "type": "microphone", "origin": rcv.tolist(), "direction": (src - rcv).tolist(),
                "film": {"type": "tape", "frequencies": ", ".join(f"{f:g}" for f in freqs),
                         "time_bins": time_bins},
            })
            t0 = time.time()
            # Große Strahlenzahlen in mehreren Durchgängen mit eigenem Startwert rechnen und mitteln
            n_pass = max(1, math.ceil(spp / MAX_SPP_PER_PASS))
            etc = np.zeros((time_bins, len(freqs)))
            for seed in range(n_pass):
                etc += np.array(mi.render(scene, sensor=mic, integrator=integrator, spp=max(spp // n_pass, 1),
                                          seed=seed), dtype=np.float64).reshape(time_bins, len(freqs))
            etc /= n_pass
            dt = 1.0 / fs
            t = (np.arange(time_bins) + 0.5) * dt
            if use_air:
                etc *= np.exp(-np.outer(c * t, m_air))
            # Die Quelle ist eine Kugel: der Direktschall trifft ab (Abstand - Radius) / c ein.
            src_radius = float(cfg["source"].get("radius", 0.1))
            _, res = metrics(etc, freqs, dt, max(float(np.linalg.norm(src - rcv)) - src_radius, 0.0) / c)
            for k, rr in enumerate(res):
                rr.update(T_sabine_s=float(rt_sabine[k]), T_eyring_s=float(rt_eyring[k]),
                          alpha_mean=float(alpha_mean[k]))
            lp_a = None
            if lw is not None:
                # Die Quellkugel (Radius R, Strahldichte 1) liefert im Freifeld die Energie 4 R² / (4 pi r²);
                # damit ist L_p = L_W + 10 lg(Summe ETC / (4 R²)), im Freifeld also L_W - 10 lg(4 pi r²).
                with np.errstate(divide="ignore"):
                    lp = lw + 10.0 * np.log10(etc.sum(axis=0) / (4.0 * src_radius ** 2))
                for k, rr in enumerate(res):
                    rr["Lp_dB"] = float(lp[k])
                lp_a = float(10.0 * np.log10(np.sum(10.0 ** (0.1 * (lp + a_weight)))))
            levels[r["name"]] = lp_a
            scen_res[r["name"]] = res

            print(f"\n  Empfänger '{r['name']}' {rcv.tolist()}  "
                  f"(Abstand {np.linalg.norm(src - rcv):.2f} m, {time.time() - t0:.0f} s)")
            hdr = f"  {'f [Hz]':>7} {'EDT':>6} {'T20':>6} {'T30':>6} {'Sabine':>7} {'Eyring':>7} {'C80':>6} {'D50':>5}"
            print(hdr + "\n  " + "-" * (len(hdr) - 2))
            for x in res:
                print(f"  {x['frequency_hz']:7g} {x['EDT_s']:6.2f} {x['T20_s']:6.2f} {x['T30_s']:6.2f} "
                      f"{x['T_sabine_s']:7.2f} {x['T_eyring_s']:7.2f} {x['C80_dB']:6.1f} {x['D50_pct']:4.0f}%")
            if lp_a is not None:
                print("  Schalldruckpegel: " + "  ".join(f"{x['frequency_hz']:g} Hz: {x['Lp_dB']:.1f}" for x in res)
                      + f"  ->  {lp_a:.1f} dB(A)")
            bad = [f"{x['frequency_hz']:g} Hz" for x in res if not (x["t_minus35_fraction"] < 0.7)]
            if bad:
                print(f"  WARNUNG: Abklingkurve bei {', '.join(bad)} nicht vollständig erfasst – "
                      f"'max_time' erhöhen (aktuell {max_time:.2f} s).")

            plot_decay(out_dir / f"abklingkurven_{r['name']}.png",
                       f"{name} / {scen} / {r['name']}", t, etc, freqs, res)
            np.savetxt(out_dir / f"etc_{r['name']}.csv", np.column_stack([t, etc]), delimiter=",",
                       header="time_s," + ",".join(f"{f:g}Hz" for f in freqs), comments="")

        t30 = np.array([[x["T30_s"] for x in res] for res in scen_res.values()])
        summary[scen] = {"T30_mean": np.nanmean(t30, 0).tolist(), "T30_min": np.nanmin(t30, 0).tolist(),
                         "T30_max": np.nanmax(t30, 0).tolist(), "T_sabine": rt_sabine.tolist(),
                         "T_eyring": rt_eyring.tolist()}
        all_results[scen] = {"volume_m3": V, "surface_m2": S, "max_time_s": max_time,
                             "materials": {s.name: s.material_key for s in surfaces},
                             "receivers": scen_res, "LpA_dB": levels, "summary": summary[scen]}
        print(f"\n  Mittel T30 über alle Empfänger: " +
              "  ".join(f"{f:g} Hz: {v:.2f} s" for f, v in zip(freqs, summary[scen]["T30_mean"])))

    plot_summary(out_root / "nachhallzeit.png", f"{name}: Nachhallzeit T30", freqs, summary)
    (out_root / "ergebnisse.json").write_text(json.dumps({
        "source": src.tolist(), "receivers": receivers, "frequencies_hz": freqs,
        "simulation": {"variant": mi.variant(), "spp": spp, "sampling_rate": fs, "air_absorption": use_air},
        "scenarios": all_results,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nErgebnisse in {out_root}/")


if __name__ == "__main__":
    main()
