"""
Verlet-Seil in Python – exakt die Logik, die man 1:1 in Scratch nachbauen kann.

Entspricht dem Scratch-Aufbau:
- Listen: X, Y, alteX, alteY        (je ein Element pro Seilpunkt)
- Konstanten: SCHWERKRAFT, DAEMPFUNG, SEGMENT_LAENGE, ITERATIONEN
- Pro Frame:
    1) Integration (Trägheit + Schwerkraft)
    2) Constraints mehrmals lösen (Abstand benachbarter Punkte korrigieren)
    3) Anker (Punkt 0) auf Maus-/Fixposition setzen
    4) Zeichnen (Stift) -> hier: matplotlib
"""

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter

# ----------------------------- Konstanten -----------------------------
N_PUNKTE       = 30      # Anzahl Seilpunkte
SEGMENT_LAENGE = 14      # Ruhelänge eines Segments (Pixel)
SCHWERKRAFT    = 0.35    # pro Frame (wie in Scratch)
DAEMPFUNG      = 0.985   # Geschwindigkeitserhalt pro Frame
ITERATIONEN    = 8       # Constraint-Durchgänge pro Frame (wichtig!)
W, H           = 480, 360
BODEN_Y        = H - 30  # Boden-Kollision (optionaler Bonus)

# ----------------------------- Zustand --------------------------------
rng = np.random.default_rng(7)
# Seil startet waagrecht, haengt dann von selbst durch
X     = np.linspace(60, 60 + N_PUNKTE * SEGMENT_LAENGE, N_PUNKTE, dtype=float)
Y     = np.full(N_PUNKTE, 60.0)
alteX = X.copy()
alteY = Y.copy()

# Anker schwingt hin und her (wie die Maus in Scratch)
def maus_pos(frame):
    t = frame / 40
    return 90 + 90 * np.sin(t * 2 * np.pi), 70 + 15 * np.sin(t * 4 * np.pi)

# ----------------------------- Physik ---------------------------------
def integration():
    """Schritt 1: Trägheit + Schwerkraft (Verlet)."""
    global X, Y, alteX, alteY
    vx = (X - alteX) * DAEMPFUNG
    vy = (Y - alteY) * DAEMPFUNG
    alteX, alteY = X.copy(), Y.copy()
    X += vx
    Y += vy + SCHWERKRAFT

def constraints():
    """Schritt 2+3: Abstände korrigieren + Anker setzen (ITERATIONEN-mal)."""
    global X, Y
    for _ in range(ITERATIONEN):
        # Kette vorwärts UND rückwärts -> stabilere Steife
        for i in list(range(N_PUNKTE - 1)) + list(range(N_PUNKTE - 2, 0, -1)):
            j = i + 1
            dx = X[j] - X[i]
            dy = Y[j] - Y[i]
            d  = np.hypot(dx, dy) or 1e-9
            diff = (d - SEGMENT_LAENGE) / d / 2   # halbe Korrektur pro Punkt
            X[i] += dx * diff
            Y[i] += dy * diff
            X[j] -= dx * diff
            Y[j] -= dy * diff
        # Anker: Punkt 0 exakt auf Mausposition (jede Iteration!)
        mx, my = maus_pos(frame_holder[0])
        X[0], Y[0] = mx, my
        # Bonus: Boden
        Y[Y > BODEN_Y] = BODEN_Y

frame_holder = [0]

def schritt(frame):
    """Ein kompletter Frame: Integration -> Constraints."""
    frame_holder[0] = frame
    integration()
    constraints()

# ----------------------------- Rendering ------------------------------
fig, ax = plt.subplots(figsize=(4.8, 3.6), dpi=100)
ax.set_xlim(0, W); ax.set_ylim(H, 0)   # y nach unten wie in Scratch
ax.set_facecolor("#101820"); fig.patch.set_facecolor("#101820")
ax.axhline(BODEN_Y, color="#3a4a5a", lw=2)
ax.set_xticks([]); ax.set_yticks([])
line, = ax.plot([], [], color="#e8c170", lw=3, solid_capstyle="round")
anchor = ax.scatter([], [], s=60, color="#ff5252", zorder=5)

def update(frame):
    schritt(frame)
    line.set_data(X, Y)
    anchor.set_offsets(np.c_[X[0], Y[0]])
    return line, anchor

anim = FuncAnimation(fig, update, frames=240, interval=33, blit=True)
anim.save("seil.gif", writer=PillowWriter(fps=30))
print("Fertig – 240 Frames gerendert.")

# Kleine Physik-Verifikation: Seillänge bleibt konstant?
laenge = np.sum(np.hypot(np.diff(X), np.diff(Y)))
print(f"Seilgesamtlänge am Ende: {laenge:.1f} (Soll: {(N_PUNKTE-1)*SEGMENT_LAENGE:.1f})")
