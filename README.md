# Rope Sim – Verlet-Physik-Spielplatz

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

## 🎮 Scratch-Projekt (Rope Physik.sb3)

**`Rope Physik.sb3`** ist die fertige Scratch-Umsetzung – direkt auf [scratch.mit.edu](https://scratch.mit.edu) über *Datei → Von deinem Computer laden* öffnen.

- **Steuerung:** Grüne Fahne → Seil hängt oben in der Mitte (0, 180), Box, Ball und Person fallen auf den Boden
- **Objekte (alle greifbar – Maustaste in 60 px Reichweite drücken, ziehen, loslassen):**
  - ⚪ **Seil** (gold): 20 Punkte, hängt am Anker und schwingt
  - 🟫 **Box** (braun): 4 Ecken + Diagonalen-Versteifung – kippt und dreht sich physikalisch korrekt
  - 🔴 **Ball** (rot): springt mit Restitution 0,4 auf dem Boden und **rollt** – wirf ihn weg und er dreht auf dem Boden entlang (Rollbedingung v = ω·r, mit sichtbarer Speiche); Wurfdrall bleibt in der Luft erhalten
  - 🟦 **Person** (blau): klotzige Ragdoll-Figur aus 11 Gelenken – zusammenziehen, schleudern, fallen lassen
- **Doppelklick = am Seil festmachen/lösen:** Doppelklick (< 0,35 s zwischen den Klicks) auf ein Objekt in der Nähe des Seils verbindet den nächsten Seilpunkt fest damit (graue Verbindungslinie) – so kann die Person an der Hand am Seil hängen oder die Box am Seil baumeln. Erneuter Doppelklick auf dieselbe Verbindung löst sie.
- **Objekte reagieren aufeinander:** Person und Ball können auf der Box liegen, Punkte werden aus dem Ball-Kreis hinausgedrängt und von den Box-Kanten weggeschoben, das Seil legt sich über Objekte (Anti-Tunneling: maximale Fallgeschwindigkeit, Kanten-Marge)
- **Physik (identisch zu rope_sim.py):** 37 Punkte in den Listen `X`, `Y`, `alte X`, `alte Y`, generische Constraint-Tabelle (`CA`/`CB`/`CR` = Punkt a, Punkt b, Ruhelänge), Schwerkraft −0,35/Frame, Dämpfung 0,985, 10 Constraint-Iterationen, Bodenkollision mit Reibung
- **Angepasst für Scratch:** y-Achse invertiert (Scratch: +y = oben), Punkt 1 (Seilanker) ist fest oben in der Mitte verankert, gegriffener Punkt folgt der Maus, Variable `Ziehen` = 1 beim Ziehen, `klebB` ≠ 0 = ein Objekt ist am Seil festgemacht (beide als Monitor sichtbar)

### Selbst generieren

```bash
python3 gen_sb3.py   # erzeugt Rope Physik.sb3 aus dem Block-Generator
```

Der Generator baut `project.json` (Scratch-Block-Graph) programmatisch – nützlich als Vorlage, um weitere Scratch-Projekte per Skript zu erzeugen.

### ⚠️ Wichtig: „Ohne Bildschirmaktualisierung"

Die komplette Physik steckt im Custom-Block `Physik` mit **„Ohne Bildschirmaktualisierung ausführen"** (Warp). Ohne dieses Detail führt Scratch im Normalmodus jede `wiederhole`-Iteration nur **1× pro Frame** aus – ein Physik-Schritt würde ~12 s brauchen und der Stift würde Halbzustände zeichnen (wildes Linien-Chaos). Das ist der häufigste Grund, warum Verlet-Seile in Scratch „komische Linien" malen.
