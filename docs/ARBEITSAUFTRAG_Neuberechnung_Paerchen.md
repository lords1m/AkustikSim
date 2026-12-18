# Arbeitsauftrag für Claude Code: Neuberechnung Gastraum Pärchen

Stand: 18.12.2026 · Zweig `claude/neuberechnung-paerchen-v2`

## Worum es geht

Die Bar „Pärchen“ ist bei mittlerer bis voller Besetzung sehr laut, man versteht sein Gegenüber schlecht. Der Bericht vom 16.12.2026 beruht auf dem DWG-Modell (`isimpa/paerchen_dwg/`), überschätzt aber die Polsterung, lässt Tische und Stühle weg und bewertet nicht gegen DIN 18041. Ziel der Neuberechnung: belastbar zeigen, ab welcher Personenzahl Gespräche kritisch werden und was Filzvorhang und Deckenabsorber daran ändern.

Die vollständige Arbeitsliste steht unten. Dieser Kopf sagt, was schon im Zweig liegt, was die vorhandenen Ergebnisse bereits zeigen und wo im Code die Änderungen hingehören.

## Schon im Zweig

- `tools/raumakustik_bewertung.py`: A aus T30 (Sabine), A/V gegen DIN 18041 Gruppe B, akustische Kapazität und Grundpegel nach Rindel, Absorption je Person, Flächenbilanz, Absorberbedarf, Filz mit Luftspalt (Miki-Modell). Aufruf auf vorhandene Ergebnisse:
  `python tools/raumakustik_bewertung.py --repo isimpa/paerchen_dwg`
- `tools/test_raumakustik_bewertung.py`: 8 Tests, prüfen gegen Bericht, Norm und die Daten in `isimpa/paerchen_dwg/`. Aufruf: `python tools/test_raumakustik_bewertung.py` oder `pytest tools/test_raumakustik_bewertung.py`.
- `materials.json`: neue Einträge `holz_moebel`, `polster_kunstleder`, `fenster_isolierglas`, `filz_1cm_vor_glas`, `deckenabsorber_glaswolle_200`, `deckenabsorber_mineral_200`, jeweils mit Quelle im `_info`. Bestehende Einträge sind unverändert; `material_ids()` in `tools/isimpa_dwg.py` nimmt nur genutzte Materialien, die IDs bleiben also gleich.

## Was die vorhandenen Ergebnisse schon zeigen

Aus `python tools/raumakustik_bewertung.py --repo isimpa/paerchen_dwg`:

| Größe (leer, 1 kHz) | Wert |
| --- | --- |
| Σ S·α aus `modell.json` und `materials.json` | 47,4 m² |
| davon `sitzbank_gepolstert` (BANK 51,67 m² + HOCHBANK 19,84 m²) | 28,6 m² |
| A aus T30 der Simulation (V_luft 190,2 m³) | 25,9 m² |
| Anteil, den die Simulation von Σ S·α umsetzt | 55 % (alle Varianten und Bänder: 51–81 %) |
| A/V (V_brutto 201,6 m³), 250 / 500 / 1000 / 2000 Hz | 0,100 / 0,119 / 0,129 / 0,140 |
| Orientierungswert DIN 18041, h = 3,20 m: B3 / B4 | ≥ 0,182 / ≥ 0,222 |
| akustische Kapazität nach Rindel, ohne / mit Vorhang | ca. 7,5 / 9,1 Personen |
| wirksame Absorption je Person, Reihe halb – voll – gedrängt | 0,43 / 0,38 / 0,31 m² |

Folgerungen für die Arbeit:

1. Die Simulation setzt nur gut die Hälfte der nominellen Absorption um. Mögliche Gründe: Bankflächen, die an Wand oder Boden liegen (nur durch den Spalt `GAP` erreichbar), oder ein stark nicht diffuses Feld (Absorption unten, schallharte Decke). Erst klären, dann den Sabine-Abschätzungen trauen. Hinweis: Der Vorhang bringt in der Simulation mehr A als nominell (+6,2 statt +5,1 m² bei 1 kHz); senkrechte Absorber wirken hier also eher besser als nach Sabine.
2. Die 71,5 m² `sitzbank_gepolstert` passen nicht zum Raum: Holzbänke mit Kunstlederkissen, laut Plan 14,28 m Bank (Eingang 4,54 m, Bühne 5,15 m, Buddies 4,59 m). Nach Korrektur fällt die Absorption im leeren Raum deutlich; T30 wird länger.
3. Der Filzvorhang 4 × 2 m, 1 cm, ist mit dem bestehenden `filzvorhang_vor_glas` plausibel abgebildet (Rechenwert `filz_1cm_vor_glas` liegt nahe daran).

