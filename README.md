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
