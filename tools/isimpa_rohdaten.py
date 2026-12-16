"""Rohdaten der SPPS-Läufe verlustfrei und ohne libsimpa lesbar ins Repo packen (und zurück).

Die vollständigen Laufordner (~2,2 GB, Netze, Animationen, Binärformate von I-Simpa) bleiben
lokal. Ins Repo kommen alle Ergebnisdaten, aus denen die Auswertungen und Karten entstehen:

  isimpa/paerchen/rohdaten/
    mehrquellen_empfaenger.npz   Energie je Zeitschritt [Szenario, Quelle, Empfänger, Band, t]
                                 aus "Punctual receivers/*/Sound level.recp" (float32, 10 ms),
                                 dazu Quell-/Empfängerpositionen je Szenario
    einzelquelle_<szenario>.npz  Quelle an der Bühne: Punktempfänger R1–R4 [Empfänger, Band, t]
                                 und Schnitt-Flächenempfänger je Schnitt: Dreiecke [n, 3, 3] und
                                 Energie [Band, n, t] aus "Surface receiver/<Band>/rs_cut.csbin"
    laeufe_protokolle.tar.xz     config.xml und solver.log aller Läufe

Schritte (packen braucht vorher die Exporte, beide mit I-Simpa-Python):
    "C:\\Program Files\\I-SIMPA\\python.exe" tools/isimpa_export_empfaenger.py <WS>/mehrquellen
    "C:\\Program Files\\I-SIMPA\\python.exe" tools/isimpa_export_schnitte.py <lauf> <WS>/_export/<szenario>/<Band> --band <Band>
    .venv/Scripts/python tools/isimpa_rohdaten.py packen
Zurück in die Ordnerstruktur, die isimpa_mehrquellen.py auswerten bzw. isimpa_karten.py lesen:
    python tools/isimpa_rohdaten.py entpacken ZIEL
"""
import argparse
import io
import json
import sys
import tarfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from isimpa_mehrquellen import ARBEIT, BANDS, OUT, VARIANTEN, WS  # noqa: E402

ROH = OUT.parent / "rohdaten"
DT = 0.01


def _kurven(d, namen, n_t):
    a = np.zeros((len(namen), len(BANDS), n_t), np.float32)
    for i, n in enumerate(namen):
        for j, b in enumerate(BANDS):
            x = np.asarray(d[n][b], np.float32)
            a[i, j, :len(x)] = x
    return a


def packen(_a):
    ROH.mkdir(exist_ok=True)
    pos = json.loads((OUT / "positionen.json").read_text(encoding="utf-8"))
    var = list(VARIANTEN)
    # Mehrquellen
    n_q = len(pos["szenarien"][var[0]]["quellen"])
    n_e = len(pos["szenarien"][var[0]]["empfaenger"])
    e_namen = [f"E{j:02d}" for j in range(1, n_e + 1)]
    probe = json.loads((ARBEIT / var[0] / "q01" / "empfaenger.json").read_text())
    n_t = len(probe[e_namen[0]][BANDS[0]])
    energie = np.zeros((len(var), n_q, n_e, len(BANDS), n_t), np.float32)
    for i, v in enumerate(var):
        for k in range(n_q):
            d = json.loads((ARBEIT / v / f"q{k + 1:02d}" / "empfaenger.json").read_text())
            energie[i, k] = _kurven(d, e_namen, n_t)
    np.savez_compressed(
        ROH / "mehrquellen_empfaenger.npz", energie=energie, dt=DT,
        szenarien=np.array(var), baender=np.array(BANDS), empfaenger=np.array(e_namen),
        quellen_pos=np.array([pos["szenarien"][v]["quellen"] for v in var], np.float32),
        empfaenger_pos=np.array([pos["szenarien"][v]["empfaenger"] for v in var], np.float32))
    print("mehrquellen_empfaenger.npz", energie.shape)
    # Einzelquelle
    for v, (basis, _) in VARIANTEN.items():
        lauf = WS / basis
        d = json.loads((lauf / "empfaenger.json").read_text())
        r_namen = sorted(k for k in d if not k.startswith("_"))
        felder = {"empfaenger": np.array(r_namen), "punkt_energie": _kurven(d, r_namen, n_t),
                  "dt": DT, "baender": np.array(BANDS)}
        schnitte = sorted(p.stem for p in (WS / "_export" / v / BANDS[0]).glob("*.f32"))
        for s in schnitte:
            meta = json.loads((WS / "_export" / v / BANDS[0] / f"{s}.json").read_text())
            nf, nt = len(meta["dreiecke"]), meta["n_t"]
            felder[f"{s}__dreiecke"] = np.array(meta["dreiecke"], np.float32)
            felder[f"{s}__dt"] = meta["dt"]
            felder[f"{s}__energie"] = np.stack([
                np.fromfile(WS / "_export" / v / b / f"{s}.f32", np.float32).reshape(nf, nt)
                for b in BANDS])
        felder["schnitte"] = np.array(schnitte)
        np.savez_compressed(ROH / f"einzelquelle_{v}.npz", **felder)
        print(f"einzelquelle_{v}.npz", r_namen, schnitte)
    # Protokolle
    with tarfile.open(ROH / "laeufe_protokolle.tar.xz", "w:xz") as tar:
        laeufe = [WS / b for b, _ in VARIANTEN.values()]
        laeufe += sorted(p for v in var for p in (ARBEIT / v).glob("q*"))
        for lauf in laeufe:
            for f in ("config.xml", "solver.log"):
                if (lauf / f).exists():
                    tar.add(lauf / f, arcname=f"{lauf.relative_to(WS).as_posix()}/{f}")
    print("laeufe_protokolle.tar.xz", len(laeufe), "Läufe")


def entpacken(a):
    ziel = Path(a.ziel)
    m = np.load(ROH / "mehrquellen_empfaenger.npz")
    for i, v in enumerate(m["szenarien"]):
        for k in range(m["energie"].shape[1]):
            d = {str(e): {str(b): m["energie"][i, k, j, bi].tolist() for bi, b in enumerate(m["baender"])}
                 for j, e in enumerate(m["empfaenger"])}
            d["_dt"] = float(m["dt"])
            o = ziel / "mehrquellen" / str(v) / f"q{k + 1:02d}"
            o.mkdir(parents=True, exist_ok=True)
            (o / "empfaenger.json").write_text(json.dumps(d))
    for f in sorted(ROH.glob("einzelquelle_*.npz")):
        v = f.stem.removeprefix("einzelquelle_")
        z = np.load(f)
        bae = [str(b) for b in z["baender"]]
        d = {str(r): {b: z["punkt_energie"][i, j].tolist() for j, b in enumerate(bae)}
             for i, r in enumerate(z["empfaenger"])}
        for j, b in enumerate(bae):
            o = ziel / "einzelquelle" / v / b
            o.mkdir(parents=True, exist_ok=True)
            (o / "empfaenger.json").write_text(json.dumps(d))
            for s in map(str, z["schnitte"]):
                e = z[f"{s}__energie"][j]
                (o / f"{s}.json").write_text(json.dumps({
                    "name": s, "dt": float(z[f"{s}__dt"]), "n_t": e.shape[1],
                    "dreiecke": z[f"{s}__dreiecke"].tolist()}))
                e.astype(np.float32).tofile(o / f"{s}.f32")
    print("entpackt nach", ziel)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(required=True)
    sub.add_parser("packen").set_defaults(f=packen)
    p = sub.add_parser("entpacken")
    p.add_argument("ziel")
    p.set_defaults(f=entpacken)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