## Wo die Änderungen hingehören

| Aufgabe | Ort im Code |
| --- | --- |
| Bänke: Korpus und Lehne `holz_moebel`, nur Sitz-Oberseite `polster_kunstleder` | `EINBAUTEN` und `SITZHOEHEN` in `tools/isimpa_dwg.py`; Prismenbau in `bauteile` / `einbauten_platzieren` |
| Flächen an Wand und Boden nicht als Absorber zählen | `einbauten_platzieren`, `GAP`; Kennzahl in `modell.json` getrennt ausweisen |
| Tische (ca. 10), Stühle (ca. 12), Barhocker (ca. 17) ergänzen | neue Gruppe in `tools/isimpa_dwg.py`; Positionen aus Plan 251115_PAR_03_GR_BA_001 (PDF liegt beim Nutzer, `tools/grundriss_aus_pdf.py`) |
| Vorhang 4 × 2 m statt 4,54 × 1,95 m | `VORHANG` in `tools/isimpa_dwg.py` |
| Deckenabsorber als neue Variante (Teilfläche der Decke) | Hüllfacetten in `huelle`; neues Material aus `materials.json` |
| Personenzahl-Reihe statt halb/voll/gedrängt | `SZENARIEN` (Dichte stehend, Belegung Sitzplätze); Personenzahl je Lauf in `modell.json` |
| Zeitschritt für die Stichprobe | `pasdetemps` in `tools/isimpa_linux/config_vorlage.xml`; als Parameter in `lauf.config_schreiben` |
| Neue Ergebnisse | `isimpa/paerchen_dwg_v2/`, `isimpa/paerchen_dwg/` bleibt unverändert |
| C50/C80/D50 nur mit Fenster ab Direktschall | `tools/isimpa_einzelquelle_iso.py`, Karten in `tools/isimpa_karten.py` |
| Auswertung A/V, Rindel, Flächenbilanz, Absorption je Person | `tools/raumakustik_bewertung.py --repo isimpa/paerchen_dwg_v2` |

## Regeln

- `isimpa/paerchen_dwg/` und die bisherigen Läufe nicht überschreiben.
- Jede Eingabe mit Quelle oder als „Annahme“ kennzeichnen.
- Keine Aussage darüber, wie viele Gäste in den Raum passen. Personenzahlen sind Rechenannahmen.
- Offene Punkte beim Nutzer erfragen, bis dahin mit Annahme rechnen und sie nennen: Abstand Vorhang–Glas (Annahme 10 cm), Einbauten an der Decke (Annahme: höchstens 45 m² Deckenfläche für Absorber).
- Kontrollmessungen macht der Nutzer vor Ort; vorbereiten (Messpositionen als Teilmenge des Rasters), nicht simulieren.
- Rechenzeit sparen: Personenzahl-Reihen und Varianten mit 10 statt 50 Quellen, volles Raster nur für A0 bis A3.
- Arbeit auf diesem Zweig committen; am Ende kurz berichten, was gerechnet wurde, was offen ist und welche Annahmen gelten.

## Fertig, wenn

- Modell v2 mit korrigierten Bänken, Möbeln und Vorhang steht, mit Flächenbilanz in `modell.json` und Draufsicht.
- Stichprobe Zeitschritt und Teilchenzahl ist dokumentiert und die Hauptrechnung entsprechend eingestellt.
- Läufe A0, A1, A2, A2+, A3, A0g, B-Reihe und BM liegen in `isimpa/paerchen_dwg_v2/`.
- `python tools/raumakustik_bewertung.py --repo isimpa/paerchen_dwg_v2` liefert A/V gegen B3/B4, Kapazität und Grundpegel je Variante, Absorption je Person und Flächenbilanz; die Abweichung Σ S·α gegen A aus T30 ist erklärt.
- Die Tests laufen.

---

## Arbeitsliste Neuberechnung Gastraum Pärchen

### Ziel und Grundsätze

Die Neuberechnung soll zeigen, ab welcher Gästezahl Gespräche im Gastraum kritisch werden und was Vorhang und Deckenabsorber daran ändern.

