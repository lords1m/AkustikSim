#!/usr/bin/env python3
"""Nachhallrechnung nach Sabine und Eyring für den Gastraum Pärchen.

Eingaben:
  modelle/paerchen_gastraum/paerchen_gastraum_flaechen.csv   Flächen je Layer aus dem DWG-Modell
  materials.json                                             Absorptionsgrade je Oktavband
  ZUORDNUNG / SZENARIEN / MASSNAHMEN in dieser Datei         Annahmen

Ausgabe: alle Zwischenwerte als Markdown-Tabellen (für den Bericht) auf stdout.

    python tools/nachhall_rechnung.py > docs/nachhall_rechnung.md
"""

import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BANDS = [125, 250, 500, 1000, 2000, 4000]
MID = [250, 500, 1000, 2000]                 # Mittelungsbereich DIN 18041 Gruppe B
AIR_DB_KM = [0.4, 1.3, 2.7, 4.7, 9.9, 29.7]  # ISO 9613-1, 20 °C, 50 % r. F.

# Annahmen: Layer des Modells -> Material aus materials.json
ZUORDNUNG = {
    "BODEN": "holz_parkett", "DECKE": "putz", "WAND": "putz",
    "FASSADE_GLAS": "fenster_glas", "FENSTERBANK": "holz_lackiert",
    "OEFFNUNG": "holz_lackiert", "WINDFANG": "holz_lackiert",
    "WAND_BUEHNE": "holz_lackiert", "LAMELLEN": "holz_lackiert",
    "PODEST_BUEHNE": "holz_parkett",
    "BANK": "sitzbank_gepolstert", "HOCHBANK": "sitzbank_gepolstert",
    "TRESEN_KORPUS": "holz_lackiert", "TRESEN_PLATTE": "holz_lackiert",
    "RUECKBUFFET": "holz_lackiert", "ABLAGE": "holz_lackiert", "REGAL": "holz_lackiert",
}

# Geplanter Filzvorhang (Vlies/Filz 2-3 cm) vor dem größten Fensterfeld (Fassade, x = 6,33 ... 10,87 m
# im Modell). Er hängt ab der Glasoberkante (2,90 m) bis 0,95 m über dem Boden:
# 4,544 × (2,90 − 0,95) = 8,86 m², vollständig vor Glas. Unter ihm bleiben 4,544 × 0,75 = 3,41 m²
# Glas frei, darüber liegt der Sturz (Putz).
# Für den Filz liegen keine Messwerte vor; Ersatzwerte "vorhang_schwer". Hinter dem Vorhang
# bleibt das Glas als Tieftonabsorber wirksam: je Band gilt der größere der beiden Werte
# (Schreibweise "a|b" = Maximum aus Material a und b).
VORHANG = [("FASSADE_GLAS", 8.86, "vorhang_schwer|fenster_glas")]
M3 = [("DECKE", 35.0, "akustikdecke"), ("WAND_BUEHNE", 7.93, "absorber_5cm"),
      ("WAND", 4.07, "absorber_5cm")]           # 12 m² Wandabsorber: ganze Bühnenwand + Rest Wand

# Maßnahmen: (Bezeichnung, [(Layer, Fläche m², neues Material)]). Die Fläche ersetzt einen Teil
# des Layers; der Rest behält sein bisheriges Material.
MASSNAHMEN = {
    "G1": ("geplant: Filzvorhang vor dem größten Fensterfeld, 8,9 m²", VORHANG),
    "M1": ("Absorber 5 cm direkt auf der Decke, 35 m²", [("DECKE", 35.0, "absorber_5cm")]),
    "M2": ("Abgehängte Akustikdecke mit Hohlraum, 35 m²", [("DECKE", 35.0, "akustikdecke")]),
    "M3": ("M2 + Wandabsorber 5 cm, 12 m² (Bühnenwand und Wand)", M3),
    "G1+M3": ("Filzvorhang und M3", VORHANG + M3),
}

