"""Diagramme zum Ausbreitungsverhalten aus exportierten I-Simpa-Schnitten
(tools/isimpa_export_schnitte.py).

    .venv/Scripts/python tools/isimpa_karten.py ROOM_JSON OUT_DIR leer=EXPORT_DIR halb=EXPORT_DIR ...

Erzeugt (alle für das exportierte Band, i. d. R. 1 kHz):
  1_pegelkarte.png         Schalldruckpegel (stationär) auf 1,2 m Höhe je Szenario
  2_ausbreitung_zeit.png   Energie in Zeitfenstern nach dem Impuls (Wellenfront, Nachhall)
  3_d50_karte.png          Deutlichkeit D50 auf 1,2 m Höhe
  4_laengsschnitt.png      Pegel im vertikalen Schnitt durch die Quelle
  5_pegel_entfernung.png   Pegel über Abstand zur Quelle
  6_abklingkurven.png      Schroeder-Abklingkurven an den Empfängern
  7_ausbreitung.gif        Animation der ersten 300 ms
"""
import sys, json, argparse
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.tri as mtri
from matplotlib import animation

I0 = 1e-12
LABEL = {"leer": "leer", "halb": "halb besetzt", "voll": "voll", "gedraenge": "gedrängt"}


class Schnitt:
    def __init__(self, export_dir, name):
        meta = json.loads((Path(export_dir) / (name + ".json")).read_text())
        self.dt, self.nt = meta["dt"], meta["n_t"]
        tri = np.asarray(meta["dreiecke"], dtype=float)          # (n, 3, 3)
        self.tri = tri
        e = np.fromfile(Path(export_dir) / (name + ".f32"), dtype=np.float32)
        self.e = e.reshape(len(tri), self.nt).astype(float)      # W je Dreieck und Zeitschritt
        a = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        self.area = 0.5 * np.linalg.norm(a, axis=1)
        self.centroid = tri.mean(axis=1)
        self.maske = np.ones(len(tri), bool)

    def clip_footprint(self, footprint, min_anteil=0.3):
        """Randzellen: Energie auf die Flaeche innerhalb des Raums beziehen (sonst zu dunkel)."""
        from shapely.geometry import Polygon
        fp = Polygon(footprint)
        for i, t in enumerate(self.tri):
            a = Polygon(t[:, :2]).intersection(fp).area
            if a < min_anteil * self.area[i]:
                self.maske[i] = False
            else:
                self.area[i] = a

    def mask_blockiert(self, axes, radius=0.35, schwelle_db=4.0):
        """Zellen, die ein Koerper/Einbau teilweise schneidet, bekommen kaum Partikel und waeren
        dunkle Ausreisser: ausblenden, wenn > schwelle_db unter dem Median der Nachbarn."""
        L = self.spl()
        c = self.centroid[:, list(axes)]
        ok = self.maske & np.isfinite(L)
        neu = ok.copy()
        for i0 in range(0, len(c), 400):
            d = np.linalg.norm(c[i0:i0 + 400, None, :] - c[None, ok, :], axis=2)
            Lo = L[ok]
            for j in range(d.shape[0]):
                i = i0 + j
                if not ok[i]:
                    continue
                nb = Lo[(d[j] < radius) & (d[j] > 1e-6)]
                if len(nb) >= 3 and L[i] < np.median(nb) - schwelle_db:
                    neu[i] = False
        self.maske = neu

    def triang(self, ax0, ax1):
        n = len(self.tri)
        return mtri.Triangulation(self.tri[:, :, ax0].ravel(), self.tri[:, :, ax1].ravel(),
                                  np.arange(3 * n).reshape(n, 3))

    ref = 0.0  # Bezugspegel (dB), wird in main() gesetzt

    def spl(self, i0=0, i1=None, roh=False):
        e = self.e[:, i0:i1].sum(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            L = np.where(e > 0, 10 * np.log10(e / self.area / I0), np.nan) - self.ref
        return L if roh else np.where(self.maske, L, np.nan)

    def d50(self):
        n50 = int(round(0.05 / self.dt))
        tot = self.e.sum(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            d = np.where(tot > 0, 100 * self.e[:, :n50].sum(axis=1) / tot, np.nan)
        return np.where(self.maske, d, np.nan)


def grundriss(ax, room, src, recs):
    fp = np.asarray(room["room"]["footprint"] + [room["room"]["footprint"][0]])
    ax.plot(fp[:, 0], fp[:, 1], color="#222", lw=1.2)
    for ob in room["room"]["obstacles"]:
        p = np.asarray(ob["footprint"] + [ob["footprint"][0]])
        ax.plot(p[:, 0], p[:, 1], color="#444", lw=0.6)
    ax.plot(src[0], src[1], marker="*", ms=13, color="white", mec="black", mew=1.0, zorder=5)
    for i, r in enumerate(recs, 1):
        ax.plot(r["position"][0], r["position"][1], "o", ms=6, color="white", mec="black", zorder=5)
        ax.annotate("R%d" % i, r["position"][:2], xytext=(4, 4), textcoords="offset points", fontsize=7,
                    color="black", zorder=6, bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.7))
    ax.set_aspect("equal")
    ax.set_xlim(-0.3, 12.5)
    ax.set_ylim(-0.3, 9.3)
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")


def tripc(ax, s, values, axes=(0, 1), **kw):
    t = s.triang(*axes)
    t.set_mask(~np.isfinite(values))
    return ax.tripcolor(t, facecolors=np.nan_to_num(values), **kw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("room_json")
    ap.add_argument("out_dir")
    ap.add_argument("szenarien", nargs="+", help="name=export_dir")
    ap.add_argument("--band", default="1 kHz")
    ap.add_argument("--band-spalte", default="1000 Hz", help="Spalte der Punktempfänger-Daten")
    a = ap.parse_args()
    room = json.loads(Path(a.room_json).read_text(encoding="utf-8"))
    src, recs = room["source"]["position"], room["receivers"]
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    sz = [s.split("=", 1) for s in a.szenarien]
    plan = {n: Schnitt(d, "Grundriss_z120") for n, d in sz}
    lang = {n: Schnitt(d, "Laengsschnitt_y324") for n, d in sz}
    rec = {n: json.loads((Path(d) / "empfaenger.json").read_text()) for n, d in sz}
    names = [n for n, _ in sz]
    for n in names:
        plan[n].clip_footprint(room["room"]["footprint"])
        for _ in range(2):  # zweiter Durchgang erwischt Zellen, deren Nachbarn selbst geschnitten waren
            plan[n].mask_blockiert((0, 1), radius=0.45, schwelle_db=3.0)
            lang[n].mask_blockiert((0, 2), radius=0.25, schwelle_db=3.0)
    # Bezug: Median-Pegel im Abstand 1 m von der Quelle im ersten Szenario (Quelle ist unkalibriert)
    s0 = plan[names[0]]
    r0 = np.linalg.norm(s0.centroid - np.asarray(src), axis=1)
    bezug = np.nanmedian(s0.spl()[np.abs(r0 - 1.0) < 0.2])
    for n in names:
        plan[n].ref = lang[n].ref = bezug
    EINH = "dB re. Pegel in 1 m Abstand (%s)" % LABEL.get(names[0], names[0])
    plt.rcParams.update({"font.size": 9, "figure.dpi": 130})

    # 1 Pegelkarte -------------------------------------------------------------------------
    L = {n: plan[n].spl() for n in names}
    vmax = np.nanpercentile(np.concatenate(list(L.values())), 99.5)
    fig, axs = plt.subplots(2, 2, figsize=(11, 8.2), constrained_layout=True)
    for ax, n in zip(axs.flat, names):
        pc = tripc(ax, plan[n], L[n], cmap="magma", vmin=vmax - 20, vmax=vmax)
        grundriss(ax, room, src, recs)
        ax.set_title("%s – Raummittel %.1f dB" % (LABEL.get(n, n), 10 * np.log10(np.nanmean(10 ** (L[n] / 10)))))
    fig.colorbar(pc, ax=axs, shrink=0.8, label="Schalldruckpegel (%s)" % EINH)
    fig.suptitle("Stationärer Schalldruckpegel auf 1,2 m Höhe (%s, SPPS) · weiße Flecken = Gäste im Schnitt" % a.band)
    fig.savefig(out / "1_pegelkarte.png")
    plt.close(fig)

    # 2 Ausbreitung in Zeitfenstern ---------------------------------------------------------
    win = [(0, 10), (10, 20), (20, 40), (40, 80), (80, 160), (160, 320), (320, 640)]
    show = [n for n in ("leer", "gedraenge") if n in names] or names[:2]
    fig, axs = plt.subplots(len(show), len(win), figsize=(2.6 * len(win), 2.0 * len(show) + 0.7),
                            constrained_layout=True, squeeze=False)
    ref = max(np.nanmax(plan[n].spl(0, 1)) for n in show)
    for r, n in enumerate(show):
        s = plan[n]
        for c, (t0, t1) in enumerate(win):
            i0, i1 = int(round(t0 / 1000 / s.dt)), int(round(t1 / 1000 / s.dt))
            # Pegel als mittlere Leistung im Fenster (auf 10 ms normiert), damit Fenster vergleichbar
            v = s.spl(i0, i1) - 10 * np.log10(max(i1 - i0, 1))
            ax = axs[r, c]
            pc = tripc(ax, s, v, cmap="inferno", vmin=ref - 55, vmax=ref)
            grundriss(ax, room, src, recs)
            ax.set_xlabel("")
            ax.set_ylabel(LABEL.get(n, n) if c == 0 else "")
            if c:
                ax.set_yticklabels([])
            if r == 0:
                ax.set_title("%d–%d ms" % (t0, t1))
    fig.colorbar(pc, ax=axs, shrink=0.8, label="Pegel je 10 ms (%s)" % EINH)
    fig.suptitle("Ausbreitung nach einem Impuls: Energie auf 1,2 m Höhe in Zeitfenstern (%s)" % a.band)
    fig.savefig(out / "2_ausbreitung_zeit.png")
    plt.close(fig)

    # 3 D50-Karte -------------------------------------------------------------------------
    fig, axs = plt.subplots(2, 2, figsize=(11, 8.2), constrained_layout=True)
    for ax, n in zip(axs.flat, names):
        d = plan[n].d50()
        pc = tripc(ax, plan[n], d, cmap="viridis", vmin=0, vmax=100)
        grundriss(ax, room, src, recs)
        ax.set_title("%s – Median D50 %.0f %%" % (LABEL.get(n, n), np.nanmedian(d)))
    fig.colorbar(pc, ax=axs, shrink=0.8, label="D50 (%)  ·  > 50 % gute Sprachverständlichkeit")
    fig.suptitle("Deutlichkeit D50 auf 1,2 m Höhe (%s)" % a.band)
    fig.savefig(out / "3_d50_karte.png")
    plt.close(fig)

    # 4 Längsschnitt ----------------------------------------------------------------------
    fig, axs = plt.subplots(len(names), 1, figsize=(10, 2.3 * len(names) + 0.6), constrained_layout=True,
                            squeeze=False)
    LL = {n: lang[n].spl() for n in names}
    vmax = np.nanpercentile(np.concatenate(list(LL.values())), 99.5)
    for ax, n in zip(axs[:, 0], names):
        pc = tripc(ax, lang[n], LL[n], axes=(0, 2), cmap="magma", vmin=vmax - 20, vmax=vmax)
        ax.plot(src[0], src[2], marker="*", ms=12, color="white", mec="black")
        ax.axhline(1.2, color="white", lw=0.6, ls="--")
        ax.set_aspect("equal")
        ax.set_xlim(-0.2, 12.4)
        ax.set_ylim(0, 3.5)
        ax.set_ylabel("z (m)")
        ax.set_title(LABEL.get(n, n), loc="left")
    axs[-1, 0].set_xlabel("x (m)  ·  Schnitt bei y = 3,24 m durch die Quelle, gestrichelt = Ohrhöhe 1,2 m")
    fig.colorbar(pc, ax=axs, shrink=0.8, label="Schalldruckpegel (%s)" % EINH)
    fig.suptitle("Pegel im Längsschnitt durch die Quelle (%s)" % a.band)
    fig.savefig(out / "4_laengsschnitt.png")
    plt.close(fig)

    # 5 Pegel über Entfernung ---------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(8, 5), constrained_layout=True)
    farben = dict(zip(names, ["#1f77b4", "#2ca02c", "#ff7f0e", "#d62728"]))
    bins = np.arange(0.5, 12.5, 0.5)
    for n in names:
        s = plan[n]
        r = np.linalg.norm(s.centroid - np.asarray(src), axis=1)
        v = L[n]
        ok = np.isfinite(v)
        ax.scatter(r[ok], v[ok], s=2, alpha=0.15, color=farben[n], lw=0)
        idx = np.digitize(r[ok], bins)
        med = [np.median(v[ok][idx == k]) if np.any(idx == k) else np.nan for k in range(1, len(bins))]
        ax.plot(0.5 * (bins[1:] + bins[:-1]), med, color=farben[n], lw=2, label=LABEL.get(n, n))
    rr = np.linspace(0.7, 12, 50)
    ax.plot(rr, 0 - 20 * np.log10(rr / 1.0), "k--", lw=1, label="Freifeld (−6 dB je Abstandsverdopplung)")
    ax.set_xlabel("Abstand zur Quelle (m)")
    ax.set_ylabel("Schalldruckpegel (%s)" % EINH)
    ax.set_title("Pegelabnahme über den Abstand auf 1,2 m Höhe (%s), Linie = Median" % a.band)
    ax.set_ylim(-30, 3)
    ax.grid(alpha=0.3)
    ax.legend()
    fig.savefig(out / "5_pegel_entfernung.png")
    plt.close(fig)

    # 6 Abklingkurven ----------------------------------------------------------------------
    recn = sorted(k for k in rec[names[0]] if not k.startswith("_"))
    fig, axs = plt.subplots(1, len(recn), figsize=(3.4 * len(recn), 3.8), constrained_layout=True,
                            sharey=True, squeeze=False)
    for ax, rn in zip(axs[0], recn):
        for n in names:
            e = rec[n].get(rn, [])
            if isinstance(e, dict):  # neues Exportformat: alle Bänder
                e = e.get(a.band_spalte, [])
            e = np.asarray(e, dtype=float)
            if not len(e):
                continue
            edc = np.cumsum(e[::-1])[::-1]
            with np.errstate(divide="ignore"):
                db = 10 * np.log10(edc / edc[0])
            t = np.arange(len(e)) * plan[n].dt
            ax.plot(t, db, color=farben[n], label=LABEL.get(n, n))
        i = int(rn.split()[-1])
        ax.set_title("R%d %s" % (i, recs[i - 1]["name"] if i <= len(recs) else ""))
        ax.set_ylim(-60, 2)
        ax.set_xlim(0, 1.6)
        ax.axhline(-5, color="gray", lw=0.5, ls=":")
        ax.axhline(-35, color="gray", lw=0.5, ls=":")
        ax.set_xlabel("Zeit (s)")
        ax.grid(alpha=0.3)
    axs[0, 0].set_ylabel("Abklingkurve (dB)")
    axs[0, -1].legend()
    fig.suptitle("Schroeder-Abklingkurven an den Empfängern (%s)" % a.band)
    fig.savefig(out / "6_abklingkurven.png")
    plt.close(fig)

    # 7 Animation --------------------------------------------------------------------------
    fig, axs = plt.subplots(1, len(show), figsize=(6 * len(show), 4.8), constrained_layout=True, squeeze=False)
    nfr = min(30, plan[show[0]].nt)
    pcs = []
    cmap = plt.get_cmap("inferno").copy()
    cmap.set_bad("white")  # noch nicht erreicht (keine Energie) bzw. Gast im Schnitt
    for ax, n in zip(axs[0], show):
        t = plan[n].triang(0, 1)
        t.set_mask(~plan[n].maske)  # feste Maske, damit die Reihenfolge der Zellen gleich bleibt
        pcs.append(ax.tripcolor(t, facecolors=np.zeros(len(plan[n].tri)), cmap=cmap, vmin=ref - 55, vmax=ref))
        grundriss(ax, room, src, recs)
    fig.colorbar(pcs[0], ax=axs, shrink=0.8, label="Pegel je 10 ms (%s)" % EINH)

    def frame(k):
        for ax, pc, n in zip(axs[0], pcs, show):
            v = plan[n].spl(k, k + 1)[plan[n].maske]
            pc.set_array(np.ma.masked_invalid(v))
            ax.set_title("%s – t = %d–%d ms" % (LABEL.get(n, n), 10 * k, 10 * (k + 1)))
        return pcs

    anim = animation.FuncAnimation(fig, frame, frames=nfr)
    anim.save(out / "7_ausbreitung.gif", writer=animation.PillowWriter(fps=4))
    plt.close(fig)
    print("geschrieben:", sorted(p.name for p in out.iterdir()))


if __name__ == "__main__":
    main()
