# AkustikSim

Raumakustik-Simulation quaderförmiger Räume mit [misuka](https://pypi.org/project/misuka/)
(differenzierbarer akustischer Path-Tracer der TU Berlin, basiert auf Mitsuba 3).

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

- `abklingkurven.png` – ETC und Schroeder-Abklingkurven aller Bänder
- `ergebnisse.json` – alle Kennwerte
- `etc.csv` – Energie-Zeit-Kurve (Spalten: Zeit, je Frequenz eine Spalte)

Optionen:

- `--spp 262144` – weniger Strahlen: schneller, aber verrauschter (Standard: 1 048 576 je Frequenz)
- `--variant cuda_ad_acoustic` – auf NVIDIA-GPU rechnen; ohne Angabe wird automatisch
  CUDA → LLVM (CPU) → scalar probiert

## Eigenen Raum anlegen

Eine der Dateien in `rooms/` kopieren und anpassen:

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
Holzpaneel, Polsterbestuhlung, Absorber. Eigene Materialien dort ergänzen oder direkt inline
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
- **Möbel/Personen** sind nicht modelliert. Ihr Effekt lässt sich näherungsweise über höhere
  Streugrade und Absorptionsgrade der Boden-/Wandmaterialien abbilden.
- Erscheint eine **WARNUNG**, dass die Abklingkurve nicht vollständig erfasst wurde,
  `max_time` erhöhen.
- Geometrische Akustik ist unterhalb der Schroeder-Frequenz (bei kleinen Räumen ca. 100–200 Hz)
  nur eingeschränkt gültig, da Raummoden nicht abgebildet werden.

## Lizenz von misuka

misuka steht unter der PolyForm-Noncommercial-Lizenz 1.0.0 – private und akademische Nutzung
ist erlaubt, kommerzielle Nutzung nur nach Absprache mit den Autoren.