- Rechenbasis ist nur noch das DWG-Modell (Zeichnung 251116\_PAR, Raumhöhe 3,20 m). Modell 1 mit angenommenen 3,50 m wird nicht neu gerechnet und steht nur noch im Anhang als Vergleich.
- Neue Ergebnisse kommen in einen eigenen Ordner, z. B. `isimpa/paerchen_dwg_v2/`. Die bisherigen Ergebnisse bleiben unverändert.
- Jede Eingabe bekommt eine Quelle oder die Kennzeichnung „Annahme“.
- Personenzahlen sind Rechenannahmen. Der Bericht trifft keine Aussage darüber, wie viele Gäste tatsächlich oder zulässig in den Raum passen.

### Stand der Umsetzung

Am 18.12.2026 ist alles erledigt, was ohne den Rechner mit dem I-Simpa-Projekt möglich war. Modell, Rechenläufe und Messungen stehen noch aus.

| Arbeitspaket | Stand |
| --- | --- |
| Normprüfung DIN 18041 (Nutzungsart, Zielwerte, Volumenbegriff) | erledigt, siehe „Vorab klären“ |
| Materialdaten mit Quellen (DIN 18041, Anhang G) | erledigt, siehe „Materialdaten“ |
| Auswertemodul `raumakustik_bewertung.py` mit Tests: A/V, Rindel, Absorption je Person, Flächenbilanz, Absorberbedarf, Filz mit Luftspalt | erledigt, liegt in `tools/` |
| Vordimensionierung der Deckenabsorber | erledigt, siehe eigener Abschnitt |
| Geometrie, Materialien im Modell, Stichproben, Rechenläufe A0 bis BM | erledigt am 18.12.2026 unter Linux, siehe `docs/NEUBERECHNUNG_v2.md` |
| Kontrollmessungen | vor Ort; Messpositionen und A0-Vorhersage vorbereitet |
| Restliche Klärungen: Abstand des Vorhangs zum Glas, Deckeneinbauten | erledigt (Nutzer, 18.12.2026): 10 cm, glatt; höchstens 45 m² Decke frei |

### Vorab klären

Die Angaben zu Raum, Möbeln und Norm sind geklärt. Offen sind nur noch der Abstand des Vorhangs zum Glas und die Einbauten an der Decke.

| Punkt | Befund | Folge für Modell und Bericht |
| --- | --- | --- |
| Stühle und Tische | Holz, Stuhlsitze lederartig gepolstert | Möbel als Holz, Sitzflächen als Kunstlederpolster |
| Bänke | Holz mit lederartiger Polsterung, handelsübliche Sitzkissen | Kissen nur auf der Sitzfläche; im Bericht als Annahme ohne Detailmaße |
| Höhen von Tischen und Barhockern | Standardhöhen | Standardmaße ansetzen, als Annahme kennzeichnen |
| Decke und Wände | verputzt | Werte für Putz bleiben |
| Vorhang | Filz, ca. 1 cm dick, ca. 4 × 2 m (8 m²) | eigener α-Satz für 1 cm Filz |
| DIN 18041, Nutzungsart | Speiseräume gehören zu B3. Bei mehreren Nutzungen gilt die höhere Empfehlung (4.3.2); die Theke als ständiger Arbeitsplatz entspricht B4 (vgl. Ausgabebereiche in Kantinen) | Vorschlag: B4 ansetzen, B3 als Untergrenze nennen |
| DIN 18041, Nachweis | A/V in jeder Oktave von 250 bis 2000 Hz, ohne Absorption durch Personen; V ist das Bruttovolumen ohne Abzug der Einbauten (3.16, 4.3.3) | Bei h = 3,20 m: B3 A/V ≥ 0,18, B4 A/V ≥ 0,22 m²/m³ |

- [ ] Vorhang: Abstand zum Glas und Hängung (glatt oder in Falten). Beides bestimmt die Absorption bei tiefen Frequenzen.
- [ ] Decke: Leuchten, Lüftungsauslässe oder andere Einbauten, die Platz für Deckenabsorber kosten.

### Geometrie und Möblierung

Die Bänke sind im Modell etwa zehnmal zu stark gepolstert, und Tische, Stühle und Hocker fehlen ganz. Betroffen sind `modelle/paerchen_gastraum/` und `tools/isimpa_dwg.py`.

