# AkustikSim – Bedienungsanleitung

AkustikSim berechnet, wie ein Raum klingt: wie lange Schall nachhallt, wie klar Musik
und wie verständlich Sprache ist. Sie beschreiben den Raum (Form, Materialien,
Möblierung, Position von Schallquelle und Zuhörern) in einer Textdatei, starten die
Simulation und erhalten Tabellen und Diagramme.

Grundlage ist [misuka](https://pypi.org/project/misuka/), ein akustischer Strahlenverfolger
(Path-Tracer) der TU Berlin. Er schickt pro Frequenz bis zu einer Million Schallstrahlen
durch den Raum und verfolgt jede Reflexion an Wänden, Decke, Boden und Möbeln.

---

## Inhalt

1. [Installation](#1-installation)
2. [Schnellstart](#2-schnellstart)
3. [Die Raumdatei im Überblick](#3-die-raumdatei-im-überblick)
4. [Quaderförmige Räume](#4-quaderförmige-räume)
5. [Räume mit beliebigem Grundriss](#5-räume-mit-beliebigem-grundriss)
6. [Quelle und Empfänger](#6-quelle-und-empfänger)
7. [Materialien](#7-materialien)
8. [Szenarien: Varianten vergleichen](#8-szenarien-varianten-vergleichen)
9. [Simulationseinstellungen](#9-simulationseinstellungen)
10. [Simulation starten (Kommandozeile)](#10-simulation-starten-kommandozeile)
11. [Ergebnisse lesen](#11-ergebnisse-lesen)
12. [Grundriss aus einem PDF übernehmen](#12-grundriss-aus-einem-pdf-übernehmen)
13. [Grenzen der Simulation](#13-grenzen-der-simulation)
14. [Fehlermeldungen und Lösungen](#14-fehlermeldungen-und-lösungen)
15. [Lizenz](#15-lizenz)

---

## 1. Installation

**Voraussetzungen**

| Was | Wozu | Pflicht? |
|---|---|---|
| Python ≥ 3.9 | Ausführung | ja |
| LLVM ≥ 15 (z. B. `sudo apt install llvm`, macOS: `brew install llvm`) | schnelle Berechnung auf allen CPU-Kernen | dringend empfohlen |
| NVIDIA-Grafikkarte mit Treiber ≥ 535 | Berechnung auf der GPU | optional |

Ohne LLVM und ohne GPU läuft misuka nur im langsamen Einzelkern-Modus (`scalar_acoustic`).

**Einrichten** (einmalig, im Projektordner):

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements.txt
```

Unter Windows heißt der Pfad `.venv\Scripts\python` statt `.venv/bin/python`.

**Test:**

```bash
.venv/bin/python simulate.py rooms/beispiel_buero.json --spp 65536
```

Nach wenigen Sekunden erscheint eine Tabelle mit Nachhallzeiten. Die erste Zeile
`misuka-Variante : llvm_ad_acoustic` bestätigt, dass die schnelle CPU-Variante aktiv ist.

---

## 2. Schnellstart

1. Eine Beispieldatei aus `rooms/` kopieren, z. B.
   `rooms/beispiel_buero.json` → `rooms/mein_raum.json`.
2. In der Kopie `name`, Raummaße, Materialien und Positionen anpassen.
3. Simulation starten:

   ```bash
   .venv/bin/python simulate.py rooms/mein_raum.json
   ```

4. Ergebnisse ansehen in `results/mein_raum/`, zuerst `grundriss.png` (stimmt das
   Modell?), dann `nachhallzeit.png`.

Mitgelieferte Beispiele:

| Datei | Raum |
|---|---|
| `rooms/beispiel_buero.json` | Büro 6 × 8 × 3 m mit Akustikdecke |
| `rooms/klassenzimmer_unbehandelt.json` | Klassenzimmer 9 × 7 × 3,2 m ohne Akustikmaßnahmen |
| `rooms/paerchen_gastraum.json` | Gastraum mit freiem Grundriss, Theke, Bänken, Bühne; Szenarien leer/besetzt |

---

## 3. Die Raumdatei im Überblick

Die Raumdatei ist eine JSON-Datei mit folgenden Abschnitten:

```jsonc
{
  "name": "mein_raum",            // Name des Ergebnisordners
  "room": { ... },                // Geometrie und Oberflächen  -> Kapitel 4 / 5
  "source": { ... },              // Schallquelle               -> Kapitel 6
  "receivers": [ ... ],           // Hörpositionen              -> Kapitel 6
  "scenarios": { ... },           // Varianten (optional)       -> Kapitel 8
  "simulation": { ... },          // Rechenparameter            -> Kapitel 9
  "materials_file": "materials.json"  // optional, Standard: materials.json
}
```

**Regeln für JSON:**
- Dezimaltrennzeichen ist der **Punkt** (`3.5`, nicht `3,5`).
- Texte stehen in doppelten Anführungszeichen.
- Nach dem letzten Eintrag einer Liste oder eines Objekts **kein Komma**.
- Kommentare (`// ...`) sind in JSON nicht erlaubt. Sie stehen in dieser Anleitung nur
  zur Erklärung. Schlüssel, die mit `_` beginnen (z. B. `"_info"`), werden ignoriert und
  eignen sich für Notizen.

**Koordinaten:** Alle Längen in Metern. `x` und `y` liegen in der Grundrissebene,
`z` ist die Höhe über dem Fußboden.

---

## 4. Quaderförmige Räume

Für rechteckige Räume genügen die drei Maße und ein Material je Fläche:

```json
"room": {
  "dimensions": [6.0, 8.0, 3.0],
  "surfaces": {
    "floor":   "holz_parkett",
    "ceiling": "akustikdecke",
    "x0": "putz",
    "x1": "fenster_glas",
    "y0": "putz",
    "y1": "gipskarton"
  }
}
```

- `dimensions`: Länge (x), Breite (y), Höhe (z).
- Der Ursprung (0, 0, 0) liegt in einer Bodenecke.
- `x0` / `x1` sind die Wände bei x = 0 bzw. x = Länge, `y0` / `y1` die Wände bei
  y = 0 bzw. y = Breite.
- Alle sechs Flächen müssen angegeben werden.

---

## 5. Räume mit beliebigem Grundriss

Für Räume mit schrägen Wänden, Nischen oder Möblierung verwenden Sie den Typ
`"grundriss"`. Der Grundriss ist ein Polygon, das senkrecht bis zur Raumhöhe hochgezogen
wird. Einbauten (Theke, Bänke, Regale, Podeste) werden ebenso als Blöcke hochgezogen.

```json
"room": {
  "type": "grundriss",
  "height": 3.5,
  "footprint": [[0, 0], [10, 0], [10, 6], [4, 8], [0, 6]],
  "materials": {
    "boden":  "holz_parkett",
    "decke":  "putz",
    "waende": "putz"
  },
  "wall_rules": [
    {"name": "fassade", "material": "fenster_glas",
     "near_line": [[0, 0], [10, 0]], "tolerance": 0.10}
  ],
  "obstacles": [
    {"name": "theke", "height": 1.10, "material": "holz_lackiert",
     "footprint": [[3, 2], [6, 2], [6, 2.8], [3, 2.8]]},
    {"name": "bank", "height": 0.45, "material": "sitzbank_gepolstert",
     "footprint": [[0.05, 1], [0.55, 1], [0.55, 4], [0.05, 4]]}
  ]
}
```

### `footprint`: die Raumkontur

- Liste der Eckpunkte `[x, y]` in Metern, der Reihe nach um den Raum herum.
- Umlaufrichtung ist egal, der erste Punkt wird **nicht** am Ende wiederholt.
- Die Kontur darf sich nicht selbst schneiden. Innenhöfe/Stützen (Löcher) werden nicht
  unterstützt. Stützen lassen sich als Einbau mit Raumhöhe modellieren.
- Rundungen durch mehrere kurze Kanten annähern.

### `materials`: Standardmaterialien

| Schlüssel | Fläche |
|---|---|
| `boden` | gesamter Fußboden |
| `decke` | gesamte Decke (flach, auf Höhe `height`) |
| `waende` | alle Wände, für die keine `wall_rules` greift |

### `wall_rules`: einzelnen Wänden ein anderes Material geben

Jede Regel beschreibt eine Linie durch zwei Punkte (`near_line`). Alle Wandkanten, deren
beide Endpunkte höchstens `tolerance` Meter (Standard 0,1 m) von dieser Linie entfernt
liegen, bekommen das Material der Regel. Die Linie gilt als unendlich verlängert. Die
erste passende Regel gewinnt.

Beispiel: Fensterfront entlang y = 0 und eine Akustikwand entlang x = 10:

```json
"wall_rules": [
  {"name": "fassade",  "material": "fenster_glas", "near_line": [[0, 0], [10, 0]]},
  {"name": "rueckwand", "material": "absorber_5cm", "near_line": [[10, 0], [10, 6]]}
]
```

Der `name` wird in Szenarien zum Überschreiben des Materials verwendet (Kapitel 8).

### `obstacles`: Einbauten und Möbel

| Feld | Bedeutung |
|---|---|
| `name` | Bezeichnung |
| `footprint` | Grundfläche des Blocks, Eckpunkte wie oben |
| `height` | Höhe der Oberkante über dem Boden in m |
| `z0` | optional: Höhe der Unterkante in m (Standard 0). Für schwebende Teile wie Deckensegel oder Unterzüge; mit `height` = Raumhöhe schließt das Teil an die Decke an. |
| `material` | Material aller Seiten und der Oberseite |
| `group` | optional: Gruppenname. Mehrere Teile mit derselben Gruppe lassen sich in Szenarien gemeinsam ändern. Ohne Angabe gilt `name`. |

Hinweise:
- Einbauten müssen innerhalb der Raumkontur liegen. An Wänden ca. 1 cm Abstand lassen.
- Einbauten sollten sich nicht überlappen. Zusammengesetzte Formen als ein Polygon angeben.
- Berücksichtigen Sie große, massive Elemente (Theken, Bänke, Regale, Podeste, Raumteiler).
  Einzelne Stühle und Tische können entfallen.

---

## 6. Quelle und Empfänger

```json
"source": {"name": "buehne", "position": [9.7, 3.2, 1.7], "radius": 0.1},
"receivers": [
  {"name": "bar",     "position": [4.7, 3.1, 1.2]},
  {"name": "fenster", "position": [6.9, 1.2, 1.6]}
]
```

- **Quelle:** kugelförmiger, in alle Richtungen gleich abstrahlender Lautsprecher.
  `radius` (Standard 0,1 m) ist die Größe der Kugel. Kleiner ist genauer, größer verringert
  das Rauschen.
- **Schalldruckpegel:** Mit `"power_level_db"` in der Quelle (Schallleistungspegel in dB,
  eine Zahl für alle Frequenzen oder eine Liste mit einem Wert je Frequenz, unbewertet) gibt
  das Programm je Empfänger den Schalldruckpegel je Frequenz und den A-bewerteten
  Summenpegel aus.
- **Empfänger:** ungerichtete Mikrofone (Kugelcharakteristik). Beliebig viele, jeder mit
  eigenem `name`. Jeder Empfänger kostet eine eigene Rechnung.
- Statt `receivers` darf auch ein einzelner `"receiver": {"position": [...]}` stehen.
- Typische Höhen: sitzend 1,2 m, stehend 1,6 m, Sprecher 1,5–1,7 m (auf Podest plus
  Podesthöhe).
- Quelle und Empfänger müssen im Raum und **nicht** in einem Einbau liegen. Sonst bricht das
  Programm mit einer Meldung ab.
- Halten Sie mindestens 1 m Abstand zwischen Quelle und Empfänger und 0,5 m zu Wänden ein,
  sonst dominiert der Direktschall die Kennwerte.

Die Nachhallzeit ist im Raum weitgehend ortsunabhängig. C80 und D50 hängen dagegen
stark von der Position ab. Wählen Sie Empfänger an den Stellen, die Sie interessieren
(Sitzplätze, Arbeitsplätze, hintere Reihen).

---

## 7. Materialien

Jede Fläche hat zwei Eigenschaften je Oktavband (125, 250, 500, 1000, 2000, 4000 Hz):

- **Absorptionsgrad α** (0–1): Anteil der Schallenergie, der bei einer Reflexion
  verschluckt wird. 0 = schallhart (Beton), 1 = vollständig absorbierend.
- **Streugrad s** (0–1): Anteil, der diffus (in alle Richtungen) statt spiegelnd reflektiert
  wird. Glatte Flächen ≈ 0,05, strukturierte Flächen, Regale, Polster 0,3–0,7.

### Mitgelieferte Materialien (`materials.json`)

| Name | Beschreibung |
|---|---|
| `beton` | Sichtbeton, glatt |
| `putz` | Putz auf Mauerwerk |
| `gipskarton` | Gipskartonwand (schwingt bei tiefen Frequenzen) |
| `fenster_glas` | Fensterglas |
| `holz_parkett` | Parkett/Dielen |
| `teppich` | Teppichboden |
| `akustikdecke` | abgehängte Akustikdecke (Mineralfaser) |
| `vorhang_schwer` | schwerer, gefalteter Vorhang |
| `holzpaneel` | Holzverkleidung mit Hohlraum |
| `polsterbestuhlung` | gepolsterte Stuhlreihen |
| `absorber_5cm` | poröser Absorber 5 cm |
| `holz_lackiert` | massives, lackiertes Holz (Theken, Möbel) |
| `sitzbank_gepolstert` | gepolsterte Sitzbank |
| `publikum_stehend` | grobe Näherung für stehende Personen (~1 Person/m²) |

Die Werte sind typische Tabellenwerte. Für belastbare Planungen ersetzen Sie sie durch
Herstellerangaben (Prüfzeugnis nach DIN EN ISO 354).

### Eigene Materialien

**In `materials.json` ergänzen** (dann in allen Räumen verwendbar):

```json
"mein_absorber": {"absorption": [0.30, 0.60, 0.90, 0.90, 0.85, 0.80],
                  "scattering": [0.10, 0.20, 0.30, 0.40, 0.50, 0.50]}
```

**Oder direkt in der Raumdatei** statt eines Namens:

```json
"decke": {"name": "deckensegel",
          "absorption": [0.25, 0.55, 0.85, 0.95, 0.95, 0.90],
          "scattering": [0.10, 0.15, 0.20, 0.25, 0.30, 0.35]}
```

Immer genau sechs Werte (für die sechs Oktavbänder) angeben. Werte für andere Frequenzen
werden interpoliert. Unterhalb 125 Hz und oberhalb 4 kHz gelten die Randwerte. Eine eigene
Bandliste ist mit `"bands": [...]` im Material möglich.

---

## 8. Szenarien: Varianten vergleichen

Mit Szenarien rechnen Sie denselben Raum mit unterschiedlichen Materialien in einem Lauf,
z. B. leer gegen besetzt oder vor gegen nach einer Akustikmaßnahme:

```json
"scenarios": {
  "leer":         {},
  "besetzt":      {"boden": "publikum_stehend"},
  "akustikdecke": {"decke": "akustikdecke"},
  "decke_und_bank": {"decke": "akustikdecke", "bank": "polsterbestuhlung"}
}
```

Jeder Eintrag ordnet einem **Flächennamen** ein anderes Material zu. Gültige Flächennamen:

| Raumtyp | Flächennamen |
|---|---|
| Quader | `floor`, `ceiling`, `x0`, `x1`, `y0`, `y1` |
| Grundriss | `boden`, `decke`, `waende`, Namen aus `wall_rules`, `group`/`name` der Einbauten |

Ein leeres Objekt `{}` bedeutet „wie in `room` angegeben“. Ohne `scenarios` wird ein
Szenario `standard` gerechnet. Einzelne Szenarien lassen sich mit `--scenario` auswählen
(Kapitel 10).

Teilflächen (z. B. nur 20 m² Deckensegel statt der ganzen Decke) lassen sich nicht
getrennt modellieren, denn Decke und Boden haben je ein Material, und Einbauten stehen
immer auf dem Boden. Berechnen Sie stattdessen einen Mischwert für die ganze Decke
und legen Sie ihn als eigenes Material an:
α_misch = (A_segel · α_segel + A_rest · α_putz) / A_decke, für jedes Oktavband.
Bei Wänden geht es genauer: Eine Wand mit Absorbern bekommt über `wall_rules` ihr
eigenes Material.

---

## 9. Simulationseinstellungen

```json
"simulation": {
  "frequencies": [125, 250, 500, 1000, 2000, 4000],
  "spp": 1048576,
  "max_time": "auto",
  "sampling_rate": 10000,
  "speed_of_sound": 343.0,
  "max_energy_loss": 80,
  "air_absorption": true,
  "specular_lobe_width": 0.001,
  "max_depth": -1
}
```

| Parameter | Bedeutung | Standard |
|---|---|---|
| `frequencies` | berechnete Frequenzen in Hz | die Oktavbänder aus `materials.json` |
| `spp` | Strahlen je Frequenz und Empfänger. Mehr = genauer und langsamer. Bei kaum streuenden Flächen und großem Abstand r zur Quelle mindestens 10⁶ · (r / 1 m)² wählen, sonst rauscht der Direktschall. | 1 048 576 |
| `max_time` | simulierte Dauer in s. `"auto"` = 2,5 × Sabine-Nachhallzeit (0,5–10 s) | `"auto"` |
| `sampling_rate` | Zeitauflösung der Energie-Zeit-Kurve (Abschnitte pro Sekunde) | 10 000 |
| `speed_of_sound` | Schallgeschwindigkeit in m/s (343 bei 20 °C) | 343 |
| `max_energy_loss` | Strahlen, die mehr als so viele dB verloren haben, werden beendet | 80 |
| `air_absorption` | Luftdämpfung nach ISO 9613-1. Wichtig in großen Räumen und bei hohen Frequenzen. | `true` |
| `temperature_c` | Lufttemperatur in °C für die Luftdämpfung | 20 |
| `relative_humidity_pct` | relative Luftfeuchte in % für die Luftdämpfung | 50 |
| `specular_lobe_width` | Breite der spiegelnden Reflexion. Klein = ideal spiegelnd. | 0,001 |
| `max_depth` | maximale Anzahl Reflexionen (−1 = unbegrenzt, 1 = nur Direktschall) | −1 |

**Richtwerte für `spp`:**

| Zweck | `spp` |
|---|---|
| schneller Test, Modell prüfen | 65 536 |
| Varianten vergleichen | 262 144 |
| Endergebnis | 1 048 576 |

Rechenzeit auf einem aktuellen Mehrkern-Prozessor (LLVM): Büro 144 m³ mit 1 048 576
Strahlen ca. 30 s je Empfänger. Gastraum 212 m³ mit 262 144 Strahlen ca. 50 s je
Empfänger und Szenario. Die Zeit wächst etwa linear mit `spp`, Anzahl der Empfänger,
Anzahl der Szenarien und Nachhallzeit.

---

## 10. Simulation starten (Kommandozeile)

```bash
.venv/bin/python simulate.py <raumdatei.json> [Optionen]
```

| Option | Wirkung |
|---|---|
| `--spp N` | Strahlenzahl für diesen Lauf (überschreibt die Datei) |
| `--scenario NAME` | nur dieses Szenario rechnen. Mehrfach angeben für mehrere. |
| `--variant NAME` | Rechenwerk wählen: `llvm_ad_acoustic` (CPU), `cuda_ad_acoustic` (NVIDIA-GPU), `scalar_acoustic` (langsam, ohne LLVM). Ohne Angabe: GPU → CPU → scalar. |
| `--out ORDNER` | anderer Ergebnisordner (Standard `results/`) |

Beispiele:

Erst schnell das Modell prüfen:

```bash
.venv/bin/python simulate.py rooms/paerchen_gastraum.json --spp 65536 --scenario leer
```

Dann nur zwei Szenarien genau rechnen:

```bash
.venv/bin/python simulate.py rooms/paerchen_gastraum.json --scenario leer --scenario akustikdecke
```

Während der Rechnung erscheint für jedes Szenario und jeden Empfänger eine Tabelle, am
Ende eine Zeile mit dem Mittelwert von T30 über alle Empfänger.

---

## 11. Ergebnisse lesen

### Dateien in `results/<name>/`

| Datei | Inhalt |
|---|---|
| `grundriss.png` | Draufsicht des Modells: Kontur, Einbauten mit Höhe und Material, Quelle (Stern), Empfänger (Dreiecke). **Immer zuerst prüfen.** |
| `nachhallzeit.png` | T30 je Frequenz für jedes Szenario (Linie = Mittel, Band = Spanne der Empfänger), gestrichelt die Eyring-Formel |
| `<szenario>/abklingkurven_<empfänger>.png` | oben die Energie-Zeit-Kurve, unten die Abklingkurven je Frequenz |
| `<szenario>/etc_<empfänger>.csv` | Energie-Zeit-Kurve als Tabelle (Zeit in s, eine Spalte je Frequenz), z. B. für Excel |
| `<szenario>/geometrie/*.obj` | das erzeugte 3D-Modell, mit jedem 3D-Programm (z. B. Blender) ansehbar |
| `ergebnisse.json` | alle Kennwerte maschinenlesbar |

Ein neuer Lauf überschreibt die Dateien. Den Ordner vorher umbenennen, wenn Sie alte
Ergebnisse behalten wollen.

### Kennwerte

| Kennwert | Bedeutung | Orientierung |
|---|---|---|
| **T30** | Nachhallzeit: Zeit, in der der Schall um 60 dB abklingt (aus dem Abfall −5 … −35 dB hochgerechnet). Wichtigster Wert. | Büro/Klassenzimmer 0,5–0,7 s, Restaurant/Bar 0,6–0,9 s, Konzertsaal 1,6–2,2 s |
| **T20** | wie T30, aus −5 … −25 dB. Robuster bei wenig Strahlen. | nahe T30 |
| **EDT** | Frühe Abklingzeit (0 … −10 dB). Entspricht dem subjektiv empfundenen Nachhall. | |
| **Sabine / Eyring** | Nachhallzeit aus Formeln (Volumen und Absorptionsfläche), ohne Raumform | Vergleichswert |
| **C80** | Klarheit für Musik: Energie der ersten 80 ms gegen den Rest, in dB | −2 … +4 dB üblich, höher = klarer |
| **D50** | Deutlichkeit für Sprache: Anteil der Energie in den ersten 50 ms | > 50 % gut verständlich |

Die Orientierungswerte sind grobe Anhaltspunkte. Verbindliche Anforderungen (z. B.
DIN 18041 für Unterrichts- und Gasträume) gelten je nach Nutzung und Raumvolumen.

### Simulation und Formel weichen voneinander ab?

Sabine und Eyring setzen voraus, dass sich der Schall gleichmäßig im Raum verteilt.
Das stimmt nur, wenn die Absorption gleichmäßig verteilt ist und viele Flächen streuen.
Liegt die Absorption vor allem an Decke oder Boden und sind die Wände glatt, läuft der
Schall waagerecht zwischen den Wänden hin und her. Die Simulation zeigt dann zu Recht
längere Nachhallzeiten als die Formel. Die Simulation ist in diesem Fall das
zuverlässigere Ergebnis.

### Warnung „Abklingkurve nicht vollständig erfasst“

Die simulierte Dauer reichte nicht, um den Abfall auf −35 dB sicher zu erfassen. T30 ist
dann zu niedrig. Abhilfe: in der Raumdatei `"max_time"` auf einen festen, größeren Wert
setzen (z. B. 2 × die angezeigte T30).

---

## 12. Grundriss aus einem PDF übernehmen

`tools/grundriss_aus_pdf.py` erzeugt eine Raumdatei aus einem **Vektor-PDF** (PDF-Export
aus einem CAD-Programm, kein Scan). Das Skript ist auf den Plan
251115_PAR_03_GR_BA_001 („Pärchen“) zugeschnitten:

```bash
.venv/bin/python tools/grundriss_aus_pdf.py Gastraum.pdf rooms/paerchen_gastraum.json
```

So funktioniert es:
1. Alle Linien einer bestimmten Strichstärke und Farbe werden aus dem PDF gelesen.
2. Daraus werden geschlossene Flächen gebildet.
3. Die Raumkontur ist die Vereinigung aller Flächen, die mit der freien Bodenfläche
   verbunden sind (Wandschraffuren ausgenommen).
4. Möbelflächen werden über ihre Nummer Gruppen (Theke, Bänke, …) mit Höhe und Material
   zugeordnet (`GROUPS` am Anfang des Skripts).
5. Umrechnung über den Maßstab (`PT_TO_M`, hier 1:50) in Meter.

**Für einen anderen Plan** müssen Maßstab, Linienfilter, die Nummern der Wand- und
Möbelflächen sowie Quelle/Empfänger angepasst werden. Das erfordert Programmierkenntnisse.
Einfacher ist meist, die Eckpunkte von Kontur und Einbauten aus dem CAD-Programm
abzulesen und direkt in eine Raumdatei einzutragen (Kapitel 5).

**DWG-Dateien** werden nicht direkt gelesen. Exportieren Sie den Grundriss aus dem
CAD-Programm als Vektor-PDF oder lesen Sie die Koordinaten dort ab.

**Wichtig:** Ein Grundriss enthält weder Raumhöhe noch Materialien. Diese Angaben nach dem
Import in der Raumdatei prüfen und korrigieren.

---

## 13. Grenzen der Simulation

- **Tiefe Frequenzen:** Das Verfahren behandelt Schall als Strahlen. Unterhalb der
  Schroeder-Frequenz (in kleinen Räumen ca. 100–200 Hz) prägen Raummoden (stehende
  Wellen) den Klang. Diese werden nicht abgebildet. Werte bei 125 Hz sind daher nur
  eingeschränkt aussagekräftig.
- **Geometrie:** Decken sind flach, Wände senkrecht. Schrägen, Gewölbe und Galerien werden
  nicht abgebildet.
- **Personen:** `publikum_stehend` als Bodenmaterial ist eine grobe Näherung. Die Absorption
  sitzt im Modell auf dem Boden statt im Raum. Dadurch fällt die simulierte T30 im besetzten
  Zustand eher zu lang aus. Die Wahrheit liegt meist zwischen Simulation und Eyring-Formel.
- **Materialwerte** bestimmen das Ergebnis maßgeblich. Mit Tabellenwerten ist eine
  Unsicherheit von ±10–20 % üblich.
- **Kein Hörbeispiel:** Die Software berechnet Energieverläufe, keine Audiodateien.
- **Rauschen:** Die Ergebnisse schwanken bei wiederholten Läufen leicht, bei 262 144 Strahlen
  in halligen Räumen um wenige Hundertstelsekunden in T30, in stark gedämpften Räumen mehr.
  Unterschiede zwischen Varianten von nur wenigen Prozent sind daher nicht aussagekräftig.
  Im Zweifel mit mehr Strahlen wiederholen.

---

## 14. Fehlermeldungen und Lösungen

| Meldung | Ursache | Lösung |
|---|---|---|
| `Unbekanntes Material 'xyz'` | Tippfehler oder Material fehlt in `materials.json` | Namen prüfen. Die Meldung listet alle verfügbaren Materialien. |
| `Material '…': 'absorption' braucht 6 Werte` | falsche Anzahl Werte | genau einen Wert je Oktavband angeben |
| `Quelle/Empfänger […] liegt nicht im Raum` | Position außerhalb der Kontur oder über der Decke | Koordinaten mit `grundriss.png` vergleichen |
| `… liegt in einem Einbau` | Position innerhalb eines Möbels unterhalb seiner Oberkante | Position verschieben oder höher legen |
| `Grundriss-Polygon ist ungültig` | Kontur schneidet sich selbst, Punkte in falscher Reihenfolge | Eckpunkte der Reihe nach um den Raum herum angeben |
| `JSONDecodeError` | Syntaxfehler in der Raumdatei | Komma zu viel/zu wenig, Komma statt Punkt als Dezimaltrenner, Kommentare entfernen |
| `misuka-Variante : scalar_acoustic` und sehr langsam | LLVM nicht gefunden | LLVM ≥ 15 installieren. Ggf. Pfad setzen: `export DRJIT_LIBLLVM_PATH=/pfad/zu/libLLVM.so` |
| Ergebnis offensichtlich falsch (z. B. sehr kurze Nachhallzeit) | Lücke in der Geometrie, Strahlen entweichen | `grundriss.png` und die `.obj`-Dateien prüfen |

---

## 15. Lizenz

misuka steht unter der **PolyForm-Noncommercial-Lizenz 1.0.0**. Private und akademische
Nutzung ist erlaubt. Für kommerzielle Nutzung (z. B. Beratungsleistungen für Kunden) ist
eine Lizenz der Autoren an der TU Berlin nötig (Kontakt siehe
[misuka auf PyPI](https://pypi.org/project/misuka/)).
