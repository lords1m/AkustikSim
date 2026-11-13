#!/usr/bin/env python3
"""Raumakustik-Simulation eines quaderförmigen Raums mit misuka.

Aufruf:
    python simulate.py rooms/beispiel_buero.json
    python simulate.py rooms/beispiel_buero.json --spp 262144   # schneller, mehr Rauschen

Ergebnisse (Plot + JSON + Energie-Zeit-Kurve als CSV) landen in results/<name>/.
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

# Luftabsorption nach ISO 9613-1 bei 20 °C / 50 % rel. Feuchte, in dB/km.
AIR_ABSORPTION_DB_PER_KM = {
    63: 0.1, 125: 0.4, 250: 1.3, 500: 2.7, 1000: 4.7, 2000: 9.9, 4000: 29.7, 8000: 105.0,
}

# Namen der sechs Quaderflächen
SURFACES = ("floor", "ceiling", "x0", "x1", "y0", "y1")


# --------------------------------------------------------------------------- #
# Konfiguration
# --------------------------------------------------------------------------- #
def load_materials(path: Path) -> tuple[list[float], dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    bands = data.pop("_bands")
    mats = {k: v for k, v in data.items() if not k.startswith("_")}
    return bands, mats


def resolve_material(spec, bands, library) -> dict:
    """Material ist entweder ein Name aus materials.json oder ein Inline-Objekt
    {"absorption": [...], "scattering": [...], optional "bands": [...]}."""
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
    return mat


def to_spectrum(bands, values) -> list[tuple[float, float]]:
    """Frequenz-Stützstellen für misuka. Die Spektren sind außerhalb ihres
    Bereichs 0, darum werden die Randwerte bis 10 Hz / 24 kHz fortgesetzt."""
    pts = [(float(f), float(v)) for f, v in zip(bands, values)]
    if pts[0][0] > 10:
        pts.insert(0, (10.0, pts[0][1]))
    if pts[-1][0] < 24000:
        pts.append((24000.0, pts[-1][1]))
    return pts


def interp_logf(bands, values, freqs) -> np.ndarray:
    return np.interp(np.log(freqs), np.log(np.asarray(bands, float)), np.asarray(values, float))


def air_absorption_m(freqs) -> np.ndarray:
    """Energie-Dämpfungskonstante m in 1/m (E ~ exp(-m * x))."""
    f = sorted(AIR_ABSORPTION_DB_PER_KM)
    db_km = interp_logf(f, [AIR_ABSORPTION_DB_PER_KM[k] for k in f], freqs)
    return db_km / 1000.0 / (10.0 * math.log10(math.e))


# --------------------------------------------------------------------------- #
# Szene
# --------------------------------------------------------------------------- #
def build_scene(mi, dims, surface_mats, src_pos, src_radius, lobe_width):
    T = mi.ScalarTransform4f
    scene = {
        "type": "scene",
        "source": {
            "type": "sphere",
            "radius": src_radius,
            "center": list(src_pos),
            "emitter": {"type": "area", "radiance": {"type": "uniform", "value": 1.0}},
        },
    }
    for name, mat in surface_mats.items():
        scene[f"bsdf_{name}"] = {
            "type": "acousticbsdf",
            "absorption": {"type": "spectrum", "value": to_spectrum(mat["bands"], mat["absorption"])},
            "scattering": {"type": "spectrum", "value": to_spectrum(mat["bands"], mat["scattering"])},
            "specular_lobe_width": lobe_width,
        }

    # Einheitswürfel [0,1]^3 aus Rechtecken (Normalen zeigen nach innen),
    # danach per Instanz auf die Raummaße skaliert.
    unit = T().scale(0.5).translate([1, 1, 0])  # Rechteck [-1,1]^2 -> [0,1]^2
    faces = {
        "floor":   (T() @ unit, False),
        "ceiling": (T().translate([0, 0, 1]) @ unit, True),
        "x0":      (T().rotate(axis=[0, -1, 0], angle=90) @ unit, True),
        "x1":      (T().translate([1, 0, 1]).rotate(axis=[0, 1, 0], angle=90) @ unit, True),
        "y0":      (T().rotate(axis=[1, 0, 0], angle=90) @ unit, True),
        "y1":      (T().translate([0, 1, 0]).rotate(axis=[1, 0, 0], angle=90) @ unit, False),
    }
    group = {"type": "shapegroup"}
    for name, (to_world, flip) in faces.items():
        group[name] = {
            "type": "rectangle",
            "to_world": to_world,
            "flip_normals": flip,
            "bsdf": {"type": "ref", "id": f"bsdf_{name}"},
        }
    scene["cube"] = group
    scene["room"] = {
        "type": "instance",
        "geometry": {"type": "ref", "id": "cube"},
        "to_world": T().scale(list(dims)),
    }
    return mi.load_dict(scene)


# --------------------------------------------------------------------------- #
# Auswertung
# --------------------------------------------------------------------------- #
def statistical_rt(dims, surface_mats, freqs, m_air):
    """Nachhallzeit nach Sabine und Eyring (inkl. Luftabsorption)."""
    lx, ly, lz = dims
    V = lx * ly * lz
    areas = {"floor": lx * ly, "ceiling": lx * ly, "x0": ly * lz, "x1": ly * lz, "y0": lx * lz, "y1": lx * lz}
    S = sum(areas.values())
    A = sum(areas[n] * interp_logf(m["bands"], m["absorption"], freqs) for n, m in surface_mats.items())
    alpha_mean = A / S
    air = 4.0 * m_air * V
    sabine = 0.161 * V / (A + air)
    eyring = 0.161 * V / (-S * np.log(1.0 - np.clip(alpha_mean, 0, 0.999)) + air)
    return V, S, alpha_mean, sabine, eyring


def schroeder_edc_db(etc_band):
    edc = np.cumsum(etc_band[::-1])[::-1]
    with np.errstate(divide="ignore"):
        return 10.0 * np.log10(edc / edc[0])


def decay_time(t, edc_db, start, stop):
    """Lineare Regression des EDC zwischen start und stop dB, extrapoliert auf -60 dB."""
    mask = (edc_db <= start) & (edc_db >= stop)
    if mask.sum() < 5 or edc_db.min() > stop:
        return float("nan")
    slope, _ = np.polyfit(t[mask], edc_db[mask], 1)
    return float(-60.0 / slope) if slope < 0 else float("nan")


def metrics(etc, freqs, dt, t_direct):
    t = (np.arange(etc.shape[0]) + 0.5) * dt
    i0 = max(int(t_direct / dt) - 1, 0)  # Bin des Direktschalls
    out = []
    for k, f in enumerate(freqs):
        e = etc[:, k]
        edc = schroeder_edc_db(e)
        e_after = e[i0:]
        n50, n80 = int(round(0.050 / dt)), int(round(0.080 / dt))
        early80, late80 = e_after[:n80].sum(), e_after[n80:].sum()
        out.append({
            "frequency_hz": f,
            "EDT_s": decay_time(t, edc, 0.0, -10.0),
            "T20_s": decay_time(t, edc, -5.0, -25.0),
            "T30_s": decay_time(t, edc, -5.0, -35.0),
            "C80_dB": float(10 * np.log10(early80 / late80)) if late80 > 0 else float("nan"),
            "D50_pct": float(100 * e_after[:n50].sum() / e_after.sum()) if e_after.sum() > 0 else float("nan"),
            "dynamic_range_dB": float(-edc[np.isfinite(edc)].min()),
            # Zeitpunkt, an dem das EDC -35 dB erreicht (relativ zur Simulationsdauer)
            "t_minus35_fraction": float(t[np.argmax(edc <= -35.0)] / t[-1]) if (edc <= -35.0).any() else float("nan"),
        })
    return t, out


def plot(path, title, t, etc, freqs, results):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)
    peak = etc.max()
    for k, f in enumerate(freqs):
        with np.errstate(divide="ignore"):
            ax1.plot(t, 10 * np.log10(etc[:, k] / peak), lw=0.7, label=f"{f:g} Hz")
            ax2.plot(t, schroeder_edc_db(etc[:, k]), lw=1.2,
                     label=f"{f:g} Hz  (T30 = {results[k]['T30_s']:.2f} s)")
    ax1.set_ylim(-80, 3)
    ax1.set_ylabel("Energie-Zeit-Kurve [dB]")
    ax1.set_title(title)
    ax1.legend(ncol=3, fontsize=8)
    ax1.grid(alpha=0.3)
    ax2.set_ylim(-70, 3)
    ax2.set_xlim(0, t[-1])
    ax2.set_xlabel("Zeit [s]")
    ax2.set_ylabel("Abklingkurve (Schroeder) [dB]")
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description="Raumakustik-Simulation mit misuka")
    ap.add_argument("config", type=Path, help="Raum-Konfiguration (JSON)")
    ap.add_argument("--spp", type=int, help="Strahlen pro Frequenz (überschreibt Konfiguration)")
    ap.add_argument("--variant", default=None,
                    help="misuka-Variante, z. B. llvm_ad_acoustic (CPU), cuda_ad_acoustic (NVIDIA-GPU), scalar_acoustic")
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    args = ap.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    sim = cfg.get("simulation", {})
    bands, library = load_materials(ROOT / cfg.get("materials_file", "materials.json"))

    dims = [float(x) for x in cfg["room"]["dimensions"]]
    surface_mats = {s: resolve_material(cfg["room"]["surfaces"][s], bands, library) for s in SURFACES}
    src = np.array(cfg["source"]["position"], float)
    rcv = np.array(cfg["receiver"]["position"], float)
    src_radius = float(cfg["source"].get("radius", 0.1))
    for label, p in (("Quelle", src), ("Empfänger", rcv)):
        if np.any(p <= 0) or np.any(p >= dims):
            sys.exit(f"{label} {p.tolist()} liegt nicht innerhalb des Raums {dims}.")

    freqs = [float(f) for f in sim.get("frequencies", bands)]
    c = float(sim.get("speed_of_sound", 343.0))
    fs = float(sim.get("sampling_rate", 10000))
    spp = int(args.spp or sim.get("spp", 2**20))
    use_air = bool(sim.get("air_absorption", True))
    m_air = air_absorption_m(freqs) if use_air else np.zeros(len(freqs))

    V, S, alpha_mean, rt_sabine, rt_eyring = statistical_rt(dims, surface_mats, freqs, m_air)
    max_time = sim.get("max_time", "auto")
    if max_time == "auto":
        # Sabine unterschätzt T in nicht-diffusen Räumen (z. B. nur Decke absorbierend)
        # oft deutlich, deshalb großzügig: 2.5 x Sabine, mind. 0.5 s, max. 10 s.
        max_time = float(np.clip(2.5 * np.nanmax(rt_sabine), 0.5, 10.0))
    max_time = float(max_time)
    time_bins = int(round(max_time * fs))

    import misuka as mi
    variants = [args.variant] if args.variant else ["cuda_ad_acoustic", "llvm_ad_acoustic", "scalar_acoustic"]
    for v in variants:
        try:
            mi.set_variant(v)
            break
        except Exception:
            continue
    else:
        sys.exit(f"Keine der Varianten {variants} verfügbar.")

    print(f"misuka-Variante : {mi.variant()}")
    print(f"Raum            : {dims[0]} x {dims[1]} x {dims[2]} m  (V = {V:.1f} m³, S = {S:.1f} m²)")
    print(f"Quelle/Empfänger: {src.tolist()} -> {rcv.tolist()}  (Abstand {np.linalg.norm(src - rcv):.2f} m)")
    print(f"Simulation      : {max_time:.2f} s, {time_bins} Bins, {spp} Strahlen je Frequenz")

    scene = build_scene(mi, dims, surface_mats, src, src_radius, float(sim.get("specular_lobe_width", 0.001)))
    mic = mi.load_dict({
        "type": "microphone",
        "origin": rcv.tolist(),
        "direction": (src - rcv).tolist(),
        "film": {
            "type": "tape",
            "frequencies": ", ".join(f"{f:g}" for f in freqs),
            "time_bins": time_bins,
        },
    })
    integrator = mi.load_dict({
        "type": "acoustic_path",
        "speed_of_sound": c,
        "max_depth": int(sim.get("max_depth", -1)),
        "max_time": max_time,
        "max_energy_loss": float(sim.get("max_energy_loss", 80)),
    })

    t_start = time.time()
    etc = mi.render(scene, sensor=mic, integrator=integrator, spp=spp)
    etc = np.array(etc, dtype=np.float64).reshape(time_bins, len(freqs))
    print(f"Rechenzeit      : {time.time() - t_start:.1f} s")

    dt = 1.0 / fs
    t = (np.arange(time_bins) + 0.5) * dt
    if use_air:  # Luftdämpfung entlang des Laufwegs x = c * t
        etc *= np.exp(-np.outer(c * t, m_air))

    t_direct = float(np.linalg.norm(src - rcv)) / c
    t, res = metrics(etc, freqs, dt, t_direct)
    for k, r in enumerate(res):
        r["T_sabine_s"] = float(rt_sabine[k])
        r["T_eyring_s"] = float(rt_eyring[k])
        r["alpha_mean"] = float(alpha_mean[k])

    # Ausgabe
    print()
    hdr = f"{'f [Hz]':>8} {'EDT':>6} {'T20':>6} {'T30':>6} {'Sabine':>7} {'Eyring':>7} {'C80':>6} {'D50':>5}"
    print(hdr + "\n" + "-" * len(hdr))
    for r in res:
        print(f"{r['frequency_hz']:8g} {r['EDT_s']:6.2f} {r['T20_s']:6.2f} {r['T30_s']:6.2f} "
              f"{r['T_sabine_s']:7.2f} {r['T_eyring_s']:7.2f} {r['C80_dB']:6.1f} {r['D50_pct']:4.0f}%")
    print("(Zeiten in s, C80 in dB)")
    bad = [f"{r['frequency_hz']:g} Hz" for r in res
           if not (r["t_minus35_fraction"] < 0.7)]  # NaN zählt auch als kritisch
    if bad:
        print(f"\nWARNUNG: Abklingkurve bei {', '.join(bad)} nicht vollständig erfasst – T30 unsicher.\n"
              f"         'max_time' in der Konfiguration erhöhen (aktuell {max_time:.2f} s).")

    name = cfg.get("name", args.config.stem)
    out_dir = args.out / name
    out_dir.mkdir(parents=True, exist_ok=True)
    plot(out_dir / "abklingkurven.png", f"{name}: {dims[0]}×{dims[1]}×{dims[2]} m", t, etc, freqs, res)
    np.savetxt(out_dir / "etc.csv", np.column_stack([t, etc]), delimiter=",",
               header="time_s," + ",".join(f"{f:g}Hz" for f in freqs), comments="")
    (out_dir / "ergebnisse.json").write_text(json.dumps({
        "room": {"dimensions_m": dims, "volume_m3": V, "surface_m2": S,
                 "materials": {k: v["name"] for k, v in surface_mats.items()}},
        "source": src.tolist(), "receiver": rcv.tolist(),
        "simulation": {"variant": mi.variant(), "spp": spp, "max_time_s": max_time,
                       "sampling_rate": fs, "air_absorption": use_air},
        "results": res,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nErgebnisse in {out_dir}/")


if __name__ == "__main__":
    main()
