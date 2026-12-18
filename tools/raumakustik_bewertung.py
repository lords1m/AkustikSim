"""
Raumakustische Bewertung Gastraum "Pärchen" - Auswertemodul
============================================================

Ergänzt die I-Simpa-Auswertung um die Größen, die für die Beschwerde des
Betreibers (Lärm bei mittlerer bis voller Besetzung) entscheidend sind:

* äquivalente Absorptionsfläche A aus T (Sabine)
* A/V-Verhältnis gegen DIN 18041:2016-03, Gruppe B (Tabelle 3)
* akustische Kapazität und Grundpegel nach Rindel (Lombard-Modell)
* wirksame Absorption je Person aus einer Personenzahl-Reihe
* Flächenbilanz Σ S·α aus einer Flächenliste
* Bedarf an Absorberfläche für ein A/V-Ziel
* Vergleich von Maßnahmenwirkungen mit Unterschiedsschwellen (ISO 3382-1)
* Schätzung des Absorptionsgrads eines Filzvorhangs mit Luftspalt (Miki-Modell)

Nur Standardbibliothek und numpy. Aufruf ohne Argumente rechnet das Beispiel
mit den Werten des DWG-Modells aus dem Bericht vom 16.12.2026.

Quellen (im Bericht zu zitieren):
  [DIN18041]  DIN 18041:2016-03, Tabelle 3 (A/V), Tabelle A.1 (Personen),
              Anhang G, Tabellen G.1 und G.2 (Beispielwerte Absorption)
  [Rindel]    J. H. Rindel, Restaurant acoustics - the science behind verbal
              communication in eating establishments (2017/2018);
              Acoustical capacity as a means of noise control in eating
              establishments, BNAM 2012
  [ISO3382]   DIN EN ISO 3382-1:2009-10, Anhang A (Unterschiedsschwellen)
  [Miki]      Y. Miki, Acoustical properties of porous materials - Modifications
              of Delany-Bazley models, J. Acoust. Soc. Jpn. (E) 11 (1990)
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass

import numpy as np

BANDS = (125, 250, 500, 1000, 2000, 4000)
BANDS_B = (250, 500, 1000, 2000)  # Nachweisbänder Gruppe B, DIN 18041 4.3.1/4.3.3

# ---------------------------------------------------------------------------
# Grundlagen
# ---------------------------------------------------------------------------

def sabine_A(V: float, T: float) -> float:
    """Äquivalente Absorptionsfläche in m² aus Nachhallzeit T (s) und Volumen V (m³)."""
    return 0.163 * V / T


def sabine_T(V: float, A: float) -> float:
    """Nachhallzeit in s aus Volumen V (m³) und äquivalenter Absorptionsfläche A (m²)."""
    return 0.163 * V / A


# ---------------------------------------------------------------------------
# DIN 18041:2016-03, Gruppe B
# ---------------------------------------------------------------------------

# Tabelle 3: Mindestwert A/V für h <= 2,5 m bzw. Konstante c in
# A/V >= 1 / (c + 4,69 lg(h/1 m)) für h > 2,5 m  (Gleichungen 7 bis 10)
_DIN_B = {
    "B2": (0.15, 4.80),
    "B3": (0.20, 3.13),
    "B4": (0.25, 2.13),
    "B5": (0.30, 1.47),
}


def din18041_av_target(h: float, nutzungsart: str) -> float:
    """Orientierungswert für das mindestens erforderliche A/V in 1/m.

    h ist die lichte Raumhöhe in m. Der Wert gilt in jeder Oktave von 250 bis
    2000 Hz, ohne Absorption durch Personen; V ist das Raumvolumen ohne Abzug
    der Einbauten (DIN 18041, 3.16 und 4.3.3).
    """
    if nutzungsart == "B1":
        return 0.0
    low, c = _DIN_B[nutzungsart]
    if h <= 2.5:
        return low
    return 1.0 / (c + 4.69 * math.log10(h))


def av_check(A_bands: dict[int, float], V_brutto: float, h: float,
             nutzungsart: str) -> dict[int, dict[str, float]]:
    """A/V je Nachweisband mit Ziel, Defizit (m²) und Erfüllung."""
    target = din18041_av_target(h, nutzungsart)
    out = {}
    for f in BANDS_B:
        A = A_bands[f]
        av = A / V_brutto
        out[f] = {
            "A": A,
            "A/V": av,
            "Ziel A/V": target,
            "Ziel A": target * V_brutto,
            "Defizit A": max(0.0, target * V_brutto - A),
            "erfuellt": av >= target,
        }
    return out


# ---------------------------------------------------------------------------
# Rindel: Grundpegel und akustische Kapazität
# ---------------------------------------------------------------------------

@dataclass
class RindelParameter:
    g: float = 3.5        # Personen je sprechender Person (Gruppengröße)
    A_p: float = 0.35     # zusätzliche Absorption je Person in m² (Mittenfrequenzen)
    L_grenz: float = 71.0  # dB(A); entspricht SNR -3 dB in 1 m ("ausreichend")


def rindel_level(N: float, V: float, T_m: float,
                 p: RindelParameter = RindelParameter()) -> float:
    """A-bewerteter Grundpegel in dB(A) bei N Personen.

    L_N,A = 93 + 20 lg(N / (g A)),  A = 0,16 V / T_m + N A_p,
    T_m: Nachhallzeit des möblierten, unbesetzten Raums, Mittel 500/1000 Hz.
    """
    if N <= 0:
        return float("-inf")
    A = 0.16 * V / T_m + N * p.A_p
    return 93.0 + 20.0 * math.log10(N / (p.g * A))


def rindel_capacity(V: float, T_m: float,
                    p: RindelParameter = RindelParameter()) -> float:
    """Akustische Kapazität: größte Personenzahl mit L_N,A <= L_grenz.

    Exakte Auflösung der Pegelgleichung; ergibt etwa V / (20 T_m).
    """
    k = 10 ** ((p.L_grenz - 93.0) / 20.0) * p.g
    A0 = 0.16 * V / T_m
    return k * A0 / (1.0 - k * p.A_p)


def rindel_level_reduction(N: float, V: float, T_alt: float, T_neu: float,
                           p: RindelParameter = RindelParameter()) -> float:
    """Pegelminderung in dB bei N Personen durch Senkung von T_m."""
    return rindel_level(N, V, T_alt, p) - rindel_level(N, V, T_neu, p)


# ---------------------------------------------------------------------------
# Personen, Flächenbilanz, Absorberbedarf
# ---------------------------------------------------------------------------

def absorption_per_person(V: float, T_leer: float,
                          T_by_N: dict[int, float]) -> dict[int, float]:
    """Wirksame zusätzliche Absorption je Person (m²) aus einer Personenzahl-Reihe.

    V ist das simulierte Luftvolumen. Vergleichswerte: DIN 18041 Tabelle A.1
    (stehend, 1 Person je 6 m², typischer Höchstwert: 1,20 m² bei 1 kHz) und
    Tabelle G.2, Zeile 5 (typischer Mindestwert: 0,35 m² bei 1 kHz).
    """
    A0 = sabine_A(V, T_leer)
    return {N: (sabine_A(V, T) - A0) / N for N, T in T_by_N.items() if N > 0}


def flaechenbilanz(flaechen: list[tuple[str, float, str]],
                   materialien: dict[str, tuple[float, ...]],
                   objekte: list[tuple[str, int, tuple[float, ...]]] = ()) -> dict[int, float]:
    """Σ S·α (+ Σ n·A_obj) je Oktave.

    flaechen:  (Bezeichnung, Fläche m², Materialname)
    objekte:   (Bezeichnung, Anzahl, A_obj je Stück in m² je Oktave)
    """
    tot = dict.fromkeys(BANDS, 0.0)
    for _, S, mat in flaechen:
        for f, a in zip(BANDS, materialien[mat]):
            tot[f] += S * a
    for _, n, A_obj in objekte:
        for f, a in zip(BANDS, A_obj):
            tot[f] += n * a
    return tot


def absorber_flaeche(defizit: dict[int, float], alpha_abs: tuple[float, ...],
                     alpha_ersetzt: tuple[float, ...]) -> tuple[float, dict[int, float]]:
    """Nötige Absorberfläche (m²), wenn der Absorber eine Fläche mit alpha_ersetzt bedeckt.

    Gibt das Maximum über die Bänder und die Fläche je Band zurück.
    """
    per = {}
    for f in defizit:
        i = BANDS.index(f)
        d_alpha = alpha_abs[i] - alpha_ersetzt[i]
        per[f] = defizit[f] / d_alpha if d_alpha > 0 else float("inf")
    return max(per.values()), per


# ---------------------------------------------------------------------------
# Unterschiedsschwellen nach ISO 3382-1, Anhang A (Werte im Normtext prüfen)
# ---------------------------------------------------------------------------

JND = {
    "EDT_rel": 0.05,  # 5 % relativ
    "C80": 1.0,       # dB
    "D50": 0.05,      # Anteil, d. h. 5 Prozentpunkte
    "Ts": 0.010,      # s
    "G": 1.0,         # dB
}


def ueber_schwelle(groesse: str, delta: float, bezug: float | None = None) -> float:
    """Änderung in Vielfachen der Unterschiedsschwelle (>= 1: wahrnehmbar)."""
    if groesse == "EDT_rel":
        return abs(delta) / (JND[groesse] * bezug)
    return abs(delta) / JND[groesse]


# ---------------------------------------------------------------------------
# Filzvorhang mit Luftspalt: Absorptionsgrad (Miki-Modell, statistischer Einfall)
# ---------------------------------------------------------------------------

RHO0, C0 = 1.204, 343.2


def filz_alpha(f: float, d: float, sigma: float, spalt: float,
               theta_max_deg: float = 78.0, n_theta: int = 90) -> float:
    """Absorptionsgrad (statistischer Einfall, Paris-Formel) einer porösen Schicht.

    d: Dicke der Schicht in m, sigma: Strömungswiderstand in Pa s/m²,
    spalt: Luftspalt vor schallharter Rückwand in m. Die Schicht wird lokal
    reagierend behandelt, der Luftspalt winkelabhängig. Glas wird als schallhart
    angenommen; seine Eigenabsorption bei tiefen Frequenzen kommt hinzu.
    Glatt hängend; Falten erhöhen die Absorption.
    """
    w = 2 * math.pi * f
    k0 = w / C0
    Z0 = RHO0 * C0
    X = f / sigma
    Zc = Z0 * complex(1 + 0.070 * X ** -0.632, -0.107 * X ** -0.632)
    kc = k0 * complex(1 + 0.109 * X ** -0.618, -0.160 * X ** -0.618)
    num = den = 0.0
    for th in np.linspace(1e-3, math.radians(theta_max_deg), n_theta):
        ct = math.cos(th)
        Zg = -1j * (Z0 / ct) / math.tan(k0 * spalt * ct) if spalt > 0 else complex(1e12, 0)
        t = np.tan(kc * d)
        Zin = Zc * (Zg + 1j * Zc * t) / (Zc + 1j * Zg * t)
        R = (Zin * ct - Z0) / (Zin * ct + Z0)
        a = 1 - abs(R) ** 2
        num += a * math.sin(2 * th)
        den += math.sin(2 * th)
    return float(num / den)


def filz_alpha_oktaven(d: float, sigma: float, spalt: float) -> tuple[float, ...]:
    """Oktavmittel aus je drei Terzmitten."""
    out = []
    for fc in BANDS:
        fs = [fc * 2 ** (k / 3) for k in (-1, 0, 1)]
        out.append(sum(filz_alpha(f, d, sigma, spalt) for f in fs) / 3)
    return tuple(out)


# ---------------------------------------------------------------------------
# Beispieldaten
# ---------------------------------------------------------------------------

# Material- und Objektwerte, DIN 18041:2016-03 Anhang G (Vordimensionierung)
G1 = {
    "Glattputz (G.1 Z.3)": (0.02, 0.02, 0.03, 0.03, 0.04, 0.06),
    "Fenster Isolierverglasung (G.1 Z.10)": (0.28, 0.20, 0.11, 0.06, 0.03, 0.02),
    "Parkett aufgeklebt (G.1 Z.11)": (0.04, 0.04, 0.05, 0.06, 0.06, 0.06),
    "Holzplatte dicht vor Untergrund (G.1 Z.20)": (0.04, 0.04, 0.05, 0.06, 0.06, 0.06),
    "Mineralplatte 15 mm Vlies, 200 mm abgehängt (G.1 Z.32)": (0.50, 0.65, 0.70, 0.85, 1.00, 1.00),
    "Recycle-Glaswolle 15 mm, 200 mm abgehängt (G.1 Z.37)": (0.40, 0.85, 1.00, 0.90, 1.00, 1.00),
    "Recycle-Glaswolle 20 mm + Tieftonabsorber (G.1 Z.36)": (0.75, 0.95, 0.95, 1.00, 1.00, 1.00),
}
G2 = {
    "Polsterstuhl Kunstleder (G.2 Z.3)": (0.05, 0.15, 0.20, 0.10, 0.03, 0.03),
    "Person in Gruppe, typ. Mindestwert (G.2 Z.5)": (0.05, 0.10, 0.20, 0.35, 0.50, 0.65),
    "Deckensegel 2,4 x 1,2 m, 200 mm abgehängt (G.2 Z.16)": (0.90, 2.40, 3.40, 4.00, 4.10, 3.80),
}
PERSON_STEHEND_MAX = (0.12, 0.45, 0.80, 1.20, 1.30, 1.40)  # DIN 18041 Tabelle A.1 Z.1

# Bericht vom 16.12.2026, Modell nach DWG-Plan, Szenario leer, T30 Raummittel
DWG = {
    "V_luft": 190.0,
    "V_brutto": 63.0 * 3.20,
    "h": 3.20,
    "T_leer": {125: 1.50, 250: 1.54, 500: 1.29, 1000: 1.20, 2000: 1.10, 4000: 0.96},
    "T_leer_vorhang": {125: 1.46, 250: 1.41, 500: 1.10, 1000: 0.96, 2000: 0.88, 4000: 0.78},
    "T_belegung": {  # 1 kHz, Personen laut Bericht 6.1
        26: 0.81, 51: 0.65, 85: 0.54},
    "putz_modell": (0.02, 0.02, 0.03, 0.04, 0.05, 0.05),
}


def _fmt(x: float, nd: int = 2) -> str:
    return f"{x:.{nd}f}".replace(".", ",")


def beispiel() -> None:
    d = DWG
    A_ist = {f: sabine_A(d["V_luft"], T) for f, T in d["T_leer"].items()}
    A_vh = {f: sabine_A(d["V_luft"], T) for f, T in d["T_leer_vorhang"].items()}
    Tm = lambda T: (T[500] + T[1000]) / 2  # noqa: E731

    print("1) A/V nach DIN 18041 (V brutto = %s m³, h = %s m)" % (_fmt(d["V_brutto"], 1), _fmt(d["h"])))
    for na in ("B3", "B4"):
        print(f"   {na}: Ziel A/V >= {_fmt(din18041_av_target(d['h'], na), 3)}, "
              f"A >= {_fmt(din18041_av_target(d['h'], na) * d['V_brutto'], 1)} m²")
    for f, r in av_check(A_ist, d["V_brutto"], d["h"], "B4").items():
        print(f"   {f:>5} Hz: A = {_fmt(r['A'], 1)} m², A/V = {_fmt(r['A/V'], 3)}")

    print("\n2) Wirksame Absorption je Person (1 kHz) aus der Belegungsreihe")
    for N, a in absorption_per_person(d["V_luft"], d["T_leer"][1000], d["T_belegung"]).items():
        print(f"   N = {N:>3}: {_fmt(a)} m²/Person  (DIN 18041: 0,35 Mindest- bis 1,20 Höchstwert)")

    print("\n3) Akustische Kapazität und Grundpegel (Rindel)")
    for name, T in (("leer", d["T_leer"]), ("leer + Vorhang", d["T_leer_vorhang"])):
        print(f"   {name:<16} T_m = {_fmt(Tm(T))} s, N_max = {_fmt(rindel_capacity(d['V_luft'], Tm(T)), 1)}")

    print("\n4) Deckenabsorber: Fläche für B3/B4 ohne und mit Vorhang")
    for ziel in ("B3", "B4"):
        for name, A in (("ohne Vorhang", A_ist), ("mit Vorhang", A_vh)):
            defz = {f: r["Defizit A"] for f, r in av_check(A, d["V_brutto"], d["h"], ziel).items()}
            for prod in ("Mineralplatte 15 mm Vlies, 200 mm abgehängt (G.1 Z.32)",
                         "Recycle-Glaswolle 15 mm, 200 mm abgehängt (G.1 Z.37)"):
                S, _ = absorber_flaeche(defz, G1[prod], d["putz_modell"])
                print(f"   {ziel} {name:<13} {prod[:22]:<22}: {_fmt(S, 0)} m²")

    print("\n5) Filz 10 mm vor Glas, glatt hängend (Miki), Oktaven 125-4000 Hz")
    for sigma in (20e3, 50e3):
        for spalt in (0.05, 0.10, 0.20):
            a = filz_alpha_oktaven(0.010, sigma, spalt)
            print(f"   sigma {sigma/1e3:>3.0f} kPa s/m², Spalt {spalt*100:>3.0f} cm: "
                  + " / ".join(_fmt(x) for x in a))


# ---------------------------------------------------------------------------
# Auswertung direkt aus dem Repository (modell.json, spektrum.csv, materials.json)
# ---------------------------------------------------------------------------

def lade_repo(ergebnis_dir: str, materialien_pfad: str) -> dict:
    """Liest modell.json und spektrum.csv eines Ergebnisordners (z. B. isimpa/paerchen_dwg).

    Rückgabe je Variante: V_luft, V_brutto, N (Personen), flaechen {Name: (S, Material)},
    T30 {Band: Mittelwert}. Dazu die Absorptionsgrade aus materials.json.
    """
    import csv
    import json
    import os
    import re

    with open(os.path.join(ergebnis_dir, "modell.json"), encoding="utf-8") as fh:
        modell = json.load(fh)
    with open(materialien_pfad, encoding="utf-8") as fh:
        mat = json.load(fh)
    alpha = {k: tuple(v["absorption"]) for k, v in mat.items()
             if isinstance(v, dict) and "absorption" in v}
    t30: dict[str, dict[int, float]] = {}
    with open(os.path.join(ergebnis_dir, "spektrum.csv"), encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter=";"):
            if row["kennwert"] == "T30":
                t30.setdefault(row["variante"], {})[int(row["band_hz"])] = float(row["mittel"])
    varianten = {}
    for name, v in modell.items():
        if name.startswith("_") or name not in t30:
            continue
        fl = {}
        for k, S in v["flaechen_m2"].items():
            m = re.search(r"\((.*)\)\s*$", k)
            fl[k] = (S, m.group(1) if m else k)
        varianten[name] = {
            "V_luft": v["V_luft_m3"], "V_brutto": v["V_brutto_m3"],
            "N": v.get("stehend", 0) + v.get("sitzend", 0),
            "flaechen": fl, "T30": t30[name],
        }
    return {"varianten": varianten, "alpha": alpha}


def repo_bericht(ergebnis_dir: str, materialien_pfad: str, h: float = 3.20) -> None:
    daten = lade_repo(ergebnis_dir, materialien_pfad)
    var, alpha = daten["varianten"], daten["alpha"]

    print(f"Flächenbilanz gegen A aus T30 ({ergebnis_dir})")
    print("  Variante              Band:   " + "  ".join(f"{f:>6}" for f in BANDS))
    A_sim = {}
    for name, v in var.items():
        sa = flaechenbilanz([(k, S, m) for k, (S, m) in v["flaechen"].items()], alpha)
        A_sim[name] = {f: sabine_A(v["V_luft"], v["T30"][f]) for f in BANDS}
        print(f"  {name:<20} ΣS·α    " + "  ".join(f"{sa[f]:6.1f}" for f in BANDS))
        print(f"  {'':<20} A(T30)  " + "  ".join(f"{A_sim[name][f]:6.1f}" for f in BANDS))
        print(f"  {'':<20} Anteil  " + "  ".join(f"{A_sim[name][f] / sa[f]:6.2f}" for f in BANDS))

    for basis in ("leer", "leer_vorhang"):
        if basis not in var:
            continue
        v = var[basis]
        print(f"\nA/V nach DIN 18041 und Rindel, {basis} (V brutto {v['V_brutto']:.1f} m³, h {h} m)")
        for na in ("B3", "B4"):
            r = av_check(A_sim[basis], v["V_brutto"], h, na)
            print(f"  {na}: " + ", ".join(f"{f} Hz {r[f]['A/V']:.3f} (Defizit {r[f]['Defizit A']:.1f} m²)"
                                       for f in BANDS_B))
        T_m = (v["T30"][500] + v["T30"][1000]) / 2
        print(f"  T_m = {T_m:.2f} s, akustische Kapazität = {rindel_capacity(v['V_luft'], T_m):.1f} Personen")

    print("\nWirksame Absorption je Person bei 1 kHz (gegen den leeren Zustand derselben Reihe)")
    for name, v in var.items():
        if v["N"] <= 0:
            continue
        basis = "leer_vorhang" if name.endswith("_vorhang") else "leer"
        if basis in A_sim:
            print(f"  {name:<20} N = {v['N']:>3}: "
                  f"{(A_sim[name][1000] - A_sim[basis][1000]) / v['N']:.2f} m²/Person")


# ---------------------------------------------------------------------------
# Modell v2 (isimpa/paerchen_dwg_v2): Varianten A0-A3, A2p, A0g, B-Reihe, BM
# ---------------------------------------------------------------------------

def luft_m(f: float, T_c: float = 20.0, rh: float = 50.0, p_kpa: float = 101.325) -> float:
    """Energie-Dämpfungskoeffizient m der Luft in 1/m nach ISO 9613-1 (wie in SPPS: 20 °C, 50 %)."""
    T, T0, T01, pr = T_c + 273.15, 293.15, 273.16, p_kpa / 101.325
    C_ = -6.8346 * (T01 / T) ** 1.261 + 4.6151
    h = rh * 10 ** C_ / pr
    frO = pr * (24 + 4.04e4 * h * (0.02 + h) / (0.391 + h))
    frN = pr * (T / T0) ** -0.5 * (9 + 280 * h * math.exp(-4.170 * ((T / T0) ** (-1 / 3) - 1)))
    a = 8.686 * f ** 2 * (1.84e-11 / pr * (T / T0) ** 0.5 + (T / T0) ** -2.5 * (
        0.01275 * math.exp(-2239.1 / T) / (frO + f ** 2 / frO) + 0.1068 * math.exp(-3352.0 / T) / (frN + f ** 2 / frN)))
    return a / (10 * math.log10(math.e))  # dB/m -> 1/m (Energie)


V2_MASSNAHMEN = {"A0": "ohne Maßnahme", "A1": "Vorhang 4 × 2 m", "A2": "Decke 30 m²", "A2p": "Decke 45 m²",
                 "A3": "Decke 30 m² + Vorhang", "A0g": "Glasvariante (Isolierglas)",
                 "A0s": "wie A0, Streugrad Putz wie v1", "A2s": "wie A2, Streugrad Putz wie v1"}


def lade_v2(ergebnis_dir: str, materialien_pfad: str) -> dict:
    """Wie lade_repo, dazu Personenzahl und verdeckte Flächen je Variante."""
    import json
    import os
    d = lade_repo(ergebnis_dir, materialien_pfad)
    with open(os.path.join(ergebnis_dir, "modell.json"), encoding="utf-8") as fh:
        modell = json.load(fh)
    for name, v in d["varianten"].items():
        v["N"] = modell[name].get("personen", v["N"])
        v["verdeckt"] = modell[name].get("flaechen_verdeckt_m2", {})
        v["konfiguration"] = modell[name].get("konfiguration", {})
    return d


def bewertung_v2(ergebnis_dir: str, materialien_pfad: str, h: float = 3.20, zeichnen: bool = True) -> dict:
    """Kennzahlen des Modells v2; schreibt bewertung.json (und Diagramme) in ergebnis_dir."""
    import json
    import os
    import re
    d = lade_v2(ergebnis_dir, materialien_pfad)
    var, alpha = d["varianten"], d["alpha"]
    out = {"_info": {
        "A_T30": "A = 0,163 V_luft / T30 (Sabine), V_luft = simuliertes Luftvolumen",
        "A_wand": "A_T30 − 4 m V_luft: Anteil der Flächen ohne Luftabsorption (m nach ISO 9613-1, 20 °C, 50 %)",
        "A/V": "DIN 18041: A_T30 / V_brutto (201,6 m³), Bänder 250–2000 Hz, ohne Personen",
        "Rindel": "T_m = Mittel T30 500/1000 Hz, V = V_luft, g = 3,5, A_p aus der B-Reihe (Mittel 500/1000 Hz)"},
        "varianten": {}}
    A = {}
    for name, v in var.items():
        sa = flaechenbilanz([(k, S, m) for k, (S, m) in v["flaechen"].items()], alpha)
        A[name] = {f: sabine_A(v["V_luft"], v["T30"][f]) for f in BANDS}
        A_wand = {f: A[name][f] - 4 * luft_m(f) * v["V_luft"] for f in BANDS}
        out["varianten"][name] = {
            "N": v["N"], "V_luft": v["V_luft"], "V_brutto": v["V_brutto"], "T30": v["T30"],
            "T_m": (v["T30"][500] + v["T30"][1000]) / 2,
            "sum_S_alpha": sa, "A_T30": A[name], "A_wand": A_wand,
            "anteil": {f: A_wand[f] / sa[f] for f in BANDS},
            "verdeckt_m2": round(sum(v["verdeckt"].values()), 1)}
    # Absorption je Person: B gegen A0, BM gegen A3 (je Variante eigenes V_luft)
    ap = {}
    for name, v in var.items():
        m = re.fullmatch(r"(BM|B)(\d+)", name)
        basis = {"B": "A0", "BM": "A3"}.get(m.group(1)) if m else None
        if basis in A and v["N"] > 0:
            ap[name] = {f: (A[name][f] - A[basis][f]) / v["N"] for f in BANDS}
            out["varianten"][name]["A_je_person"] = ap[name]
    b_reihe = [n for n in ap if n.startswith("B") and not n.startswith("BM")]
    A_p = float(np.mean([(ap[n][500] + ap[n][1000]) / 2 for n in b_reihe])) if b_reihe else 0.35
    out["A_p_rindel"] = A_p
    p = RindelParameter(A_p=A_p)
    # A/V, Kapazität, Grundpegel je Maßnahme
    for name in V2_MASSNAHMEN:
        if name not in var:
            continue
        v, o = var[name], out["varianten"][name]
        for na in ("B3", "B4"):
            o[f"AV_{na}"] = {f: {"A/V": r["A/V"], "Defizit_A": r["Defizit A"], "erfuellt": r["erfuellt"]}
                             for f, r in av_check(A[name], v["V_brutto"], h, na).items()}
        o["AV_min"] = min(A[name][f] / v["V_brutto"] for f in BANDS_B)
        o["AV_nominell"] = {f: o["sum_S_alpha"][f] / v["V_brutto"] for f in BANDS_B}  # Vordimensionierung ΣS·α
        o["kapazitaet"] = rindel_capacity(v["V_luft"], o["T_m"], p)
        o["grundpegel"] = {N: rindel_level(N, v["V_luft"], o["T_m"], p) for N in (10, 20, 30, 40, 50, 60)}
    out["ziel_AV"] = {na: din18041_av_target(h, na) for na in ("B3", "B4")}
    # Wirkung der Maßnahmen in Vielfachen der Unterschiedsschwelle (ISO 3382-1 Anh. A), Raummittel 500/1000 Hz
    mw_pfad = os.path.join(ergebnis_dir, "mittelwerte.json")
    if os.path.exists(mw_pfad):
        with open(mw_pfad, encoding="utf-8") as fh:
            mw = json.load(fh)

        def mitte(v, kw, stat="mittel"):
            return (mw[v]["kennwerte"]["500 Hz"][kw][stat] + mw[v]["kennwerte"]["1000 Hz"][kw][stat]) / 2
        out["schwellen"] = {"_info": "Δ gegen A0 (Mittel 500/1000 Hz) in Vielfachen der Unterschiedsschwelle: "
                                     "EDT 5 % relativ, C80 1 dB, D50 5 Prozentpunkte (Werte im Normtext prüfen)"}
        if "A0" in mw:
            for name in V2_MASSNAHMEN:
                if name == "A0" or name not in mw:
                    continue
                dE = mitte(name, "EDT") - mitte("A0", "EDT")
                dC = mitte(name, "C80") - mitte("A0", "C80")
                dD = (mitte(name, "D50") - mitte("A0", "D50")) / 100
                out["schwellen"][name] = {
                    "dEDT_s": dE, "dC80_dB": dC, "dD50_pp": dD * 100,
                    "EDT_x": ueber_schwelle("EDT_rel", dE, mitte("A0", "EDT")),
                    "C80_x": ueber_schwelle("C80", dC), "D50_x": ueber_schwelle("D50", dD)}
    with open(os.path.join(ergebnis_dir, "bewertung.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False, default=float)
    if zeichnen:
        _zeichne_v2(ergebnis_dir, out, var, p)
    return out


def _zeichne_v2(ergebnis_dir, out, var, p):
    import os
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 5))
    N = np.arange(1, 61)
    for name, label in V2_MASSNAHMEN.items():
        if name not in var or name in ("A0g", "A0s", "A2s"):
            continue
        o = out["varianten"][name]
        ax.plot(N, [rindel_level(n, o["V_luft"], o["T_m"], p) for n in N],
                label=f"{name} {label} (T_m {o['T_m']:.2f} s)".replace(".", ","))
    ax.axhline(p.L_grenz, color="k", ls="--", lw=1)
    ax.text(2, p.L_grenz + 0.4, "71 dB(A): Grenze ausreichender Verständigung (Rindel)", fontsize=8)
    ax.set_xlabel("Personen N (Rechenannahme)")
    ax.set_ylabel("Grundpegel L_N,A in dB(A)")
    ax.set_title(f"Grundpegel nach Rindel, g = 3,5, A_p = {p.A_p:.2f} m² (aus B-Reihe)".replace(".", ","), fontsize=10)
    ax.grid(alpha=.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(ergebnis_dir, "grundpegel.png"), dpi=150)
    plt.close(fig)
    # T30 über der Personenzahl (500/1000 Hz)
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for reihe, basis, farbe in (("B", "A0", "#1f77b4"), ("BM", "A3", "#d62728")):
        pts = sorted([(0, basis)] + [(var[n]["N"], n) for n in var
                                     if n.startswith(reihe) and n[len(reihe):].isdigit()])
        pts = [(n, k) for n, k in pts if k in var]
        for f, ls in ((500, "-"), (1000, "--")):
            ax.plot([n for n, _ in pts], [var[k]["T30"][f] for _, k in pts], ls, marker="o", color=farbe,
                    label=f"{'ohne Maßnahme' if reihe == 'B' else 'Decke 30 m² + Vorhang'}, {f} Hz")
    ax.set_xlabel("Personen N (Rechenannahme)")
    ax.set_ylabel("T30 in s (Raummittel)")
    ax.grid(alpha=.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(ergebnis_dir, "t30_personen.png"), dpi=150)
    plt.close(fig)


def repo_bericht_v2(ergebnis_dir: str, materialien_pfad: str, h: float = 3.20) -> None:
    out = bewertung_v2(ergebnis_dir, materialien_pfad, h)
    V = out["varianten"]
    print(f"Modell v2 ({ergebnis_dir}); Ziel A/V B3 {out['ziel_AV']['B3']:.3f}, B4 {out['ziel_AV']['B4']:.3f} 1/m")
    print("\n1) Flächenbilanz Σ S·α (sichtbare Flächen) gegen A aus T30, ohne Luftanteil 4mV")
    print("  Variante   N         " + "  ".join(f"{f:>6}" for f in BANDS))
    for name, o in V.items():
        print(f"  {name:<6} {o['N']:>3}  ΣS·α   " + "  ".join(f"{o['sum_S_alpha'][f]:6.1f}" for f in BANDS))
        print(f"  {'':<10} A(T30)  " + "  ".join(f"{o['A_T30'][f]:6.1f}" for f in BANDS))
        print(f"  {'':<10} A−4mV   " + "  ".join(f"{o['A_wand'][f]:6.1f}" for f in BANDS))
        print(f"  {'':<10} Anteil  " + "  ".join(f"{o['anteil'][f]:6.2f}" for f in BANDS))
    print("\n2) A/V nach DIN 18041 (V brutto), akustische Kapazität und Grundpegel nach Rindel"
          f" (A_p = {out['A_p_rindel']:.2f} m²)")
    print("  Variante                          T_m    A/V 250/500/1k/2k (T30)    B3   B4   N_max  L(20)  L(40)"
          "   A/V nominell ΣS·α")
    for name, label in V2_MASSNAHMEN.items():
        if name not in V:
            continue
        o = V[name]
        av = "/".join(f"{o['AV_B3'][f]['A/V']:.3f}" for f in BANDS_B)
        b3 = "ja" if all(o["AV_B3"][f]["erfuellt"] for f in BANDS_B) else "nein"
        b4 = "ja" if all(o["AV_B4"][f]["erfuellt"] for f in BANDS_B) else "nein"
        print(f"  {name:<4} {label:<28} {o['T_m']:.2f}  {av}  {b3:<4} {b4:<4} {o['kapazitaet']:5.1f}"
              f"  {o['grundpegel'][20]:5.1f}  {o['grundpegel'][40]:5.1f}   "
              + "/".join(f"{o['AV_nominell'][f]:.3f}" for f in BANDS_B))
    if "schwellen" in out:
        print("\n   Wirkung gegen A0 (500/1000 Hz) in Vielfachen der Unterschiedsschwelle ISO 3382-1:")
        for name, x in out["schwellen"].items():
            if not name.startswith("_"):
                print(f"   {name:<4} ΔEDT {x['dEDT_s']:+.2f} s ({x['EDT_x']:.1f}×), ΔC80 {x['dC80_dB']:+.1f} dB "
                      f"({x['C80_x']:.1f}×), ΔD50 {x['dD50_pp']:+.0f} Pp. ({x['D50_x']:.1f}×)")
    print("\n3) Wirksame Absorption je Person ΔA/N (m²), B gegen A0, BM gegen A3")
    print("  Variante   N   " + "  ".join(f"{f:>6}" for f in BANDS))
    for name, o in V.items():
        if "A_je_person" in o:
            print(f"  {name:<6} {o['N']:>4}   " + "  ".join(f"{o['A_je_person'][f]:6.2f}" for f in BANDS))
    print("  Vergleich DIN 18041: G.2 Z. 5 (Mindestwert) 0,05/0,10/0,20/0,35/0,50/0,65; "
          "Tab. A.1 Z. 1 (Höchstwert) 0,12/0,45/0,80/1,20/1,30/1,40")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] in ("-h", "--help"):
        print(__doc__)
        print("Aufruf:\n  python raumakustik_bewertung.py                 # Beispiel mit Berichtswerten\n"
              "  python raumakustik_bewertung.py --repo isimpa/paerchen_dwg [--materialien materials.json]")
    elif args and args[0] == "--repo":
        ziel = args[1]
        mat_pfad = args[args.index("--materialien") + 1] if "--materialien" in args else "materials.json"
        import json
        import os
        with open(os.path.join(ziel, "modell.json"), encoding="utf-8") as fh:
            v2 = "A0" in json.load(fh)
        (repo_bericht_v2 if v2 else repo_bericht)(ziel, mat_pfad)
    else:
        beispiel()
