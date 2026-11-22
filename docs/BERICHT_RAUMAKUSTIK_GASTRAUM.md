# Raumakustische Untersuchung Gastraum „Pärchen“

Objekt: Pärchen, Zionskirchstraße 40, 10119 Berlin, Erdgeschoss, Gastraum
Stand: 22.11.2026
Bearbeitung: ____________________

---

## 1 Aufgabe

Für den Gastraum soll die Nachhallzeit im geplanten Zustand ermittelt und mit den Empfehlungen
der DIN 18041 verglichen werden. Wo die Empfehlungen nicht eingehalten werden, sind Maßnahmen zu
benennen und in ihrer Wirkung zu beziffern.

## 2 Unterlagen

| Nr. | Unterlage | Inhalt |
|---|---|---|
| U1 | `251116_PAR.dwg` (Vectorworks-Export, 16.11.2025) | 3D-Modell: Wände, Boden, Podest, Tresen, Bänke, Lamellen, Mobiliar |
| U2 | Grundriss EG, Bank, Plan-Nr. 251115_PAR_03_GR_BA_001, M 1:50, 15.11.2025 | Grundriss mit Bemaßung, laufende Meter Bank |
| U3 | DIN 18041:2016-03 „Hörsamkeit in Räumen“ | Zielwerte Gruppe A und B |
| U4 | `materials.json` in diesem Repository | Tabellenwerte für Absorptionsgrade je Oktavband |

Angaben zu Oberflächenmaterialien enthalten U1 und U2 nicht. Die Materialien in Abschnitt 4 sind
deshalb Annahmen und müssen mit der Planung abgestimmt werden.

## 3 Raum und Rechenmodell

Aus U1 wurde ein geschlossenes Flächenmodell des Gastraums abgeleitet
(`tools/modell_aus_dwg.py`, Ergebnis in `modelle/paerchen_gastraum/`). Die Raumhöhe von 3,20 m
und die Höhen der Einbauten sind dem 3D-Modell entnommen. Form und Lage der Einbauten wurden im
Sichtvergleich mit U2 geprüft.

| Kenngröße | Wert |
|---|---|
| Grundfläche Gastraum | 62,8 m² |
| Lichte Raumhöhe h | 3,20 m |
| Lichtes Raumvolumen (Grundfläche × Höhe) | 201,1 m³ |
| Luftvolumen V (abzüglich Tresen, Bänke, Podest usw.) | 187,1 m³ |
| Gesamte Oberfläche S | 357,9 m² |

Im Modell enthalten sind Wände, Glasfassade, Windfang, Bühnenpodest mit Wandverkleidung, Tresen
mit Platte und Rückbuffet, Sitz- und Hochbänke, Fensterbänke, Ablagen, Regalböden und die
Lamellenwände als einzelne Latten. Nicht enthalten ist loses Mobiliar (Barhocker, Stühle, Tische).
Dessen Absorption ist gering. Seine Streuwirkung spielt für die statistische Rechnung keine Rolle.

Die Flächen je Bauteilgruppe stammen aus `modelle/paerchen_gastraum/paerchen_gastraum_flaechen.csv`
und stehen in Anhang Tabelle A.

## 4 Annahmen

### 4.1 Materialien

| Bauteilgruppe | Fläche [m²] | angesetztes Material | Begründung |
|---|---:|---|---|
| Boden | 41,9 | Holzdielen/Parkett | üblich im Bestand, nicht festgelegt |
| Decke | 62,8 | Putz | Altbau, keine abgehängte Decke im Modell |
| Wände | 98,4 | Putz | wie Decke |
| Glasfassade (über Fensterbank) | 21,6 | Fensterglas | Schaufensterfront zur Straße |
| Bühnenpodest | 8,1 | Holzdielen | wie Boden |
| Wandverkleidung Bühne | 8,3 | Holz, lackiert | Aufbau unbekannt, schallhart angesetzt |
| Lamellenwände | 36,8 | Holz, lackiert | Hinterlegung unbekannt, schallhart angesetzt |
| Sitzbank, Hochbank | 25,2 | Sitzbank gepolstert | in U2 als Bank geführt, Polsterung angenommen |
| Tresen, Rückbuffet, Ablagen, Regale, Fensterbänke | 40,1 | Holz, lackiert | |
| Windfang, Türen (Durchgänge) | 14,7 | Holz, lackiert | |

