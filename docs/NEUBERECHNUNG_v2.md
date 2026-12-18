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

## Rechenläufe

| Lauf | Zustand | Quellen × Empfänger | Läufe |
| --- | --- | --- | --- |
| A0 | möbliert, leer, ohne Maßnahme | 50 × 24 | 50 |
| A1 | A0 + Filzvorhang 4 × 2 m | 50 × 24 | 50 |
| A2 | A0 + Deckenabsorber 30 m² | 50 × 24 | 50 |
| A2p | A0 + Deckenabsorber 45 m² (größte freie Fläche) | 10 × 24 | 10 |
| A3 | A0 + Decke 30 m² + Vorhang | 50 × 24 | 50 |
| A0g | A0 mit Isolierglas (G.1 Z. 10) | 10 × 24 | 10 |
| B10–B50 | A0 mit 10, 20, 30, 40, 50 Personen | 10 × 24 | 50 |
| BM20, BM40 | A3 mit 20 und 40 Personen | 10 × 24 | 20 |
| A0s, A2s | wie A0/A2, Streugrad Putz 0,10–0,30 wie v1 (Empfindlichkeit, zusätzlich) | 10 × 24 | 20 |

Alle 310 Läufe mit 1 ms, 250 000 Teilchen, 2 s; Archiv `laeufe/`, Netze `netze/`. Auswertung:
`python tools/isimpa_dwg_v2.py auswerten` (→ `mittelwerte.json`, `spektrum.csv`, `paare.npz`,
`messung_vorhersage_A0.csv`) und `python tools/raumakustik_bewertung.py --repo isimpa/paerchen_dwg_v2`
(→ `bewertung.json`, `grundpegel.png`, `t30_personen.png`).

## Ergebnisse

Raummittel aller Paare ab d_min. T_m = Mittel T30 500/1000 Hz. A/V nach DIN 18041 mit V_brutto = 201,6 m³; Ziel
B3 ≥ 0,182, B4 ≥ 0,222 (h = 3,20 m). Kapazität und Grundpegel nach Rindel (g = 3,5, 71 dB(A), A_p = 0,20 m² aus der
B-Reihe). Personenzahlen sind Rechenannahmen.

| Variante | T30 1 kHz (s) | EDT 1 kHz (s) | T_m (s) | A/V 250/500/1k/2k (aus T30) | A/V nominell ΣS·α | Kapazität (Pers.) | L bei 20 / 40 Pers. (dB(A)) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A0 ohne Maßnahme | 1,28 | 1,28 | 1,28 | 0,105 / 0,121 / 0,119 / 0,117 | 0,10–0,12 | 7 | 79 / 84 |
| A1 Vorhang | 1,01 | 1,01 | 1,04 | 0,115 / 0,145 / 0,152 / 0,144 | 0,11–0,14 | 9 | 78 / 83 |
| A2 Decke 30 m² | 0,84 | 0,73 | 0,87 | 0,158 / 0,173 / 0,182 / 0,197 | 0,23–0,27 | 10 | 76 / 81 |
| A2p Decke 45 m² | 0,80 | 0,61 | 0,82 | 0,166 / 0,182 / 0,191 / 0,209 | 0,29–0,34 | 11 | 76 / 81 |
| A3 Decke 30 m² + Vorhang | 0,65 | 0,61 | 0,68 | 0,174 / 0,215 / 0,237 / 0,248 | 0,23–0,29 | 13 | 74 / 80 |
| A2s Decke 30 m², Streugrad v1 | 0,66 | 0,65 | 0,66 | 0,191 / 0,230 / 0,234 / 0,256 | 0,23–0,27 | 13–14 | 74 / 80 |
| A0g Isolierglas | 1,36 | 1,35 | 1,36 | 0,100 / 0,113 / 0,113 / 0,112 | 0,10–0,12 | 7 | 80 / 85 |

Wirkung gegen A0 bei 500/1000 Hz in Vielfachen der Unterschiedsschwelle (ISO 3382-1 Anh. A: EDT 5 %, C80 1 dB,
D50 5 Pp.): Vorhang EDT 3,6×, C80 1,3×, D50 1,2×; Decke 30 m² EDT 8,5×, C80 4,4×, D50 4,2×; Decke 30 m² + Vorhang
EDT 10×, C80 5,7×, D50 5,1×. Alle Maßnahmen sind deutlich hörbar; der Vorhang allein knapp.

Gesprächspaare 0,8–1,5 m (67 Paare, 1 kHz, Median, nur Raumakustik ohne Störgeräusch): D50 A0 61 %, A1 72 %,
A2 82 %, A3 87 %.

