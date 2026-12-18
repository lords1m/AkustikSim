"""Mittelung über viele Quell- und Empfängerpositionen (sender- und empfängerunabhängige Kennwerte).

Ablauf (alle Schritte idempotent, Zwischenstände liegen im Arbeitsordner):

    .venv/Scripts/python tools/isimpa_mehrquellen.py positionen
    .venv/Scripts/python tools/isimpa_mehrquellen.py vorbereiten [--teilchen 250000]
    .venv/Scripts/python tools/isimpa_mehrquellen.py rechnen [--parallel 8]
    "C:\\Program Files\\I-SIMPA\\python.exe" tools/isimpa_export_empfaenger.py ARBEITSORDNER
    .venv/Scripts/python tools/isimpa_mehrquellen.py auswerten

positionen   50 Quellen (1,5 m) und 24 Empfänger (1,2 m) gleichmäßig im freien Grundriss
             (Abstand zu Wänden ≥ 0,5 m, zu Möbeln und Gästen aller Szenarien ≥ 0,3 m;
             Höhen nach DIN EN ISO 3382-2). Farthest-Point-Auswahl aus Zufallskandidaten, Seed fest.
vorbereiten  je Szenario und Quelle ein Lauf: config.xml/mesh/tetramesh aus dem Basislauf kopiert,
             Quelle versetzt, Punktempfänger ersetzt, Schnittempfänger entfernt.
rechnen      spps.exe für alle Läufe ohne Ergebnis, mehrere parallel.
auswerten    EDT, T30, C50, C80, D50 je Quelle-Empfänger-Paar und Band. Paare mit Abstand
             < d_min = 2·sqrt(V/(c·T)) (DIN EN ISO 3382-2, Gl. 1) werden verworfen.
             Zeitfenster für C50/C80/D50 beginnen beim Eintreffen des Direktschalls
             (erstes Zeitintervall mit Energie, 10-ms-Raster). Ausgabe: Mittel, Standardabweichung,
             Median und 10/90-%-Quantile über alle Paare.
"""
import argparse
import json
import math
import os
import random
import shutil
import struct
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ROOM = ROOT / "rooms" / "paerchen_gastraum.json"
MODELL = ROOT / "isimpa" / "paerchen"
OUT = MODELL / "mehrquellen"
# Arbeitsordner der Läufe; ohne lokale Läufe: ISIMPA_WS auf das Ziel von
# "tools/isimpa_rohdaten.py entpacken" setzen.
WS = Path(os.environ.get("ISIMPA_WS", Path.home() / "Documents" / "isimpa-mcp-runs"))
ARBEIT = WS / "mehrquellen"
SPPS = Path(r"C:\Program Files\I-SIMPA\spps.exe")

VARIANTEN = {  # Name -> (Basislauf, 3DS-Modell)
    "leer": ("gastraum_leer_karte", "gastraum.3ds"),
    "halb": ("gastraum_halb_karte", "gastraum_halb.3ds"),
    "voll": ("gastraum_voll_karte", "gastraum_voll.3ds"),
    "gedraenge": ("gastraum_gedraenge_karte", "gastraum_gedraenge.3ds"),
    "leer_vorhang": ("gastraum_leer_vorhang_karte", "gastraum_leer_vorhang.3ds"),
    "halb_vorhang": ("gastraum_halb_vorhang_karte", "gastraum_halb_vorhang.3ds"),
    "voll_vorhang": ("gastraum_voll_vorhang_karte", "gastraum_voll_vorhang.3ds"),
    "gedraenge_vorhang": ("gastraum_gedraenge_vorhang_karte", "gastraum_gedraenge_vorhang.3ds"),
}
HUELLE = {"BODEN", "DECKE", "WAENDE", "FASSADE", "VORHANG", "BUEHNE"}  # Bühne: 0,2 m Podest
BANDS = ["125 Hz", "250 Hz", "500 Hz", "1000 Hz", "2000 Hz", "4000 Hz"]
Z_QUELLE, Z_EMPF = 1.5, 1.2
N_QUELLEN, N_EMPF = 50, 24
C = 343.0


