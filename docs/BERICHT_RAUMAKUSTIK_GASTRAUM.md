# Raumakustische Untersuchung Gastraum „Pärchen“

Objekt: Pärchen, Zionskirchstraße 40, 10119 Berlin, Erdgeschoss, Gastraum
Stand: 24.11.2026 (Abschnitte 7 bis 9 in Bearbeitung)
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
| U5 | Leitfaden „Raumakustische Beratung für Bars und Gastronomie“ | Zielwerte für Belegung und Beschallung (Rindel 2019 u. a.) |
| U6 | Angaben Bauherr, 22.11. und 24.11.2026 | Raumhöhe 3,20 m, lichte Höhe auf der Bühne 2,80 m, Glasfront 2,70 m hoch; Filzvorhang (Vlies, 2–3 cm) vor dem größten Fensterfeld, von oben bis 0,95 m über Boden |

Angaben zu Oberflächenmaterialien enthalten U1 und U2 nicht. Die Materialien in Abschnitt 4 sind
deshalb Annahmen und müssen mit der Planung abgestimmt werden.

## 3 Raum und Rechenmodell

Aus U1 wurde ein geschlossenes Flächenmodell des Gastraums abgeleitet
(`tools/modell_aus_dwg.py`, Ergebnis in `modelle/paerchen_gastraum/`). Die Höhen der Einbauten
sind dem 3D-Modell entnommen. Die Raumhöhe von 3,20 m aus U1 ist durch U6 bestätigt. Die Glasfront
ist nach U6 2,70 m hoch; im Modell reicht sie von der Fensterbank (0,20 m) bis 2,90 m, darüber
liegt ein 0,30 m hoher Sturz, der als Wandfläche gerechnet wird. Form und Lage der Einbauten wurden im
Sichtvergleich mit U2 geprüft.

| Kenngröße | Wert |
|---|---|
| Grundfläche Gastraum | 62,8 m² |
| Lichte Raumhöhe h | 3,20 m |
| Höhe Glasfront | 2,70 m (0,20 bis 2,90 m über Boden) |
| Lichte Höhe über dem Bühnenpodest | 2,80 m nach U6, 2,88 m im Modell (siehe unten) |
| Lichtes Raumvolumen (Grundfläche × Höhe) | 201,1 m³ |
| Luftvolumen V (abzüglich Tresen, Bänke, Podest usw.) | 187,1 m³ |
| Gesamte Oberfläche S | 357,9 m² |

Im Modell enthalten sind Wände, Glasfassade, Windfang, Bühnenpodest mit Wandverkleidung, Tresen
mit Platte und Rückbuffet, Sitz- und Hochbänke, Fensterbänke, Ablagen, Regalböden und die
Lamellenwände als einzelne Latten. Nicht enthalten ist loses Mobiliar (Barhocker, Stühle, Tische).
Dessen Absorption ist gering. Seine Streuwirkung spielt für die statistische Rechnung keine Rolle.

Lichte Höhe auf der Bühne: Nach U1 ist das Podest 0,32 m hoch, damit ergeben sich unter der
Decke 3,20 − 0,32 = 2,88 m. Die Angabe 2,80 m (U6) weicht um 8 cm ab. Entweder ist das Podest
0,40 m hoch oder die Decke über der Bühne ist abgesenkt. Der Unterschied macht weniger als 1 m³
Volumen aus (unter 0,5 %) und wird in der Rechnung vernachlässigt. Er ist mit der Planung zu klären.

Die Flächen je Bauteilgruppe stammen aus `modelle/paerchen_gastraum/paerchen_gastraum_flaechen.csv`
und stehen in Anhang Tabelle A.

## 4 Annahmen

### 4.1 Materialien

