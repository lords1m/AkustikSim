"""Prüfung von AkustikSim nach dem Vorbild von DIN 38457:2025-05
("Software für die Berechnung von Schall in Arbeitsräumen – Qualitätssicherung
der implementierten Verfahren"), Testaufgaben T01 bis T15.

Jede Aufgabe wird als normale Raum-Konfiguration für simulate.py erzeugt und über
simulate.main() gerechnet. Sollwerte und Toleranzen stammen aus der Norm.

Nicht bearbeitbar sind T09, T11, T14 und T15: sie verlangen Beugung an Schirmkanten,
die das Programm nicht berechnet. Der STI (T12, T13) ist keine Programmfunktion; er
wird hier im Prüfskript aus der vom Programm gelieferten Energie-Zeit-Kurve gebildet.

Aufruf:
    python validierung/din38457.py                 # alle bearbeitbaren Aufgaben (ca. 2 h auf 4 Kernen)
    python validierung/din38457.py --tasks T04,T05 # Auswahl
    python validierung/din38457.py --report        # nur Bericht aus vorhandenen Ergebnissen
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import simulate as S

OUT = HERE / "ergebnisse" / "din38457"
F7 = [125, 250, 500, 1000, 2000, 4000, 8000]
F6 = F7[:6]
A_W = np.array([S.A_WEIGHTING_DB[f] for f in F7])
CLIMATE = {"temperature_c": 20.0, "relative_humidity_pct": 60.0, "speed_of_sound": 343.0,
           "air_absorption": True, "sampling_rate": 10000}
# Tabelle 22 nennt A-bewertete Bandpegel (Summe 70 dB(A)); das Programm erwartet lineare Pegel.
SPEECH_LW = (np.array([56.8, 64.3, 66.0, 63.2, 58.4, 52.2, 44.1]) - A_W).tolist()


def mat(name, alpha, s, bands=F7):
    a = alpha if isinstance(alpha, (list, tuple)) else [alpha] * len(bands)
    sc = s if isinstance(s, (list, tuple)) else [s] * len(bands)
    return {"name": name, "bands": list(bands), "absorption": list(a), "scattering": list(sc)}


def shoebox(dims, m):
    surf = m if "floor" in m else {k: m for k in ("floor", "ceiling", "x0", "x1", "y0", "y1")}
    return {"dimensions": list(dims), "surfaces": surf}


def run(name, room, source, receivers, freqs, spp, max_time, reuse):
    """Rechnet eine Konfiguration und gibt {Empfänger: [Ergebnis je Frequenz]} plus ETC zurück."""
    res_file = OUT / name / "ergebnisse.json"
    if not (reuse and res_file.exists()):
        cfg = {"name": name, "room": room, "source": source,
               "receivers": [{"name": k, "position": list(v)} for k, v in receivers.items()],
               "simulation": dict(CLIMATE, frequencies=freqs, spp=int(spp), max_time=max_time)}
        OUT.mkdir(parents=True, exist_ok=True)
        p = OUT / f"_{name}.json"
        p.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
        sys.argv = ["simulate.py", str(p), "--out", str(OUT)]
        S.main()
    sc = json.loads(res_file.read_text())["scenarios"]["standard"]
    return sc


def etc_of(name, receiver):
    a = np.loadtxt(OUT / name / "standard" / f"etc_{receiver}.csv", delimiter=",", skiprows=1)
    return a[:, 0], a[:, 1:]


def a_sum(levels, freqs=F7):
    w = np.array([S.A_WEIGHTING_DB[f] for f in freqs])
    return float(10 * np.log10(np.sum(10 ** (0.1 * (np.asarray(levels) + w)))))


def spp_free_field(r):
    """Im Freifeld trifft nur der Bruchteil (R / 2r)² der Strahlen die Quellkugel (R = 0,1 m)."""
    return int(max(2 ** 20, 1.0e6 * r * r))


# --------------------------------------------------------------------------- #
# STI nach DIN EN IEC 60268-16 (männlicher Sprecher) – Auswertung im Prüfskript
# --------------------------------------------------------------------------- #
STI_FM = [0.63, 0.8, 1.0, 1.25, 1.6, 2.0, 2.5, 3.15, 4.0, 5.0, 6.3, 8.0, 10.0, 12.5]
STI_ALPHA = [0.085, 0.127, 0.230, 0.233, 0.309, 0.224, 0.173]
STI_BETA = [0.085, 0.078, 0.065, 0.011, 0.047, 0.095]
STI_ART = [46.0, 27.0, 12.0, 6.5, 7.5, 8.0, 12.0]            # Hörschwelle je Oktavband, dB


def sti_from_mtf(m, levels=None, noise=None):
    """m: Matrix 14 x 7 (Modulationsfrequenz x Oktavband). levels/noise: Oktavpegel in dB."""
    m = np.array(m, float)
    if levels is not None:
        lev = np.asarray(levels, float)
        i_sig = 10 ** (0.1 * lev)
        i_n = 10 ** (0.1 * np.asarray(noise, float)) if noise is not None else np.zeros(7)
        i_tot = i_sig + i_n
        l_tot = 10 * np.log10(i_tot)
        i_am = np.zeros(7)
        for k in range(1, 7):                                  # Verdeckung durch das nächsttiefere Band
            L = l_tot[k - 1]
            amdb = (0.5 * L - 65 if L < 63 else 1.8 * L - 146.9 if L < 67 else 0.5 * L - 59.8 if L < 100 else -10.0)
            i_am[k] = i_tot[k - 1] * 10 ** (0.1 * amdb)
        i_rt = 10 ** (0.1 * np.array(STI_ART))
        m = m * (i_sig / (i_sig + i_n + i_am + i_rt))[None, :]
    m = np.clip(m, 1e-6, 1 - 1e-6)
    snr = np.clip(10 * np.log10(m / (1 - m)), -15, 15)
    mti = ((snr + 15) / 30).mean(axis=0)
    return float(np.dot(STI_ALPHA, mti) - np.dot(STI_BETA, np.sqrt(mti[:-1] * mti[1:])))


def mtf_from_etc(t, etc):
    e = etc / etc.sum(axis=0, keepdims=True)
    return np.array([np.abs((e * np.exp(-2j * np.pi * fm * t)[:, None]).sum(axis=0)) for fm in STI_FM])


def mtf_from_t(T):
    return np.array([[1 / math.sqrt(1 + (2 * math.pi * fm * Tk / 13.8) ** 2) for Tk in T] for fm in STI_FM])


# --------------------------------------------------------------------------- #
# Testaufgaben
# --------------------------------------------------------------------------- #
T01_R = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 16, 18, 20]
T01_SOLL = [88.97, 82.93, 79.38, 76.86, 74.90, 73.29, 71.93, 70.75, 69.70, 68.76, 67.14, 65.76, 64.55, 63.49, 62.53]
T03_SOLL = [89.6, 84.3, 81.2, 78.9, 77.0, 75.5, 74.2, 73.0, 72.0, 71.1, 69.5, 68.1, 66.9, 65.9, 64.9]
T02_POINTS = [(1.00, 1.00, 19.00), (3.39, 3.01, 18.73), (5.72, 4.96, 17.91), (7.89, 6.79, 16.59),
              (9.86, 8.44, 14.79), (14.79, 1.00, 12.57), (14.58, 3.39, 12.57), (13.96, 5.72, 12.57),
              (12.94, 7.89, 12.57), (11.56, 9.86, 12.57), (9.86, 11.56, 12.57), (7.89, 12.94, 12.57),
              (5.72, 13.96, 12.57), (3.39, 14.58, 12.57), (1.00, 14.79, 12.57), (12.94, 11.02, 10.00),
              (13.96, 11.87, 7.16), (14.58, 12.39, 4.13), (14.79, 12.57, 1.00)]


def free_field(tag, floor, soll, reuse, scale):
    absorber = mat("absorber", 1.0, 0.0)
    surf = {k: absorber for k in ("ceiling", "x0", "x1", "y0", "y1")}
    surf["floor"] = floor
    rows = []
    for r, ls in zip(T01_R, soll):
        d = r / math.sqrt(2)
        sc = run(f"{tag}_r{r:02d}", shoebox([20, 20, 6], surf), {"position": [1, 1, 1], "power_level_db": 93.0},
                 {"R": (1 + d, 1 + d, 1)}, F7, spp_free_field(r) * scale, 0.5, reuse)
        la = sc["LpA_dB"]["R"]
        rows.append({"r": r, "soll": ls, "ist": la, "diff": la - ls})
    return {"rows": rows, "tol": 0.2, "ok": all(abs(x["diff"]) <= 0.2 for x in rows)}


def t01(reuse, scale):
    return free_field("T01", mat("absorber", 1.0, 0.0), T01_SOLL, reuse, scale)


def t03(reuse, scale):
    return free_field("T03", mat("boden", [0.10, 0.20, 0.30, 0.40, 0.30, 0.20, 0.10], 0.0), T03_SOLL, reuse, scale)


def t02(reuse, scale):
    rows = []
    for n, p in enumerate(T02_POINTS, 1):
        sc = run(f"T02_p{n:02d}", shoebox([20, 20, 20], mat("absorber", 1.0, 0.0)),
                 {"position": [1, 1, 1], "power_level_db": 93.0}, {"R": p}, F7, spp_free_field(18) * 0.6 * scale, 0.5, reuse)
        la = sc["LpA_dB"]["R"]
        rows.append({"n": n, "soll": 63.5, "ist": la, "diff": la - 63.5})
    return {"rows": rows, "tol": 0.2, "ok": all(abs(x["diff"]) <= 0.2 for x in rows)}


HALL_SRC = {"position": [5.5, 5.5, 3.0], "power_level_db": 100.0}
HALL_RCV = {"R1": (1, 1, 1), "R2": (2, 5, 2.5), "R3": (5, 2, 3)}
HALL_L_SOLL = [95.5, 95.5, 95.3, 95.2, 94.9, 93.9]
HALL_T_SOLL = [3.16, 3.11, 3.03, 2.92, 2.73, 2.18]
T06_T_SOLL = [2.23, 2.20, 2.16, 2.11, 2.00, 1.69]


def hall_room(obstacles=()):
    wall = "wand_diffus"
    room = {"type": "grundriss", "height": 6.0, "footprint": [[0, 0], [6, 0], [6, 6], [0, 6]],
            "materials": {"boden": mat("boden_spiegelnd", 0.05, 0.0), "decke": mat(wall, 0.05, 1.0),
                          "waende": mat(wall, 0.05, 1.0)},
            "obstacles": list(obstacles)}
    return room


def hall(name, obstacles, reuse, scale):
    return run(name, hall_room(obstacles), HALL_SRC, HALL_RCV, F7, 2 ** 18 * scale, 6.0, reuse)


def mean_over_receivers(sc, key, n=6):
    return [float(np.mean([sc["receivers"][r][k][key] for r in sc["receivers"]])) for k in range(n)]


def t04(reuse, scale):
    sc = hall("T04_hallraum", [], reuse, scale)
    ist = mean_over_receivers(sc, "Lp_dB")
    diff = [a - b for a, b in zip(ist, HALL_L_SOLL)]
    return {"soll": HALL_L_SOLL, "ist": ist, "diff": diff, "tol": 0.5,
            "einzel": {r: [x["Lp_dB"] for x in v[:6]] for r, v in sc["receivers"].items()},
            "ok": all(abs(d) <= 0.5 for d in diff)}


def rt_task(sc, soll):
    ist = mean_over_receivers(sc, "T30_s")
    diff = [a - b for a, b in zip(ist, soll)]
    return {"soll": soll, "ist": ist, "diff": diff, "tol": 0.1, "T20": mean_over_receivers(sc, "T20_s"),
            "einzel": {r: [x["T30_s"] for x in v[:6]] for r, v in sc["receivers"].items()},
            "ok": all(abs(d) <= 0.1 for d in diff)}


def t05(reuse, scale):
    return rt_task(hall("T04_hallraum", [], True if (OUT / "T04_hallraum" / "ergebnisse.json").exists() else reuse, scale),
                   HALL_T_SOLL)


T06_PLATE = [{"name": "prueffläche", "height": 0.03, "material": mat("pruefflaeche", 0.5, 0.0),
              "footprint": [[1.5, 1.5], [4.2, 1.5], [4.2, 5.1], [1.5, 5.1]]}]


def t06(reuse, scale):
    return rt_task(hall("T06_prueffläche", T06_PLATE, reuse, scale), T06_T_SOLL)


def slab(p, q, thickness):
    """Dünne Platte zwischen zwei Grundrisspunkten als Polygon."""
    p, q = np.array(p, float), np.array(q, float)
    d = (q - p) / np.linalg.norm(q - p)
    n = np.array([-d[1], d[0]]) * thickness / 2
    return [list(p + n), list(q + n), list(q - n), list(p - n)]


def t07_obstacles():
    frame = [(2.45, 0.95), (4.79, 2.30), (2.99, 5.42), (0.65, 4.07)]
    baffles = [((2.65, 1.07), (0.85, 4.18)), ((3.04, 1.29), (1.24, 4.41)), ((3.43, 1.52), (1.63, 4.63)),
               ((3.82, 1.74), (2.02, 4.86)), ((4.21, 1.97), (2.41, 5.08)), ((4.60, 2.19), (2.80, 5.31))]
    obs = [{"name": f"rahmen{i}", "group": "rahmen", "height": 0.45, "material": mat("rahmen", 0.0, 0.0),
            "footprint": slab(frame[i], frame[(i + 1) % 4], 0.01)} for i in range(4)]
    obs += [{"name": f"kulisse{i}", "group": "kulissen", "height": 0.45, "material": mat("kulisse", 1.0, 0.0),
             "footprint": slab(p, q, 0.01)} for i, (p, q) in enumerate(baffles)]
    return obs


def t07(reuse, scale):
    sc = hall("T07_kulissen", t07_obstacles(), reuse, scale)
    t2 = mean_over_receivers(sc, "T30_s")
    alpha = [0.163 * 216.0 / 9.72 * (1 / b - 1 / a) for a, b in zip(HALL_T_SOLL, t2)]
    return {"T1": HALL_T_SOLL, "T2": t2, "alpha": alpha, "alpha_mittel": float(np.mean(alpha)), "soll": 0.84,
            "tol": 0.1, "ok": all(abs(a - 0.84) <= 0.1 for a in alpha)}


def t08(reuse, scale):
    wall = mat("diffus", 0.05, 1.0)
    base = {"type": "grundriss", "height": 6.0, "footprint": [[0, 0], [12, 0], [12, 6], [0, 6]],
            "materials": {"boden": wall, "decke": wall, "waende": wall}}
    x0, x1 = 5.99, 6.01                                      # Trennwand, 2 cm dick

    def part(name, y0, y1, z0, h):
        return {"name": name, "group": "trennwand", "z0": z0, "height": h, "material": wall,
                "footprint": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]}

    closed = dict(base, obstacles=[part("zu", 0, 6, 0, 6)])
    opened = dict(base, obstacles=[part("links", 0, 2, 0, 6), part("rechts", 4, 6, 0, 6),
                                   part("unten", 2, 4, 0, 2), part("oben", 2, 4, 4, 6)])
    src = {"position": [5.0, 1.0, 4.0], "power_level_db": 100.0}
    r1 = {"R11": (2.81, 2.81, 2.81), "R12": (3.39, 3.39, 3.39), "R13": (3.96, 3.96, 3.96)}
    r2 = {"R21": (8.81, 2.81, 2.81), "R22": (9.39, 3.39, 3.39), "R23": (9.96, 3.96, 3.96)}
    a = run("T08_geschlossen", closed, src, r1, F6, 2 ** 18 * scale, 6.0, reuse)
    b = run("T08_offen", opened, src, {**r1, **r2}, F6, 2 ** 18 * scale, 6.0, reuse)

    def mean(sc, names):
        return np.array([np.mean([sc["receivers"][r][k]["Lp_dB"] for r in names]) for k in range(6)])

    l1c, l1o, l2o = mean(a, r1), mean(b, r1), mean(b, r2)
    d11, d12 = l1c - l1o, l1o - l2o
    return {"L1_zu": l1c.tolist(), "L1_offen": l1o.tolist(), "L2_offen": l2o.tolist(),
            "dL11": d11.tolist(), "dL12": d12.tolist(), "dL11_mittel": float(d11.mean()),
            "dL12_mittel": float(d12.mean()), "soll": [1.0, 5.6], "tol": 0.3,
            "ok": abs(d11.mean() - 1.0) <= 0.3 and abs(d12.mean() - 5.6) <= 0.3}


T10_R = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 16]


def t10(reuse, scale):
    a_s = [0.03, 0.04, 0.04, 0.05, 0.05, 0.06]
    a_w = [0.06, 0.07, 0.08, 0.08, 0.09, 0.11]
    a_c = [0.28, 0.34, 0.65, 0.87, 0.88, 0.99]
    obs = []
    for j in range(9):
        y = 1.88 + 3.34 * j
        skip = min(range(8), key=lambda i: abs(1.88 + 3.75 * i - y))   # Quader auf der Diagonalen entfällt
        for i in range(8):
            if i == skip:
                continue
            x = 1.88 + 3.75 * i
            obs.append({"name": f"q{i}{j}", "group": "quader", "height": 5.0, "material": mat("quader", a_s, 1.0, F6),
                        "footprint": [[x - .75, y - .75], [x + .75, y - .75], [x + .75, y + .75], [x - .75, y + .75]]})
    room = {"type": "grundriss", "height": 6.0, "footprint": [[0, 0], [30, 0], [30, 30], [0, 30]],
            "materials": {"boden": mat("boden", a_w, 0.0, F6), "decke": mat("decke", a_c, 0.0, F6),
                          "waende": mat("wand", a_w, 0.0, F6)}, "obstacles": obs}
    rcv = {f"R{r:02d}": (3 + r / math.sqrt(2), 3 + r / math.sqrt(2), 1.5) for r in T10_R}
    sc = run("T10_flachraum", room, {"position": [3, 3, 1.5], "power_level_db": 93.7}, rcv, F6,
             2 ** 21 * scale, 2.0, reuse)
    la = [sc["LpA_dB"][f"R{r:02d}"] for r in T10_R]
    dlf = [(L - 100) + 11 + 20 * math.log10(r) for L, r in zip(la, T10_R)]

    def rng(n, m):
        num = sum((dlf[i] + dlf[i - 1]) * math.log10(T10_R[i] / T10_R[i - 1]) for i in range(n + 1, m + 1))
        return num / (2 * math.log10(T10_R[m] / T10_R[n]))

    nah, mittel = rng(0, 4), rng(4, 12)
    return {"r": T10_R, "LA": la, "DLf": dlf, "DLf_nah": nah, "DLf_mittel": mittel, "soll": [4.2, 8.0], "tol": 0.5,
            "n_quader": len(obs), "ok": abs(nah - 4.2) <= 0.5 and abs(mittel - 8.0) <= 0.5}


def t12(reuse, scale):
    out = {"rows": [], "ok": True}
    for tag, name, (lo, hi), t_norm, sti_norm in (
            ("T05", "T04_hallraum", (0.38, 0.44), [3.16, 3.11, 3.03, 2.92, 2.73, 2.18, 1.22], 0.41),
            ("T06", "T06_prueffläche", (0.44, 0.50), [2.18, 2.15, 2.11, 2.06, 1.96, 1.66, 1.04], 0.47),
            ("T07", "T07_kulissen", (0.46, 0.52), [1.83, 1.81, 1.78, 1.74, 1.67, 1.45, 0.95], 0.49)):
        if not (OUT / name / "ergebnisse.json").exists():
            continue
        t, etc = etc_of(name, "R1")
        sti = sti_from_mtf(mtf_from_etc(t, etc))
        row = {"raum": tag, "soll": [lo, hi], "ist": sti, "kontrolle_formel": sti_from_mtf(mtf_from_t(t_norm)),
               "norm_tabelle": sti_norm, "ok": lo <= sti <= hi}
        out["rows"].append(row)
        out["ok"] &= row["ok"]
    out["ok"] = bool(out["ok"] and len(out["rows"]) == 3)
    return out


def t13(reuse, scale):
    wall = mat("wand", 0.05, 0.15)
    inner, outer = mat("schirm_innen", 1.0, 0.0), mat("schirm_aussen", 0.05, 0.0)
    d = 0.01                                                   # zwei aneinanderliegende 1-cm-Platten
    obs = [
        {"name": "innen", "height": 4.0, "material": inner,
         "footprint": [[6 - d, 1.5], [6, 1.5], [6, 6], [1.5, 6], [1.5, 6 - d], [6 - d, 6 - d]]},
        {"name": "aussen", "height": 4.0, "material": outer,
         "footprint": [[6, 1.5], [6 + d, 1.5], [6 + d, 6 + d], [1.5, 6 + d], [1.5, 6], [6, 6]]},
    ]
    room = {"type": "grundriss", "height": 6.0, "footprint": [[0, 0], [20, 0], [20, 15], [0, 15]],
            "materials": {"boden": wall, "decke": wall, "waende": wall}, "obstacles": obs}
    out = {"rows": [], "ok": True}
    for tag, s, r, (l_lo, l_hi), (s_lo, s_hi) in (("Q1-R1", (5, 3, 1.5), (2, 3, 1.5), (55.0, 57.0), (0.65, 0.75)),
                                                   ("Q2-R2", (14, 9, 1.5), (11.2, 9, 1.5), (57.0, 59.0), (0.40, 0.50))):
        name = "T13_" + tag.replace("-", "_")
        sc = run(name, room, {"position": list(s), "power_level_db": SPEECH_LW}, {"R": r}, F7, 2 ** 21 * scale, 5.0, reuse)
        lp = [x["Lp_dB"] for x in sc["receivers"]["R"]]
        t, etc = etc_of(name, "R")
        sti = sti_from_mtf(mtf_from_etc(t, etc), levels=lp)
        row = {"variante": tag, "LpA": sc["LpA_dB"]["R"], "LpA_soll": [l_lo, l_hi], "STI": sti, "STI_soll": [s_lo, s_hi],
               "T30": [x["T30_s"] for x in sc["receivers"]["R"]]}
        row["ok"] = bool(l_lo <= row["LpA"] <= l_hi and s_lo <= sti <= s_hi)
        out["rows"].append(row)
        out["ok"] &= row["ok"]
    return out


TASKS = {"T01": t01, "T02": t02, "T03": t03, "T04": t04, "T05": t05, "T06": t06, "T07": t07, "T08": t08,
         "T10": t10, "T12": t12, "T13": t13}
NOT_POSSIBLE = {"T09": "Beugung an der Schirmkante im Freifeld – nicht implementiert",
                "T11": "Abschirmung mit Beugung im Raum – nicht implementiert",
                "T14": "STI mit Abschirmung (Beugung bestimmt den Pegel) – nicht implementiert",
                "T15": "wie T14, zusätzlich Fremdgeräusch – nicht implementiert"}


# --------------------------------------------------------------------------- #
def fmt(v, n=2):
    return "  ".join(f"{x:.{n}f}" for x in v)


def report(res):
    L = []
    P = L.append
    for k in sorted(res):
        r = res[k]
        P(f"\n=== {k}: {'ERFÜLLT' if r['ok'] else 'NICHT ERFÜLLT'} ===")
        if k in ("T01", "T03"):
            P("   r [m]   Soll dB(A)   Ist dB(A)   Ist-Soll   (Toleranz ±0,2 dB)")
            for x in r["rows"]:
                P(f"   {x['r']:5d}   {x['soll']:10.2f}   {x['ist']:9.2f}   {x['diff']:+8.2f}")
        elif k == "T02":
            P("   Punkt   Soll dB(A)   Ist dB(A)   Ist-Soll   (Toleranz ±0,2 dB)")
            for x in r["rows"]:
                P(f"   {x['n']:5d}   {x['soll']:10.1f}   {x['ist']:9.2f}   {x['diff']:+8.2f}")
        elif k in ("T04", "T05", "T06"):
            unit = "dB" if k == "T04" else "s"
            P(f"   Frequenz Hz      {'  '.join(f'{f:>5d}' for f in F6)}   (Toleranz ±{r['tol']} {unit})")
            P(f"   Soll             {'  '.join(f'{x:5.2f}' for x in r['soll'])}")
            for n, v in r["einzel"].items():
                P(f"   Ist {n}           {'  '.join(f'{x:5.2f}' for x in v)}")
            P(f"   Ist Mittel       {'  '.join(f'{x:5.2f}' for x in r['ist'])}")
            P(f"   Ist - Soll       {'  '.join(f'{x:+5.2f}' for x in r['diff'])}")
        elif k == "T07":
            P(f"   Frequenz Hz      {'  '.join(f'{f:>5d}' for f in F6)}")
            P(f"   T1 (Norm) s      {'  '.join(f'{x:5.2f}' for x in r['T1'])}")
            P(f"   T2 Mittel s      {'  '.join(f'{x:5.2f}' for x in r['T2'])}")
            P(f"   alpha_P          {'  '.join(f'{x:5.2f}' for x in r['alpha'])}   (Soll 0,84 ± 0,1)")
        elif k == "T08":
            P(f"   Frequenz Hz      {'  '.join(f'{f:>5d}' for f in F6)}   Mittel   Soll (±0,3 dB)")
            P(f"   L1 geschlossen   {'  '.join(f'{x:5.1f}' for x in r['L1_zu'])}")
            P(f"   L1 offen         {'  '.join(f'{x:5.1f}' for x in r['L1_offen'])}")
            P(f"   L2 offen         {'  '.join(f'{x:5.1f}' for x in r['L2_offen'])}")
            P(f"   dL1,1            {'  '.join(f'{x:5.2f}' for x in r['dL11'])}   {r['dL11_mittel']:6.2f}   1,0")
            P(f"   dL1,2            {'  '.join(f'{x:5.2f}' for x in r['dL12'])}   {r['dL12_mittel']:6.2f}   5,6")
        elif k == "T10":
            P(f"   {r['n_quader']} Quader.   r [m]   L dB(A)   DLf dB")
            for a, b, c in zip(r["r"], r["LA"], r["DLf"]):
                P(f"               {a:5d}   {b:7.2f}   {c:6.2f}")
            P(f"   DLf nah    = {r['DLf_nah']:.2f} dB  (Soll 4,2 ± 0,5)")
            P(f"   DLf mittel = {r['DLf_mittel']:.2f} dB  (Soll 8,0 ± 0,5)")
        elif k == "T12":
            P("   Raum   STI Soll        STI Ist   [Kontrolle: Formel (16) mit Norm-T / Normtabelle]")
            for x in r["rows"]:
                P(f"   {x['raum']}    {x['soll'][0]:.2f} bis {x['soll'][1]:.2f}   {x['ist']:.3f}     "
                  f"[{x['kontrolle_formel']:.3f} / {x['norm_tabelle']:.2f}]")
        elif k == "T13":
            P("   Variante   Lp Soll dB(A)   Lp Ist   STI Soll        STI Ist")
            for x in r["rows"]:
                P(f"   {x['variante']}      {x['LpA_soll'][0]:.1f} bis {x['LpA_soll'][1]:.1f}   {x['LpA']:6.2f}   "
                  f"{x['STI_soll'][0]:.2f} bis {x['STI_soll'][1]:.2f}   {x['STI']:.3f}")
    P("\n=== Tabelle 32: Bearbeitung der Testaufgaben ===")
    for n in range(1, 16):
        k = f"T{n:02d}"
        if k in NOT_POSSIBLE:
            P(f"   {k}   nicht bearbeitbar   {NOT_POSSIBLE[k]}")
        elif k in res:
            P(f"   {k}   {'Ja (korrekt)' if res[k]['ok'] else 'NICHT ERFÜLLT'}")
        else:
            P(f"   {k}   nicht gerechnet")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default=",".join(TASKS))
    ap.add_argument("--report", action="store_true", help="nur vorhandene Ergebnisse auswerten")
    ap.add_argument("--reuse", action="store_true", help="vorhandene Einzelrechnungen wiederverwenden")
    ap.add_argument("--spp-scale", type=float, default=1.0, help="Strahlenzahl skalieren (Probeläufe)")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    store = OUT / "din38457_ergebnisse.json"
    res = json.loads(store.read_text()) if store.exists() else {}
    if not args.report:
        for k in args.tasks.split(","):
            res[k] = TASKS[k](args.reuse, args.spp_scale)
            res[k]["ok"] = bool(res[k]["ok"])
            store.write_text(json.dumps(res, indent=1, default=float))
    text = report(res)
    print("\n" + "=" * 78 + text)
    (OUT / "din38457_bericht.txt").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
