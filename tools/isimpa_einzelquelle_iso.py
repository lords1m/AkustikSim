"""Kennwerte R1–R4 der Einzelquellen-Läufe (Quelle an der Bühne) mit Zeitfenstern ab
Eintreffen des Direktschalls nach DIN EN ISO 3382-1, wie in der Mehrquellen-Auswertung.

Voraussetzung: empfaenger.json in jedem Lauf (tools/isimpa_export_empfaenger.py).
    .venv/Scripts/python tools/isimpa_einzelquelle_iso.py
Schreibt isimpa/paerchen/diagramme/kennwerte/kennwerte_empfaenger_iso.json
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from isimpa_mehrquellen import kennwerte  # noqa: E402

LAEUFE = Path(r"C:\Users\simeo\Documents\isimpa-mcp-runs")
ZIEL = Path(__file__).parents[1] / "isimpa/paerchen/diagramme/kennwerte/kennwerte_empfaenger_iso.json"
BEGINN_DB = 20  # dB unter dem Maximum, siehe isimpa_mehrquellen.kennwerte
VARIANTEN = ["leer", "halb", "voll", "gedraenge",
             "leer_vorhang", "halb_vorhang", "voll_vorhang", "gedraenge_vorhang"]


def main():
    out = {"_info": "Fenster C50/C80/D50 ab Beginn nach DIN EN ISO 3382-1 A.3.4: erster Zeitschritt, dessen Energie "
                    "höchstens 20 dB unter dem Maximum liegt (ohne Sichtverbindung: erste kräftige Reflexion); "
                    "Quelle Bühne"}
    for v in VARIANTEN:
        d = json.loads((LAEUFE / f"gastraum_{v}_karte" / "empfaenger.json").read_text())
        dt = d.pop("_dt")
        out[v] = {}
        for rec in sorted(d):
            out[v][rec] = {}
            for band, e in d[rec].items():
                k = kennwerte(e, dt, beginn_db=BEGINN_DB)
                e = np.asarray(e, float)
                t0 = float(np.flatnonzero(e >= e.max() * 10 ** (-BEGINN_DB / 10))[0] * dt)
                out[v][rec][band] = {"t0_s": t0, **{p: round(float(x), 3) for p, x in k.items()}}
    ZIEL.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("geschrieben:", ZIEL)


if __name__ == "__main__":
    main()