| Bauteilgruppe | Fläche [m²] | angesetztes Material | Begründung |
|---|---:|---|---|
| Boden | 41,9 | Holzdielen/Parkett | üblich im Bestand, nicht festgelegt |
| Decke | 62,8 | Putz | Altbau, keine abgehängte Decke im Modell |
| Wände (einschl. Sturz über der Glasfront) | 100,6 | Putz | wie Decke |
| Glasfassade (0,20 bis 2,90 m) | 19,4 | Fensterglas | Schaufensterfront zur Straße |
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
Personen, also im möblierten, unbesetzten Zustand. Platzzahl und Bewertung der Belegung stehen in
Abschnitt 7.

## 5 Rechenverfahren

Die Nachhallzeit wird je Oktavband (125 Hz bis 4 kHz) nach Sabine berechnet, zum Vergleich auch
nach Eyring:

    T_Sabine = 0,161 · V / (A + 4·m·V)
    T_Eyring = 0,161 · V / (−S · ln(1 − ᾱ) + 4·m·V)

    A  = Σ (S_i · α_i)   äquivalente Absorptionsfläche [m²]
    ᾱ  = A / S           mittlerer Absorptionsgrad
    m  = Energiedämpfungskonstante der Luft [1/m] nach ISO 9613-1 (20 °C, 50 % r. F.)

Rechenbeispiel 500 Hz, Ist-Zustand leer:

    A        = 23,46 m²             (Summe Tabelle A, Spalte A 500)
    4·m·V    = 4 · 0,000622 · 187,1 = 0,47 m²
    T_Sabine = 0,161 · 187,1 / (23,46 + 0,47) = 30,12 / 23,93 = 1,26 s

    ᾱ        = 23,46 / 357,9 = 0,0655
    −S·ln(1−ᾱ) = 357,9 · 0,0678 = 24,26 m²
    T_Eyring = 30,12 / (24,26 + 0,47) = 1,22 s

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
| leer, Sabine [s] | 1,53 | 1,55 | 1,26 | 1,13 | 1,02 | 0,89 | 1,24 |
| leer, Eyring [s] | 1,49 | 1,51 | 1,22 | 1,09 | 0,98 | 0,86 | 1,20 |
| besetzt, Sabine [s] | 1,14 | 0,93 | 0,68 | 0,56 | 0,52 | 0,48 | 0,67 |
| besetzt, Eyring [s] | 1,10 | 0,89 | 0,64 | 0,52 | 0,47 | 0,45 | 0,63 |

Sabine und Eyring liegen nah beieinander, weil die mittleren Absorptionsgrade klein sind
(ᾱ = 0,05 bis 0,08 im leeren Raum).

### 6.2 Vergleich mit DIN 18041 Gruppe B

| Zustand | A Mittel [m²] | A/V [1/m] | B3 | B4 | B5 |
|---|---:|---:|:-:|:-:|:-:|
| leer | 24,1 | 0,120 | nein | nein | nein |

Im unbesetzten Zustand fehlen bis zur Empfehlung B4 rund 21 m² und bis B5 rund 28 m²
äquivalente Absorptionsfläche.

### 6.3 Bewertung

Der Raum ist nahezu vollständig schallhart. Die einzigen nennenswerten Absorber sind die
gepolsterten Bänke und, bei tiefen Frequenzen, die Glasfassade. Mit 1,2 s im mittleren und 1,5 s
im tiefen Frequenzbereich ist der leere Raum für einen Gastraum deutlich zu hallig.

Mit Gästen sinkt die Nachhallzeit rechnerisch auf etwa 0,7 s. Das täuscht über das eigentliche
Problem hinweg: Die Gäste sind zugleich die Schallquellen. In halligen Gasträumen sprechen alle
lauter, um verstanden zu werden, und der Pegel schaukelt sich hoch. Gegen diesen Effekt hilft nur
fest eingebaute Absorption, deshalb bewertet DIN 18041 Gruppe B den unbesetzten Raum.

