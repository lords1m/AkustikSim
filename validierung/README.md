# Validierung der Berechnung

Fünf Prüfungen: die Testaufgaben nach DIN 38457, drei Einzelprüfungen gegen Normformeln
und exakte Lösungen sowie ein gemessener Benchmark-Raum. Alle Skripte laufen eigenständig:

```bash
.venv/bin/python validierung/din38457.py
```

```bash
.venv/bin/python validierung/test_auswertung.py
```

```bash
.venv/bin/python validierung/test_spiegelquellen.py
```

```bash
.venv/bin/python validierung/test_diffusfeld.py
```

```bash
.venv/bin/python validierung/bras_cr2.py
```

Stand der Zahlen unten: misuka 0.1.0, `llvm_ad_acoustic`, Lauf vom 13.11.2026.

## 0. Testaufgaben nach DIN 38457:2025-05 (`din38457.py`)

DIN 38457 („Software für die Berechnung von Schall in Arbeitsräumen – Qualitätssicherung
der implementierten Verfahren") gibt 15 Testaufgaben mit Sollwerten und Toleranzen vor.
Das Skript erzeugt jede Aufgabe als normale Raum-Konfiguration und rechnet sie mit
`simulate.py`. Vollständige Zahlen: `din38457_bericht.txt`. Geprüft: AkustikSim
(Stand dieses Commits) mit misuka 0.1.0, `llvm_ad_acoustic`, Lauf vom 13.11.2026.

### Bearbeitung der Testaufgaben (Tabelle 32 der Norm)

| Aufgabe | Inhalt | Toleranz | Ergebnis | Status |
|---|---|---|---|---|
| T01 | Freifeld, 15 Abstände 1–20 m | ±0,2 dB(A) | −0,13 … 0,00 dB | erfüllt |
| T02 | Freifeld, 19 Punkte auf Kugel (Isotropie) | ±0,2 dB(A) | −0,09 … −0,08 dB | erfüllt |
| T03 | Freifeld über reflektierendem Boden | ±0,2 dB(A) | −0,13 … −0,03 dB | erfüllt |
| T04 | Pegel im Hallraum | ±0,5 dB | −0,40 … −0,28 dB | erfüllt |
| T05 | Nachhallzeit Hallraum leer | ±0,1 s | −0,05 … −0,03 s | erfüllt |
| T06 | Nachhallzeit mit Prüffläche | ±0,1 s | −0,08 … −0,05 s | erfüllt |
| T07 | Absorptionsgrad Kulissenanordnung | 0,84 ± 0,1 | 0,85 … 0,86 | erfüllt |
| T08 | Gekoppelte Räume | 1,0 / 5,6 dB ± 0,3 | 1,02 / 5,57 dB | erfüllt |
| T09 | Abschirmung im Freifeld | – | – | nicht bearbeitbar (Beugung) |
| T10 | Flachraum mit 63 Streukörpern | 4,2 / 8,0 dB ± 0,5 | 4,13 / 7,81 dB | erfüllt |
| T11 | Abschirmung im Raum | – | – | nicht bearbeitbar (Beugung) |
| T12 | STI im diffusen Schallfeld | 0,38–0,44 / 0,44–0,50 / 0,46–0,52 | 0,41 / 0,47 / 0,50 | erfüllt, STI im Prüfskript |
| T13 | STI im nicht diffusen Schallfeld | 55–57 dB(A), 0,65–0,75 / 57–59 dB(A), 0,40–0,50 | 55,6 dB(A), 0,67 / 58,3 dB(A), 0,43 | erfüllt, STI im Prüfskript |
| T14 | STI mit Abschirmung | – | – | nicht bearbeitbar (Beugung) |
| T15 | STI mit Abschirmung und Fremdgeräusch | – | – | nicht bearbeitbar (Beugung) |

### Anwendungsbereiche (Tabelle 33 der Norm)

| Bereich | verlangt | Nachweis |
|---|---|---|
| 1 Schallausbreitung und Nachhallzeit | T01–T09, T11 | **nicht vollständig**: T01–T08 erfüllt, T09 und T11 nicht bearbeitbar |
| 2 Räume mit sehr vielen Objekten | T10 | **erbracht** |
| 3 STI pauschal aus Nachhallzeit | T12 | Sollwerte erreicht, aber der STI ist keine Programmfunktion |
| 4 STI je Sprecher-Hörer-Position | T13–T15 | **nicht erbracht**: T14, T15 nicht bearbeitbar |

### Einschränkungen und Beobachtungen

- **Keine Beugung.** Das Programm rechnet rein geometrisch. Schall erreicht den Bereich
  hinter einem Schirm nur über Reflexionen, nicht über die Kante. Für Räume mit
  Stellwänden oder Teiltrennwänden sind Pegel im Schattenbereich deshalb zu niedrig.
- **STI.** Das Programm liefert die Energie-Zeit-Kurve und Pegel; der STI nach
  DIN EN IEC 60268-16 (männlicher Sprecher, mit Verdeckung und Hörschwelle) wird im
  Prüfskript daraus gebildet. Dessen Formel liefert mit den Nachhallzeiten der Normtabellen
  0,395 / 0,458 / 0,490 gegenüber 0,41 / 0,47 / 0,49 in der Norm.
- **T13 enthält einen Schirm.** Beide Sprecher-Hörer-Paare haben Sichtverbindung, die
  fehlende Beugung wirkt sich hier nicht aus.
- **Strahlenzahl im Freifeld (T01–T03).** Ohne streuende Flächen trifft nur der Bruchteil
  (0,1 m / 2r)² der Strahlen die Quellkugel. Die Toleranz von ±0,2 dB wird mit
  10⁶ · (r / 1 m)² Strahlen je Frequenz eingehalten (T02: 60 % davon); mit der
  Standard-Strahlenzahl streut der Pegel bei 20 m um mehrere dB. Die Regel steht in der
  Bedienungsanleitung.
- **Systematisch −0,08 dB im Freifeld.** Die Pegelkalibrierung der Quellkugel liegt
  gleichmäßig 0,08 dB unter dem Sollwert, unabhängig von Abstand, Richtung und Kugelradius.
  Ursache ungeklärt (vermutlich im Renderer), innerhalb der Toleranz.
- **T04 systematisch −0,3 dB.** Der Sollwert ist die Formel für das ideale Diffusfeld.
  Die Simulation berücksichtigt, dass das Raumschallfeld am Empfänger erst nach der
  Laufzeit des Direktschalls einsetzt; das ergibt bei 5–7 m Abstand rund −0,3 dB.
- **T05/T06 systematisch −0,03 … −0,08 s.** Die Norm rechnet mit der Konstanten 0,163
  (Schallgeschwindigkeit 339 m/s), das Programm mit 343 m/s (20 °C).
- **Programmerweiterungen für diese Prüfung.** Schalldruckpegel aus dem
  Schallleistungspegel der Quelle (`power_level_db`), Luftabsorption für beliebiges
  Raumklima (`temperature_c`, `relative_humidity_pct`), Einbauten mit Unterkante (`z0`,
  für die Wandöffnung in T08) und das Aufteilen großer Strahlenzahlen auf mehrere
  Durchgänge sind neu in `simulate.py`.
- **Tabelle 22 der Norm** nennt A-bewertete Bandpegel (Summe 70 dB(A)); als Eingabe für
  das Programm wurden sie in lineare Pegel umgerechnet.

## 1. Auswertung gegen Normen (`test_auswertung.py`)

| Prüfung | Referenz | Ergebnis |
|---|---|---|
| Luftabsorption 20 °C / 60 % | DIN 38457 Tab. 2 (nach ISO 9613-1) | 125 Hz – 8 kHz: ≤ 1,3 % Abweichung. Früher feste, gerundete Tabelle für 20 °C / 50 %; jetzt Formel der ISO 9613-1 für beliebiges Raumklima |
| EDT, T20, T30, C80, D50 | ISO 3382-1, ideal exponentielles Abklingen (geschlossene Lösung) | T20/T30 exakt; C80 ≤ 0,02 dB, D50 ≤ 0,1 %-Punkte. EDT nach Korrektur exakt (vorher bis +14 %, siehe unten) |
| Sabine / Eyring | Handrechnung Quader 6 × 8 × 3 m | Volumen, Fläche und Nachhallzeit exakt |

## 2. Path-Tracer gegen Spiegelquellen (`test_spiegelquellen.py`)

Quader 6 × 8 × 3 m, jede Fläche mit anderem Absorptionsgrad, spiegelnde Wände, mit
Luftabsorption. Die Spiegelquellenmethode ist hier die exakte Lösung.

| | EDT | T20 | T30 | C80 | D50 |
|---|---|---|---|---|---|
| 500 Hz Simulation | 0,720 s | 1,109 s | 1,284 s | 6,57 dB | 66,8 % |
| 500 Hz exakt | 0,733 s | 1,094 s | 1,270 s | 6,36 dB | 66,2 % |
| 4 kHz Simulation | 0,594 s | 0,721 s | 0,789 s | 7,61 dB | 71,1 % |
| 4 kHz exakt | 0,585 s | 0,732 s | 0,794 s | 7,87 dB | 71,5 % |

Abweichungen ≤ 1,8 % (Zeiten), ≤ 0,26 dB (C80), ≤ 0,6 %-Punkte (D50); Energie je
Zeitabschnitt bis 800 ms innerhalb ±0,6 dB. Das ist Monte-Carlo-Rauschen bei 2²⁰ Strahlen.
Damit sind Geometrie, Zuordnung der Materialien zu den Flächen, Energiebilanz, Zeitachse
und Luftabsorption bestätigt.

## 3. Path-Tracer im diffusen Grenzfall (`test_diffusfeld.py`)

Raum 5 × 5,6 × 4,4 m, überall gleicher Absorptionsgrad, Streugrad 1, ohne Luft.

| α | T30 Simulation | Eyring | Kuttruff-Korrektur | Sabine |
|---|---|---|---|---|
| 0,05 | 2,577 s | 2,590 s | 2,613 s | 2,657 s |
| 0,15 | 0,840 s | 0,818 s | 0,841 s | 0,886 s |
| 0,30 | 0,396 s | 0,373 s | 0,397 s | 0,443 s |
| 0,60 | 0,166 s | 0,145 s | 0,172 s | 0,221 s |

Die Simulation folgt der Theorie für streuende Wände (Kuttruff, *Room Acoustics*, Kap. 5)
auf −0,1 … −3,4 %.

## 4. BRAS-Benchmark, Szene CR2 (`bras_cr2.py`)

[BRAS – Benchmark for Room Acoustical Simulation](https://doi.org/10.14279/depositonce-6726.3)
(TU Berlin / RWTH Aachen, CC BY-SA 4.0) ist der Referenzdatensatz des internationalen
Ringversuchs zur Raumakustik-Simulation. CR2 ist ein Seminarraum der RWTH Aachen
(146 m³). Verglichen wird das Mittel über 2 Quellen × 5 Mikrofone in Terzbändern mit den
in der Datenbank mitgelieferten Messwerten. Eingangsdaten: `bras_cr2_daten.json`.

| f [Hz] | T20 Sim | T20 Messung | Δ | C80 Sim | C80 Messung | Δ | D50 Sim | D50 Messung |
|---|---|---|---|---|---|---|---|---|
| 250 | 1,69 s | 1,35 s | +26 % | 0,4 dB | 0,9 dB | −0,5 | 38 % | 39 % |
| 500 | 2,31 s | 2,02 s | +15 % | −1,7 dB | −1,9 dB | +0,1 | 28 % | 28 % |
| 1000 | 2,15 s | 1,93 s | +11 % | −1,5 dB | −0,6 dB | −0,9 | 29 % | 32 % |
| 2000 | 1,85 s | 1,71 s | +8 % | −0,7 dB | −0,5 dB | −0,2 | 32 % | 36 % |
| 4000 | 1,69 s | 1,60 s | +5 % | −0,2 dB | 0,2 dB | −0,3 | 35 % | 37 % |

Mittlere Abweichung 250 Hz – 5 kHz (18 Terzbänder gerechnet): T20 11,6 %, EDT 11,0 %,
C80 0,53 dB, D50 2,8 %-Punkte. Wahrnehmungsschwellen nach ISO 3382-1: 5 %, 5 %, 1 dB, 5 %-Punkte.

Einordnung der zu langen Nachhallzeit:

- **Modellvereinfachung (ca. 6 %).** Die Geometrie liegt nur als SketchUp-Datei vor; daraus
  wurden die Eckpunkte gelesen und der Raum als extrudierter Grundriss nachgebaut. Leuchten,
  Heizkörper, Fensterlaibungen und Unterzug fehlen, das Modell hat 192 m² statt 202,5 m²
  Oberfläche. Die BRAS-Absorptionsgrade sind per Eyring-Formel auf 202,5 m² angepasst – mit
  den offiziellen Flächen trifft die Eyring-Rechnung dieses Programms die Messung auf
  ±0,01 s (zweite Tabelle der Skriptausgabe).
- **Schwach gestreutes Schallfeld (Rest).** Gegenüber der Eyring-Zeit des eigenen Modells
  liegt die Simulation ab 1,25 kHz bei +0,6 … +3 %, darunter steigt der Abstand bis +18 %
  (250 Hz). Dort sind die Streugrade laut BRAS nur 5 %; zwischen den parallelen, schwach
  absorbierenden Wänden hält sich der Schall länger als im diffusen Feld. Das ist das
  bekannte Verhalten der geometrischen Akustik, kein Rechenfehler (siehe Prüfung 2 und 3).

Unter 250 Hz ist geometrische Akustik für einen Raum dieser Größe grundsätzlich nur
bedingt gültig (Schroeder-Frequenz ca. 230 Hz).

## Gefundene und behobene Fehler

- **C80 / D50: Direktschall fiel aus dem Auswertefenster.** Die Quelle ist eine Kugel mit
  10 cm Radius, ihr Schall trifft bis zu 0,3 ms vor `Abstand / c` ein. Das Fenster begann
  aber erst 0,1 ms vor `Abstand / c`, sodass rund 70 % der Direktschallenergie fehlten.
  Auswirkung im BRAS-Raum: C80 um 0,25 dB, D50 um 2 %-Punkte zu niedrig; in trockenen Räumen
  und bei kleinem Abstand mehr.
- **EDT: Zeitnullpunkt.** Die Abklingkurve begann beim Aussenden statt beim Eintreffen des
  Direktschalls; die Laufzeit ging als flaches Stück in die EDT-Regression ein
  (+14 % bei T = 0,3 s und 4,7 m Abstand, +2 % bei T = 1,2 s).

- **Absturz bei Streugrad 0.** Ein Material mit Streugrad 0 (oder Absorptionsgrad 0) in
  allen Bändern ließ misuka mit `no probability mass found` abbrechen. Solche Werte werden
  jetzt intern auf 10⁻⁶ angehoben; Werte außerhalb 0 … 1 werden mit Fehlermeldung abgelehnt.

- **Sabine/Eyring bei Einbauten.** Die Bodenfläche unter Einbauten zählte als Oberfläche
  mit. Boden und Decke werden jetzt ohne die verdeckten Flächen aufgebaut. Betrifft nur
  die Vergleichswerte Sabine und Eyring, nicht die Simulation.

Die ersten beiden Punkte sind in `metrics` korrigiert, der dritte in `to_spectrum` /
`resolve_material`. T20 und T30 waren nicht betroffen.

## Offene Hinweise

- Bei spiegelnden Wänden streut der Direktschallpegel mit 2²⁰ Strahlen um etwa ±0,4 dB
  (nur ca. 100 Strahlen treffen die Quellkugel direkt). Für belastbare C80/D50-Werte nicht
  unter die Standard-Strahlenzahl gehen.
- Liegt T30 weit über Eyring (z. B. `beispiel_buero`: 1,4 s gegenüber 0,5 s), ist das die
  Folge von 5 % Streugrad an kahlen parallelen Wänden. In möblierten Räumen sind
  Streugrade von 0,3 und mehr für Wandflächen realistischer.