### Personen

Wirksame Absorption je Person im Modell (ΔA/N gegen A0, B-Reihe): 0,05 / 0,07 / 0,13–0,19 / 0,24–0,28 /
0,31–0,35 / 0,32–0,35 m² (125–4000 Hz). Das liegt bei 1 kHz unter dem typischen Mindestwert der DIN 18041
(G.2 Z. 5: 0,35 m²), weil fast alle Personen sitzen (Quader 0,42 × 0,30 × 0,85 m, teils von Tisch und Lehne
abgeschattet). T30 bei 1 kHz sinkt von 1,28 s (leer) auf 0,96 s (30 Personen) und 0,83 s (50 Personen).
Für Rindel ist A_p = 0,20 m² angesetzt (Mittel 500/1000 Hz); mit 0,35 m² stiege die Kapazität um etwa 5 %.

### Flächenbilanz gegen A aus T30

Ohne Maßnahme, mit Vorhang und in der B-Reihe setzt die Simulation 88–105 % von Σ S·α um (nach Abzug der
Luftabsorption 4mV, ISO 9613-1). Die Abweichung von v1 (51–81 %) ist erklärt (`abweichung_v1.json`): 34,9 der
71,5 m² `sitzbank_gepolstert` lagen verdeckt an Wand oder Boden und waren nur durch den 1-cm-Spalt erreichbar;
gegen die sichtbaren Flächen setzt v1 80–101 % um.

Deckenabsorber allein bleiben darunter: A2 64–94 %, A2p 53–87 % (am wenigsten bei 250–500 Hz). Ursache ist ein
nicht diffuses Feld: Sitzt die Absorption nur an der Decke, klingt das waagerechte Feld zwischen den harten Wänden,
der Glasfront und dem Tresen langsamer ab, als Sabine annimmt. Belege: EDT fällt stärker als T30 (A2 0,73 gegen
0,84 s), 45 m² bringen kaum mehr als 30 m², und der Vorhang an der Wand verbessert die Umsetzung (A3 74–95 %).
Wie stark dieser Effekt ist, hängt am Streugrad der Wände: Mit der Anhebung aus v1 (A2s) setzt dieselbe Decke 84–100 %
um, und T_m sinkt auf 0,66 statt 0,87 s; im leeren Raum ohne Maßnahme ändert der Streugrad nichts (A0s ≈ A0).
Die Wirkung der Decke wird deshalb als Bandbreite angegeben: **30 m² Deckenabsorber senken T_m auf 0,66–0,87 s
und erreichen A/V = 0,16–0,19 bei 250 Hz.** B3 wird mit 30 m² allein nur am oberen Rand erreicht, B4 in keiner
Variante in allen Bändern; das Band 250 Hz begrenzt. Die Vordimensionierung nach Sabine (Auftrag: 20 m² für B3,
30 m² für B4) ist zu optimistisch.

### Kontrollmessung

`messung_vorhersage_A0.csv`: T30 und EDT von A0 an den 12 Messpaaren (q01, q02 × E04, E10, E11, E20, E22, E24).
T30: 1,52 / 1,46 / 1,27 / 1,29 / 1,31 / 1,17 s (125–4000 Hz). Weicht die Messung um mehr als etwa 10 % ab:
Glas, Kissen, Putz anpassen, A0 wiederholen und die Kalibrierung offenlegen. Die Messung klärt nicht, wie diffus
das Feld mit Deckenabsorbern ist (A0 hängt kaum vom Streugrad ab); das zeigt erst eine Messung nach dem Einbau.

## Offen

- Kontrollmessungen vor Ort (Nachhallzeit vor Einbau des Vorhangs; Pegel im Betrieb mit Personenzählung).
  Bis dahin ist das Modell unkalibriert; die Maßnahmenläufe sind vor der Messung gerechnet und müssen bei einer
  Kalibrierung wiederholt werden.
- Plan 251115_PAR_03_GR_BA_001: Lage der Tische, Stühle und Hocker prüfen (im Modell angenommen).
- Barhocker: Material vor Ort prüfen.
- Deckenabsorber: konkretes Produkt mit α je Oktave für Montageart und Abhängehöhe; dann A2/A3 neu rechnen.
  Für B4 bei 250 Hz braucht es voraussichtlich einen Absorber mit Tieftonwirkung oder zusätzliche Wandabsorber.
- Einzelquelle „Bühne“ (z = 1,90 m) und Karten wurden für v2 nicht gerechnet (nur Ausblick laut Auftrag).
- Bericht neu aufbauen (Auftrag, Abschnitt „Bericht neu aufbauen“).