Einordnung: Speiseräume und Kantinen gehören nach DIN 18041 zur Gruppe B3, Gaststätten ordnet die
BGN ebenfalls B3 zu (U5). B3 ist damit die normative Untergrenze. Weil die Norm die Zahl der Gäste
nicht berücksichtigt und der Raum sehr dicht belegt ist (Abschnitt 7), wird hier B4 als
Mindestziel und B5 als Planungsziel angesetzt.


## 7 Besetzung

Bearbeitungsstand: offen. Die Platzzahl ist aus U2 geschätzt und mit dem Betreiber abzustimmen.

### 7.1 Platzzahl

| Platzart | Anzahl | Herleitung |
|---|---:|---|
| Barhocker | 17 | Blöcke „Barhocker“ in U1 |
| Stühle an Bistrotischen | 12 | Blöcke „Bistro_Chair“ in U1 |
| Bankplätze | 24 | 14,28 lfm Bank laut U2 (4,54 + 5,15 + 4,59 m), 0,6 m je Platz |
| Summe N | 53 | |

Bei Veranstaltungen auf der Bühne kommen stehende Gäste hinzu. Ihre Zahl ist nicht bekannt.

### 7.2 Bewertung nach Rindel

DIN 18041 berücksichtigt die Zahl der Gäste nicht. Der Leitfaden U5 bewertet deshalb zusätzlich
nach Rindel (2019). Maßgeblich ist die Nachhallzeit des möblierten, unbesetzten Raums im Mittel
aus 500 und 1000 Hz:

    Acoustic Capacity    N_max = V / (20 · T)
    Plätze höchstens     1,25 · N_max
    Schallklasse         V / (N · T):  A ≥ 40, B ≥ 25, C ≥ 16, D ≥ 10 m³/s

Rechenweg Ist-Zustand: T = (1,26 + 1,13) / 2 = 1,19 s, N_max = 187,1 / (20 · 1,19) = 7,8 Personen,
höchstens 1,25 · 7,8 = 9,8 Plätze. Mit 53 Plätzen ergibt sich V / (N · T) = 187,1 / (53 · 1,19)
= 3,0 m³/s.

| Zustand | T 500/1000 Hz [s] | N_max | zulässige Plätze | V/(N·T) [m³/s] | Klasse | A je Platz [m²] |
|---|---:|---:|---:|---:|:-:|---:|
| Ist | 1,19 | 7,8 | 9,8 | 3,0 | unter D | 0,47 |
| G1 Filzvorhang | 1,00 | 9,4 | 11,7 | 3,5 | unter D | 0,56 |
| M3 | 0,53 | 17,8 | 22,3 | 6,7 | unter D | 1,07 |
| G1 + M3 | 0,48 | 19,4 | 24,2 | 7,3 | unter D | 1,17 |

Zielwerte nach U5: Absorptionsfläche je Platz mindestens 1,5 m², besser etwa 3 m²; Volumen je
Platz mindestens 20 · T, bei T = 0,5 s also 10 m³.

### 7.3 Ergebnis

Der Raum hat 3,5 m³ Volumen je Platz. Das ist für 53 Plätze sehr wenig. Auch mit allen
untersuchten Maßnahmen bleibt er unter Klasse D, die für Pubs und Kantinen im Bestand typisch ist.
Klasse D bei 53 Plätzen würde T ≤ 187,1 / (10 · 53) = 0,35 s verlangen. Umgekehrt erreicht der Raum
mit G1 + M3 (T = 0,48 s) Klasse D bis etwa 39 Plätze. Für 1,5 m² Absorptionsfläche je Platz wären
rund 80 m² nötig, mit G1 + M3 sind es 62 m².

Das heißt: Bei voller Belegung wird es laut, auch nach der Sanierung. Absorption allein reicht
nicht. Wirksam sind zusätzlich Maßnahmen, die die Verständigung am Tisch unterstützen: Absorber
auf Kopfhöhe nah an den Gästen, hohe gepolsterte Rückenlehnen, Abschirmungen zwischen
Sitzgruppen und eine leise Hintergrundmusik bei voller Belegung (Abschnitt 8).

