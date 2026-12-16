"""Vergleich zweier Modellvarianten (z. B. ohne / mit Vorhang) aus exportierten I-Simpa-Läufen
(tools/isimpa_export_schnitte.py).

    .venv/Scripts/python tools/isimpa_vergleich.py ROOM_JSON OUT_DIR --titel "Filzvorhang" \\
        leer=OHNE_DIR@MIT_DIR voll=OHNE_DIR@MIT_DIR ...

Erzeugt:
  vergleich_nachhall.png   EDT und T30 je Oktavband (Mittel über die Empfänger), ohne/mit
  vergleich_karten.png     Pegel- und D50-Differenz (mit − ohne) auf 1,2 m Höhe
  vergleich.json           Kennwerte je Szenario, Empfänger und Band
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


def decay_time(e, dt, start, stop):
    """Nachhallzeit aus der Schroeder-Kurve: Regression zwischen start und stop dB, auf 60 dB."""
    e = np.asarray(e, float)
    edc = np.cumsum(e[::-1])[::-1]
    if edc[0] <= 0:
        return np.nan
    with np.errstate(divide="ignore"):
        db = 10 * np.log10(edc / edc[0])
    t = np.arange(len(e)) * dt
    sel = (db <= start) & (db >= stop)
    if sel.sum() < 3:
        return np.nan
    k = np.polyfit(t[sel], db[sel], 1)[0]
    return -60.0 / k if k < 0 else np.nan


def kennwerte(rec, dt):
    out = {}
    for rn, bands in rec.items():
        if rn.startswith("_"):
            continue
        out[rn] = {b: {"EDT": decay_time(bands[b], dt, 0, -10), "T30": decay_time(bands[b], dt, -5, -35)}
                   for b in BANDS if b in bands}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("room_json")
    ap.add_argument("out_dir")
    ap.add_argument("paare", nargs="+", help="name=ohne_dir@mit_dir")
    ap.add_argument("--titel", default="Variante")
    a = ap.parse_args()
    room = json.loads(Path(a.room_json).read_text(encoding="utf-8"))
    src, recs = room["source"]["position"], room["receivers"]
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paare = []
    for p in a.paare:
        n, dirs = p.split("=", 1)
        ohne, mit = dirs.split("@", 1)
        paare.append((n, ohne, mit))
    plt.rcParams.update({"font.size": 9, "figure.dpi": 130})
    freqs = [125, 250, 500, 1000, 2000, 4000]
    farben = {"leer": "#1f77b4", "halb": "#2ca02c", "voll": "#ff7f0e", "gedraenge": "#d62728"}

    # Kennwerte ------------------------------------------------------------------------------
    res = {}
    for n, ohne, mit in paare:
        res[n] = {}
        for k, d in (("ohne", ohne), ("mit", mit)):
            dt = json.loads((Path(d) / "Grundriss_z120.json").read_text())["dt"]
            res[n][k] = kennwerte(json.loads((Path(d) / "empfaenger.json").read_text()), dt)
    (out / "vergleich.json").write_text(json.dumps(res, indent=1), encoding="utf-8")

    fig, axs = plt.subplots(1, 2, figsize=(11, 4.4), constrained_layout=True, sharey=True)
    for ax, par in zip(axs, ("EDT", "T30")):
        for n, _, _ in paare:
            for k, ls in (("ohne", "-"), ("mit", "--")):
                v = [np.nanmean([res[n][k][r][b][par] for r in res[n][k]]) for b in BANDS]
                ax.plot(freqs, v, ls, marker="o" if k == "ohne" else "s", ms=4, color=farben.get(n),
                        label="%s %s" % (LABEL.get(n, n), "ohne" if k == "ohne" else "mit " + a.titel))
        ax.set_xscale("log")
        ax.set_xticks(freqs)
        ax.set_xticklabels([str(f) for f in freqs])
        ax.minorticks_off()
        ax.set_xlabel("Oktavband (Hz)")
        ax.set_title("%s, Mittel über R1–R4" % par)
        ax.grid(alpha=0.3)
    axs[0].set_ylabel("Nachhallzeit (s)")
    axs[1].legend(fontsize=7, ncol=2)
    fig.suptitle("Nachhall ohne (durchgezogen) und mit %s (gestrichelt)" % a.titel)
    fig.savefig(out / "vergleich_nachhall.png")
    plt.close(fig)

    # Differenzkarten -----------------------------------------------------------------------
    fig, axs = plt.subplots(2, len(paare), figsize=(4.6 * len(paare), 7.4), constrained_layout=True,
                            squeeze=False)
    for c, (n, ohne, mit) in enumerate(paare):
        so, sm = Schnitt(ohne, "Grundriss_z120"), Schnitt(mit, "Grundriss_z120")
        for s in (so, sm):
            s.clip_footprint(room["room"]["footprint"])
            for _ in range(2):
                s.mask_blockiert((0, 1), radius=0.45, schwelle_db=3.0)
        mask = so.maske & sm.maske
        so.maske = sm.maske = mask
        dL = sm.spl() - so.spl()
        dD = sm.d50() - so.d50()
        pc1 = tripc(axs[0, c], so, dL, cmap="RdBu_r", vmin=-3, vmax=3)
        pc2 = tripc(axs[1, c], so, dD, cmap="PiYG", vmin=-15, vmax=15)
        for r, (v, u) in enumerate(((dL, "dB"), (dD, "%-Pkt."))):
            grundriss(axs[r, c], room, src, recs)
            for pn in room["room"].get("wall_panels", []):
                (x0, y0), (x1, y1) = pn["line"]
                axs[r, c].plot([x0, x1], [y0, y1], color="#00a000", lw=4, solid_capstyle="butt")
            axs[r, c].set_title("%s: Median %+.1f %s" % (LABEL.get(n, n), np.nanmedian(v), u))
    fig.colorbar(pc1, ax=axs[0, :], shrink=0.8, label="Δ Pegel (dB), mit − ohne")
    fig.colorbar(pc2, ax=axs[1, :], shrink=0.8, label="Δ D50 (%-Punkte), mit − ohne")
    fig.suptitle("Wirkung %s auf 1,2 m Höhe (1 kHz) · grün = Lage des Vorhangs" % a.titel)
    fig.savefig(out / "vergleich_karten.png")
    plt.close(fig)
    print(json.dumps({n: {k: {par: round(float(np.nanmean([res[n][k][r]["1000 Hz"][par] for r in res[n][k]])), 2)
                              for par in ("EDT", "T30")} for k in ("ohne", "mit")} for n in res}, indent=0))


if __name__ == "__main__":
    main()
