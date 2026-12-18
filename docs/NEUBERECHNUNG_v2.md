# Neuberechnung Gastraum Pärchen, Modell v2: Rechenmodell und Rechenparameter

Stand: 18.12.2026 · Zweig `claude/neuberechnung-paerchen-v2` · Auftrag: `docs/ARBEITSAUFTRAG_Neuberechnung_Paerchen.md`

Diese Notiz gehört in den Berichtsteil „Modell- und Berechnungsdokumentation“. Werkzeug: `tools/isimpa_dwg_v2.py`
(baut auf `tools/isimpa_dwg.py` auf; v1 und `isimpa/paerchen_dwg/` bleiben unverändert). Ergebnisse:
`isimpa/paerchen_dwg_v2/`.

## Geklärte Punkte (Nutzer, 18.12.2026)

- Filzvorhang: etwa 10 cm vor dem Glas, glatt gehängt. Rechenwert `filz_1cm_vor_glas` (Miki, 30 kPa·s/m², 10 cm
  Spalt, mit dem Glas kombiniert).
- Decke: höchstens 45 m² für Absorber frei (Leuchten, Lüftung). Varianten mit 30 m² (A2, A3, BM) und 45 m² (A2p).

## Rechenmodell

| Punkt | Umsetzung | Quelle / Kennzeichnung |
| --- | --- | --- |
| Geometrie | DWG 251116_PAR, h = 3,20 m, Grundfläche 63,0 m² | Zeichnung |
| Volumen | brutto 201,6 m³ (A/V nach DIN 18041), netto ohne Einbauten 189,9 m³, Luftvolumen je Belegung 189,9 (leer) bis 184,4 m³ (50 Personen) | Modell |
| Bänke | Korpus und Lehne `holz_moebel`, nur die Sitz-Oberseite `polster_kunstleder`: 5,6 m² Kissen (bisher 71,5 m² `sitzbank_gepolstert`) | Sitzflächen aus der DWG; Kissen Annahme ohne Detailmaße |
| Verdeckte Flächen | an Wand, Boden oder Nachbarkörper anliegend (Spalt 1 cm): bleiben im Netz, zählen nicht in der Flächenbilanz (A0: 94 m², darunter 15,8 m² Boden unter Einbauten) | `modell.json` → `flaechen_verdeckt_m2` |
| Möbel | 10 Bistrotische (Ø 0,60 m, Platte 0,72–0,75 m), 12 Stühle (Sitz 0,42 × 0,42 m auf 0,47 m, Lehne bis 0,90 m), 17 Barhocker (Ø 0,36 m auf 0,76 m); Sitze `polster_kunstleder`, sonst `holz_moebel`; ohne Gestelle | Anzahl: Zählung im Plan 251115_PAR_03_GR_BA_001; **Lage und Maße Annahme** (Plan nicht im Repo) |
| Podest | 0,40 m, als Sitzbereich mit Bank, 4 Tischen und 4 Stühlen | DWG; Möblierung Annahme |
| Vorhang (A1, A3, BM) | 4,00 × 2,00 m = 8,0 m², x 6,60–10,60 m, z 0,90–2,90 m vor dem größten Glasfeld | Maße: Betreiber; Lage mittig: Annahme |
| Deckenabsorber (A2, A2p, A3, BM) | Teilfläche der Decke, mittig, Rand 0,73 m (30 m²) bzw. 0,37 m (45 m²) frei; `deckenabsorber_glaswolle_200` | DIN 18041 G.1 Z. 37; **Annahme bis Produktdaten** |
| Glasvariante (A0g) | `fenster_isolierglas` statt `fenster_glas` | DIN 18041 G.1 Z. 10 |
| Personen (B, BM) | Quadermodell wie v1 (sitzend 0,42 × 0,30 × 0,85 m, stehend 0,45 × 0,28 × 1,70 m); erst Sitzplätze in zufälliger Reihenfolge, dann stehend | **Rechenannahme**, keine Aussage zur Belegung |
| Streugrade | Tabellenwerte aus `materials.json`; die Anhebung bei Putz aus v1 entfällt, weil die Möbel jetzt im Modell sind | materials.json |

Auf den Sitzflächen der DWG finden 19 Personenquader Platz (angesetzt waren 24 Bankplätze zu je 0,6 m). Mit
12 Stühlen und 17 Hockern gibt es 48 Sitzplätze; bei 50 Personen stehen 2.

Flächenbilanz je Variante und Material (S, α je Oktave, S·α): `isimpa/paerchen_dwg_v2/flaechenbilanz.csv`.
Draufsichten: `modell_A0.png`, `modell_A3.png`, `modell_B50.png`, `modell_BM40.png`.