- [ ] Bänke: Länge gegen den Plan prüfen (Eingang 4,54 m, Bühne 5,15 m, Buddies 4,59 m, zusammen 14,28 m). Korpus und Lehne als „Holz lackiert“, Kunstlederkissen nur auf der Sitzfläche. Bei 0,40–0,50 m Sitztiefe sind das ca. 5,7–7,1 m² statt bisher 71,5 m².
- [ ] Flächen, die an Wand oder Boden anliegen, aus dem Modell entfernen. Kein Teilchen erreicht sie, sie verfälschen aber die Flächenbilanz.
- [ ] Möbel aus Plan 251115\_PAR\_03\_GR\_BA\_001 ergänzen: nach Zählung im Plan ca. 10 Bistrotische, 12 Stühle oder Sessel und 17 Barhocker (vor Ort prüfen). Vereinfacht modellieren: Tischplatte als dünne Scheibe, Stuhl als Quader für Sitz und Lehne, Hocker als Sitzscheibe. Tische und Stühle aus Holz, Stuhlsitze mit Kunstlederpolster, Höhen als Standardmaße (Annahme). Material der Barhocker vor Ort prüfen, sonst wie Stühle ansetzen.
- [ ] Podest (0,40 m) als Sitzbereich modellieren, so wie es heute genutzt wird. Die Einzelquelle „Bühne“ dient nur noch dem Ausblick, mit Quellhöhe 1,50 m über dem Podest (z = 1,90 m).
- [ ] Vorhang als Maßnahme anlegen, nicht als Ist-Zustand: Filz, ca. 1 cm dick, 4 × 2 m (8 m²) vor dem größten Glasfeld.
- [ ] Volumen einheitlich ausweisen: brutto (Grundfläche × 3,20 m), netto ohne Einbauten und netto je Belegung ohne Personen. Sabine, d\_min und Rindel rechnen mit dem simulierten Luftvolumen. A/V nach DIN 18041 bezieht sich dagegen auf das Bruttovolumen ohne Abzug der Einbauten (Norm 3.16), hier 201,6 m³.
- [ ] Flächenbilanz als Tabelle exportieren: je Material Fläche S, α je Oktavband und S · α.

Abnahme: Kissenfläche höchstens ca. 7 m², Flächenbilanz passt zur Zeichnung, Draufsicht mit Möbeln als Abbildung.

### Materialdaten

Für Holzbänke, Kissen und Möbel braucht `materials.json` neue Einträge, und jeder Wert eine Literaturquelle.

- [ ] Neue Materialien anlegen: „Polster Kunstleder“ für Bankkissen und Stuhlsitze, „Möbel Holz“ (Werte wie Holz lackiert) und „Filz 1 cm“ für den Vorhang, passend zu seinem Abstand vom Glas. Alle α-Sätze aus Literatur oder Herstellerdaten. Ein dichter Kunstlederbezug absorbiert bei mittleren und hohen Frequenzen in der Regel deutlich weniger als ein Stoffpolster.
- [ ] „Sitzbank gepolstert“ nicht mehr verwenden; der Wert gilt für Stoffpolster. „Filzvorhang vor Glas“ nur behalten, wenn seine Quelle zu 1 cm Filz passt.
- [ ] Zu jedem α-Wert die Quelle eintragen (Werk, Tabelle, Seite).
- [ ] Streugrade je Material und Band tabellieren. Die Anhebung bei Putz auf 0,10–0,30 sollte die Möblierung abbilden. Da die Möbel jetzt im Modell sind, wird sie sonst doppelt gezählt: Variante mit Tabellenwert rechnen.
- [ ] Glas: Grundwerte bleiben (0,35 / 0,25 / 0,18 / 0,12 / 0,07 / 0,04). Dazu eine Variante mit Tabellenwerten für große, schwere Scheiben, z. B. 0,18 / 0,06 / 0,04 / 0,03 / 0,02 / 0,02 (Quelle prüfen und angeben).
- [ ] Personen: Das Quadermodell bleibt. Wie viel ein Gast im Modell tatsächlich absorbiert, wird in der Auswertung aus T30 zurückgerechnet.

Vorgeschlagene Werte: α je Oktave, bei Objekten und Personen A in m² je Stück.

