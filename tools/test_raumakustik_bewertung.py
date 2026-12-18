"""Tests für raumakustik_bewertung.py gegen Werte aus Bericht, Norm und Literatur.

Aufruf: python -m pytest test_raumakustik_bewertung.py   (oder direkt mit python)
"""
import math

import raumakustik_bewertung as rb


def approx(a, b, tol):
    return abs(a - b) <= tol


def test_sabine_wie_bericht_anhang_A2():
    # Bericht A2: A Ist bei V = 227,2 m³ und T30 1 kHz
    for T, A in ((1.59, 23.3), (1.01, 36.7), (0.80, 46.3), (0.65, 57.0)):
        assert approx(rb.sabine_A(227.2, T), A, 0.05)
    # Vorhang nach Sabine (Bericht A2): 1,22 / 0,84 / 0,69 / 0,58 s
    for A, T in ((23.3, 1.22), (36.7, 0.84), (46.3, 0.69), (57.0, 0.58)):
        assert approx(rb.sabine_T(227.2, A + 7.2), T, 0.006)


def test_din18041_tabelle3():
    assert rb.din18041_av_target(2.5, "B3") == 0.20
    assert rb.din18041_av_target(2.4, "B5") == 0.30
    assert rb.din18041_av_target(3.0, "B1") == 0.0
    # Vergleichswerte FSA-Leitfaden (B3): 3 m -> 0,19, 3,5 m -> 0,18, 5 m -> 0,16
    assert approx(rb.din18041_av_target(3.0, "B3"), 0.19, 0.005)
    assert approx(rb.din18041_av_target(3.5, "B3"), 0.18, 0.005)
    assert approx(rb.din18041_av_target(5.0, "B3"), 0.16, 0.005)
    # Stetigkeit bei h = 2,5 m (Gleichung liefert dort etwa den Tabellenwert)
    for na, low in (("B2", 0.15), ("B3", 0.20), ("B4", 0.25), ("B5", 0.30)):
        assert approx(rb.din18041_av_target(2.5001, na), low, 0.005)


def test_rindel_kapazitaet():
    for V, T in ((190, 1.245), (500, 0.5), (2000, 0.8)):
        n = rb.rindel_capacity(V, T)
        assert approx(n, V / (20 * T), 0.05 * V / (20 * T))
        assert approx(rb.rindel_level(n, V, T), 71.0, 1e-6)
    # Pegel steigt mit N und sinkt mit kürzerem T
    assert rb.rindel_level(40, 190, 1.2) > rb.rindel_level(20, 190, 1.2)
    assert rb.rindel_level_reduction(40, 190, 1.2, 0.6) > 0


def test_absorption_je_person():
    r = rb.absorption_per_person(190, 1.20, {26: 0.81, 51: 0.65, 85: 0.54})
    assert approx(r[26], 0.48, 0.01) and approx(r[85], 0.37, 0.01)


def test_absorberflaeche():
    S, per = rb.absorber_flaeche({250: 10.0, 500: 5.0}, (0, 0.52, 0.53, 0, 0, 0),
                                 (0, 0.02, 0.03, 0, 0, 0))
    assert approx(S, 20.0, 1e-9) and approx(per[500], 10.0, 1e-9)


def test_poroeser_absorber_plausibel():
    # 50 mm poröser Absorber, sigma 10 kPa s/m², schallhart: steigt mit f, hoch ab 2 kHz.
    # Gegenprobe senkrechter Einfall 500 Hz: Delany-Bazley von Hand 0,53, Miki hier ~0,49.
    a = rb.filz_alpha_oktaven(0.05, 10e3, 0.0)
    assert a[0] < a[2] < a[3] and a[4] > 0.85
    assert approx(rb.filz_alpha(500, 0.05, 10e3, 0.0, theta_max_deg=0.5, n_theta=2), 0.51, 0.05)
    # Luftspalt verbessert die tiefen Frequenzen eines dünnen Filzes
    ohne = rb.filz_alpha_oktaven(0.01, 50e3, 0.0)
    mit = rb.filz_alpha_oktaven(0.01, 50e3, 0.10)
    assert mit[1] > ohne[1] and mit[2] > ohne[2]
    assert all(0 <= x <= 1 for x in mit)