Offene Punkte:

- tatsächliche Platzzahl und Tischplan, Zahl der stehenden Gäste bei Veranstaltungen
- Stoßzeiten und typische Belegung
- Pegelmessung L_Aeq und L_A95 im Betrieb mit gleichzeitiger Personenzählung (nach Eröffnung)

## 8 Beschallung und Hintergrundmusik

Bearbeitungsstand: offen. Zu Musikanlage, Lautsprechern und Veranstaltungen liegen keine Angaben vor.

### 8.1 Zielwerte

| Größe | Zielwert | Quelle |
|---|---|---|
| Hintergrundmusik | höchstens 60 dB, maximal 60–65 dB | Rindel 2019 (U5) |
| Hintergrundmusik nur bis | etwa 0,7 · N_max Gäste, mit G1 + M3 also rund 14 Gäste | Rindel 2019 (U5) |
| Hintergrundpegel im Betrieb | ideal 50–55 dB(A), unter 60 dB(A) | U5 |
| Personal, Tages-Lärmexposition | Auslösewerte 80 dB(A) und 85 dB(A) | LärmVibrationsArbSchV § 6 |
| Personal, Kundenbedienung | Beurteilungspegel höchstens 70 dB(A) | ASR A3.7 |

Bei der Belegung aus Abschnitt 7 sollte die Musik ab etwa einem Viertel der Plätze deutlich
zurückgenommen werden. Sonst steigt der Pegel, weil die Gäste gegen die Musik ansprechen.

### 8.2 Hinweise zur Planung

Viele kleine Lautsprecher mit geringem Pegel, auf die Sitzbereiche gerichtet, sind wenigen lauten
Lautsprechern vorzuziehen. Lautsprecher nicht auf die Glasfassade oder auf die schallharten
Wandflächen richten.

Die Anlage erhält einen Pegelbegrenzer (Limiter), getrennt einstellbar für Hintergrundmusik und
Veranstaltungen. Für Veranstaltungen ist ein Grenzpegel mit dem Betreiber festzulegen und das
Personal über Pegel und Gehörschutz zu informieren.

Bei verstärkter Musik auf der Bühne sind die tiefen Frequenzen das Hauptproblem. Nach U5 sollte
der Tiefton im leeren Raum eher kürzer nachhallen als die Mitten. Mit G1 + M3 liegt T bei 125 Hz
mit 0,78 s noch deutlich über dem Mittel von 0,49 s. Wird regelmäßig verstärkte Musik gespielt,
sind zusätzlich Tieftonabsorber vorzusehen, z. B. Plattenresonatoren oder Kantenabsorber in den
Raumecken hinter der Bühne. Die Messung sollte dann ab 63 Hz erfolgen.

Der Gastraum liegt im Erdgeschoss eines Wohngebäudes. Die Schallübertragung in die Wohnungen
und nach außen ist nicht Gegenstand dieses Berichts, muss bei Musik mit Bühne aber gesondert
geprüft werden.

Offene Punkte:

- Art der Nutzung: nur Hintergrundmusik, DJ, Live-Musik verstärkt oder unverstärkt, Lesungen
- Häufigkeit und Uhrzeiten der Veranstaltungen
- vorhandene oder geplante Anlage, Lautsprecherpositionen, Limiter
- Schallschutz zu den Wohnungen und nach außen

## 9 Geplante Maßnahme: Filzvorhang vor der Fensterwand

Bearbeitungsstand: Geometrie nach U6, Absorptionsgrade angenommen. Messwerte für den vorgesehenen
Filz liegen nicht vor.

### 9.1 Beschreibung und Annahmen

