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


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok ", name)
