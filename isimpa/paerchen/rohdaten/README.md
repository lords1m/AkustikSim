# Rohdaten der I-Simpa-Läufe (Gastraum Pärchen)

Ergebnisdaten aller SPPS-Läufe, verlustfrei (float32 wie von I-Simpa geschrieben) und ohne
I-Simpa/libsimpa lesbar (`numpy.load`). Die vollständigen Laufordner (~2,2 GB mit Netzen,
Animationen und I-Simpa-Binärformaten) liegen nur lokal unter `Documents/isimpa-mcp-runs`.

Erzeugt mit `tools/isimpa_rohdaten.py packen`.

| Datei | Inhalt |
|---|---|
| `mehrquellen_empfaenger.npz` | `energie` [8 Szenarien, 50 Quellen, 24 Empfänger, 6 Bänder, 300 Zeitschritte], `dt` = 0,01 s, `szenarien`, `baender`, `empfaenger`, `quellen_pos` und `empfaenger_pos` [Szenario, n, xyz] in m. Quelle: `Punctual receivers/E??/Sound level.recp` der 400 Läufe. |
| `einzelquelle_<szenario>.npz` | Quelle an der Bühne. `punkt_energie` [R1–R4, 6 Bänder, 300] und je Schnitt (`schnitte`: `Grundriss_z120`, `Laengsschnitt_y324`) `<schnitt>__dreiecke` [n, 3, 3] in m, `<schnitt>__energie` [6 Bänder, n, Zeitschritte], `<schnitt>__dt`. Quelle: `Punctual receivers` und `Surface receiver/<Band>/rs_cut.csbin`. |
| `laeufe_protokolle.tar.xz` | `config.xml` und `solver.log` aller 408 Läufe (Teilchenzahl, Seed, Positionen, Materialien, Rechenzeit). |

Bänder: 125, 250, 500, 1000, 2000, 4000 Hz.

## Auswertung ohne lokale Läufe

```
python tools/isimpa_rohdaten.py entpacken /tmp/laeufe
ISIMPA_WS=/tmp/laeufe python tools/isimpa_mehrquellen.py auswerten
python tools/isimpa_karten.py leer=/tmp/laeufe/einzelquelle/leer/1000\ Hz ...
```

`entpacken` stellt die Ordnerstruktur wieder her, die `isimpa_mehrquellen.py auswerten`
(`<ziel>/mehrquellen/<szenario>/qNN/empfaenger.json`) und `isimpa_karten.py`
(`<ziel>/einzelquelle/<szenario>/<Band>/<schnitt>.json + .f32`) erwarten.