| Material | 125 Hz | 250 Hz | 500 Hz | 1 kHz | 2 kHz | 4 kHz | Quelle |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Putz, Decke und Wände (bisheriger Wert bleibt) | 0,02 | 0,02 | 0,03 | 0,04 | 0,05 | 0,05 | Bericht; DIN 18041 G.1 Z. 3 und 4 bestätigen die Größe |
| Holz: Bänke, Tische, Stühle, Theke | 0,04 | 0,04 | 0,05 | 0,06 | 0,06 | 0,06 | DIN 18041 G.1 Z. 20 |
| Parkett, aufgeklebt | 0,04 | 0,04 | 0,05 | 0,06 | 0,06 | 0,06 | DIN 18041 G.1 Z. 11 |
| Glas, Variante Isolierverglasung | 0,28 | 0,20 | 0,11 | 0,06 | 0,03 | 0,02 | DIN 18041 G.1 Z. 10 |
| Kunstlederpolster je Sitzplatz (A in m²) | 0,05 | 0,15 | 0,20 | 0,10 | 0,03 | 0,03 | DIN 18041 G.2 Z. 3, Polsterstuhl mit Kunstleder |
| Kunstlederkissen als Fläche 0,6 × 0,45 m (α) | 0,19 | 0,56 | 0,74 | 0,37 | 0,11 | 0,11 | aus der Zeile darüber, eher Obergrenze |
| Filz 1 cm, glatt, 10 cm vor dem Glas (α) | 0,06–0,11 | 0,18–0,32 | 0,44–0,64 | 0,64–0,85 | 0,51–0,68 | 0,62–0,77 | eigene Rechnung (Miki), Strömungswiderstand 20–50 kPa·s/m² |
| Deckenabsorber, Glaswolle 15 mm, 200 mm abgehängt | 0,40 | 0,85 | 1,00 | 0,90 | 1,00 | 1,00 | DIN 18041 G.1 Z. 37 |
| Deckenabsorber, Mineralplatte 15 mm, 200 mm abgehängt | 0,50 | 0,65 | 0,70 | 0,85 | 1,00 | 1,00 | DIN 18041 G.1 Z. 32 |
| Person, Gruppe, typischer Mindestwert (A in m²) | 0,05 | 0,10 | 0,20 | 0,35 | 0,50 | 0,65 | DIN 18041 G.2 Z. 5 |
| Person stehend, typischer Höchstwert (A in m²) | 0,12 | 0,45 | 0,80 | 1,20 | 1,30 | 1,40 | DIN 18041 Tabelle A.1 Z. 1 |

- Polster: Angesetzt sind ca. 24 Bankplätze (je 0,6 m Bank) und 12 Stühle. Das ergibt bei 1 kHz rund 3,6 m² statt nominell 28,6 m² im bisherigen Modell und bei 500 Hz rund 7 statt 21 m². Der Wert stammt von einem ganzen Polsterstuhl und ist für ein Sitzkissen eher zu hoch.
- Filz: Der Rechenwert gilt für einen schallharten Hintergrund. Das Glas absorbiert bei 125 und 250 Hz zusätzlich. Erfahrungsgemäß liegt ein solcher Rechenwert unter Hallraum-Messwerten; Herstellerdaten haben Vorrang. Mit 5 cm Spalt sinken die Werte bis 500 Hz deutlich, mit 20 cm steigen sie.
- Personen: Das bisherige Modell ergibt bei 1 kHz 0,37–0,48 m² je Gast und liegt damit am unteren Rand der Normwerte.

### Rechenparameter prüfen

Zwei Stichproben vor der Hauptrechnung zeigen, ob 10 ms Zeitschritt und 250 000 Teilchen genügen. Ein Zeitschritt entspricht heute 20 % des 50-ms-Fensters von C50 und D50.

- [ ] Zeitschritt: 6 Quellen × alle 24 Empfänger, leer und mit einer Belegung, je mit 10 ms und 1 ms (oder 2 ms). T30, EDT, C50, C80 und D50 vergleichen.
- [ ] Teilchenzahl: dieselbe Stichprobe mit 250 000 und 1 Mio. Teilchen je Band.
- [ ] Empfängergröße (Radius oder Volumen) dokumentieren.
- [ ] Alle Läufe einer Variante auf demselben System rechnen, Linux oder Windows.