Vor das größte Fensterfeld (rechts vom Windfang) kommt ein Vorhang aus dickem Filz bzw. Vlies
(2–3 cm). Er hängt von oben herab und endet 0,95 m über dem Boden (U6). Oben wird er an der Decke
(3,20 m) angenommen.

| Größe | Wert |
|---|---|
| Breite (Fensterfeld) | 4,54 m |
| Höhe | 3,20 m − 0,95 m = 2,25 m |
| Vorhangfläche | 4,54 × 2,25 = 10,2 m² |
| verdeckt | 8,9 m² Glas (4,54 × 1,95 m, von 0,95 bis 2,90 m) und 1,4 m² Sturz (4,54 × 0,30 m) |
| frei unter dem Vorhang | 3,4 m² Glas (4,54 × 0,75 m, von 0,20 bis 0,95 m) |

Für 2–3 cm Filz sind keine Absorptionsgrade bekannt. Angesetzt werden die Tabellenwerte für einen
schweren Vorhang aus U4. Hinter dem Vorhang wirkt das Glas weiter als Tieftonabsorber. Je
Oktave gilt deshalb vor dem Glas der größere der beiden Werte, vor dem Sturz der Wert des Vorhangs:

| | 125 Hz | 250 Hz | 500 Hz | 1 kHz | 2 kHz | 4 kHz |
|---|---:|---:|---:|---:|---:|---:|
| Vorhang schwer (U4) | 0,14 | 0,35 | 0,55 | 0,72 | 0,70 | 0,65 |
| Fensterglas (U4) | 0,35 | 0,25 | 0,18 | 0,12 | 0,07 | 0,04 |
| angesetzt vor Glas | 0,35 | 0,35 | 0,55 | 0,72 | 0,70 | 0,65 |
| angesetzt vor Sturz | 0,14 | 0,35 | 0,55 | 0,72 | 0,70 | 0,65 |

### 9.2 Wirkung

Rechenweg für 1 kHz: Vorher absorbieren das verdeckte Glas und der Sturz 8,86 · 0,12 + 1,36 · 0,04
= 1,12 m², mit Vorhang 10,22 · 0,72 = 7,36 m². A steigt um 6,24 m² von 25,96 auf 32,20 m², und T
sinkt von 1,13 s auf 0,161 · 187,1 / (32,20 + 0,81) = 0,91 s.

| Zustand | 125 Hz | 250 Hz | 500 Hz | 1 kHz | 2 kHz | 4 kHz | Mittel 250–2000 | A/V [1/m] |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Ist, leer [s] | 1,53 | 1,55 | 1,26 | 1,13 | 1,02 | 0,89 | 1,24 | 0,120 |
| G1 Vorhang, leer [s] | 1,52 | 1,45 | 1,08 | 0,91 | 0,84 | 0,75 | 1,07 | 0,142 |
| G1 Vorhang, besetzt [s] | 1,14 | 0,89 | 0,63 | 0,50 | 0,46 | 0,44 | 0,62 | – |

Der Vorhang senkt die Nachhallzeit im mittleren und hohen Bereich, im Mittel um 0,17 s. Bei 125
und 250 Hz bewirkt er fast nichts. Allein erreicht er weder B3 (A/V = 0,142 statt 0,182) noch das
Sanierungsziel von unter 1 s im ganzen Spektrum. Er ist eine sinnvolle Ergänzung, ersetzt aber die
Maßnahmen an Decke und Wänden nicht (Abschnitt 10).

### 9.3 Hinweise zur Ausführung

- Die Wirkung gilt nur bei geschlossenem Vorhang. Ist er tagsüber offen, gilt dort der Ist-Zustand.
- Ein Abstand von 10–15 cm zum Glas und Faltenwurf erhöhen die Absorption, vor allem bei mittleren
  Frequenzen.
- Brandverhalten: mindestens B-s1,d0 bzw. B1 (U5).
- Vom Hersteller Absorptionsgrade nach DIN EN ISO 354 für den gewählten Filz, die Dicke und den
  Wandabstand anfordern und die Rechnung damit wiederholen.
