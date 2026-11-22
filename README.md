# AkustikSim

Raumakustik-Simulation mit [misuka](https://pypi.org/project/misuka/)
(differenzierbarer akustischer Path-Tracer der TU Berlin, basiert auf Mitsuba 3):
Quaderräume und Räume mit beliebigem Grundriss samt Möblierung.

**Ausführliche Anleitung: [docs/BEDIENUNGSANLEITUNG.md](docs/BEDIENUNGSANLEITUNG.md)**

Pro Frequenzband werden berechnet:

| Größe | Bedeutung |
|---|---|
| **ETC** | Energie-Zeit-Kurve am Empfänger (Direktschall + Reflexionen) |
| **EDT, T20, T30** | Nachhallzeiten aus der Schroeder-Rückwärtsintegration |
| **Sabine / Eyring** | statistische Nachhallzeit zum Vergleich |
| **C80** | Klarheitsmaß (Musik), dB |
| **D50** | Deutlichkeit (Sprache), % |

## Installation

Voraussetzung: Python ≥ 3.9. Für die schnelle CPU-Variante (`llvm_ad_acoustic`) muss LLVM ≥ 15
installiert sein (z. B. `sudo apt install llvm`), für die GPU-Variante ein NVIDIA-Treiber ≥ 535.

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements.txt
```

## Simulation starten

```bash
.venv/bin/python simulate.py rooms/beispiel_buero.json
```

Beispielausgabe (6 × 8 × 3 m Büro mit Akustikdecke, ca. 30 s auf der CPU):

```
  f [Hz]    EDT    T20    T30  Sabine  Eyring    C80   D50
----------------------------------------------------------
     125   0.69   0.98   1.08    0.61    0.54    6.7   67%
     500   0.88   1.34   1.55    0.59    0.53    5.2   61%
    1000   0.89   1.38   1.56    0.55    0.48    5.4   63%
   ...
```

Die Ergebnisse landen in `results/<name>/`:

- `grundriss.png` – Draufsicht des Modells mit Quelle und Empfängern (zur Kontrolle)
- `nachhallzeit.png` – T30 je Frequenz (Mittel über die Empfänger) und Eyring, je Szenario
- `<szenario>/abklingkurven_<empfänger>.png` – ETC und Schroeder-Abklingkurven
- `<szenario>/etc_<empfänger>.csv` – Energie-Zeit-Kurve (Spalten: Zeit, je Frequenz eine Spalte)
- `ergebnisse.json` – alle Kennwerte

Optionen:

- `--spp 262144` – weniger Strahlen: schneller, aber verrauschter (Standard: 1 048 576 je Frequenz)
- `--variant cuda_ad_acoustic` – auf NVIDIA-GPU rechnen; ohne Angabe wird automatisch
  CUDA → LLVM (CPU) → scalar probiert

## Räume mit beliebigem Grundriss

Neben Quaderräumen versteht `simulate.py` den Raumtyp `"grundriss"`: ein beliebiges
Polygon (in m), senkrecht auf `height` extrudiert, plus Einbauten (Theke, Bänke, Podest …)
als extrudierte Blöcke mit eigener Höhe und eigenem Material. Mehrere Empfänger und
Szenarien (z. B. leer/besetzt) werden in einem Lauf gerechnet.

```jsonc
"room": {
  "type": "grundriss",
  "height": 3.5,
  "footprint": [[0, 0], [10, 0], [10, 6], [0, 6]],
  "materials": {"boden": "holz_parkett", "decke": "putz", "waende": "putz"},
  "wall_rules": [   // Wandkanten nahe einer Linie bekommen ein eigenes Material
    {"name": "fassade", "material": "fenster_glas", "near_line": [[0, 0], [10, 0]], "tolerance": 0.1}
  ],
  "obstacles": [
    {"name": "theke", "height": 1.1, "material": "holz_lackiert",
     "footprint": [[3, 2], [6, 2], [6, 2.8], [3, 2.8]]}
  ]
},
"receivers": [{"name": "platz_1", "position": [2, 2, 1.2]}, ...],
"scenarios": {"leer": {}, "besetzt": {"boden": "publikum_stehend"}}
```

Szenarien überschreiben Materialien über die Flächennamen (`boden`, `decke`, `waende`,
Namen der `wall_rules`, Gruppennamen der Einbauten).

### Beispiel: Gastraum „Pärchen“ (aus Vektor-PDF importiert)

`rooms/paerchen_gastraum.json` wurde mit `tools/grundriss_aus_pdf.py` aus dem Grundriss
251115_PAR_03_GR_BA_001 (1:50) erzeugt: Die Linien des PDFs werden polygonisiert, die
Raumkontur und die Möblierung daraus abgeleitet (Maßstab über die Bemaßung geprüft).
Das Skript ist auf genau diesen Plan zugeschnitten (Zuordnung der Flächen per Index).

```bash
.venv/bin/python tools/grundriss_aus_pdf.py Gastraum.pdf rooms/paerchen_gastraum.json
```

**Nicht im Plan enthalten und daher angenommen:** Raumhöhe 3,5 m, Materialien
(Dielenboden, Putz an Wänden und Decke, Glasfassade, lackierte Holztheke, gepolsterte Bänke),
Möbelhöhen. Diese Werte direkt in der JSON-Datei anpassen.

## 3D-Modell für CadnaR & Co. (aus der DWG)

`modelle/paerchen_gastraum/` enthält den Gastraum „Pärchen“ als bereinigtes Flächenmodell für
Raumakustik-Software (CadnaR, ODEON, CATT, EASE …), erzeugt aus dem 3D-Modell `251116_PAR.dwg`:

```bash
.venv/bin/python tools/modell_aus_dwg.py 251116_PAR.dwg modelle/paerchen_gastraum
```

| Datei | Inhalt |
|---|---|
| `paerchen_gastraum_3dface.dxf` | geschlossenes 3DFACE-Netz (Meter, Z oben), **ein Layer je Oberfläche** |
| `paerchen_gastraum_cadnar.ifc` | **für CadnaR**: IFC4, ein Bauteil je Layer, ohne Boden/Decke; dazu `*_cadnar_einstellungen.txt` |
| `paerchen_gastraum_ease5.dwg` | **für EASE 5**: DWG (AutoCAD 2000) mit 596 geschlossenen, ebenen 3D-Polylinien statt Dreiecken |
| `paerchen_gastraum_extrusion.dxf` | dasselbe als geschlossene 2D-Polylinien mit Erhebung + Objekthöhe (Raumkontur, Einbauten als Prismen) |
| `paerchen_gastraum.obj` / `.mtl` | zur Sichtkontrolle in jedem 3D-Viewer |
| `paerchen_gastraum_flaechen.csv` | Fläche je Layer, Volumen |
| `*_draufsicht.png`, `*_ansicht_*.png` | Kontrollbilder |

Die DWG speichert Wände, Podest und Tresen als ACIS-Volumenkörper (3DSOLID), die Akustikprogramme
nicht importieren. Das Skript liest sie aus und reduziert sie auf ein Höhenmodell über dem
Grundriss: Der Boden-Körper liefert die Raumkontur, alles Raumhohe wird Wand, Einbauten werden
Blöcke. Kennwerte: 62,8 m² Grundfläche, 3,20 m Raumhöhe, 187,1 m³, 1465 Flächen. Das Netz ist
geschlossen und alle Normalen zeigen in den Raum (das Skript prüft das über das Volumen).

Layer: `BODEN`, `DECKE`, `WAND`, `FASSADE_GLAS`, `OEFFNUNG` (geschlossene Durchgänge nach hinten),
`WAND_BUEHNE` (Wandverkleidung am Podest), `WINDFANG`, `LAMELLEN`, `PODEST_BUEHNE`, `BANK`,
`HOCHBANK`, `FENSTERBANK`, `TRESEN_KORPUS`, `TRESEN_PLATTE`, `RUECKBUFFET`, `ABLAGE`, `REGAL`.
Ursprung: linke Raumecke an der Straßenfassade, x entlang der Fassade, y in den Raum.

**CadnaR** kennt als Raum nur einen Quader (Grundraum); Wände, Einbauten usw. sind Objekte darin
([Raum](https://doku.datakustik.com/CadnaR/en/Eigenschaften_Raumdaten.html)). Der DWG/DXF-Import
macht aus 3DFACEs nur Schirme (senkrechte Vierecke) und flache Quader (waagerechte Vierecke)
([DWG-Import](https://doku.datakustik.com/CadnaR/en/Datei_Import_DWG.html)) – die dreieckigen
Oberseiten von Bänken, Tresen und Podest gingen dabei verloren. Deshalb gibt es
`paerchen_gastraum_cadnar.ifc` für den
[IFC4-Import](https://doku.datakustik.com/CadnaR/en/Datei_Import_IFC4_STEP.html), der beliebige
ebene Flächen als (vertikale) PolyMeshes übernimmt:

1. Grundraum anlegen: **13,42 × 9,98 × 3,20 m** (Länge x, Breite y, Höhe z). Boden und Decke des
   Grundraums sind Boden und Decke des Gastraums; das Modell hat 0,5 m Abstand zu seinen Wänden.
2. *Datei > Import > IFC4 STEP*, Typ-Preset **M** (Standard), *Connect faces* und
   *Create boxes if possible* einschalten, Skalierung 1.
3. Absorption je Bauteil zuweisen: Es gibt ein IFC-Bauteil je Layer (Name = Layer, im Memo als
   `ifc_name`), z. B. `IfcWall` *WAND*, `IfcCurtainWall` *FASSADE_GLAS*, `IfcCovering` *BANK*.
   Boden- und Deckenmaterial im Raum-Dialog setzen.

Hinweise: CadnaR zeigt das Brutto-Volumen des Grundraums an (133,9 m² Grundfläche, 428,6 m³); der Gastraum hat
netto **187,1 m³**. PolyMeshes rechnet CadnaR nur mit dem Teilchenmodell. Möbel sind mangels eigener
IFC-Klasse im Standard-Preset als `IfcCovering` bzw. `IfcSlab` angelegt.

**EASE 5** importiert nur DWG und daraus u. a. 3D-Polylinien und 3D-Flächen, die eben und
überschneidungsfrei sein müssen; Layer werden zu Selection Sets
([AFMG: DWG-Import](https://www.afmg.eu/en/what-do-i-have-consider-when-importing-dwg-models)).
`paerchen_gastraum_ease5.dwg` ist darauf zugeschnitten: jede ebene Fläche ist *ein* lochfreies
Polygon, und die Eckpunkte laufen von der Raumseite aus gesehen im Uhrzeigersinn – so liegt die
akustisch wirksame Seite innen. In EASE: *File > Open*, danach mit der Hole Detection prüfen und
die Materialien je Selection Set zuweisen.

**Vereinfachungen** (für geometrische Akustik üblich):

- Lose Möblierung (Stühle, Hocker, Tische, Fliesen) fehlt – in der Software als Streukörper bzw.
  über Absorption/Streugrad berücksichtigen.
- Einbauten reichen bis zum Boden (z. B. Hochbank, Tresenkorpus bis Unterkante Platte); geneigte
  Sitz- und Lehnenflächen sind waagerecht gestuft.
- Lamellenwände bestehen aus einzelnen Latten (34 Stück, ca. 30 mm breit, 15 mm Fugen); die Fugen
  sind offen. Die Latten über der Bank am Eingang beginnen auf der Rückenlehne (1,12 m).
- Fenster und Türen sind in der DWG nicht modelliert: Die Fassade ist oberhalb der Fensterbank
  durchgehend `FASSADE_GLAS`, der Windfang ein geschlossener Körper.
- Materialien sind nicht zugewiesen – das geschieht in der Akustiksoftware je Layer.

## Bericht Gastraum

[docs/BERICHT_RAUMAKUSTIK_GASTRAUM.md](docs/BERICHT_RAUMAKUSTIK_GASTRAUM.md): Nachhallzeit nach
Sabine/Eyring aus dem DWG-Modell, Vergleich mit DIN 18041, Maßnahmen. Rechentabellen erzeugt
`python3 tools/nachhall_rechnung.py > docs/nachhall_rechnung.md`.

## Eigenen Raum anlegen

Quaderraum: `rooms/beispiel_buero.json` kopieren und anpassen:

```jsonc
{
  "name": "mein_raum",
  "room": {
    "dimensions": [6.0, 8.0, 3.0],          // x = Länge, y = Breite, z = Höhe [m]
    "surfaces": {                           // Ursprung = Bodenecke
      "floor":   "holz_parkett",            // z = 0
      "ceiling": "akustikdecke",            // z = Höhe
      "x0": "putz",  "x1": "fenster_glas",  // Wände bei x = 0 und x = Länge
      "y0": "putz",  "y1": "gipskarton"     // Wände bei y = 0 und y = Breite
    }
  },
  "source":   {"position": [3.0, 6.0, 1.5], "radius": 0.1},
  "receiver": {"position": [2.0, 1.5, 1.2]},
  "simulation": {
    "frequencies": [125, 250, 500, 1000, 2000, 4000],
    "spp": 1048576,          // Strahlen je Frequenz
    "max_time": "auto",      // oder Sekunden, z. B. 2.5
    "sampling_rate": 10000,  // Zeitauflösung der ETC (Bins/s)
    "speed_of_sound": 343.0,
    "max_energy_loss": 80,   // Pfade mit mehr Dämpfung (dB) werden verworfen
    "air_absorption": true   // Luftdämpfung nach ISO 9613-1 (20 °C, 50 % r. F.)
  }
}
```

### Materialien

`materials.json` enthält Richtwerte für Absorptionsgrad α und Streugrad s je Oktavband
(125 Hz – 4 kHz): Beton, Putz, Gipskarton, Glas, Parkett, Teppich, Akustikdecke, Vorhang,
Holzpaneel, Polsterbestuhlung, Absorber, lackiertes Holz, Polsterbank sowie
`publikum_stehend` (grobe Näherung für stehende Gäste als absorbierende Bodenfläche). Eigene Materialien dort ergänzen oder direkt inline
in der Raumdatei angeben:

```json
"x1": {"name": "mein_absorber",
       "absorption": [0.3, 0.6, 0.9, 0.9, 0.85, 0.8],
       "scattering": [0.1, 0.2, 0.3, 0.4, 0.5, 0.5]}
```

Zwischen den Oktavbändern wird linear interpoliert; außerhalb gelten die Randwerte.

## Hinweise zur Interpretation

- **Simulation vs. Sabine:** Sabine/Eyring setzen ein diffuses Schallfeld voraus. Ist die
  Absorption ungleich verteilt (z. B. nur an der Decke) und sind die Wände glatt und parallel,
  liefert die Simulation zu Recht längere Nachhallzeiten (horizontale Flatterechos).
  In einem gleichmäßig absorbierenden, stark streuenden Raum stimmen Simulation und Eyring
  überein (geprüft: T30 = 0,60 s vs. Eyring 0,58 s).
- **Möbel** lassen sich im Raumtyp `grundriss` als Einbauten modellieren. **Personen** nur
  grob über das Bodenmaterial `publikum_stehend`.
- Erscheint eine **WARNUNG**, dass die Abklingkurve nicht vollständig erfasst wurde,
  `max_time` erhöhen.
- Geometrische Akustik ist unterhalb der Schroeder-Frequenz (bei kleinen Räumen ca. 100–200 Hz)
  nur eingeschränkt gültig, da Raummoden nicht abgebildet werden.

## Lizenz von misuka

misuka steht unter der PolyForm-Noncommercial-Lizenz 1.0.0 – private und akademische Nutzung
ist erlaubt, kommerzielle Nutzung nur nach Absprache mit den Autoren.