# --- Geometrie -------------------------------------------------------------------------------
def lies_3ds(path):
    """{Objektname: [(x, y, z), ...] je Dreieck} aus einer mit isimpa_geometrie.py geschriebenen 3DS."""
    data = Path(path).read_bytes()
    out = {}

    def chunks(a, b):
        while a < b:
            cid, ln = struct.unpack_from("<HI", data, a)
            yield cid, a + 6, a + ln
            a += ln

    def walk(a, b, name=None):
        verts = None
        for cid, p, e in chunks(a, b):
            if cid in (0x4D4D, 0x3D3D, 0x4100):
                walk(p, e, name)
            elif cid == 0x4000:
                z = data.index(b"\0", p)
                walk(z + 1, e, data[p:z].decode("ascii"))
            elif cid == 0x4110:
                n = struct.unpack_from("<H", data, p)[0]
                verts = [struct.unpack_from("<3f", data, p + 2 + 12 * i) for i in range(n)]
                out.setdefault(name, {"v": [], "t": []})["v"] = verts
            elif cid == 0x4120:
                n = struct.unpack_from("<H", data, p)[0]
                out.setdefault(name, {"v": [], "t": []})["t"] = [
                    struct.unpack_from("<3H", data, p + 2 + 8 * i) for i in range(n)]
    walk(0, len(data))
    return out