- Feuchte und Kondensat zwischen Vorhang und kalter Scheibe im Winter beachten.

Offene Punkte:

- Filzprodukt, Dicke, Abstand zum Glas, Faltenzugabe
- Befestigung oben: an der Decke (angenommen) oder auf Höhe der Glasoberkante
- Bleiben die beiden kleineren Fensterfelder links vom Windfang ohne Vorhang?

## 10 Weitere Maßnahmen und Wirkung

Untersucht wurden drei Varianten an Decke und Wänden, jeweils allein und die stärkste zusätzlich
zusammen mit dem Filzvorhang. Die Fläche von 35 m² entspricht etwa 55 % der Decke und lässt
Platz für Leuchten, Lüftung und einen schallharten Bereich über der Bühne.

| Variante | Beschreibung |
|---|---|
| G1 | Filzvorhang vor dem größten Fensterfeld, 10,2 m², von der Decke bis 0,95 m über Boden (Abschnitt 9) |
| M1 | 35 m² Absorber 5 cm direkt auf der Decke (z. B. Akustikplatten, Akustikputz-System) |
| M2 | 35 m² abgehängte Akustikdecke mit Hohlraum |
| M3 | wie M2, zusätzlich 12 m² Wandabsorber 5 cm (Bühnenrückwand 8,3 m², weitere Wandfläche 3,8 m²) |
| G1 + M3 | Filzvorhang und M3 |

| Zustand | T 125 Hz [s] | T Mittel 250–2000 Hz [s] | A/V [1/m] | B4 | B5 | Pegelminderung ΔL [dB] |
|---|---:|---:|---:|:-:|:-:|---:|
| Ist, leer | 1,53 | 1,24 | 0,120 | nein | nein | – |
| G1, leer | 1,52 | 1,07 | 0,142 | nein | nein | 0,7 |
| M1, leer | 1,16 | 0,57 | 0,264 | erfüllt | erfüllt | 3,4 |
| M2, leer | 0,83 | 0,64 | 0,231 | erfüllt | nein | 2,9 |
| M3, leer | 0,79 | 0,53 | 0,280 | erfüllt | erfüllt | 3,7 |
| G1 + M3, leer | 0,78 | 0,49 | 0,303 | erfüllt | erfüllt | 4,0 |
| G1, besetzt | 1,14 | 0,62 | – | – | – | 0,4 |
| M1, besetzt | 0,92 | 0,41 | – | – | – | 2,1 |
| M2, besetzt | 0,70 | 0,44 | – | – | – | 1,7 |
| M3, besetzt | 0,67 | 0,39 | – | – | – | 2,3 |
| G1 + M3, besetzt | 0,67 | 0,37 | – | – | – | 2,5 |

ΔL = 10 · lg(A_neu / A_Ist) beschreibt, um wie viel der Pegel einer gleich lauten Geräuschquelle
im Raum sinkt, bezogen auf den Ist-Zustand im jeweils gleichen Besetzungszustand.

Was die Zahlen zeigen:

M1 erreicht mit der geringsten Fläche die Empfehlung B5, lässt aber die tiefen Frequenzen fast
unverändert. Die Nachhallzeit bei 125 Hz ist dann doppelt so lang wie im mittleren Bereich. Ein
solcher Raum klingt dumpf, und das Grundgeräusch von Gesprächen, Lüftung und Bassanteilen der
Musik bleibt stehen.

M2 dämpft die tiefen Frequenzen wesentlich besser, erreicht im mittleren Bereich aber nur B4.

M3 kombiniert beides. Die Nachhallzeit ist über alle Bänder ausgeglichener (0,79 s bei 125 Hz,
0,53 s im Mittel), B5 wird erreicht.