def test_unterschiedsschwelle():
    assert approx(rb.ueber_schwelle("D50", 0.028), 0.56, 1e-9)
    assert approx(rb.ueber_schwelle("EDT_rel", -0.06, 0.68), 1.76, 0.01)


def test_repo_daten_dwg():
    """Liest isimpa/paerchen_dwg aus dem Repository, falls vorhanden (sonst übersprungen)."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    erg = root / "isimpa" / "paerchen_dwg"
    if not (erg / "modell.json").exists():
        return
    d = rb.lade_repo(str(erg), str(root / "materials.json"))
    leer = d["varianten"]["leer"]
    A = rb.sabine_A(leer["V_luft"], leer["T30"][1000])
    assert approx(A, 25.9, 0.3)  # Bericht 6.5
    fl = rb.flaechenbilanz([(k, S, m) for k, (S, m) in leer["flaechen"].items()], d["alpha"])
    assert approx(fl[1000], 47.4, 0.3)  # Σ S·α mit 71,5 m² "sitzbank_gepolstert"
    assert leer["V_brutto"] == 201.6


def test_luftdaempfung_iso9613():
    # ISO 9613-1, Tabelle 1 (20 °C, 50 %): 1 kHz 4,66 dB/km, 2 kHz 9,86 dB/km (±1 %)
    assert approx(rb.luft_m(1000) * 4343, 4.66, 0.05)
    assert approx(rb.luft_m(2000) * 4343, 9.86, 0.1)


def test_modell_v2_flaechen():
    """Modell v2: Kissenfläche der Bänke höchstens ca. 7 m², verdeckte Flächen getrennt, Volumen DIN 18041."""
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    f = root / "isimpa" / "paerchen_dwg_v2" / "modell.json"
    if not f.exists():
        return
    m = json.loads(f.read_text(encoding="utf-8"))
    a0 = m["A0"]
    kissen = sum(S for k, S in a0["flaechen_m2"].items() if k.startswith(("BANK oben", "HOCHBANK oben"))
                 and "polster_kunstleder" in k)
    assert 4.0 <= kissen <= 7.1
    assert not any("sitzbank_gepolstert" in k for k in a0["flaechen_m2"])
    assert a0["V_brutto_m3"] == 201.6 and a0["V_luft_m3"] < a0["V_brutto_m3"]
    assert a0["moebel"] == {"tische": 10, "stuehle": 12, "hocker": 17}
    vh = sum(S for k, S in m["A1"]["flaechen_m2"].items() if "filz_1cm_vor_glas" in k)
    assert approx(vh, 8.0, 0.05)  # Vorhang 4 × 2 m
    assert approx(m["A2"]["decke_absorber"]["flaeche_m2"], 30.0, 0.3)
    assert m["A2p"]["decke_absorber"]["flaeche_m2"] <= 45.0 + 0.3
    for n in (10, 20, 30, 40, 50):
        assert m[f"B{n}"]["personen"] == m[f"B{n}"]["sitzend"] + m[f"B{n}"]["stehend"] == n


def test_repo_daten_v2():
    """Auswertung v2: Flächenbilanz und A aus T30 stimmen innerhalb ca. 20 % überein (sonst erklären)."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    erg = root / "isimpa" / "paerchen_dwg_v2"
    if not (erg / "spektrum.csv").exists():
        return
    out = rb.bewertung_v2(str(erg), str(root / "materials.json"), zeichnen=False)
    a0 = out["varianten"]["A0"]
    for f in rb.BANDS_B:
        assert 0.8 <= a0["anteil"][f] <= 1.2
    # Maßnahmen senken T_m und erhöhen die Kapazität
    if "A3" in out["varianten"]:
        assert out["varianten"]["A3"]["T_m"] < out["varianten"]["A1"]["T_m"] < a0["T_m"]
        assert out["varianten"]["A3"]["kapazitaet"] > a0["kapazitaet"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok ", name)
