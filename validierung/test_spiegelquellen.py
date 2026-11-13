"""Prüfung des Path-Tracers gegen die exakte Spiegelquellen-Lösung (Quaderraum,
rein spiegelnde Wände, je Wand anderer Absorptionsgrad, mit Luftabsorption).

Für diesen Fall ist die energetische Spiegelquellenmethode (Allen & Berkley 1979)
die exakte Lösung der geometrischen Akustik – jede Abweichung wäre ein Fehler in
Geometrie/Materialzuordnung, Energiebilanz, Zeitachse oder Luftabsorption.

Aufruf:  python validierung/test_spiegelquellen.py [--spp 1048576]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import simulate as S

DIM = (6.0, 8.0, 3.0)
SRC, RCV = (4.2, 6.1, 1.6), (1.7, 2.2, 1.2)
FREQS = [500.0, 4000.0]
ALPHA = {  # je Fläche [500 Hz, 4 kHz] – bewusst unsymmetrisch
    "floor": [0.10, 0.30], "ceiling": [0.45, 0.20], "x0": [0.05, 0.15],
    "x1": [0.30, 0.10], "y0": [0.15, 0.40], "y1": [0.08, 0.05]}
C, FS, TMAX = 343.0, 10000.0, 1.2


def ism_etc(k):
    n_t = int(round(TMAX * FS))
    etc = np.zeros(n_t)
    axes = []
    for L, s, r, a0, a1 in zip(DIM, SRC, RCV, ("x0", "y0", "floor"), ("x1", "y1", "ceiling")):
        nmax = int(TMAX * C / (2 * L)) + 2
        n = np.arange(-nmax, nmax + 1)
        d, refl = [], []
        for q in (0, 1):
            d.append((1 - 2 * q) * s + 2 * n * L - r)
            refl.append((1 - ALPHA[a0][k]) ** np.abs(n - q) * (1 - ALPHA[a1][k]) ** np.abs(n))
        axes.append((np.concatenate(d), np.concatenate(refl)))
    (dx, rx), (dy, ry), (dz, rz) = axes
    m = S.air_absorption_m([FREQS[k]])[0]
    dxy2 = dx[:, None] ** 2 + dy[None, :] ** 2
    rxy = rx[:, None] * ry[None, :]
    for z, r in zip(dz, rz):
        dist = np.sqrt(dxy2 + z * z)
        ok = dist < TMAX * C
        d = dist[ok]
        e = rxy[ok] * r / (4 * np.pi * d * d)
        idx = (d / C * FS).astype(int)
        np.add.at(etc, idx[idx < n_t], (e * np.exp(-m * d))[idx < n_t])
    return etc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spp", type=int, default=2 ** 20)
    ap.add_argument("--out", type=Path, default=HERE / "ergebnisse")
    args = ap.parse_args()
    cfg = {
        "name": "spiegelquellen_test",
        "room": {"dimensions": list(DIM), "surfaces": {
            k: {"name": k, "bands": FREQS, "absorption": v, "scattering": [1e-4, 1e-4]} for k, v in ALPHA.items()}},
        "source": {"position": list(SRC)}, "receiver": {"position": list(RCV)},
        "simulation": {"frequencies": FREQS, "spp": args.spp, "max_time": TMAX, "sampling_rate": FS,
                       "speed_of_sound": C, "air_absorption": True},
    }
    p = HERE / "_spiegelquellen.json"
    p.write_text(json.dumps(cfg, indent=1))
    sys.argv = ["simulate.py", str(p), "--out", str(args.out)]
    S.main()
    sim = np.loadtxt(args.out / "spiegelquellen_test" / "standard" / "etc_empfaenger.csv", delimiter=",", skiprows=1)[:, 1:]
    dt = 1 / FS
    t_dir = float(np.linalg.norm(np.subtract(SRC, RCV))) / C
    print("\n" + "=" * 78)
    for k, f in enumerate(FREQS):
        ref = ism_etc(k)
        s = sim[:, k]
        i_sim, i_ref = int(np.argmax(s > 0)), int(np.argmax(ref > 0))
        scale = s.sum() / ref.sum()
        _, (ms,) = S.metrics(s[:, None], [f], dt, t_dir - 0.1 / C)   # Quellkugel r = 0.1 m
        _, (mr,) = S.metrics(ref[:, None], [f], dt, t_dir)
        print(f"\n{f:g} Hz: Direktschall in Bin {i_sim} (soll {i_ref}, t = {t_dir * 1000:.2f} ms); "
              f"Pegelkalibrierung Simulation/Freifeld-Referenz = {10 * np.log10(scale):+.2f} dB")
        win = slice(i_ref - 5, i_ref + 3)
        print(f"   Direktschall / Gesamtenergie: Sim {10 * np.log10(s[win].sum() / s.sum()):.2f} dB, "
              f"Spiegelquellen {10 * np.log10(ref[win].sum() / ref.sum()):.2f} dB")
        for a, b in ((0, 0.02), (0.02, 0.05), (0.05, 0.1), (0.1, 0.2), (0.2, 0.4), (0.4, 0.8)):
            sl = slice(int(a * FS), int(b * FS))
            print(f"   Energie {a * 1000:4.0f}-{b * 1000:4.0f} ms: Abweichung "
                  f"{10 * np.log10(s[sl].sum() / ref[sl].sum() / scale):+.2f} dB")
        print(f"   {'':14}{'EDT':>7}{'T20':>7}{'T30':>7}{'C80':>7}{'D50':>6}")
        for lab, m in (("Simulation", ms), ("Spiegelquellen", mr)):
            print(f"   {lab:14}{m['EDT_s']:7.3f}{m['T20_s']:7.3f}{m['T30_s']:7.3f}{m['C80_dB']:7.2f}{m['D50_pct']:6.1f}")


if __name__ == "__main__":
    main()