Mit dem geplanten Filzvorhang zusätzlich (G1 + M3) sinkt das Mittel auf 0,49 s. Bei 125 Hz ändert
sich nichts, das Verhältnis von tiefen zu mittleren Frequenzen wird damit etwas ungünstiger. Für
reine Gastronomie ist das unkritisch, für verstärkte Musik siehe Abschnitt 8.2.

### 10.1 Empfindlichkeit der Annahmen

Die unsicherste Annahme ist die Polsterung der Bänke. Sind die Bänke aus Holz ohne Polster, gilt:

| Zustand | A Mittel [m²] | A/V [1/m] | T Mittel [s] |
|---|---:|---:|---:|
| Ist, leer, Bänke ohne Polster | 16,6 | 0,083 | 1,74 |
| M1, leer, Bänke ohne Polster | 45,6 | 0,227 | 0,66 |

Ohne Polster ist der Ist-Zustand noch einmal deutlich halliger, und M1 erreicht nur noch B4. Die
Polsterung muss deshalb vor der Bemessung der Maßnahmen geklärt werden.

## 11 Empfehlungen

1. Filzvorhang (geplant): wie vorgesehen ausführen, mit 10–15 cm Abstand zum Glas, Faltenwurf
   und Brandschutzklasse B-s1,d0. Vor der Bestellung Absorptionsgrade des Herstellers anfordern.

2. Decke: Auf etwa 35 m² eine abgehängte Akustikdecke oder Deckensegel mit mindestens 10 cm
   Abstand zur Rohdecke vorsehen. Der Hohlraum ist für die Wirkung bei tiefen Frequenzen
   entscheidend. Die Absorber über dem Sitz- und Tresenbereich verteilen, nicht an einer Stelle
   bündeln. Über der Bühne kann ein Streifen schallhart bleiben.

3. Bühnenrückwand: Die Wandverkleidung am Podest (8,3 m²) als Absorber ausführen, z. B. mit
   gelochter oder geschlitzter Oberfläche und Mineralwolle dahinter. Das senkt Reflexionen von der
   Bühne zurück in den Raum und gehört zu Variante M3.

4. Lamellenwände: Die vorhandenen Lamellen (Fugen ca. 15 mm, etwa ein Drittel offene Fläche)
   lassen sich mit 4 bis 5 cm Mineralwolle hinterlegen, ohne dass sich das Erscheinungsbild ändert.
   Das ergibt einen breitbandigen Absorber auf Flächen, die ohnehin gebaut werden. In der Rechnung
   ist das nicht berücksichtigt, weil belastbare Absorptionsgrade für diesen Aufbau fehlen. Mit
   Herstellerdaten kann ein Teil der Wandabsorber aus Empfehlung 3 entfallen. Weil die Lamellen
   an den Bänken auf Kopfhöhe der Gäste liegen, wirken sie für die Verständigung am Tisch besser
   als dieselbe Fläche an der Decke (U5).

5. Sitzbänke: Gepolsterte Sitze und Rückenlehnen mit offenporigem Bezug ausführen. Kunstleder
   oder beschichtete Stoffe absorbieren deutlich weniger. Hohe Rückenlehnen schirmen
   benachbarte Sitzgruppen gegeneinander ab.

6. Materialauswahl: Für alle Absorber Herstellerangaben nach DIN EN ISO 354 anfordern
   (α_s je Oktavband, mit Angabe des Einbauabstands) und die Rechnung mit diesen Werten
   wiederholen.

7. Belegung und Musik: Hintergrundmusik bei voller Belegung zurücknehmen und über einen Limiter
   begrenzen (Abschnitt 8). Die Platzzahl mit dem Betreiber abstimmen (Abschnitt 7).

Der Vorhang allein reicht nicht. Mit Empfehlung 2 wird B4 erreicht, mit Empfehlung 2 und 3
zusammen B5. Die Belegung bleibt auch dann über dem, was der Raum nach Rindel verträgt.

## 12 Grenzen der Berechnung und nächste Schritte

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