Die Absorptionsgrade je Oktavband sind Tabellenwerte (U4) und in Anhang Tabelle A aufgeführt.

### 4.2 Besetzung

Personen werden im Zustand „besetzt“ grob als absorbierende Bodenfläche erfasst: Die freie
Bodenfläche (41,9 m²) erhält die Absorptionsgrade „Publikum stehend“ aus U4. Das entspricht etwa
einer Person je m², also rund 40 Gästen. Die Bewertung nach DIN 18041 Gruppe B erfolgt ohne
Personen, also im möblierten, unbesetzten Zustand.

## 5 Rechenverfahren

Die Nachhallzeit wird je Oktavband (125 Hz bis 4 kHz) nach Sabine berechnet, zum Vergleich auch
nach Eyring:

    T_Sabine = 0,161 · V / (A + 4·m·V)
    T_Eyring = 0,161 · V / (−S · ln(1 − ᾱ) + 4·m·V)

    A  = Σ (S_i · α_i)   äquivalente Absorptionsfläche [m²]
    ᾱ  = A / S           mittlerer Absorptionsgrad
    m  = Energiedämpfungskonstante der Luft [1/m] nach ISO 9613-1 (20 °C, 50 % r. F.)

Rechenbeispiel 500 Hz, Ist-Zustand leer:

    A        = 23,78 m²             (Summe Tabelle A, Spalte A 500)
    4·m·V    = 4 · 0,000622 · 187,1 = 0,47 m²
    T_Sabine = 0,161 · 187,1 / (23,78 + 0,47) = 30,12 / 24,25 = 1,24 s

    ᾱ        = 23,78 / 357,9 = 0,0664
    −S·ln(1−ᾱ) = 357,9 · 0,0687 = 24,61 m²
    T_Eyring = 30,12 / (24,61 + 0,47) = 1,20 s

Für die Bewertung nach DIN 18041 Gruppe B wird A über die Oktaven 250 Hz bis 2 kHz gemittelt und
auf das lichte Raumvolumen von 201,1 m³ bezogen. Bei einer Raumhöhe über 2,5 m gelten folgende
Empfehlungen:

    B3:  A/V ≥ 1 / (3,13 + 4,69 · lg h)
    B4:  A/V ≥ 1 / (2,13 + 4,69 · lg h)
    B5:  A/V ≥ 1 / (1,47 + 4,69 · lg h)

Mit h = 3,20 m (lg h = 0,505) ergibt sich:

| Gruppe | A/V [1/m] | erforderliches A [m²] |
|---|---:|---:|
| B3 | 0,182 | 36,6 |
| B4 | 0,222 | 44,7 |
| B5 | 0,260 | 52,4 |

Hinweis: Die Formeln und Zahlenwerte der DIN 18041 sind vor Weitergabe des Berichts am Normtext
zu prüfen.

Alle Zwischenwerte erzeugt das Skript `tools/nachhall_rechnung.py` (Anhang). Wer eine Annahme
ändern will, ändert sie dort und rechnet neu.

## 6 Ergebnisse Ist-Zustand

### 6.1 Nachhallzeit

| Zustand | 125 Hz | 250 Hz | 500 Hz | 1 kHz | 2 kHz | 4 kHz | Mittel 250–2000 Hz |
|---|---:|---:|---:|---:|---:|---:|---:|
| leer, Sabine [s] | 1,48 | 1,51 | 1,24 | 1,12 | 1,02 | 0,89 | 1,22 |
| leer, Eyring [s] | 1,44 | 1,47 | 1,20 | 1,08 | 0,98 | 0,86 | 1,18 |
| besetzt, Sabine [s] | 1,11 | 0,92 | 0,68 | 0,56 | 0,51 | 0,48 | 0,67 |
| besetzt, Eyring [s] | 1,07 | 0,87 | 0,64 | 0,52 | 0,47 | 0,45 | 0,63 |

Sabine und Eyring liegen nah beieinander, weil die mittleren Absorptionsgrade klein sind
(ᾱ = 0,05 bis 0,08 im leeren Raum).

### 6.2 Vergleich mit DIN 18041 Gruppe B

| Zustand | A Mittel [m²] | A/V [1/m] | B3 | B4 | B5 |
|---|---:|---:|:-:|:-:|:-:|
| leer | 24,4 | 0,121 | nein | nein | nein |