Abnahme (Vorschlag, etwa die halbe Unterschiedsschwelle nach ISO 3382-1): Weichen D50 um höchstens 2 Prozentpunkte, C50 und C80 um höchstens 0,5 dB und T30 um höchstens 0,02 s ab, bleiben 10 ms und 250 000 Teilchen. Sonst läuft die Hauptrechnung mit den feineren Werten.

### Szenarien und Rechenläufe

Kern ist der möblierte leere Raum (Lauf A0). Die Maßnahmen sind Varianten davon, die Belegung wird als Reihe von Personenzahlen gerechnet.

| Lauf | Zustand | Quellen × Empfänger | Zweck |
| --- | --- | --- | --- |
| A0 | möbliert, leer, ohne Maßnahme | 50 × 24 | Basis: Vergleich mit Messung, A/V, akustische Kapazität |
| A1 | A0 + Filzvorhang 4 × 2 m | 50 × 24 | Wirkung des Vorhangs |
| A2 | A0 + Deckenabsorber 30 m² (Produktdaten) | 50 × 24 | Wirkung der Decke, auch bei 125 und 250 Hz |
| A2+ | A0 + Deckenabsorber, größere Fläche, soweit die Decke es zulässt | 10 × 24 | Fläche, mit der das A/V-Ziel erreicht wird |
| A3 | A0 + Decke + Vorhang | 50 × 24 | Kombination |
| A0g | A0 mit Glasvariante | 10 × 24 | Einfluss des Glaswerts |
| B | A0 mit 10, 20, 30, 40 und 50 Personen | 10 × 24 | Absorption je Person, T30 über der Personenzahl |
| BM | A3 mit 20 und 40 Personen | 10 × 24 | Wirkung der Maßnahmen bei Belegung |

- Personen zuerst auf Sitzplätze setzen (Bänke, Stühle, Hocker), dann stehend verteilen. Die Verteilung je Personenzahl dokumentieren und als Rechenannahme kennzeichnen.
- Für die Reihen genügt T30 im Raummittel, deshalb reichen 10 statt 50 Quellen. Das spart etwa vier Fünftel der Rechenzeit.
- Für die Deckenabsorber ein konkretes Produkt wählen: α je Oktave für die tatsächliche Montageart und Abhängehöhe.

### Auswertung

Die Auswertung beantwortet die Beschwerde direkt: Grundpegel und akustische Kapazität über der Personenzahl, dazu A/V nach DIN 18041. Betroffen sind `tools/isimpa_mehrquellen.py` und `tools/isimpa_einzelquelle_iso.py`.

Grundpegel nach Rindel, mit N Personen, Gruppengröße g = 3,5 und äquivalenter Absorptionsfläche A in m²:

```latex
L_{N,A} = 93 + 20 \lg\frac{N}{g\,A}, \qquad A = 0{,}16\,\frac{V}{T_m} + N\,A_p
```

Akustische Kapazität, aufgelöst für 71 dB(A), die Grenze für ausreichende Verständigung (T\_m = Mittel aus 500 und 1000 Hz im möblierten, leeren Raum):

```latex
N_{max} \approx \frac{V}{20\,T_m}
```

- [ ] Nachhallzeit: T30 und EDT je Oktave von 125 bis 4000 Hz, Mittelwert und 10–90-%-Spanne, auch für T30. Dazu T\_m.
- [ ] A/V je Oktave von 250 bis 2000 Hz im möblierten Raum ohne Personen, bezogen auf 201,6 m³. Nach DIN 18041, Tabelle 3, gilt für h = 3,20 m: B3 ≥ 0,18 und B4 ≥ 0,22 m²/m³, also A ≥ ca. 37 bzw. 45 m² je Oktave. Das bisherige DWG-Modell erreicht ca. 20 m² bei 250 Hz bis 28 m² bei 2000 Hz (A/V 0,10–0,14), und das noch mit zu viel Polster. Der Vorhang bringt etwa 1,4 m² bei 250 Hz und 4,6 m² bei 1 kHz.
- [ ] Akustische Kapazität für A0 bis A3 tabellieren.
- [ ] Grundpegel als Kurve über N = 0 bis 60, je Maßnahme, mit Linie bei 71 dB(A). Für A\_p den Wert aus der B-Reihe nehmen statt pauschal 0,35 m².
- [ ] Absorption je Person: ΔA / N aus der B-Reihe (A nach Sabine aus T30) und mit Literaturwerten vergleichen.
- [ ] Flächenbilanz Σ S · α gegen A aus T30 je Oktave. Weicht sie um mehr als ca. 20 % ab, die Ursache erklären.
- [ ] C50, C80 und D50 nur noch mit Fenster ab Eintreffen des Direktschalls (ISO 3382-1). Die Regel für diesen Zeitpunkt im Skript festlegen und dokumentieren: Schwelle und Vorgehen ohne Sichtverbindung. Karten mit Fenster ab Impuls neu rechnen oder weglassen.
- [ ] Zusätzlich Paare im Gesprächsabstand von 0,8–1,5 m auswerten, getrennt gekennzeichnet, weil sie unter d\_min liegen.
- [ ] Wirkung der Maßnahmen an den Unterschiedsschwellen aus ISO 3382-1, Anhang A messen (Werte im Normtext prüfen).
- [ ] Den relativen Pegel („bezogen auf 1 m im leeren Raum“) im Skript nachvollziehen und definieren, oder durch absolute Pegel aus dem Rindel-Modell ersetzen.
- [ ] Streichen: die Bemerkung zu D50 bei 125 Hz. Die Einzelquelle „hinterer Flügel“ wandert in den Anhang.

