"""Prüfung des Path-Tracers im diffusen Grenzfall: annähernd würfelförmiger Raum,
überall gleicher Absorptionsgrad, vollständig streuende Wände (s = 1), keine Luft-
absorption. Die exakte Lösung liegt hier zwischen der Eyring-Formel und Kuttruffs
Korrektur für die Streuung der freien Weglängen (Kuttruff, Room Acoustics, Kap. 5:
alpha* = a (1 - gamma²/2 * a), a = -ln(1 - alpha), gamma² ~ 0.34 für würfelnahe Räume);
für kleine alpha fallen alle Formeln zusammen. Sabine liefert zu lange Zeiten.

Aufruf:  python validierung/test_diffusfeld.py [--spp 262144]
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import math

import simulate as S

FREQS = [250.0, 500.0, 1000.0, 2000.0]
ALPHA = [0.05, 0.15, 0.30, 0.60]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spp", type=int, default=2 ** 18)
    ap.add_argument("--out", type=Path, default=HERE / "ergebnisse")
    args = ap.parse_args()
    mat = {"name": "diffus", "bands": FREQS, "absorption": ALPHA, "scattering": [1.0] * 4}
    cfg = {
        "name": "diffusfeld_test",
        "room": {"dimensions": [5.0, 5.6, 4.4], "surfaces": {k: mat for k in ("floor", "ceiling", "x0", "x1", "y0", "y1")}},
        "source": {"position": [1.3, 1.6, 1.5]},
        "receivers": [{"name": "e1", "position": [3.6, 4.1, 2.6]}, {"name": "e2", "position": [3.9, 1.4, 1.2]}],
        "simulation": {"frequencies": FREQS, "spp": args.spp, "max_time": 3.5, "sampling_rate": 10000,
                       "speed_of_sound": 343.0, "air_absorption": False},
    }
    p = HERE / "_diffusfeld.json"
    p.write_text(json.dumps(cfg, indent=1))
    sys.argv = ["simulate.py", str(p), "--out", str(args.out)]
    S.main()
    r = json.loads((args.out / "diffusfeld_test" / "ergebnisse.json").read_text())["scenarios"]["standard"]["receivers"]
    print("\n" + "=" * 78)
    print(f"{'alpha':>6} {'T30 e1':>7} {'T30 e2':>7} {'T20 e1':>7} {'Eyring':>7} {'Sabine':>7} {'Kuttruff':>8} {'Sim/Eyring':>11} {'Sim/Kuttruff':>13}")
    for k, a in enumerate(ALPHA):
        e1, e2 = r["e1"][k], r["e2"][k]
        m = 0.5 * (e1["T30_s"] + e2["T30_s"])
        ae = -math.log(1 - a)
        kut = e1["T_eyring_s"] / (1 - 0.171 * ae)
        print(f"{a:6.2f} {e1['T30_s']:7.3f} {e2['T30_s']:7.3f} {e1['T20_s']:7.3f} {e1['T_eyring_s']:7.3f} "
              f"{e1['T_sabine_s']:7.3f} {kut:8.3f} {100 * (m / e1['T_eyring_s'] - 1):+10.1f}% {100 * (m / kut - 1):+12.1f}%")


if __name__ == "__main__":
    main()