Im unbesetzten Zustand fehlen bis zur Empfehlung B4 rund 20 m² und bis B5 rund 28 m²
äquivalente Absorptionsfläche.

### 6.3 Bewertung

Der Raum ist nahezu vollständig schallhart. Die einzigen nennenswerten Absorber sind die
gepolsterten Bänke und, bei tiefen Frequenzen, die Glasfassade. Mit 1,2 s im mittleren und 1,5 s
im tiefen Frequenzbereich ist der leere Raum für einen Gastraum deutlich zu hallig.

Mit Gästen sinkt die Nachhallzeit rechnerisch auf etwa 0,7 s. Das täuscht über das eigentliche
Problem hinweg: Die Gäste sind zugleich die Schallquellen. In halligen Gasträumen sprechen alle
lauter, um verstanden zu werden, und der Pegel schaukelt sich hoch. Gegen diesen Effekt hilft nur
fest eingebaute Absorption, deshalb bewertet DIN 18041 Gruppe B den unbesetzten Raum.

Einordnung: Speiseräume und Kantinen gehören nach DIN 18041 zur Gruppe B. Für eine Gaststätte
mit hoher Belegungsdichte, Barbetrieb und Bühne wird hier B4 als Mindestziel und B5 als
Planungsziel angesetzt.

## 7 Maßnahmen und Wirkung

Untersucht wurden drei Varianten. Die Fläche von 35 m² entspricht etwa 55 % der Decke und lässt
Platz für Leuchten, Lüftung und einen schallharten Bereich über der Bühne.

| Variante | Beschreibung |
|---|---|
| M1 | 35 m² Absorber 5 cm direkt auf der Decke (z. B. Akustikplatten, Akustikputz-System) |
| M2 | 35 m² abgehängte Akustikdecke mit Hohlraum |
| M3 | wie M2, zusätzlich 12 m² Wandabsorber 5 cm (Bühnenrückwand 8,3 m², weitere Wandfläche 3,8 m²) |

| Zustand | T 125 Hz [s] | T Mittel 250–2000 Hz [s] | A/V [1/m] | B4 | B5 | Pegelminderung ΔL [dB] |
|---|---:|---:|---:|:-:|:-:|---:|
| Ist, leer | 1,48 | 1,22 | 0,121 | nein | nein | – |
| M1, leer | 1,13 | 0,57 | 0,265 | erfüllt | erfüllt | 3,4 |
| M2, leer | 0,81 | 0,64 | 0,233 | erfüllt | nein | 2,8 |
| M3, leer | 0,77 | 0,53 | 0,282 | erfüllt | erfüllt | 3,7 |
| M1, besetzt | 0,90 | 0,41 | – | – | – | 2,1 |
| M2, besetzt | 0,69 | 0,44 | – | – | – | 1,7 |
| M3, besetzt | 0,66 | 0,39 | – | – | – | 2,3 |

ΔL = 10 · lg(A_neu / A_Ist) beschreibt, um wie viel der Pegel einer gleich lauten Geräuschquelle
im Raum sinkt, bezogen auf den Ist-Zustand im jeweils gleichen Besetzungszustand.

Was die Zahlen zeigen:

M1 erreicht mit der geringsten Fläche die Empfehlung B5, lässt aber die tiefen Frequenzen fast
unverändert. Die Nachhallzeit bei 125 Hz ist dann doppelt so lang wie im mittleren Bereich. Ein
solcher Raum klingt dumpf, und das Grundgeräusch von Gesprächen, Lüftung und Bassanteilen der
Musik bleibt stehen.

M2 dämpft die tiefen Frequenzen wesentlich besser, erreicht im mittleren Bereich aber nur B4.

M3 kombiniert beides. Die Nachhallzeit ist über alle Bänder ausgeglichen (0,77 s bei 125 Hz,
0,53 s im Mittel), B5 wird erreicht.

### 7.1 Empfindlichkeit der Annahmen

Die unsicherste Annahme ist die Polsterung der Bänke. Sind die Bänke aus Holz ohne Polster, gilt:

| Zustand | A Mittel [m²] | A/V [1/m] | T Mittel [s] |
|---|---:|---:|---:|
| Ist, leer, Bänke ohne Polster | 16,9 | 0,084 | 1,71 |
| M1, leer, Bänke ohne Polster | 45,8 | 0,228 | 0,65 |

