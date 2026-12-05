# Rope Sim – Verlet-Seil

Python-Referenzimplementierung eines realistischen Seils (Verlet-Integration + Abstands-Constraints), konzipiert als Vorlage für ein Scratch-Projekt.

## Simulation ausführen

```bash
pip install matplotlib numpy
python3 rope_sim.py   # erzeugt seil.gif (240 Frames, schwingender Anker)
```

## Parameter (in rope_sim.py)

| Parameter | Wert | Bedeutung |
|---|---|---|
| N_PUNKTE | 30 | Seilpunkte |
| SEGMENT_LAENGE | 14 | Ruhelänge eines Segments |
| SCHWERKRAFT | 0.35 | pro Frame |
| DAEMPFUNG | 0.985 | Trägheitserhalt |
| ITERATIONEN | 8 | Constraint-Durchgänge pro Frame |

## 🎮 Scratch-Projekt (rope.sb3)

**`rope.sb3`** ist die fertige Scratch-Umsetzung – direkt auf [scratch.mit.edu](https://scratch.mit.edu) über *Datei → Von deinem Computer laden* öffnen.

- **Steuerung:** Grüne Fahne → das Seil hängt an der Maus und lässt sich schwingen
- **Physik (identisch zu rope_sim.py):** 30 Punkte in den Listen `X`, `Y`, `alte X`, `alte Y`, Schwerkraft −0,35/Frame, Dämpfung 0,985, 10 Constraint-Iterationen
- **Angepasst für Scratch:** y-Achse invertiert (Scratch: +y = oben), Segmentlänge 14, Anker = Punkt 1 folgt der Maus

### Selbst generieren

```bash
python3 gen_sb3.py   # erzeugt rope.sb3 aus dem Block-Generator
```

Der Generator baut `project.json` (Scratch-Block-Graph) programmatisch – nützlich als Vorlage, um weitere Scratch-Projekte per Skript zu erzeugen.
