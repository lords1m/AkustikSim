"""Exportiert Schnitt-Flächenempfänger (rs_cut.csbin) und Punktempfänger-Abklingkurven eines
SPPS-Laufs in ein neutrales Format (JSON + float32-Binärdatei), damit sie ohne libsimpa
geplottet werden können.

Muss mit dem Python von I-Simpa laufen (braucht libsimpa):
    "C:\\Program Files\\I-SIMPA\\python.exe" tools/isimpa_export_schnitte.py RUN_DIR OUT_DIR [--band "1000 Hz"]

Ausgabe je Schnitt:  OUT_DIR/<schnitt>.json (Dreiecke, Zeitschritt) + <schnitt>.f32 (Energie
[Dreieck x Zeitschritt], W).  Punktempfänger: OUT_DIR/empfaenger.json (Energie je Zeitschritt, alle Bänder).
"""
import sys, os, json, array, argparse

sys.path.insert(0, r"C:\Program Files\I-SIMPA")
import libsimpa as ls


def export_cut(path, out_dir):
    d = ls.rsurf_data()
    if not ls.rsurf_io.Load(path, d):
        raise RuntimeError("Kann %s nicht laden" % path)
    nodes = []
    for i in range(d.GetNodesCount()):
        p = d.GetNodePositionValue(i)  # vec3: nicht iterieren (kein Bounds-Check)
        nodes.append((p[0], p[1], p[2]))
    nt = d.GetTimeStepCount()
    namen = []
    for r in range(d.GetRsCount()):
        name = d.GetRsName(r)
        nf = d.GetRsFaceCount(r)
        tris, energie = [], array.array("f", [0.0]) * (nf * nt)
        for f in range(nf):
            v = d.GetFaceVertices(r, f)
            tris.append([list(nodes[v[0]]), list(nodes[v[1]]), list(nodes[v[2]])])
            for k in range(d.GetFaceRecordCount(r, f)):
                energie[f * nt + d.GetFaceTimeStep(r, f, k)] += d.GetFaceEnergy(r, f, k)
        with open(os.path.join(out_dir, name + ".json"), "w") as fh:
            json.dump({"name": name, "dt": d.GetTimeStep(), "n_t": nt, "dreiecke": tris}, fh)
        with open(os.path.join(out_dir, name + ".f32"), "wb") as fh:
            energie.tofile(fh)
        namen.append(name)
    return namen


def export_receivers(run_dir, band):
    base = os.path.join(run_dir, "Punctual receivers")
    out = {}
    for rec in sorted(os.listdir(base)):
        g = ls.Gabe_rw()
        if not g.Load(os.path.join(base, rec, "Sound level.recp")):
            continue
        cols = [g.GetColTitle(c) for c in range(g.size())]
        out[rec] = {c: list(g.ReadColFloat(i)) for i, c in enumerate(cols) if c.endswith(" Hz")}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--band", default="1000 Hz")
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    cut = os.path.join(a.run_dir, "Surface receiver", a.band, "rs_cut.csbin")
    namen = export_cut(cut, a.out_dir)
    try:
        rec = export_receivers(a.run_dir, a.band)
    except Exception as e:  # Abklingkurven sind optional
        rec = {"_fehler": str(e)}
    with open(os.path.join(a.out_dir, "empfaenger.json"), "w") as fh:
        json.dump(rec, fh)
    print(a.run_dir, "->", namen, "Empfaenger:", list(rec)[:4])


if __name__ == "__main__":
    main()
