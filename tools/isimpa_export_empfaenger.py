"""Exportiert die Punktempfänger-Abklingkurven aller SPPS-Läufe unter einem Ordner als
empfaenger.json in den jeweiligen Lauf (Energie je 10-ms-Zeitschritt, alle Bänder).

Muss mit dem Python von I-Simpa laufen (braucht libsimpa):
    "C:\\Program Files\\I-SIMPA\\python.exe" tools/isimpa_export_empfaenger.py ORDNER [--neu]
"""
import json
import os
import sys

sys.path.insert(0, r"C:\Program Files\I-SIMPA")
os.chdir(r"C:\Program Files\I-SIMPA")
import libsimpa as ls  # noqa: E402


def export(run_dir):
    base = os.path.join(run_dir, "Punctual receivers")
    out = {}
    for rec in sorted(os.listdir(base)):
        g = ls.Gabe_rw()
        if not g.Load(os.path.join(base, rec, "Sound level.recp")):
            continue
        cols = [g.GetColTitle(c) for c in range(g.size())]
        out[rec] = {c: list(g.ReadColFloat(i)) for i, c in enumerate(cols) if c.endswith(" Hz")}
        if "_dt" not in out:
            t = g.ReadColStr(0) if hasattr(g, "ReadColStr") else None
            out["_dt"] = 0.01
    with open(os.path.join(run_dir, "empfaenger.json"), "w") as fh:
        json.dump(out, fh)
    return len(out) - 1


def main():
    root = sys.argv[1]
    neu = "--neu" in sys.argv
    n = 0
    for d, subdirs, files in os.walk(root):
        if "Punctual receivers" in subdirs and (neu or "empfaenger.json" not in files):
            k = export(d)
            n += 1
            print(d, k, "Empfaenger")
    print(n, "Laeufe exportiert")


if __name__ == "__main__":
    main()