# Besetzung (Schätzung aus U2, mit dem Betreiber abzustimmen)
PLAETZE = {"Barhocker": 17, "Stühle an Bistrotischen": 12,
           "Bankplätze (14,28 lfm / 0,6 m)": round((4.54 + 5.15 + 4.59) / 0.6)}


def load():
    areas, info = {}, {}
    with open(ROOT / "modelle/paerchen_gastraum/paerchen_gastraum_flaechen.csv", encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter=";"):
            key, val = row["Layer"], float(row["Flaeche_m2"])
            (info if key in ("SUMME", "Volumen_m3", "Raumhoehe_m", "Grundflaeche_m2") else areas)[key] = val
    mats = json.loads((ROOT / "materials.json").read_text(encoding="utf-8"))
    return areas, info, mats


def flaechen_material(areas, besetzt=False, massnahme=None):
    """-> Liste (Layer, Material, Fläche)."""
    rows = []
    rest = dict(areas)
    for layer, a, mat in (MASSNAHMEN[massnahme][1] if massnahme else []):
        rows.append((layer, mat, a))
        rest[layer] -= a
        assert rest[layer] > -0.005, f"{massnahme}: mehr Fläche als im Layer {layer} vorhanden"
    for layer, a in rest.items():
        mat = "publikum_stehend" if besetzt and layer == "BODEN" else ZUORDNUNG[layer]
        if a > 1e-6:
            rows.append((layer, mat, a))
    return rows


def alpha_band(mats, m, k):
    return max(mats[x]["absorption"][k] for x in m.split("|"))


def rechne(rows, mats, V):
    S = sum(a for _, _, a in rows)
    A = [sum(a * alpha_band(mats, m, k) for _, m, a in rows) for k in range(6)]
    m = [d / 1000 / (10 * math.log10(math.e)) for d in AIR_DB_KM]
    A_air = [4 * mm * V for mm in m]
    sabine = [0.161 * V / (A[k] + A_air[k]) for k in range(6)]
    alpha = [A[k] / S for k in range(6)]
    eyring = [0.161 * V / (-S * math.log(1 - alpha[k]) + A_air[k]) for k in range(6)]
    return dict(S=S, A=A, A_air=A_air, alpha=alpha, sabine=sabine, eyring=eyring)


def mid(values):
    return sum(values[BANDS.index(f)] for f in MID) / len(MID)


def fmt(x, n=2):
    return f"{x:.{n}f}".replace(".", ",")