## Quellen, Empfänger, Messpositionen

50 Quellen (1,5 m) und 24 Empfänger (1,2 m), Farthest-Point im freien Grundriss (0,5 m Wandabstand, Körper über
1,0 m Höhe + 0,3 m, Sitzplätze + 0,15 m). Die Quellen 1–10 sind unter sich gleichmäßig verteilt und dienen den
Varianten mit 10 Quellen. Empfänger: Punktempfänger, Radius 0,31 m (`rayon_recepteurp` der Vorlage).

Kontrollmessung der Nachhallzeit (DIN EN ISO 3382-2): Quellen q01, q02 und Mikrofone E04, E10, E11, E20, E22,
E24 aus dem Raster (`positionen.json` → `messung`, Abbildung `positionen.png`). Vergleich je Oktave mit A0 an
denselben Paaren.

## Stichprobe Rechenparameter

6 Quellen × 24 Empfänger, leer (A0) und 30 Personen (B30), Paare ab d_min (1,31 bzw. 1,50 m). Mittelwerte je Band,
Abweichung gegen 10 ms / 250 000 Teilchen. Schwellen (etwa halbe Unterschiedsschwelle ISO 3382-1): T30 und EDT
0,02 s, C50 und C80 0,5 dB, D50 2 Prozentpunkte. Ergebnis: `isimpa/paerchen_dwg_v2/stichprobe.json`.

| Vergleich | T30 | EDT | C50 | C80 | D50 | Urteil |
| --- | --- | --- | --- | --- | --- | --- |
| 1 Mio. statt 250 000 Teilchen (A0) | ≤ 0,001 s | ≤ 0,003 s | ≤ 0,02 dB | ≤ 0,02 dB | ≤ 0,1 Pp. | unter Schwelle |
| 1 Mio. statt 250 000 Teilchen (B30) | ≤ 0,001 s | ≤ 0,003 s | ≤ 0,13 dB | ≤ 0,08 dB | ≤ 0,7 Pp. | unter Schwelle |
| 1 ms statt 10 ms (A0) | ≤ 0,002 s | ≤ 0,005 s | +0,49 bis +0,53 dB | +0,35 bis +0,38 dB | +2,5 bis +2,8 Pp. | **C50/D50 über Schwelle** |
| 1 ms statt 10 ms (B30) | ≤ 0,001 s | ≤ 0,011 s | +0,44 bis +0,49 dB | +0,32 bis +0,37 dB | +2,3 bis +2,7 Pp. | **D50 über Schwelle** |

Folgerung: 250 000 Teilchen genügen. Der Zeitschritt verschiebt C50 und D50 systematisch in allen Bändern: Bei
10 ms beginnt das 50-ms-Fenster am Anfang des Zeitschritts, in dem der Direktschall eintrifft, also im Mittel
etwa 5 ms zu früh, und nimmt zu wenig frühe Energie auf. T30 und EDT sind davon unberührt. **Die Hauptrechnung
läuft mit 1 ms und 250 000 Teilchen**, Simulationsdauer 2 s (T30 braucht −35 dB, bei T ≤ 2 s nach etwa 1,2 s
erreicht). Alle Läufe rechnen unter Linux (SPPS 2.2.1, `tools/isimpa_linux/bauen.sh`).

Die C50- und D50-Werte aus v1 (10 ms) liegen danach systematisch um etwa 0,5 dB bzw. 2,5 Prozentpunkte zu tief.

## Zeitfenster C50, C80, D50

Beginn der Fenster nach DIN EN ISO 3382-1, A.3.4: erster Zeitschritt, dessen Energie höchstens 20 dB unter dem
Maximum der Energie-Zeitreihe liegt (`tools/isimpa_mehrquellen.py`, `kennwerte(..., beginn_db=20)`). Mit
Sichtverbindung ist das der Direktschall; ohne Sichtverbindung (Empfänger hinter Tresen oder Einbauten) die erste
kräftige Reflexion, nach derselben Regel. Gesprächspaare mit 0,8–1,5 m Abstand werden getrennt ausgewiesen
(`mittelwerte.json` → `gespraech_0p8_1p5m`), weil sie unter d_min liegen.

## Archiv der Läufe

`isimpa/paerchen_dwg_v2/laeufe/<Variante>/qNN.json.gz`: je Empfänger und Band die ersten 0,3 s im Rechenzeitschritt
(1 ms), danach Summen über 10 ms (`kompakt`/`expandieren` in `tools/isimpa_dwg_v2.py`). C50, C80 und D50 bleiben
exakt, T30 und EDT ändern sich um weniger als 0,001 s. Die Stichprobe liegt unter `laeufe/stichprobe/`.