### Vordimensionierung Deckenabsorber

Nach erster Abschätzung erreichen rund 20 m² Deckenabsorber die Empfehlung B3 und rund 30 m² die Empfehlung B4. Der Grundpegel sinkt damit nach Rindel um etwa 3 bis 5 dB; der Vorhang allein bringt etwa 1 dB.

| Variante | T bei 250 Hz (s) | T\_m 500/1000 Hz (s) | Kleinstes A/V 250–2000 Hz (1/m) | Kapazität nach Rindel (Personen) | Pegelminderung bei 20 / 40 Personen (dB) |
| --- | --- | --- | --- | --- | --- |
| Ist (DWG-Modell) | 1,54 | 1,25 | 0,10 | ca. 8 | – |
| Vorhang 4 × 2 m | 1,41 | 1,03 | 0,11 | ca. 9 | 1,3 / 1,1 |
| Decke 20 m² | 0,84 | 0,72 | 0,18 (B3) | ca. 13 | 3,9 / 3,3 |
| Decke 30 m² | 0,69 | 0,59 | 0,22 (B4) | ca. 16 | 5,4 / 4,6 |
| Decke 28 m² + Vorhang | 0,69 | 0,55 | 0,22 (B4) | ca. 17 | 5,9 / 5,1 |
| Decke 45 m² + Vorhang | 0,52 | 0,43 | 0,29 | ca. 22 | 7,8 / 6,8 |

- Grundlage: T30 des bisherigen DWG-Modells im leeren Raum, nach Sabine ergänzt um Absorber nach DIN 18041 G.1 Z. 37 (Glaswolle 15 mm, 200 mm abgehängt) anstelle von Putz. Der Vorhang ist mit den bisherigen Modellwerten gerechnet.
- Das Band 250 Hz bestimmt die Fläche. Eine Mineralplatte (G.1 Z. 32) braucht etwa 30 % mehr: 26 m² für B3, 39 m² für B4. Mit Deckensegeln 2,4 × 1,2 m (G.2 Z. 16) sind es ca. 8 Segel für B3 und 11 für B4. Absorber mit Tieftonteil (G.1 Z. 36) brauchen weniger Fläche.
- Die Flächen sind Mindestwerte: Das bisherige Modell setzt die Polster zu hoch an, der echte Raum absorbiert vermutlich weniger.
- Die Rindel-Werte gelten für den möblierten leeren Raum mit 3,5 Personen je Sprecher. 20 und 40 Personen sind Rechenbeispiele, keine Aussage zur Belegung. Auch mit 45 m² und Vorhang bleibt der Grundpegel bei 40 Personen über der Grenze von 71 dB(A) (ca. 76 statt 82 dB(A)).

### Kontrollmessungen

Zwei Messungen sichern die Rechnung ab: die Nachhallzeit im leeren Raum und der Pegel im laufenden Betrieb.