def belegt(path, gruppen=None, ohne=()):
    """Grundrissfläche der Einbauten bzw. Gäste (Projektion der Nicht-Hüllflächen)."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    polys = []
    for name, o in lies_3ds(path).items():
        if name in HUELLE or name in ohne or (gruppen and name not in gruppen):
            continue
        for t in o["t"]:
            p = Polygon([o["v"][i][:2] for i in t])
            if p.area > 1e-6:
                polys.append(p)
    return unary_union(polys)


def positionen(_a):
    """Punkte gleichmäßig im leeren Raum (Wand 0,5 m, Möbel 0,3 m); je Szenario werden Punkte,
    die in einem Gast (+ 0,15 m) liegen, auf den nächsten freien Punkt verschoben."""
    from shapely.geometry import Point, Polygon
    from shapely.ops import nearest_points
    room = json.loads(ROOM.read_text(encoding="utf-8"))
    fp = Polygon(room["room"]["footprint"]).buffer(0)
    moebel = belegt(MODELL / "gastraum.3ds")
    frei = fp.buffer(-0.5, join_style="mitre").difference(moebel.buffer(0.3))
    rng = random.Random(20261215)
    minx, miny, maxx, maxy = frei.bounds
    kand = []
    while len(kand) < 20000:
        p = (rng.uniform(minx, maxx), rng.uniform(miny, maxy))
        if frei.contains(Point(p)):
            kand.append(p)
    kand = np.array(kand)

    def fps(n, weg=None):
        d = np.full(len(kand), np.inf)
        for q in (weg if weg is not None else []):
            d = np.minimum(d, np.hypot(*(kand - q).T))
        wahl = [0 if weg is None else int(np.argmax(d))]
        for _ in range(n - 1):
            d = np.minimum(d, np.hypot(*(kand - kand[wahl[-1]]).T))
            wahl.append(int(np.argmax(d)))
        return kand[wahl]

    q = fps(N_QUELLEN)
    e = fps(N_EMPF, weg=q)
    res = {"_info": "Quellen auf %.1f m, Empfänger auf %.1f m, gleichmäßig (Farthest-Point) im leeren "
                    "Raum: Grundriss − 0,5 m Wandabstand − (Möbel + 0,3 m), zulässige Fläche %.1f m² von "
                    "%.1f m². Je Szenario werden Punkte in Gästen (+ 0,15 m) auf den nächsten freien Punkt "
                    "verschoben." % (Z_QUELLE, Z_EMPF, frei.area, fp.area),
           "szenarien": {}}
    gaeste_alle = {}
    for var, (_, m) in VARIANTEN.items():
        g = belegt(MODELL / m, gruppen={"PERSONEN"})
        gaeste_alle[var] = g
        frei_s = frei.difference(g.buffer(0.15)) if not g.is_empty else frei
        out, shift = {}, []
        for key, pts, z in (("quellen", q, Z_QUELLE), ("empfaenger", e, Z_EMPF)):
            lst = []
            for x, y in pts:
                pt = Point(x, y)
                if not frei_s.contains(pt):
                    pt = nearest_points(frei_s.buffer(-0.01), pt)[0]
                shift.append(math.hypot(pt.x - x, pt.y - y))
                lst.append([round(pt.x, 3), round(pt.y, 3), z])
            out[key] = lst
        out["verschiebung_max_m"] = round(max(shift), 2)
        out["verschoben"] = int(sum(s > 1e-3 for s in shift))
        res["szenarien"][var] = out
        print(var, "verschoben:", out["verschoben"], "max", out["verschiebung_max_m"], "m")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "positionen.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    zeichne_positionen(fp, moebel, frei, q, e, gaeste_alle["voll"], res["szenarien"]["voll"])
    print(res["_info"])


def zeichne_positionen(fp, blockiert, frei, q, e, gaeste, voll):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 6.5))

    def fl(g, **kw):
        for p in getattr(g, "geoms", [g]):
            if p.geom_type == "Polygon":
                ax.fill(*p.exterior.xy, **kw)
    fl(fp, color="#eeeeee", zorder=0)
    fl(frei, color="#d8ecd8", zorder=1)
    fl(blockiert, color="#777777", alpha=0.7, zorder=2)
    fl(gaeste, color="#bbbbbb", alpha=0.8, zorder=2)
    vq = np.array(voll["quellen"])[:, :2]
    ve = np.array(voll["empfaenger"])[:, :2]
    for a_, b_ in list(zip(q, vq)) + list(zip(e, ve)):
        if np.hypot(*(a_ - b_)) > 1e-3:
            ax.annotate("", b_, a_, arrowprops=dict(arrowstyle="->", color="k", lw=.6), zorder=5)
    ax.plot(*fp.exterior.xy, color="k", lw=1, zorder=3)
    ax.scatter(q[:, 0], q[:, 1], marker="*", s=70, c="#d62728", label=f"{len(q)} Quellen (1,5 m)", zorder=4)
    ax.scatter(e[:, 0], e[:, 1], marker="o", s=28, c="#1f77b4", label=f"{len(e)} Empfänger (1,2 m)", zorder=4)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.legend(loc="upper right", fontsize=8)
    ax.set_title("Quell- und Empfängerpositionen · grün = zulässig (leer), dunkelgrau = Möbel,\nhellgrau = Gäste „voll“, Pfeile = Verschiebung im Szenario „voll“", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "positionen.png", dpi=150)


# --- Läufe -----------------------------------------------------------------------------------
def vorbereiten(a):
    pos = json.loads((OUT / "positionen.json").read_text(encoding="utf-8"))
    for var, (basis, _) in VARIANTEN.items():
        b = WS / basis
        pv = pos["szenarien"][var]
        for k, qp in enumerate(pv["quellen"], 1):
            d = ARBEIT / var / f"q{k:02d}"
            if (d / "config.xml").exists():
                continue
            d.mkdir(parents=True, exist_ok=True)
            for f in ("mesh.cbin", "tetramesh.mbin"):
                shutil.copy2(b / f, d / f)
            tree = ET.parse(b / "config.xml")
            r = tree.getroot()
            sim = r.find(".//simulation")
            sim.set("nbparticules", str(a.teilchen))
            sim.set("random_seed", str(k))
            sim.set("duree_simulation", "3")
            for el in r.iter():
                if "workingdirectory" in el.attrib:
                    el.set("workingdirectory", str(d) + "\\")
            quellen = r.find(".//sources")
            src = quellen.findall("source")
            for s in src[1:]:
                quellen.remove(s)
            src[0].set("x", str(qp[0])); src[0].set("y", str(qp[1])); src[0].set("z", str(qp[2]))
            rp = r.find(".//recepteursp")
            vorlage = rp.find("recepteur_ponctuel")
            for old in list(rp.findall("recepteur_ponctuel")):
                rp.remove(old)
            for j, ep in enumerate(pv["empfaenger"], 1):
                el = ET.fromstring(ET.tostring(vorlage))
                el.set("name", f"E{j:02d}"); el.set("lbl", f"E{j:02d}")
                el.set("x", str(ep[0])); el.set("y", str(ep[1])); el.set("z", str(ep[2]))
                el.set("id", str(9000 + j))
                rp.append(el)
            rs = r.find(".//recepteurss")
            if rs is not None:
                for old in list(rs):
                    rs.remove(old)
            tree.write(d / "config.xml", encoding="utf-8", xml_declaration=True)
    print("vorbereitet:", sum(1 for _ in ARBEIT.glob("*/q*/config.xml")), "Läufe")


def _fertig(d):
    return (d / "Punctual receivers").is_dir() and "End of calculation" in (
        (d / "solver.log").read_text(errors="ignore") if (d / "solver.log").exists() else "")


def _rechne(d):
    t0 = time.time()
    with open(d / "solver.log", "wb") as log:
        subprocess.run([str(SPPS), str(d / "config.xml")], cwd=str(SPPS.parent), stdout=log,
                       stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return d, time.time() - t0


def rechnen(a):
    offen = sorted(d.parent for d in ARBEIT.glob(a.muster + "/config.xml") if not _fertig(d.parent))
    print(len(offen), "Läufe offen", flush=True)
    with ThreadPoolExecutor(a.parallel) as ex:
        for i, (d, s) in enumerate(ex.map(_rechne, offen), 1):
            print(f"{i}/{len(offen)} {d.parent.name}/{d.name} {s:.0f} s ok={_fertig(d)}", flush=True)


# --- Auswertung ------------------------------------------------------------------------------
def kennwerte(e, dt, beginn_db=None):
    """EDT, T30, C50, C80, D50 aus einer Energie-Zeitreihe; Fenster ab Direktschall.

    beginn_db=None: Beginn = erster Zeitschritt mit Energie (bisherige Auswertung).
    beginn_db=20: Beginn = erster Zeitschritt, dessen Energie höchstens 20 dB unter dem Maximum der
    Reihe liegt (DIN EN ISO 3382-1, A.3.4: Beginn mindestens 20 dB unter dem Maximum, vor dem
    wesentlichen Teil der Antwort). Gilt mit und ohne Sichtverbindung gleich: ohne Sicht ist das die
    erste kräftige Reflexion. Die Fenster 50/80 ms beginnen am Anfang dieses Zeitschritts."""
    e = np.asarray(e, float)
    nz = np.flatnonzero(e > 0) if beginn_db is None else np.flatnonzero(e >= e.max() * 10 ** (-beginn_db / 10))
    if len(nz) == 0:
        return None
    e = e[nz[0]:]
    edc = np.cumsum(e[::-1])[::-1]
    with np.errstate(divide="ignore"):
        db = 10 * np.log10(edc / edc[0])
    t = np.arange(len(e)) * dt

    def abkl(a, b):
        sel = (db <= a) & (db >= b) & np.isfinite(db)
        if sel.sum() < 3:
            return np.nan
        k = np.polyfit(t[sel], db[sel], 1)[0]
        return -60.0 / k if k < 0 else np.nan

    def frueh(ms):
        n = int(round(ms / 1000 / dt))
        return e[:n].sum(), e[n:].sum()
    f50, s50 = frueh(50)
    f80, s80 = frueh(80)
    return {"EDT": abkl(0, -10), "T30": abkl(-5, -35), "C50": 10 * np.log10(f50 / s50),
            "C80": 10 * np.log10(f80 / s80), "D50": 100 * f50 / (f50 + s50), "L": 10 * np.log10(e.sum())}


def auswerten(_a):
    pos = json.loads((OUT / "positionen.json").read_text(encoding="utf-8"))
    room = json.loads(ROOM.read_text(encoding="utf-8"))
    from shapely.geometry import Polygon
    V = Polygon(room["room"]["footprint"]).area * room["room"]["height"]
    ergebnis = {"_info": {"V_m3": round(V, 1), "quellen": N_QUELLEN, "empfaenger": N_EMPF}}
    paare_roh = {}
    for var in VARIANTEN:
        Q = np.array(pos["szenarien"][var]["quellen"]); E = np.array(pos["szenarien"][var]["empfaenger"])
        werte = {b: {p: [] for p in ("EDT", "T30", "C50", "C80", "D50", "L")} for b in BANDS}
        roh = []
        for k in range(1, len(Q) + 1):
            f = ARBEIT / var / f"q{k:02d}" / "empfaenger.json"
            if not f.exists():
                continue
            rec = json.loads(f.read_text())
            dt = rec.pop("_dt", 0.01)
            for name, bands in rec.items():
                j = int(name[1:]) - 1
                r = float(np.linalg.norm(Q[k - 1] - E[j]))
                for b in BANDS:
                    kw = kennwerte(bands[b], dt)
                    if kw:
                        roh.append({"q": k, "e": j + 1, "r": round(r, 2), "band": b, **{p: round(float(v), 3) for p, v in kw.items()}})
        if not roh:
            continue
        # d_min aus der vorläufigen T30 (Median 1 kHz) dieser Variante
        t_est = np.nanmedian([x["T30"] for x in roh if x["band"] == "1000 Hz"])
        dmin = 2 * math.sqrt(V / (C * t_est))
        gueltig = [x for x in roh if x["r"] >= dmin]
        for x in gueltig:
            for p in werte[x["band"]]:
                werte[x["band"]][p].append(x[p])
        stat = {}
        for b in BANDS:
            stat[b] = {}
            for p, v in werte[b].items():
                v = np.array(v, float)
                v = v[np.isfinite(v)]
                if p == "L":
                    continue
                stat[b][p] = {"mittel": round(float(v.mean()), 3), "std": round(float(v.std(ddof=1)), 3),
                              "median": round(float(np.median(v)), 3), "q10": round(float(np.quantile(v, .1)), 3),
                              "q90": round(float(np.quantile(v, .9)), 3), "n": int(len(v))}
        ergebnis[var] = {"d_min_m": round(dmin, 2), "laeufe": len({x["q"] for x in roh}),
                         "paare": len(gueltig) // len(BANDS), "paare_verworfen": (len(roh) - len(gueltig)) // len(BANDS),
                         "kennwerte": stat}
        paare_roh[var] = roh
    (OUT / "mittelwerte.json").write_text(json.dumps(ergebnis, indent=1, ensure_ascii=False), encoding="utf-8")
    (OUT / "paare.json").write_text(json.dumps(paare_roh), encoding="utf-8")
    zeilen = ["variante;band_hz;kennwert;mittel;median;q10;q90;std;n"]
    for var, r in ergebnis.items():
        if var.startswith("_"):
            continue
        for b in BANDS:
            for kw, x in r["kennwerte"][b].items():
                zeilen.append(";".join(str(v) for v in (var, b.split()[0], kw, x["mittel"], x["median"],
                                                        x["q10"], x["q90"], x["std"], x["n"])))
    (OUT / "spektrum.csv").write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    zeichne_ergebnis(ergebnis, paare_roh)
    for var, r in ergebnis.items():
        if var.startswith("_"):
            continue
        k = r["kennwerte"]["1000 Hz"]
        print(f"{var:18s} d_min {r['d_min_m']} m, {r['paare']} Paare | T30 {k['T30']['mittel']:.2f}±{k['T30']['std']:.2f} s"
              f" | EDT {k['EDT']['mittel']:.2f} | C50 {k['C50']['median']:.1f} dB | C80 {k['C80']['median']:.1f} dB"
              f" | D50 {k['D50']['median']:.0f} %")


def zeichne_ergebnis(erg, roh):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    f = [125, 250, 500, 1000, 2000, 4000]
    farbe = {"leer": "#1f77b4", "halb": "#2ca02c", "voll": "#ff7f0e", "gedraenge": "#d62728"}
    label = {"leer": "leer", "halb": "halb besetzt", "voll": "voll", "gedraenge": "gedrängt"}
    fig, axs = plt.subplots(2, 3, figsize=(15, 8.4))
    axs = axs.ravel()
    groessen = (("T30", "s"), ("EDT", "s"), ("C50", "dB"), ("C80", "dB"), ("D50", "%"))
    for ax, (p, unit) in zip(axs, groessen):
        lage = "mittel" if p in ("T30", "EDT") else "median"
        for b in farbe:
            for suff, ls in (("", "-"), ("_vorhang", "--")):
                v = erg.get(b + suff)
                if not v:
                    continue
                m = [v["kennwerte"][x][p][lage] for x in BANDS]
                lo = [v["kennwerte"][x][p]["q10"] for x in BANDS]
                hi = [v["kennwerte"][x][p]["q90"] for x in BANDS]
                ax.plot(f, m, ls, color=farbe[b], marker="o", ms=3,
                        label=label[b] + (" mit Vorhang" if suff else ""))
                if not suff:
                    ax.fill_between(f, lo, hi, color=farbe[b], alpha=0.12, lw=0)
        ax.set_xscale("log"); ax.set_xticks(f); ax.set_xticklabels([str(x) for x in f]); ax.minorticks_off()
        ax.set_xlabel("Oktavband (Hz)"); ax.set_ylabel(f"{p} ({unit})"); ax.grid(alpha=.3)
        ax.set_title(f"{p}: {'Mittel' if lage == 'mittel' else 'Median'} über alle Paare, Fläche = 10–90 %", fontsize=10)
    h, l = axs[0].get_legend_handles_labels()
    axs[5].axis("off")
    axs[5].legend(h, l, loc="center", fontsize=9, title="durchgezogen ohne, gestrichelt mit Vorhang")
    fig.suptitle("Mittel über %d Quellen × %d Empfänger (Paare < d_min verworfen)"
                 % (erg["_info"]["quellen"], erg["_info"]["empfaenger"]))
    fig.tight_layout()
    fig.savefig(OUT / "mittel_baender.png", dpi=150)

    fig, axs = plt.subplots(1, 2, figsize=(12, 4.4))
    for ax, p, unit in zip(axs, ("C50", "D50"), ("dB", "%")):
        for b in farbe:
            x = [r for r in roh.get(b, []) if r["band"] == "1000 Hz"]
            if x:
                ax.scatter([r["r"] for r in x], [r[p] for r in x], s=4, alpha=.35, color=farbe[b], label=label[b])
        ax.set_xlabel("Abstand Quelle–Empfänger (m)"); ax.set_ylabel(f"{p} ({unit}), 1 kHz"); ax.grid(alpha=.3)
    axs[0].legend(fontsize=8, markerscale=3)
    fig.suptitle("Deutlichkeit über dem Abstand, alle Paare ohne Vorhang (1 kHz)")
    fig.tight_layout()
    fig.savefig(OUT / "mittel_abstand.png", dpi=150)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("positionen")
    p = sp.add_parser("vorbereiten"); p.add_argument("--teilchen", type=int, default=250000)
    p = sp.add_parser("rechnen"); p.add_argument("--parallel", type=int, default=8)
    p.add_argument("--muster", default="*/q*")
    sp.add_parser("auswerten")
    a = ap.parse_args()
    {"positionen": positionen, "vorbereiten": vorbereiten, "rechnen": rechnen, "auswerten": auswerten}[a.cmd](a)


if __name__ == "__main__":
    main()
