"""Prüfung der Auswertung (ohne Path-Tracer) gegen Normwerte und geschlossene Lösungen.

1. Luftabsorption gegen ISO 9613-1 (Gl. 3-5, exakte Berechnung für reine Töne)
2. EDT/T20/T30/C80/D50 gegen die geschlossene Lösung eines ideal exponentiellen
   Abklingens (ISO 3382-1, Anhang A: Definitionen)
3. Sabine/Eyring gegen Handrechnung
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import simulate as S


def iso9613_alpha_db_per_km(f, T_c=20.0, rh=50.0, p_kpa=101.325):
    """ISO 9613-1:1993, Gl. (3)-(5) und Anhang B (Sättigungsdampfdruck)."""
    T, T0, T01, pr = T_c + 273.15, 293.15, 273.16, 101.325
    psat = pr * 10 ** (-6.8346 * (T01 / T) ** 1.261 + 4.6151)
    h = rh * (psat / pr) / (p_kpa / pr)
    frO = (p_kpa / pr) * (24 + 4.04e4 * h * (0.02 + h) / (0.391 + h))
    frN = (p_kpa / pr) * (T / T0) ** -0.5 * (9 + 280 * h * math.exp(-4.170 * ((T / T0) ** (-1 / 3) - 1)))
    a = 8.686 * f ** 2 * (1.84e-11 * (pr / p_kpa) * (T / T0) ** 0.5 + (T / T0) ** -2.5 * (
        0.01275 * math.exp(-2239.1 / T) / (frO + f ** 2 / frO)
        + 0.1068 * math.exp(-3352.0 / T) / (frN + f ** 2 / frN)))
    return a * 1000.0


def test_air():
    print("1) Luftabsorption 20 °C / 50 % r. F. [dB/km]")
    print(f"   {'f':>6} {'Code':>7} {'ISO 9613-1':>11} {'Abw.':>7}")
    worst = 0.0
    for f, v in sorted(S.AIR_ABSORPTION_DB_PER_KM.items()):
        ref = iso9613_alpha_db_per_km(f)
        worst = max(worst, abs(v - ref) / ref)
        print(f"   {f:6d} {v:7.2f} {ref:11.3f} {100 * (v - ref) / ref:+6.1f}%")
    # m = alpha[dB/m] / (10 lg e)
    m = S.air_absorption_m([1000.0])[0]
    assert abs(m - 4.7e-3 / 4.342945) < 1e-9
    return worst


def test_metrics():
    print("\n2) Raumakustische Kennwerte, ideal exponentielles Abklingen (fs = 10 kHz)")
    fs, dt = 10000.0, 1e-4
    rows = []
    for T in (0.3, 0.6, 1.2, 2.5):
        for t_direct in (0.0, 0.0137):
            for tmax_factor in (2.5, 1.2):
                n = int(round(tmax_factor * T * fs))
                t = (np.arange(n) + 0.5) * dt
                e = np.where(t >= t_direct, np.exp(-13.8155 * (t - t_direct) / T), 0.0)
                _, res = S.metrics(e[:, None], [1000.0], dt, t_direct)
                r = res[0]
                k = 6 * math.log(10) / T
                c80 = 10 * math.log10(math.exp(k * 0.08) - 1)
                d50 = 100 * (1 - math.exp(-k * 0.05))
                rows.append((T, t_direct, tmax_factor, r["EDT_s"], r["T20_s"], r["T30_s"],
                             r["C80_dB"] - c80, r["D50_pct"] - d50))
    print(f"   {'T soll':>6} {'t_dir':>6} {'tmax/T':>6} {'EDT':>6} {'T20':>6} {'T30':>6} {'ΔC80 dB':>8} {'ΔD50 %':>7}")
    for r in rows:
        print(f"   {r[0]:6.2f} {r[1]:6.4f} {r[2]:6.1f} {r[3]:6.3f} {r[4]:6.3f} {r[5]:6.3f} {r[6]:+8.3f} {r[7]:+7.2f}")
    return rows


def test_statistical():
    print("\n3) Sabine/Eyring, Quader 6 x 8 x 3 m, alpha = 0.2 überall, ohne Luft")
    surfs, _ = S.build_shoebox({"dimensions": [6, 8, 3], "surfaces": {k: "m" for k in
                                ("floor", "ceiling", "x0", "x1", "y0", "y1")}})
    mats = {"m": {"bands": [125, 4000], "absorption": [0.2, 0.2]}}
    V, A_tot, am, sab, eyr = S.statistical_rt(surfs, mats, [1000.0], np.zeros(1))
    V0, S0 = 144.0, 2 * (48 + 18 + 24)
    k = 24 * math.log(10) / 343.0
    print(f"   V = {V:.3f} (soll {V0}), S = {A_tot:.3f} (soll {S0})")
    print(f"   Sabine {sab[0]:.4f} s (soll {k * V0 / (0.2 * S0):.4f}),  "
          f"Eyring {eyr[0]:.4f} s (soll {k * V0 / (-S0 * math.log(0.8)):.4f})")


if __name__ == "__main__":
    test_air()
    test_metrics()
    test_statistical()