- [ ] Nachhallzeit nach DIN EN ISO 3382-2 im möblierten, leeren Raum, solange der Vorhang noch nicht hängt. Messpositionen als Teilmenge des Simulationsrasters wählen. Möblierung und den Zustand von Fenstern und Türen dokumentieren.
- [ ] Je Oktave mit Lauf A0 vergleichen. Weicht T30 um mehr als ca. 10 % ab, die unsicheren Eingaben (Glas, Kissen, Putz) anpassen, A0 wiederholen und die Kalibrierung im Bericht offenlegen.
- [ ] Pegel im Betrieb: L\_Aeq in 15-Minuten-Intervallen über einen Abend, je Intervall die Personenzahl grob zählen. Damit lässt sich die Rindel-Kurve prüfen.
- [ ] Ergebnis für das Personal einordnen: Die ASR A3.7 gilt für Arbeitsbereiche unter 80 dB(A). Darüber greift die Lärm- und Vibrations-Arbeitsschutzverordnung mit ihrem unteren Auslösewert von 80 dB(A) als Tagespegel über 8 Stunden. Im Bericht als Hinweis an den Arbeitgeber formulieren, nicht als Befund.

### Bericht neu aufbauen

Der Bericht beginnt mit einer Seite für den Betreiber und folgt danach einer Frage: Ab wie vielen Gästen wird es zu laut, und was hilft?

1. Ergebnis für den Betreiber: eine Seite in Alltagssprache mit Befund, Wirkung von Vorhang und Akustikdecke und den nächsten Schritten.
2. Anlass und Aufgabe: die Beschwerde bei mittlerer bis voller Besetzung, die Ortsbegehung mit Datum und die Abgrenzung (Nachbarschaft und verstärkte Musik sind nicht Gegenstand).
3. Grundlagen: DIN 18041 Gruppe B mit begründeter Nutzungsart (B4 wegen der Theke als ständigem Arbeitsplatz, B3 als Untergrenze; Orientierungswerte, keine Anforderungen), ASR A3.7, DIN EN ISO 3382-1 und -2, Modell nach Rindel.
4. Rechenmodell: DWG-Geometrie, Möblierung, Materialien mit Quellen, Flächenbilanz, Rechenparameter samt Stichprobe. Sitzkissen und Möbelhöhen nur als handelsübliche Standardausführung (Annahme), ohne Detailmaße.
5. Ist-Zustand: Nachhallzeit-Spektrum mit der Spitze bei 250 Hz, A/V gegen B3, Kapazität und Grundpegel über der Personenzahl.
6. Maßnahmen: Vorhang, Deckenabsorber, Kombination. Je Maßnahme der Gewinn an Kapazität und die Wirkung bei 125 und 250 Hz, dazu ein Hinweis zum Brandschutz.
7. Kontrollmessung und Kalibrierung.
8. Modellgrenzen und Unsicherheit.
9. Anhang: Modell 1 als Vergleich, Einzelquelle und hinterer Flügel, Spektren, Berechnungsdokumentation.

- [ ] Pflichtangaben ergänzen: Auftraggeber, Verfasser, Datum, Version, Unterschrift oder Prüfvermerk.
- [ ] Grundlagen in „Normen und Regelwerke“ und „Modell- und Berechnungsdokumentation“ trennen. Dateipfade gehören nur in den zweiten Teil.
- [ ] Interne Bezeichner in Abbildungen ersetzen, etwa „R1 bar\_hocker“ in Abb. 7 (Hinweis aus der Gemini-Prüfung, noch nicht gesehen).
- [ ] In der Zusammenfassung Bandbreiten statt Werten mit zwei Nachkommastellen.
- [ ] Begriffe bereinigen: T20 definieren oder entfernen, Ts streichen, Formelzeichen für C- und D-Werte nur in der Bedeutung nach ISO.

### Reihenfolge

Klärungen und Stichproben kommen vor der Hauptrechnung, weil sie Modell und Rechenparameter festlegen. Die Messung der Nachhallzeit kommt vor den Maßnahmenläufen, damit diese auf dem kalibrierten Modell aufbauen.

1. Restliche Punkte klären: Abstand des Vorhangs zum Glas, Einbauten an der Decke.
2. Geometrie und Materialien anpassen, Flächenbilanz prüfen.
3. Stichproben zu Zeitschritt und Teilchenzahl.
4. Lauf A0 rechnen.
5. Nachhallzeit messen, bei Bedarf kalibrieren und A0 wiederholen.
6. B-Reihe und Maßnahmenläufe A1 bis A3 rechnen.
7. Auswertung.
8. Pegel im Betrieb messen (parallel zu den Schritten 6 und 7 möglich).
9. Bericht schreiben.
