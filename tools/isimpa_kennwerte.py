"""Raumakustische Kennwerte als Karten, Echogramme und Spektren aus exportierten I-Simpa-Läufen
(tools/isimpa_export_schnitte.py). Ergänzt tools/isimpa_karten.py und tools/isimpa_vergleich.py.

    .venv/Scripts/python tools/isimpa_kennwerte.py ROOM_JSON OUT_DIR \\
        --ohne leer=DIR halb=DIR voll=DIR gedraenge=DIR \\
        --mit  leer=DIR halb=DIR voll=DIR gedraenge=DIR \\
        [--baender voll=125:DIR,250:DIR,...@125:DIR,...]

Erzeugt:
  10_t20_karte.png        Nachhallzeit T20 je Zelle (1 kHz), ohne / mit Vorhang
  11_edt_karte.png        Early Decay Time je Zelle
  12_c80_karte.png        Klarheitsmaß C80 je Zelle (Musik)
  13_ts_karte.png         Schwerpunktzeit Ts je Zelle
  14_echogramme.png       Echogramme der ersten 300 ms an den Empfängern
  15_kennwerte_empfaenger.png  EDT, T30, C50, D50 je Oktavband und Empfänger
  16_uebersicht.png       Raummittel aller Varianten auf einen Blick
  17_baender_pegel.png    Pegelkarten je Oktavband (nur mit --baender)

Hinweise: Die Zeitauflösung der SPPS-Ergebnisse ist 10 ms; C50/C80/D50 sind deshalb auf
volle 10 ms gerundet. Für die Karten wird die Energie jeder Zelle mit ihren Nachbarn im Umkreis
von 0,3 m gemittelt, sonst ist der späte Nachhall je Zelle zu verrauscht für T20.
"""
import sys, json, argparse
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).parent))
from isimpa_karten import Schnitt, grundriss, tripc, LABEL  # noqa: E402

BANDS = ["125 Hz", "250 Hz", "500 Hz", "1000 Hz", "2000 Hz", "4000 Hz"]
FREQS = [125, 250, 500, 1000, 2000, 4000]
FARBE = {"leer": "#1f77b4", "halb": "#2ca02c", "voll": "#ff7f0e", "gedraenge": "#d62728"}