def main():
    areas, info, mats = load()
    V = info["Volumen_m3"]
    h = info["Raumhoehe_m"]
    V_din = info["Grundflaeche_m2"] * h
    out = []
    p = out.append

    p(f"Luftvolumen V = {fmt(V, 1)} m³, Grundfläche {fmt(info['Grundflaeche_m2'], 1)} m², "
      f"Raumhöhe h = {fmt(h)} m, lichtes Raumvolumen {fmt(info['Grundflaeche_m2'], 2)} × {fmt(h)} "
      f"= {fmt(V_din, 1)} m³\n")

    p("## Tabelle A – Flächen, Materialien und Absorptionsflächen (Zustand leer)\n")
    p("| Fläche (Layer) | Material | S [m²] | " + " | ".join(f"α {f}" for f in BANDS) + " | "
      + " | ".join(f"A {f}" for f in BANDS) + " |")
    p("|---|---|---:|" + "---:|" * 12)
    rows = flaechen_material(areas)
    for layer, mat, a in sorted(rows):
        al = [alpha_band(mats, mat, k) for k in range(6)]
        p(f"| {layer} | {mat} | {fmt(a)} | " + " | ".join(fmt(x) for x in al) + " | "
          + " | ".join(fmt(a * x) for x in al) + " |")
    r = rechne(rows, mats, V)
    p(f"| **Summe** | | **{fmt(r['S'])}** | " + " | " * 6 + " | ".join(f"**{fmt(x)}**" for x in r["A"]) + " |")
    p("")

    p("## Tabelle B – Luftabsorption\n")
    p("| | " + " | ".join(f"{f} Hz" for f in BANDS) + " |")
    p("|---|" + "---:|" * 6)
    p("| Dämpfung [dB/km] | " + " | ".join(fmt(x, 1) for x in AIR_DB_KM) + " |")
    p("| m [1/m] | " + " | ".join(f"{d / 4343:.5f}".replace(".", ",") for d in AIR_DB_KM) + " |")
    p("| 4·m·V [m²] | " + " | ".join(fmt(x) for x in r["A_air"]) + " |")
    p("")

    p("## Tabelle C – Nachhallzeit je Zustand\n")
    cases = [("Ist, leer", False, None), ("Ist, besetzt", True, None)]
    cases += [(f"{k} leer", False, k) for k in MASSNAHMEN] + [(f"{k} besetzt", True, k) for k in MASSNAHMEN]
    p("| Zustand | Größe | " + " | ".join(f"{f} Hz" for f in BANDS) + " | Mittel 250–2000 |")
    p("|---|---|" + "---:|" * 7)
    summary = []
    for name, bes, mass in cases:
        r = rechne(flaechen_material(areas, bes, mass), mats, V)
        p(f"| {name} | A [m²] | " + " | ".join(fmt(x, 1) for x in r["A"]) + f" | {fmt(mid(r['A']), 1)} |")
        p(f"| | ᾱ | " + " | ".join(fmt(x) for x in r["alpha"]) + f" | {fmt(mid(r['alpha']))} |")
        p(f"| | T Sabine [s] | " + " | ".join(fmt(x) for x in r["sabine"]) + f" | {fmt(mid(r['sabine']))} |")
        p(f"| | T Eyring [s] | " + " | ".join(fmt(x) for x in r["eyring"]) + f" | {fmt(mid(r['eyring']))} |")
        summary.append((name, mid(r["A"]), mid(r["A"]) / V_din, mid(r["sabine"])))
    p("")

    p("## Tabelle D – Vergleich mit DIN 18041 Gruppe B (A/V, Mittel 250–2000 Hz)\n")
    lg = math.log10(h)
    soll = {"B3": 1 / (3.13 + 4.69 * lg), "B4": 1 / (2.13 + 4.69 * lg), "B5": 1 / (1.47 + 4.69 * lg)}
    p("Empfohlenes A/V für h > 2,5 m: B3 = 1/(3,13 + 4,69·lg h), B4 = 1/(2,13 + 4,69·lg h), "
      f"B5 = 1/(1,47 + 4,69·lg h); mit lg {fmt(h)} = {lg:.4f}".replace(".", ",", 1) + ":\n")
    for k, v in soll.items():
        p(f"- {k}: A/V ≥ {fmt(v, 3)} 1/m, also A ≥ {fmt(v, 3)} × {fmt(V_din, 1)} = **{fmt(v * V_din, 1)} m²**")
    p("")
    p("| Zustand | A Mittel [m²] | A/V [1/m] | T Sabine Mittel [s] | B3 | B4 | B5 |")
    p("|---|---:|---:|---:|:-:|:-:|:-:|")
    for name, A, av, T in summary:
        ok = ["erfüllt" if av >= s - 1e-9 else "nein" for s in soll.values()]
        p(f"| {name} | {fmt(A, 1)} | {fmt(av, 3)} | {fmt(T)} | " + " | ".join(ok) + " |")
    p("")

    p("## Tabelle F – Pegelminderung und Verhältnis tiefe/mittlere Frequenzen\n")
    p("ΔL = 10·lg(A_neu / A_ist) mit A = Mittel 250–2000 Hz; Bassverhältnis = T(125 Hz) / T(Mittel 250–2000 Hz), Sabine.\n")
    p("| Zustand | ΔL gegenüber Ist [dB] | T 125 Hz [s] | Bassverhältnis |")
    p("|---|---:|---:|---:|")
    base = {}
    for name, bes, mass in cases:
        r = rechne(flaechen_material(areas, bes, mass), mats, V)
        key = "besetzt" if bes else "leer"
        if mass is None:
            base[key] = mid(r["A"])
        dl = 10 * math.log10(mid(r["A"]) / base[key])
        p(f"| {name} | {fmt(dl, 1)} | {fmt(r['sabine'][0])} | {fmt(r['sabine'][0] / mid(r['sabine']))} |")
    p("")

    p("## Tabelle G – Empfindlichkeit: Bänke ohne Polster (holz_lackiert)\n")
    p("| Zustand | A Mittel [m²] | A/V [1/m] | T Sabine Mittel [s] |")
    p("|---|---:|---:|---:|")
    for name, bes, mass in [("Ist, leer", False, None), ("M1 leer", False, "M1")]:
        rows = [(l, "holz_lackiert" if l in ("BANK", "HOCHBANK") and m == "sitzbank_gepolstert" else m, a)
                for l, m, a in flaechen_material(areas, bes, mass)]
        r = rechne(rows, mats, V)
        p(f"| {name}, Bänke ungepolstert | {fmt(mid(r['A']), 1)} | {fmt(mid(r['A']) / V_din, 3)} | {fmt(mid(r['sabine']))} |")
    p("")

    p("## Tabelle H – Besetzung: Kennwerte nach Rindel (möbliert, unbesetzt, T = Mittel 500/1000 Hz)\n")
    N = sum(PLAETZE.values())
    p("Plätze: " + ", ".join(f"{k} {v}" for k, v in PLAETZE.items()) + f", zusammen N = {N}; "
      f"Volumen je Platz V/N = {fmt(V, 1)} / {N} = {fmt(V / N, 1)} m³\n")
    p("| Zustand | T 500/1000 [s] | N_max = V/(20·T) | 1,25 · N_max | V/(N·T) [m³/s] | Klasse | A 500/1000 je Platz [m²] |")
    p("|---|---:|---:|---:|---:|:-:|---:|")
    for name, mass in [("Ist", None)] + [(k, k) for k in MASSNAHMEN]:
        r = rechne(flaechen_material(areas, False, mass), mats, V)
        T = (r["sabine"][2] + r["sabine"][3]) / 2
        A = (r["A"][2] + r["A"][3]) / 2
        q = V / (N * T)
        kl = next((c for c, g in (("A", 40), ("B", 25), ("C", 16), ("D", 10)) if q >= g), "unter D")
        p(f"| {name} | {fmt(T)} | {fmt(V / (20 * T), 1)} | {fmt(1.25 * V / (20 * T), 1)} | {fmt(q, 1)} | {kl} | {fmt(A / N)} |")
    p("")
    p(f"Für Klasse D bei {N} Plätzen wäre T ≤ V/(10·N) = {fmt(V / (10 * N))} s nötig, für Klasse C "
      f"T ≤ V/(16·N) = {fmt(V / (16 * N))} s. 1,5 m² Absorptionsfläche je Platz ergeben "
      f"{fmt(1.5 * N, 1)} m², 3 m² je Platz {fmt(3 * N, 1)} m².\n")

    p("## Tabelle E – Zielwerte DIN 18041 Gruppe A (Orientierung für Bühnennutzung)\n")
    lgV = math.log10(V)
    for k, (a, b, txt) in {"A1": (0.45, 0.07, "Musik"), "A2": (0.37, -0.14, "Sprache/Vortrag"),
                           "A3": (0.32, -0.17, "Unterricht/Kommunikation")}.items():
        p(f"- {k} {txt}: T_soll = {fmt(a)}·lg V {'+' if b >= 0 else '−'} {fmt(abs(b))} = "
          f"{fmt(a)} × {lgV:.3f} {'+' if b >= 0 else '−'} {fmt(abs(b))} = **{fmt(a * lgV + b)} s**".replace(".", ",", 1))
    print("\n".join(out))


if __name__ == "__main__":
    main()
