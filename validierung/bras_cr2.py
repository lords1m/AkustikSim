"""Vergleich mit dem BRAS-Benchmark, Szene CR2 "small room (seminar room)".

BRAS – Benchmark for Room Acoustical Simulation (TU Berlin / RWTH Aachen),
Aspöck, Brinkmann, Ackermann, Weinzierl, Vorländer, DOI 10.14279/depositonce-6726.3.
Die Eingangsdaten in bras_cr2_daten.json stammen unverändert aus der Datenbank:
  * Eckpunkte des 3D-Modells (Geometry/CR2.skp), Quell- und Mikrofonpositionen
  * "fitted estimates" der Absorptions-/Streugrade (3 Surface descriptions/_csv)
  * gemessene Kennwerte T20, EDT, C80, D50, Mittel über 2 Quellen x 5 Mikrofone
    (4 Additional data/Room acoustic parameters/data)

Aufruf:  python validierung/bras_cr2.py [--spp 262144]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import simulate as S
from test_auswertung import iso9613_alpha_db_per_km

D = json.loads((HERE / "bras_cr2_daten.json").read_text(encoding="utf-8"))
FREQS = [100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000]
H = 2.988
# Fensternischen: im Original 3 Scheiben je ~1.53 x 2.118 m (zusammen 9.75 m²) hinter
# 0.148 m tiefen Nischen. simulate.py kennt nur raumhohe Wandflächen, daher flächengleiche
# raumhohe Nischen (Breite = 9.75 / 3 / H) an den Original-Positionen.
W_WIN = 9.75 / 3 / H
Y_WALL, Y_GLASS = 4.1894, 4.3374


def footprint():
    pts = [(-3.0365, -2.8906), (-1.6165, -2.8906), (-1.6165, -4.2546), (3.0935, -4.2546),
           (3.0935, -3.6946), (2.4885, -3.6946), (2.5185, -1.6946), (3.1315, -1.6946),
           (3.1535, 3.8114), (2.8685, 3.8154), (2.8685, Y_WALL)]
    for xc in (2.032, -0.006, -2.0635):          # Nischenmitten aus dem 3D-Modell
        a, b = xc + W_WIN / 2, xc - W_WIN / 2
        pts += [(a, Y_WALL), (a, Y_GLASS), (b, Y_GLASS), (b, Y_WALL)]
    pts += [(-2.8845, Y_WALL), (-2.8845, 3.7854), (-3.0365, 3.7854)]
    return [list(p) for p in pts]


def config(src_name, spp):
    return {
        "name": f"bras_cr2_{src_name}",
        "materials_file": "validierung/_bras_cr2_materials.json",
        "room": {
            "type": "grundriss", "height": H, "footprint": footprint(),
            "materials": {"boden": "mat_CR2_floor", "decke": "mat_CR2_ceiling", "waende": "mat_CR2_concrete"},
            "wall_rules": [
                {"name": "fenster", "material": "mat_CR2_windows",
                 "near_line": [[-3, Y_GLASS], [3, Y_GLASS]], "tolerance": 0.01},
                {"name": "putz_seitenwand_a", "material": "mat_CR2_plaster",
                 "near_line": [[-3.0365, -3], [-3.0365, 4]], "tolerance": 0.01},
                {"name": "putz_stirnwand", "material": "mat_CR2_plaster",
                 "near_line": [[-2, -4.2546], [3, -4.2546]], "tolerance": 0.01},
                {"name": "putz_stirnwand_versatz", "material": "mat_CR2_plaster",
                 "near_line": [[-1.6165, -4.3], [-1.6165, -2.8]], "tolerance": 0.01},
            ],
        },
        "source": {"position": D["sources"][src_name]},
        "receivers": [{"name": k, "position": v} for k, v in D["receivers"].items()],
        "simulation": {"frequencies": FREQS, "spp": spp, "max_time": 5.0, "sampling_rate": 10000,
                       "speed_of_sound": 343.2, "air_absorption": True},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spp", type=int, default=2 ** 18)
    ap.add_argument("--out", type=Path, default=HERE / "ergebnisse")
    ap.add_argument("--reuse", action="store_true", help="vorhandene Ergebnisse nur auswerten")
    args = ap.parse_args()

    mats = {"_bands": D["material_bands_hz"]}
    mats.update(D["materials_fitted"])
    (HERE / "_bras_cr2_materials.json").write_text(json.dumps(mats), encoding="utf-8")
    # Luftabsorption für das Raumklima der Messung (19.5 °C, 41.7 % r. F.) nach ISO 9613-1
    S.AIR_ABSORPTION_DB_PER_KM = {f: iso9613_alpha_db_per_km(f, 19.5, 41.7) for f in [50] + FREQS + [8000]}

    res = {}
    for src in D["sources"]:
        cfg_path = HERE / f"_bras_cr2_{src}.json"
        cfg_path.write_text(json.dumps(config(src, args.spp), indent=1), encoding="utf-8")
        if not args.reuse:
            sys.argv = ["simulate.py", str(cfg_path), "--out", str(args.out)]
            S.main()
        res[src] = json.loads((args.out / f"bras_cr2_{src}" / "ergebnisse.json").read_text())["scenarios"]["standard"]

    first = next(iter(res.values()))
    print("\n" + "=" * 78)
    print(f"Modell: V = {first['volume_m3']:.1f} m³ (BRAS: 146.1), S = {first['surface_m2']:.1f} m² (BRAS: 202.5)")
    recs = [r for s in res.values() for r in s["receivers"].values()]
    ref = D["reference"]
    rf = ref["frequencies_hz"]
    out = {"frequencies_hz": FREQS}
    print(f"\n{'f':>5} | {'T20 sim':>7} {'mess':>5} {'Δ%':>5} | {'EDT sim':>7} {'mess':>5} {'Δ%':>5} | "
          f"{'C80 sim':>7} {'mess':>5} {'Δ':>5} | {'D50 sim':>7} {'mess':>5} {'Δ':>5} | {'Eyring':>6}")
    for k, f in enumerate(FREQS):
        j = rf.index(f)
        m = {p: float(np.mean([r[k][p] for r in recs])) for p in ("T20_s", "EDT_s", "C80_dB", "D50_pct", "T_eyring_s")}
        for p in m:
            out.setdefault(p, []).append(m[p])
        t, e, c, d = ref["T20_s"][j], ref["EDT_s"][j], ref["C80_dB"][j], ref["D50_pct"][j]
        print(f"{f:5d} | {m['T20_s']:7.2f} {t:5.2f} {100 * (m['T20_s'] / t - 1):+5.0f} | "
              f"{m['EDT_s']:7.2f} {e:5.2f} {100 * (m['EDT_s'] / e - 1):+5.0f} | "
              f"{m['C80_dB']:7.1f} {c:5.1f} {m['C80_dB'] - c:+5.1f} | "
              f"{m['D50_pct']:7.0f} {d:5.0f} {m['D50_pct'] - d:+5.0f} | {m['T_eyring_s']:6.2f}")
    # Gegenrechnung: Eyring mit den offiziellen BRAS-Flächen (S = 202.53 m², V = 146.1 m³).
    # Die "fitted estimates" wurden genau so an die Messung angepasst -> muss die Messung treffen.
    # Das hier simulierte Modell ist vereinfacht (ohne Leuchten, Heizkörper, Fensterlaibungen,
    # Unterzug) und hat deshalb weniger Fläche -> sein Eyring-Wert liegt entsprechend höher.
    area = D["bras_surface_areas_m2"]
    mb, mf = D["material_bands_hz"], D["materials_fitted"]
    m_air = S.air_absorption_m(FREQS)
    print(f"\n{'f':>5} | {'T20 mess':>8} {'Eyring BRAS-Flächen':>20} | {'T20 sim':>7} {'Eyring Modell':>14} {'Sim/Eyring':>11}")
    out["sim_over_eyring_pct"] = []
    for k, f in enumerate(FREQS):
        a_mean = sum(area[n] * mf[n]["absorption"][mb.index(f)] for n in area) / sum(area.values())
        ey = 0.161 * 146.1 / (-sum(area.values()) * np.log(1 - a_mean) + 4 * m_air[k] * 146.1)
        dev = 100 * (out["T20_s"][k] / out["T_eyring_s"][k] - 1)
        out["sim_over_eyring_pct"].append(dev)
        print(f"{f:5d} | {ref['T20_s'][rf.index(f)]:8.2f} {ey:20.2f} | {out['T20_s'][k]:7.2f} "
              f"{out['T_eyring_s'][k]:14.2f} {dev:+10.1f}%")
    sel = [FREQS.index(f) for f in FREQS if f >= 250]
    jj = [rf.index(FREQS[i]) for i in sel]
    dT = 100 * (np.array(out["T20_s"])[sel] / np.array(ref["T20_s"])[jj] - 1)
    dE = 100 * (np.array(out["EDT_s"])[sel] / np.array(ref["EDT_s"])[jj] - 1)
    dC = np.array(out["C80_dB"])[sel] - np.array(ref["C80_dB"])[jj]
    dD = np.array(out["D50_pct"])[sel] - np.array(ref["D50_pct"])[jj]
    print(f"\nMittlere |Abweichung| 250 Hz - 5 kHz:  T20 {np.abs(dT).mean():.1f} %   EDT {np.abs(dE).mean():.1f} %   "
          f"C80 {np.abs(dC).mean():.2f} dB   D50 {np.abs(dD).mean():.1f} %-Punkte")
    print("Wahrnehmungsschwellen (JND, ISO 3382-1 Tab. A.1): T/EDT 5 %, C80 1 dB, D50 5 %-Punkte")
    (args.out / "bras_cr2_vergleich.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