# --- Kennwerte aus Energie-Zeitreihen (Achse -1 = Zeit) --------------------------------------
def schroeder_db(e):
    edc = np.cumsum(e[..., ::-1], axis=-1)[..., ::-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        return 10 * np.log10(edc / edc[..., :1])


def abklingzeit(e, dt, start, stop):
    """Nachhallzeit (s) je Zeile aus der Schroeder-Kurve, Regression zwischen start und stop dB."""
    db = schroeder_db(np.atleast_2d(e))
    t = np.arange(db.shape[-1]) * dt
    out = np.full(db.shape[0], np.nan)
    for i, row in enumerate(db):
        sel = (row <= start) & (row >= stop) & np.isfinite(row)
        if sel.sum() >= 3:
            k = np.polyfit(t[sel], row[sel], 1)[0]
            if k < 0:
                out[i] = -60.0 / k
    return out


def anteil_db(e, dt, grenze):
    n = int(round(grenze / dt))
    with np.errstate(divide="ignore", invalid="ignore"):
        return 10 * np.log10(e[..., :n].sum(-1) / e[..., n:].sum(-1))


def d50(e, dt):
    n = int(round(0.05 / dt))
    with np.errstate(divide="ignore", invalid="ignore"):
        return 100 * e[..., :n].sum(-1) / e.sum(-1)


def ts_ms(e, dt):
    t = (np.arange(e.shape[-1]) + 0.5) * dt
    with np.errstate(divide="ignore", invalid="ignore"):
        return 1000 * (e * t).sum(-1) / e.sum(-1)


def geglaettet(s, radius=0.3):
    """Energie-Zeitreihen je Zelle, über Nachbarzellen (gleiche Maske) gemittelt."""
    c = s.centroid[:, :2]
    ok = np.where(s.maske)[0]
    e = s.e / s.area[:, None]
    out = np.full_like(e, np.nan)
    for i0 in range(0, len(ok), 500):
        blk = ok[i0:i0 + 500]
        d = np.linalg.norm(c[blk, None, :] - c[None, ok, :], axis=2)
        w = (d <= radius).astype(float)
        out[blk] = (w @ e[ok]) / w.sum(1, keepdims=True)
    return out


def lade(dirs, room):
    out = {}
    for n, d in dirs:
        s = Schnitt(d, "Grundriss_z120")
        s.clip_footprint(room["room"]["footprint"])
        for _ in range(2):
            s.mask_blockiert((0, 1), radius=0.45, schwelle_db=3.0)
        rec = json.loads((Path(d) / "empfaenger.json").read_text())
        out[n] = (s, rec)
    return out


def paare(liste):
    return [tuple(x.split("=", 1)) for x in liste]


# --- Diagramme -------------------------------------------------------------------------------
def karten(out, room, src, recs, varianten, name, titel, einheit, fn, vmin, vmax, cmap, nachkomma=2):
    zeilen = list(varianten)
    names = list(varianten[zeilen[0]])
    fig, axs = plt.subplots(len(zeilen), len(names), figsize=(4.3 * len(names), 3.5 * len(zeilen) + 0.6),
                            constrained_layout=True, squeeze=False)
    for r, z in enumerate(zeilen):
        for c, n in enumerate(names):
            s, _ = varianten[z][n]
            v = fn(s)
            pc = tripc(axs[r, c], s, v, cmap=cmap, vmin=vmin, vmax=vmax)
            grundriss(axs[r, c], room, src, recs)
            if z == "mit":
                for pn in room["room"].get("wall_panels", []):
                    (x0, y0), (x1, y1) = pn["line"]
                    axs[r, c].plot([x0, x1], [y0, y1], color="#00a000", lw=4, solid_capstyle="butt")
            axs[r, c].set_title("%s %s – Median %.*f %s" % (LABEL.get(n, n), "mit Vorhang" if z == "mit" else "",
                                                            nachkomma, np.nanmedian(v), einheit), fontsize=8.5)
            if c:
                axs[r, c].set_ylabel("")
            if r < len(zeilen) - 1:
                axs[r, c].set_xlabel("")
    fig.colorbar(pc, ax=axs, shrink=0.8, label="%s (%s)" % (titel, einheit))
    fig.suptitle("%s auf 1,2 m Höhe (1 kHz) · oben ohne, unten mit Filzvorhang (grün)" % titel)
    fig.savefig(out / name)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("room_json")
    ap.add_argument("out_dir")
    ap.add_argument("--ohne", nargs="+", required=True)
    ap.add_argument("--mit", nargs="+", required=True)
    ap.add_argument("--baender", help="name=125:DIR,250:DIR,...@125:DIR,... (ohne@mit)")
    a = ap.parse_args()
    room = json.loads(Path(a.room_json).read_text(encoding="utf-8"))
    src, recs = room["source"]["position"], room["receivers"]
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 9, "figure.dpi": 130})
    var = {"ohne": lade(paare(a.ohne), room), "mit": lade(paare(a.mit), room)}
    names = list(var["ohne"])
    dt = var["ohne"][names[0]][0].dt

    # geglättete Zeitreihen einmal berechnen
    E = {z: {n: geglaettet(var[z][n][0]) for n in names} for z in var}
    def per_zelle(f):
        cache = {}
        def fn(s):
            for z in E:
                for n in names:
                    if var[z][n][0] is s:
                        key = (z, n)
                        if key not in cache:
                            e = E[z][n]
                            v = np.full(len(e), np.nan)
                            ok = s.maske & np.isfinite(e[:, 0])
                            v[ok] = f(e[ok])
                            cache[key] = v
                        return cache[key]
        return fn

    print("Karten ...")
    karten(out, room, src, recs, var, "10_t20_karte.png", "Nachhallzeit T20", "s",
           per_zelle(lambda e: abklingzeit(e, dt, -5, -25)), 0.4, 1.8, "viridis_r")
    karten(out, room, src, recs, var, "11_edt_karte.png", "Early Decay Time EDT", "s",
           per_zelle(lambda e: abklingzeit(e, dt, 0, -10)), 0.4, 1.8, "viridis_r")
    karten(out, room, src, recs, var, "12_c80_karte.png", "Klarheitsmaß C80", "dB",
           per_zelle(lambda e: anteil_db(e, dt, 0.08)), -6, 10, "RdYlGn", nachkomma=1)
    karten(out, room, src, recs, var, "13_ts_karte.png", "Schwerpunktzeit Ts", "ms",
           per_zelle(lambda e: ts_ms(e, dt)), 20, 140, "magma_r", nachkomma=0)

    # Echogramme -------------------------------------------------------------------------------
    print("Echogramme ...")
    recn = sorted(k for k in var["ohne"][names[0]][1] if not k.startswith("_"))
    show = [n for n in ("leer", "voll") if n in names]
    fig, axs = plt.subplots(len(show), len(recn), figsize=(3.6 * len(recn), 2.9 * len(show) + 0.5),
                            constrained_layout=True, sharex=True, sharey=True, squeeze=False)
    for r, n in enumerate(show):
        for c, rn in enumerate(recn):
            ax = axs[r, c]
            for z, col in (("ohne", FARBE[n]), ("mit", "#00a000")):
                e = np.asarray(var[z][n][1][rn]["1000 Hz"], float)
                t = np.arange(len(e)) * dt * 1000
                with np.errstate(divide="ignore"):
                    db = 10 * np.log10(e / e.max())
                ax.step(t[:31], db[:31], where="post", color=col, lw=1.3,
                        label="ohne Vorhang" if z == "ohne" else "mit Vorhang")
            ax.axvline(50, color="gray", lw=0.6, ls=":")
            ax.axvline(80, color="gray", lw=0.6, ls="--")
            ax.set_ylim(-35, 2)
            ax.grid(alpha=0.3)
            i = int(rn.split()[-1])
            ax.set_title("%s · R%d %s" % (LABEL.get(n, n), i, recs[i - 1]["name"]), fontsize=8.5)
            if r == len(show) - 1:
                ax.set_xlabel("Zeit nach Impuls (ms)")
        axs[r, 0].set_ylabel("Energie je 10 ms (dB re. Max.)")
        axs[r, -1].legend(fontsize=7)
    fig.suptitle("Echogramme an den Empfängern (1 kHz, 10-ms-Raster) · gepunktet 50 ms, gestrichelt 80 ms")
    fig.savefig(out / "14_echogramme.png")
    plt.close(fig)

    # Kennwerte je Empfänger und Band ---------------------------------------------------------
    print("Spektren ...")
    params = [("EDT", "s", lambda e: abklingzeit(e, dt, 0, -10)[0]),
              ("T30", "s", lambda e: abklingzeit(e, dt, -5, -35)[0]),
              ("C50", "dB", lambda e: float(anteil_db(e, dt, 0.05))),
              ("D50", "%", lambda e: float(d50(e, dt)))]
    fig, axs = plt.subplots(len(params), len(recn), figsize=(3.4 * len(recn), 2.5 * len(params) + 0.6),
                            constrained_layout=True, sharex=True, squeeze=False)
    tabelle = {}
    for c, rn in enumerate(recn):
        for r, (p, u, f) in enumerate(params):
            ax = axs[r, c]
            for n in names:
                for z, ls in (("ohne", "-"), ("mit", "--")):
                    v = [f(np.asarray(var[z][n][1][rn][b], float)) for b in BANDS]
                    tabelle.setdefault(z, {}).setdefault(n, {}).setdefault(rn, {})[p] = v
                    ax.plot(FREQS, v, ls, color=FARBE.get(n), marker="o" if z == "ohne" else "s", ms=3,
                            label="%s%s" % (LABEL.get(n, n), "" if z == "ohne" else " + Vorhang"))
            ax.set_xscale("log")
            ax.set_xticks(FREQS)
            ax.set_xticklabels([str(x) for x in FREQS], fontsize=7)
            ax.minorticks_off()
            ax.grid(alpha=0.3)
            if c == 0:
                ax.set_ylabel("%s (%s)" % (p, u))
            if r == 0:
                i = int(rn.split()[-1])
                ax.set_title("R%d %s" % (i, recs[i - 1]["name"]))
            if p == "D50":
                ax.axhline(50, color="gray", lw=0.6, ls=":")
            if p == "C50":
                ax.axhline(0, color="gray", lw=0.6, ls=":")
    for ax in axs[-1]:
        ax.set_xlabel("Oktavband (Hz)")
    axs[0, -1].legend(fontsize=6, ncol=2)
    fig.suptitle("Kennwerte je Oktavband an den Empfängern · durchgezogen ohne, gestrichelt mit Filzvorhang")
    fig.savefig(out / "15_kennwerte_empfaenger.png")
    plt.close(fig)
    (out / "kennwerte_empfaenger.json").write_text(json.dumps(tabelle, indent=1), encoding="utf-8")

    # Übersicht --------------------------------------------------------------------------------
    print("Übersicht ...")
    kat = [("T30 (s)", lambda z, n: np.nanmean([tabelle[z][n][rn]["T30"][3] for rn in recn])),
           ("EDT (s)", lambda z, n: np.nanmean([tabelle[z][n][rn]["EDT"][3] for rn in recn])),
           ("D50 Raummedian (%)", lambda z, n: np.nanmedian(var[z][n][0].d50())),
           ("Pegel Raummittel (dB)", None)]
    s0 = var["ohne"][names[0]][0]
    r0 = np.linalg.norm(s0.centroid - np.asarray(src), axis=1)
    bezug = np.nanmedian(s0.spl()[np.abs(r0 - 1.0) < 0.2])
    def pegel(z, n):
        L = var[z][n][0].spl() - bezug
        return 10 * np.log10(np.nanmean(10 ** (L / 10)))
    kat[3] = ("Pegel Raummittel (dB re. 1 m, leer)", pegel)
    fig, axs = plt.subplots(1, len(kat), figsize=(4 * len(kat), 3.8), constrained_layout=True)
    x = np.arange(len(names))
    for ax, (titel, f) in zip(axs, kat):
        for k, (z, col, off) in enumerate((("ohne", "#888", -0.2), ("mit", "#00a000", 0.2))):
            v = [f(z, n) for n in names]
            b = ax.bar(x + off, v, 0.38, color=[FARBE[n] for n in names] if z == "ohne" else col,
                       alpha=1.0 if z == "ohne" else 0.75, label="ohne Vorhang" if z == "ohne" else "mit Vorhang")
            for xi, vi in zip(x + off, v):
                ax.text(xi, vi, ("%.2f" if abs(vi) < 10 else "%.0f") % vi, ha="center",
                        va="bottom" if vi >= 0 else "top", fontsize=7)
        ax.set_xticks(x)
        ax.set_xticklabels([LABEL.get(n, n) for n in names], fontsize=8)
        ax.set_title(titel)
        ax.grid(axis="y", alpha=0.3)
    axs[0].legend(fontsize=7)
    fig.suptitle("Übersicht 1 kHz · T30/EDT Mittel R1–R4, D50 und Pegel über die Fläche auf 1,2 m")
    fig.savefig(out / "16_uebersicht.png")
    plt.close(fig)

    # Pegel je Oktavband ------------------------------------------------------------------------
    if a.baender:
        print("Bänder ...")
        n, rest = a.baender.split("=", 1)
        reihen = []
        for teil in rest.split("@"):
            d = dict(x.split(":", 1) for x in teil.split(","))
            reihen.append(d)
        fig, axs = plt.subplots(2, len(BANDS), figsize=(3.3 * len(BANDS), 6.2), constrained_layout=True,
                                squeeze=False)
        for r, d in enumerate(reihen):
            for c, b in enumerate(BANDS):
                f = b.split()[0]
                s = Schnitt(d[f], "Grundriss_z120")
                s.clip_footprint(room["room"]["footprint"])
                for _ in range(2):
                    s.mask_blockiert((0, 1), radius=0.45, schwelle_db=3.0)
                # Bezug je Band: Median in 1 m Abstand im Lauf ohne Vorhang dieses Bandes
                if r == 0:
                    rr = np.linalg.norm(s.centroid - np.asarray(src), axis=1)
                    ref_b = np.nanmedian(s.spl()[np.abs(rr - 1.0) < 0.2])
                    reihen[0].setdefault("_ref", {})[f] = ref_b
                L = s.spl() - reihen[0]["_ref"][f]
                pc = tripc(axs[r, c], s, L, cmap="magma", vmin=-16, vmax=2)
                grundriss(axs[r, c], room, src, recs)
                axs[r, c].set_title("%s Hz %s – Mittel %.1f dB" % (f, "mit Vorhang" if r else "",
                                    10 * np.log10(np.nanmean(10 ** (L / 10)))), fontsize=8)
                axs[r, c].set_xlabel("")
                if c:
                    axs[r, c].set_ylabel("")
        fig.colorbar(pc, ax=axs, shrink=0.8, label="Pegel (dB re. 1 m Abstand, je Band)")
        fig.suptitle("%s: Pegelverteilung je Oktavband · oben ohne, unten mit Filzvorhang" % LABEL.get(n, n))
        fig.savefig(out / "17_baender_pegel.png")
        plt.close(fig)
    print("geschrieben:", sorted(p.name for p in out.iterdir()))


if __name__ == "__main__":
    main()