Ohne Polster ist der Ist-Zustand noch einmal deutlich halliger, und M1 erreicht nur noch B4. Die
Polsterung muss deshalb vor der Bemessung der Maßnahmen geklärt werden.

## 8 Empfehlungen

1. Decke: Auf etwa 35 m² eine abgehängte Akustikdecke oder Deckensegel mit mindestens 10 cm
   Abstand zur Rohdecke vorsehen. Der Hohlraum ist für die Wirkung bei tiefen Frequenzen
   entscheidend. Die Absorber über dem Sitz- und Tresenbereich verteilen, nicht an einer Stelle
   bündeln. Über der Bühne kann ein Streifen schallhart bleiben.

2. Bühnenrückwand: Die Wandverkleidung am Podest (8,3 m²) als Absorber ausführen, z. B. mit
   gelochter oder geschlitzter Oberfläche und Mineralwolle dahinter. Das senkt Reflexionen von der
   Bühne zurück in den Raum und gehört zu Variante M3.

3. Lamellenwände: Die vorhandenen Lamellen (Fugen ca. 15 mm, etwa ein Drittel offene Fläche)
   lassen sich mit 4 bis 5 cm Mineralwolle hinterlegen, ohne dass sich das Erscheinungsbild ändert.
   Das ergibt einen breitbandigen Absorber auf Flächen, die ohnehin gebaut werden. In der Rechnung
   ist das nicht berücksichtigt, weil belastbare Absorptionsgrade für diesen Aufbau fehlen. Mit
   Herstellerdaten kann ein Teil der Wandabsorber aus Empfehlung 2 entfallen.

4. Sitzbänke: Gepolsterte Sitze und Rückenlehnen mit offenporigem Bezug ausführen. Kunstleder
   oder beschichtete Stoffe absorbieren deutlich weniger.

5. Materialauswahl: Für alle Absorber Herstellerangaben nach DIN EN ISO 354 anfordern
   (α_s je Oktavband, mit Angabe des Einbauabstands) und die Rechnung mit diesen Werten
   wiederholen.

Empfehlung 1 allein erreicht B4, zusammen mit Empfehlung 2 wird B5 erreicht.

## 9 Grenzen der Berechnung und nächste Schritte

Sabine und Eyring setzen ein diffuses Schallfeld voraus, also gleichmäßig verteilte Absorption.
Werden die Absorber im Wesentlichen an der Decke angeordnet, ist die tatsächliche Nachhallzeit
eher länger als berechnet, weil horizontal laufender Schall zwischen den Wänden weniger gedämpft
wird. Der unregelmäßige Grundriss mit schrägen Wänden mildert das ab.

Eine Simulation mit Strahlverfolgung wurde für diesen Bericht nicht durchgeführt. Dafür liegt das
Modell für CadnaR (`paerchen_gastraum_cadnar.ifc`) und EASE 5 (`paerchen_gastraum_ease5.dwg`) vor.
Die Simulation sollte vor der Ausführungsplanung folgen, insbesondere um die Verteilung der
Deckenabsorber festzulegen.

Unterhalb von etwa 150 Hz bildet die geometrische Akustik das Verhalten kleiner Räume nur
eingeschränkt ab, weil Raummoden nicht erfasst werden. Die Werte bei 125 Hz sind entsprechend
als Näherung zu lesen.

Nach Fertigstellung sollte die Nachhallzeit im unbesetzten Raum nach DIN EN ISO 3382-2 gemessen
werden.

---

## Anhang: Rechentabellen

Die vollständigen Zwischenwerte (Flächen, Absorptionsgrade, Absorptionsflächen je Bauteil und
Oktave, Luftabsorption, alle Varianten) stehen in [nachhall_rechnung.md](nachhall_rechnung.md).
Sie werden erzeugt mit:

```bash
python3 tools/nachhall_rechnung.py > docs/nachhall_rechnung.md
```

Eingaben: `modelle/paerchen_gastraum/paerchen_gastraum_flaechen.csv` (Flächen aus dem
DWG-Modell), `materials.json` (Absorptionsgrade), Zuordnung und Varianten am Anfang von
`tools/nachhall_rechnung.py`.
