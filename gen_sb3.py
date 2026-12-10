"""Erzeugt eine echte Scratch-3-Datei (Rope Physik.sb3):
Verlet-Seil + rotierende Box + springender/rollender Ball + klotzige Ragdoll-Figur
+ Rakete mit Schub + Tuch + Spawn-Menue.

Alle Objekte teilen sich EIN Punktsystem (Listen X/Y/alte X/alte Y) und eine
generische Constraint-Tabelle (Listen CA/CB/CR = Punkt a, Punkt b, Ruhelaenge).
Ziehen/Loslassen funktioniert generisch am naechsten Punkt (60 px Reichweite).
Doppelklick = am Seil festmachen / loesen (mehrere Verbindungen gleichzeitig).

Dynamische Objekte (Spawn-Menue, Tasten 1-6 + Klick):
  1 Ball, 2 Quadrat, 3 Person, 4 Rakete, 5 Tuch, 6 Seil
Rakete: Leertaste = Zuendung an/aus (Schub entlang der Raketenachse, Tank).
Waende links/rechts + Decke: Abprallen (Restitution 0,4).
Kleben: geklebte Objekte kollidieren nicht mehr mit dem Seil.
"""
import json, hashlib, zipfile

# ---------- IDs fuer Variablen & Listen ----------
VIDS = {n: f"var_{n}" for n in ["i", "j", "k", "m", "vx", "vy", "dx", "dy", "d", "diff",
                                "ang", "ca", "cb", "cr", "za", "zb", "len2", "marg", "w",
                                "seilIdx", "nc", "ux", "uy", "ropHit",
                                "treffer", "trefferIdx", "klebIdx", "segIdx",
                                "Werkzeug", "mx", "my", "wf",
                                "Ziehen", "alteZiehen", "greifIndex", "greifDist", "klebB"]}
LIDS = {n: f"list_{n}" for n in ["X", "Y", "alte X", "alte Y",
                                 "CA", "CB", "CR", "ZA", "ZB", "ZC", "ZS",
                                 "GA", "GB", "GI", "GSEG",
                                 "ROPESTART", "PINS", "PINX", "PINY",
                                 "BALLS", "SPOKE", "W", "CIRC", "HEADS", "BOXSEG",
                                 "RN", "RON", "RFUEL",
                                 "WA", "WB", "WS"]}   # Wasser: links/rechts/Oberflaeche

# ---------- Objekt-Layout (Punkt-Indizes) ----------
N_ROPE = 20                       # Punkte 1..20 (Punkt 1 = Anker oben Mitte)
BOX    = [21, 22, 23, 24]         # 4 Ecken
BALL   = 25                       # Ball-Mittelpunkt
PERSON = list(range(26, 37))      # 11 Gelenke (Kopf, Nacken, Huefte, Arme, Beine)
BALL_RIM = 37                     # Ball-Randpunkt ("Speiche") -> macht Rotation sichtbar
N_ALL  = 37
GROUND = -179                     # Buehnenunterkante
CEIL   = 179                      # Buehnenoberkante (Decke)
WALL_L = -239                     # linke Buehnenkante
WALL_R = 239                      # rechte Buehnenkante
BALL_R = 15
HEAD_R = 8

BOX_PTS = [(130, 150), (180, 150), (180, 100), (130, 100)]
BALL_PTS = [(-150, 120), (-150, 105)]   # Mitte + Randpunkt (Speiche zeigt nach oben)
# Kopf, Nacken, Huefte, EllbogenL, HandL, EllbogenR, HandR, KnieL, FussL, KnieR, FussR
PERSON_PTS = [(60, 165), (60, 148), (60, 115), (42, 132), (36, 100),
              (78, 132), (84, 100), (50, 82), (46, 52), (70, 82), (74, 52)]

CONS = []   # (Punkt a, Punkt b, Ruhelaenge)
for i in range(1, N_ROPE):        # Seil: benachbarte Punkte
    CONS.append((i, i + 1, 14))
N_ROPE_CONS = N_ROPE - 1
for a, b in [(0, 1), (1, 2), (2, 3), (3, 0)]:     # Box-Kanten
    CONS.append((BOX[a], BOX[b], 50))
for a, b in [(0, 2), (1, 3)]:                     # Box-Diagonalen (Versteifung)
    CONS.append((BOX[a], BOX[b], 70.7))
# Person: Kopf-Nacken, Nacken-Huefte, Arme, Beine (+ Kopf-Huefte zur Versteifung)
PERSON_CONS = [(0, 1, 17), (1, 2, 33), (1, 3, 24), (3, 4, 33), (1, 5, 24),
               (5, 6, 33), (2, 7, 34), (7, 8, 30), (2, 9, 34), (9, 10, 30),
               (0, 2, 50)]
for a, b, r in PERSON_CONS:
    CONS.append((PERSON[a], PERSON[b], r))
# ACHTUNG: Die Ball-Speiche bekommt KEIN Constraint mehr! Sie wird in der
# Roll-Sektion kinematisch mit dem Zentrum mitgefuehrt (Rotation + Skalierung
# auf exakt BALL_R). Ein Constraint wuerde das Zentrum in einen Selbsterregungs-
# kreis zwingen (diff-Explosion bei d~0 -> W explodiert -> Ball haengt oben).

# Constraint-Indizes der Box-Kanten (fuer Kanten-Kollision): 20..23 (1-basiert)
BOXSEG_INIT = [N_ROPE_CONS + 1, N_ROPE_CONS + 2, N_ROPE_CONS + 3, N_ROPE_CONS + 4]

SEGS = []   # (Punkt a, Punkt b) - gezeichnete Linien
for i in range(1, N_ROPE):
    SEGS.append((i, i + 1))
for a, b in [(0, 1), (1, 2), (2, 3), (3, 0)]:
    SEGS.append((BOX[a], BOX[b]))
for a, b, r in PERSON_CONS[:10]:
    SEGS.append((PERSON[a], PERSON[b]))
SEGS.append((BALL, BALL_RIM))                    # Speiche als ganz normales Segment
N_ROPE_SEG = N_ROPE - 1                       # 19
N_BOX_SEG = 4
N_PERSON_SEG = 10

class B:
    def __init__(self):
        self.d = {}
        self.c = 0
    def add(self, opcode, inputs=None, fields=None, parent=None, top=False, shadow=False):
        self.c += 1
        bid = "b%04d" % self.c
        # WICHTIG: inputs/fields TIEF kopieren! Sonst aliasieren sich Payload-
        # Listen, wenn dasselbe Payload-Objekt an mehrere Bloecke uebergeben
        # wird (z. B. addto("X", p) + addto("Y", p)) - Mutationen treffen dann
        # beide Bloecke und der Dedupe-Pass kann geteilte IDs nie trennen.
        ins = json.loads(json.dumps(inputs)) if inputs else {}
        flds = json.loads(json.dumps(fields)) if fields else {}
        b = {"opcode": opcode, "next": None, "parent": parent,
             "inputs": ins, "fields": flds,
             "shadow": shadow, "topLevel": top}
        if top:
            b["x"], b["y"] = 60, 60
        self.d[bid] = b
        return bid
    # ---- Reporter-Helfer (geben Input-Payloads zurueck) ----
    def e_num(self, bid):                       # Reporter in Zahlen-Slot (Shadow bleibt)
        sh = self.add("math_number", fields={"NUM": ["10", None]}, shadow=True)
        return [3, bid, sh]
    def e_text(self, bid):                      # Reporter in Text-Slot
        sh = self.add("text", fields={"TEXT": ["", None]}, shadow=True)
        return [3, bid, sh]
    def V(self, name):  return [3, [12, name, VIDS[name]], [4, "10"]]
    def L(self, name):  return [3, [13, name, LIDS[name]], [4, "10"]]
    def b_(self, bid):  return [2, bid]              # Boolean-Block als Input
    def eq_(self, a, b): return self.op("operator_equals", a, b)
    def gt_(self, a, b): return self.op("operator_gt", a, b)
    def lt_(self, a, b): return self.op("operator_lt", a, b)
    def and_(self, a, b): return self.add("operator_and", {"OPERAND1": self.b_(a), "OPERAND2": self.b_(b)})
    def mousedown(self): return self.add("sensing_mousedown")
    def key_(self, k):   return self.add("sensing_keypressed", None, {"KEY_OPTION": [k, None]})
    def or_(self, a, b):  return self.add("operator_or", {"OPERAND1": self.b_(a), "OPERAND2": self.b_(b)})
    def not_(self, a):    return self.add("operator_not", {"OPERAND": self.b_(a)})
    def timer(self):     return self.add("sensing_timer")
    def abs_(self, a):   return self.math_("abs", a)
    def N(self, v):     return [1, [4, str(v)]]
    def T(self, v):     return [1, [10, str(v)]]
    def _wrap(self, v):
        """Rohe Block-IDs in Zahlen-Slots als [3, id, shadow] verpacken."""
        return self.e_num(v) if isinstance(v, str) else v
    def op(self, opcode, a=None, b=None, fields=None):
        ins = {}
        if opcode in ("operator_equals", "operator_gt", "operator_lt"):
            first, second = "OPERAND1", "OPERAND2"
        elif opcode == "operator_mathop":
            first, second = "NUM", None          # operator_mathop hat nur EINEN Input: NUM
        else:
            first, second = "NUM1", "NUM2"
        if a is not None: ins[first] = self._wrap(a)
        if b is not None: ins[second] = self._wrap(b)
        return self.add(opcode, ins, fields or {})
    def add_(self, a, b): return self.op("operator_add", a, b)
    def sub_(self, a, b): return self.op("operator_subtract", a, b)
    def mul_(self, a, b): return self.op("operator_multiply", a, b)
    def div_(self, a, b): return self.op("operator_divide", a, b)
    def math_(self, name, a): return self.op("operator_mathop", a, fields={"OPERATOR": [name, None]})
    def sqrt_(self, a):   return self.math_("sqrt", a)
    def cos_(self, a):    return self.math_("cos", a)
    def sin_(self, a):    return self.math_("sin", a)
    def item(self, name, idx): return self.add("data_itemoflist", {"INDEX": self._wrap(idx)}, {"LIST": [name, LIDS[name]]})
    def mouse(self, axis):     return self.add("sensing_mousex" if axis == "x" else "sensing_mousey")

Bk = B()

# ---------- Ketten-Builder ----------
def chain(parent):
    """Returns list-appender that links blocks; returns first block id."""
    state = {"first": None, "cur": None}
    def append(opcode, inputs=None, fields=None):
        bid = Bk.add(opcode, inputs, fields, parent=state["cur"] or parent)
        if state["cur"] is None:
            state["first"] = bid
            if parent is not None:               # Hauptkette direkt an den Hat haengen
                Bk.d[parent]["next"] = bid
        else:
            Bk.d[state["cur"]]["next"] = bid
        state["cur"] = bid
        return bid
    return append, state

def substack_of(parent, steps):
    """Baut einen SUBSTACK (steps = list of (opcode, inputs, fields)), gibt [2, firstId] zurueck."""
    append, st = chain(parent)
    for op, ins, f in steps:
        append(op, ins, f)
    return [2, st["first"]]

def setv(name, value_payload):
    return ("data_setvariableto", {"VALUE": value_payload}, {"VARIABLE": [name, VIDS[name]]})

def addto(name, value_payload):
    return ("data_addtolist", {"ITEM": value_payload}, {"LIST": [name, LIDS[name]]})

def repl(name, idx, value_payload):
    return ("data_replaceitemoflist", {"INDEX": idx, "ITEM": value_payload}, {"LIST": [name, LIDS[name]]})

def dele(name, idx):
    return ("data_deleteoflist", {"INDEX": idx}, {"LIST": [name, LIDS[name]]})

def incr(name):
    return ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": [name, VIDS[name]]})

# ============================================================
# HAUPTSKRIPT: Fahne -> Setup -> Physics-Loop
# ============================================================
flag = Bk.add("event_whenflagclicked", top=True)
s, _ = chain(flag)
s("pen_clear")
for name in LIDS:
    s("data_deletealloflist", None, {"LIST": [name, LIDS[name]]})
s(*setv("i", Bk.N(0)))
s(*setv("Ziehen", Bk.N(0)))
s(*setv("alteZiehen", Bk.N(0)))
s(*setv("greifIndex", Bk.N(0)))
s(*setv("greifDist", Bk.N(60)))
s(*setv("seilIdx", Bk.N(0)))
s(*setv("klebB", Bk.N(0)))
s(*setv("klebIdx", Bk.N(0)))
s(*setv("segIdx", Bk.N(0)))
s(*setv("treffer", Bk.N(0)))
s(*setv("trefferIdx", Bk.N(0)))
s(*setv("Werkzeug", Bk.T("")))
s("sensing_resettimer")        # Doppelklick-Erkennung startet sauber

# --- Punkte anlegen ---
# Seil: vertikal haengend unter dem Anker (0, 180) -> Ruheposition, kein Pendelschwung
s("control_repeat", {"TIMES": Bk.N(N_ROPE), "SUBSTACK": substack_of(None, [
    addto("X", Bk.N(0)),
    addto("Y", Bk.e_num(Bk.sub_(Bk.N(180), Bk.mul_(Bk.V("i"), Bk.N(14))))),
    addto("alte X", Bk.N(0)),
    addto("alte Y", Bk.e_num(Bk.sub_(Bk.N(180), Bk.mul_(Bk.V("i"), Bk.N(14))))),
    incr("i"),
])})
for x, y in BOX_PTS + BALL_PTS + PERSON_PTS:
    s(*addto("X", Bk.N(x)))
    s(*addto("Y", Bk.N(y)))
    s(*addto("alte X", Bk.N(x)))
    s(*addto("alte Y", Bk.N(y)))

# --- Constraint-Tabelle anlegen ---
s(*setv("i", Bk.N(1)))
s("control_repeat", {"TIMES": Bk.N(N_ROPE_CONS), "SUBSTACK": substack_of(None, [
    addto("CA", Bk.V("i")),
    addto("CB", Bk.e_num(Bk.add_(Bk.V("i"), Bk.N(1)))),
    addto("CR", Bk.N(14)),
    incr("i"),
])})
for a, b, r in CONS[N_ROPE_CONS:]:
    s(*addto("CA", Bk.N(a)))
    s(*addto("CB", Bk.N(b)))
    s(*addto("CR", Bk.N(r)))

# --- Zeichnen-Segmente anlegen (ZA/ZB) + Farben (ZC) + Staerken (ZS) ---
s(*setv("i", Bk.N(1)))
s("control_repeat", {"TIMES": Bk.N(N_ROPE_SEG), "SUBSTACK": substack_of(None, [
    addto("ZA", Bk.V("i")),
    addto("ZB", Bk.e_num(Bk.add_(Bk.V("i"), Bk.N(1)))),
    incr("i"),
])})
for a, b in SEGS[N_ROPE_SEG:]:
    s(*addto("ZA", Bk.N(a)))
    s(*addto("ZB", Bk.N(b)))
# Farben/Staerken: 19x Seil gold, 4x Box braun, 10x Person blau, 1x Speiche rosa
s(*setv("i", Bk.N(1)))
s("control_repeat", {"TIMES": Bk.N(N_ROPE_SEG), "SUBSTACK": substack_of(None, [
    addto("ZC", Bk.T("#e8c170")), addto("ZS", Bk.N(4)), incr("i")])})
s(*setv("i", Bk.N(1)))
s("control_repeat", {"TIMES": Bk.N(N_BOX_SEG), "SUBSTACK": substack_of(None, [
    addto("ZC", Bk.T("#b5651d")), addto("ZS", Bk.N(6)), incr("i")])})
s(*setv("i", Bk.N(1)))
s("control_repeat", {"TIMES": Bk.N(N_PERSON_SEG), "SUBSTACK": substack_of(None, [
    addto("ZC", Bk.T("#4a90d9")), addto("ZS", Bk.N(5)), incr("i")])})
s(*addto("ZC", Bk.T("#ff8888")))
s(*addto("ZS", Bk.N(3)))

# --- generische Registries ---
for c in BOXSEG_INIT:
    s(*addto("BOXSEG", Bk.N(c)))
s(*addto("BALLS", Bk.N(BALL)))
s(*addto("SPOKE", Bk.N(BALL_RIM)))
s(*addto("W", Bk.N(0)))
s(*addto("CIRC", Bk.N(BALL)))
s(*addto("HEADS", Bk.N(PERSON[0])))
s(*addto("ROPESTART", Bk.N(1)))
s(*addto("PINS", Bk.N(1)))
s(*addto("PINX", Bk.N(0)))
s(*addto("PINY", Bk.N(180)))
# GA/GB/GI/GSEG, RN/RON/RFUEL bleiben leer

# ============================================================
# Custom-Block "Physik" (warp = ohne Bildschirmaktualisierung)
# Im Scratch-Normalmodus laeuft "wiederhole" nur 1x pro Frame! Nur ein warp-Block
# macht alle Iterationen atomar in einem Frame.
# ============================================================
PROC_CODE = "Physik"
proto = Bk.add("procedures_prototype", shadow=True)
Bk.d[proto]["mutation"] = {"tagName": "mutation", "children": [], "proccode": PROC_CODE,
                           "argumentids": "[]", "argumentnames": "[]",
                           "argumentdefaults": "[]", "warp": "true"}
proc_def = Bk.add("procedures_definition", {"custom_block": [1, proto]}, top=True)
Bk.d[proto]["parent"] = proc_def
physik, _ = chain(proc_def)

# 1) Ziehen = Maustaste gehalten?
physik("control_if_else",
       {"CONDITION": [2, Bk.mousedown()],
        "SUBSTACK": substack_of(None, [setv("Ziehen", Bk.N(1))]),
        "SUBSTACK2": substack_of(None, [setv("Ziehen", Bk.N(0))])}, None)

# 2) Spawn-Werkzeug waehlen (Tasten 1-6)
for key, name in [("1", "Ball"), ("2", "Quadrat"), ("3", "Person"),
                  ("4", "Rakete"), ("5", "Tuch"), ("6", "Seil"), ("7", "Wasser")]:
    physik("control_if",
           {"CONDITION": [2, Bk.key_(key)],
            "SUBSTACK": substack_of(None, [setv("Werkzeug", Bk.T(name))])}, None)

# 3) Raketen-Zuendung: Leertaste an/aus (nur wenn Tank > 0)
physik("control_if_else",
       {"CONDITION": [2, Bk.key_("space")],
        "SUBSTACK": substack_of(None, [
            setv("j", Bk.T("1")),
            ("control_repeat",
             {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["RON", LIDS["RON"]]})),
              "SUBSTACK": substack_of(None, [
                  ("control_if",
                   {"CONDITION": [2, Bk.and_(Bk.eq_(Bk.item("RON", Bk.V("j")), Bk.N(0)),
                                             Bk.gt_(Bk.item("RFUEL", Bk.V("j")), Bk.N(0)))],
                    "SUBSTACK": substack_of(None, [repl("RON", Bk.V("j"), Bk.N(1))])}, None),
                  incr("j"),
              ])}, None),
        ]),
        "SUBSTACK2": substack_of(None, [
            setv("j", Bk.T("1")),
            ("control_repeat",
             {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["RON", LIDS["RON"]]})),
              "SUBSTACK": substack_of(None, [repl("RON", Bk.V("j"), Bk.N(0)), incr("j")])}, None),
        ])}, None)

# ---- Spawn-Blaecke (Werkzeug + Mausposition) ----
def _clamp_spawn_x_steps():
    """mx auf +/-230 begrenzen (Seilanker/Tuch nicht ausserhalb spawnen)."""
    return [
        setv("mx", Bk.e_num(Bk.mouse("x"))),
        setv("my", Bk.e_num(Bk.mouse("y"))),
        ("control_if", {"CONDITION": [2, Bk.gt_(Bk.V("mx"), Bk.N(230))],
                        "SUBSTACK": substack_of(None, [setv("mx", Bk.N(230))])}, None),
        ("control_if", {"CONDITION": [2, Bk.lt_(Bk.V("mx"), Bk.N(-230))],
                        "SUBSTACK": substack_of(None, [setv("mx", Bk.N(-230))])}, None),
    ]

def _point_add_steps(xp, yp):
    return [addto("X", xp), addto("Y", yp), addto("alte X", xp), addto("alte Y", yp)]

def spawn_ball_steps():
    return _point_add_steps(Bk.V("mx"), Bk.V("my")) + [
        setv("nc", Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]}))),
    ] + _point_add_steps(Bk.V("mx"), Bk.e_num(Bk.add_(Bk.V("my"), Bk.N(15)))) + [
        # kein Constraint Mitte<->Speiche mehr: die Roll-Sektion fuehrt die
        # Speiche kinematisch mit (Rotation + Skalierung auf BALL_R)
        addto("ZA", Bk.V("nc")),
        addto("ZB", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(1)))),
        addto("ZC", Bk.T("#ff8888")), addto("ZS", Bk.N(3)),
        addto("BALLS", Bk.V("nc")),
        addto("SPOKE", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(1)))),
        addto("W", Bk.N(0)),
        addto("CIRC", Bk.V("nc")),
    ]

def spawn_box_steps():
    st = []
    for dx_, dy_ in [(-25, 25), (25, 25), (25, -25), (-25, -25)]:
        st += _point_add_steps(Bk.e_num(Bk.add_(Bk.V("mx"), Bk.N(dx_))),
                               Bk.e_num(Bk.add_(Bk.V("my"), Bk.N(dy_))))
    st += [setv("nc", Bk.e_num(Bk.sub_(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]}), Bk.N(3))))]
    for a, b in [(0, 1), (1, 2), (2, 3), (3, 0)]:
        st += [addto("CA", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(a)))),
               addto("CB", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(b)))),
               addto("CR", Bk.N(50))]
    for a, b in [(0, 2), (1, 3)]:
        st += [addto("CA", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(a)))),
               addto("CB", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(b)))),
               addto("CR", Bk.N(70.7))]
    for a, b in [(0, 1), (1, 2), (2, 3), (3, 0)]:
        st += [addto("ZA", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(a)))),
               addto("ZB", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(b)))),
               addto("ZC", Bk.T("#b5651d")), addto("ZS", Bk.N(6))]
    for off in range(4):
        st += [addto("BOXSEG", Bk.e_num(Bk.sub_(Bk.add("data_lengthoflist", None, {"LIST": ["CA", LIDS["CA"]]}), Bk.N(5 - off))))]
    return st

def spawn_person_steps():
    st = []
    for px, py in PERSON_PTS:
        st += _point_add_steps(Bk.e_num(Bk.add_(Bk.V("mx"), Bk.N(px - 60))),
                               Bk.e_num(Bk.add_(Bk.V("my"), Bk.N(py - 165))))
    st += [setv("nc", Bk.e_num(Bk.sub_(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]}), Bk.N(10))))]
    for a, b, r in PERSON_CONS:
        st += [addto("CA", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(a)))),
               addto("CB", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(b)))),
               addto("CR", Bk.N(r))]
    for a, b, r in PERSON_CONS[:10]:
        st += [addto("ZA", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(a)))),
               addto("ZB", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(b)))),
               addto("ZC", Bk.T("#4a90d9")), addto("ZS", Bk.N(5))]
    st += [addto("HEADS", Bk.V("nc"))]
    return st

def spawn_rocket_steps():
    st = _point_add_steps(Bk.V("mx"), Bk.e_num(Bk.add_(Bk.V("my"), Bk.N(20))))     # Nase
    st += _point_add_steps(Bk.e_num(Bk.sub_(Bk.V("mx"), Bk.N(12))), Bk.e_num(Bk.sub_(Bk.V("my"), Bk.N(20))))  # Finne L
    st += _point_add_steps(Bk.e_num(Bk.add_(Bk.V("mx"), Bk.N(12))), Bk.e_num(Bk.sub_(Bk.V("my"), Bk.N(20))))  # Finne R
    st += [setv("nc", Bk.e_num(Bk.sub_(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]}), Bk.N(2))))]
    for a, b, r in [(0, 1, 41.8), (0, 2, 41.8), (1, 2, 24)]:
        st += [addto("CA", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(a)))),
               addto("CB", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(b)))),
               addto("CR", Bk.N(r))]
    for a, b in [(0, 1), (0, 2), (1, 2)]:
        st += [addto("ZA", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(a)))),
               addto("ZB", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(b)))),
               addto("ZC", Bk.T("#d8d8d8")), addto("ZS", Bk.N(5))]
    st += [addto("RN", Bk.V("nc")), addto("RON", Bk.N(0)), addto("RFUEL", Bk.N(100))]
    return st

def spawn_cloth_steps():
    st = []
    # Top-Y auf max. 175 begrenzen (za als Temp)
    st += [setv("za", Bk.e_num(Bk.add_(Bk.V("my"), Bk.N(25)))),
           ("control_if", {"CONDITION": [2, Bk.gt_(Bk.V("za"), Bk.N(175))],
                           "SUBSTACK": substack_of(None, [setv("za", Bk.N(175))])}, None)]
    top_y = Bk.V("za")
    for r in range(3):
        for c in range(4):
            xp = Bk.e_num(Bk.add_(Bk.V("mx"), Bk.N(-37.5 + 25 * c)))
            yp = Bk.e_num(Bk.sub_(top_y, Bk.N(25 * r)))
            st += _point_add_steps(xp, yp)
    st += [setv("nc", Bk.e_num(Bk.sub_(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]}), Bk.N(11))))]
    cons = []
    for r in range(3):
        for c in range(3):
            cons.append((r * 4 + c, r * 4 + c + 1))
    for r in range(2):
        for c in range(4):
            cons.append((r * 4 + c, (r + 1) * 4 + c))
    for a, b in cons:
        st += [addto("CA", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(a)))),
               addto("CB", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(b)))),
               addto("CR", Bk.N(25))]
    for a, b in cons:
        st += [addto("ZA", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(a)))),
               addto("ZB", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(b)))),
               addto("ZC", Bk.T("#7fd4e8")), addto("ZS", Bk.N(2))]
    for c in range(4):   # obere Reihe festpinnen
        st += [addto("PINS", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.N(c)))),
               addto("PINX", Bk.e_num(Bk.add_(Bk.V("mx"), Bk.N(-37.5 + 25 * c)))),
               addto("PINY", top_y)]
    return st

def spawn_rope_steps():
    # 20 Punkte vertikal von y=175 nach unten, erster Punkt gepinnt
    st = _clamp_spawn_x_steps()
    st += [setv("i", Bk.N(0)),
           ("control_repeat", {"TIMES": Bk.N(N_ROPE), "SUBSTACK": substack_of(None, [
               addto("X", Bk.V("mx")),
               addto("Y", Bk.e_num(Bk.sub_(Bk.N(175), Bk.mul_(Bk.V("i"), Bk.N(14))))),
               addto("alte X", Bk.V("mx")),
               addto("alte Y", Bk.e_num(Bk.sub_(Bk.N(175), Bk.mul_(Bk.V("i"), Bk.N(14))))),
               incr("i"),
           ])}, None),
           setv("nc", Bk.e_num(Bk.sub_(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]}), Bk.N(N_ROPE - 1)))),
           setv("i", Bk.N(0)),
           ("control_repeat", {"TIMES": Bk.N(N_ROPE_CONS), "SUBSTACK": substack_of(None, [
               addto("CA", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.V("i")))),
               addto("CB", Bk.e_num(Bk.add_(Bk.add_(Bk.V("nc"), Bk.V("i")), Bk.N(1)))),
               addto("CR", Bk.N(14)),
               incr("i"),
           ])}, None),
           setv("i", Bk.N(0)),
           ("control_repeat", {"TIMES": Bk.N(N_ROPE_CONS), "SUBSTACK": substack_of(None, [
               addto("ZA", Bk.e_num(Bk.add_(Bk.V("nc"), Bk.V("i")))),
               addto("ZB", Bk.e_num(Bk.add_(Bk.add_(Bk.V("nc"), Bk.V("i")), Bk.N(1)))),
               addto("ZC", Bk.T("#e8c170")), addto("ZS", Bk.N(4)),
               incr("i"),
           ])}, None),
           addto("ROPESTART", Bk.V("nc")),
           addto("PINS", Bk.V("nc")),
           addto("PINX", Bk.V("mx")),
           addto("PINY", Bk.N(175)),
           ]
    return st

def spawn_water_steps():
    # Becken: 160 px breit, Oberflaeche = Klick-y (geklemmt), Boden = Buehnenunterkante
    st = [
        setv("za", Bk.e_num(Bk.sub_(Bk.V("mx"), Bk.N(80)))),          # linke Kante
        ("control_if", {"CONDITION": [2, Bk.lt_(Bk.V("za"), Bk.N(-238))],
                        "SUBSTACK": substack_of(None, [setv("za", Bk.N(-238))])}, None),
        setv("zb", Bk.e_num(Bk.add_(Bk.V("za"), Bk.N(160)))),         # rechte Kante
        ("control_if", {"CONDITION": [2, Bk.gt_(Bk.V("zb"), Bk.N(238))],
                        "SUBSTACK": substack_of(None, [setv("zb", Bk.N(238)), setv("za", Bk.N(78))])}, None),
        setv("d", Bk.e_num(Bk.add_(Bk.V("my"), Bk.N(0)))),            # Oberflaeche
        ("control_if", {"CONDITION": [2, Bk.gt_(Bk.V("d"), Bk.N(160))],
                        "SUBSTACK": substack_of(None, [setv("d", Bk.N(160))])}, None),
        ("control_if", {"CONDITION": [2, Bk.lt_(Bk.V("d"), Bk.N(-40))],
                        "SUBSTACK": substack_of(None, [setv("d", Bk.N(-40))])}, None),
        addto("WA", Bk.V("za")),
        addto("WB", Bk.V("zb")),
        addto("WS", Bk.V("d")),
        # max. 8 Becken: aeltestes loeschen (Index-Verschiebung ist unkritisch,
        # WA/WB/WS werden nur als Liste paarweise gelesen)
        ("control_if", {"CONDITION": [2, Bk.gt_(Bk.add("data_lengthoflist", None, {"LIST": ["WA", LIDS["WA"]]}), Bk.N(8))],
                        "SUBSTACK": substack_of(None, [dele("WA", Bk.N(1)), dele("WB", Bk.N(1)), dele("WS", Bk.N(1))])}, None),
    ]
    return st

SPAWNS = [("Ball", spawn_ball_steps), ("Quadrat", spawn_box_steps), ("Person", spawn_person_steps),
          ("Rakete", spawn_rocket_steps), ("Tuch", spawn_cloth_steps), ("Seil", spawn_rope_steps),
          ("Wasser", spawn_water_steps)]

# 4) Steigende Flanke (0->1): Spawn-Werkzeug ODER naechstgelegenen Punkt greifen
flank_steps = [
    setv("greifIndex", Bk.N(0)),
    setv("greifDist", Bk.N(60)),
    setv("i", Bk.T("1")),
    ("control_repeat",
     {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]})),
      "SUBSTACK": substack_of(None, [
          setv("dx", Bk.e_text(Bk.sub_(Bk.mouse("x"), Bk.item("X", Bk.V("i"))))),
          setv("dy", Bk.e_text(Bk.sub_(Bk.mouse("y"), Bk.item("Y", Bk.V("i"))))),
          setv("d", Bk.e_text(Bk.sqrt_(Bk.add_(Bk.mul_(Bk.V("dx"), Bk.V("dx")), Bk.mul_(Bk.V("dy"), Bk.V("dy")))))),
          ("control_if",
           {"CONDITION": [2, Bk.gt_(Bk.V("greifDist"), Bk.V("d"))],
            "SUBSTACK": substack_of(None, [
                setv("greifDist", Bk.V("d")),
                setv("greifIndex", Bk.V("i")),
            ])}, None),
          incr("i"),
      ])}, None),
]

# ---- Seil-Suche fuer Festmachen (naechster Punkt irgendeines Seils in 50 px) ----
def seil_search_steps():
    return [
        setv("seilIdx", Bk.N(0)),
        setv("greifDist", Bk.N(50)),
        setv("j", Bk.T("1")),
        ("control_repeat",
         {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["ROPESTART", LIDS["ROPESTART"]]})),
          "SUBSTACK": substack_of(None, [
              setv("i", Bk.e_text(Bk.item("ROPESTART", Bk.V("j")))),
              setv("m", Bk.T("1")),
              ("control_repeat", {"TIMES": Bk.N(N_ROPE), "SUBSTACK": substack_of(None, [
                  setv("dx", Bk.e_text(Bk.sub_(Bk.mouse("x"), Bk.item("X", Bk.V("i"))))),
                  setv("dy", Bk.e_text(Bk.sub_(Bk.mouse("y"), Bk.item("Y", Bk.V("i"))))),
                  setv("d", Bk.e_text(Bk.sqrt_(Bk.add_(Bk.mul_(Bk.V("dx"), Bk.V("dx")), Bk.mul_(Bk.V("dy"), Bk.V("dy")))))),
                  ("control_if",
                   {"CONDITION": [2, Bk.gt_(Bk.V("greifDist"), Bk.V("d"))],
                    "SUBSTACK": substack_of(None, [
                        setv("greifDist", Bk.V("d")),
                        setv("seilIdx", Bk.V("i")),
                    ])}, None),
                  incr("i"),
              ])}, None),
              incr("j"),
          ])}, None),
    ]

# ---- Doppelklick: festmachen / loesen (mehrere Verbindungen moeglich) ----
glue_steps = [
    # Gibt es bereits eine Klebung an diesem Punkt? (GA = Seilpunkt, GB = Objektpunkt)
    setv("treffer", Bk.N(0)),
    setv("trefferIdx", Bk.N(0)),
    setv("j", Bk.T("1")),
    ("control_repeat",
     {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["GI", LIDS["GI"]]})),
      "SUBSTACK": substack_of(None, [
          ("control_if",
           {"CONDITION": [2, Bk.or_(Bk.eq_(Bk.item("GA", Bk.V("j")), Bk.V("greifIndex")),
                                    Bk.eq_(Bk.item("GB", Bk.V("j")), Bk.V("greifIndex")))],
            "SUBSTACK": substack_of(None, [
                setv("treffer", Bk.N(1)),
                setv("trefferIdx", Bk.V("j")),
            ])}, None),
          incr("j"),
      ])}, None),
    ("control_if_else",
     {"CONDITION": [2, Bk.eq_(Bk.V("treffer"), Bk.N(1))],
      "SUBSTACK": substack_of(None, [            # ---- LOESEN ----
          setv("klebIdx", Bk.e_text(Bk.item("GI", Bk.V("trefferIdx")))),
          setv("segIdx", Bk.e_text(Bk.item("GSEG", Bk.V("trefferIdx")))),
          dele("CA", Bk.V("klebIdx")),
          dele("CB", Bk.V("klebIdx")),
          dele("CR", Bk.V("klebIdx")),
          dele("GA", Bk.V("trefferIdx")),
          dele("GB", Bk.V("trefferIdx")),
          dele("GI", Bk.V("trefferIdx")),
          dele("GSEG", Bk.V("trefferIdx")),
          dele("ZA", Bk.V("segIdx")),
          dele("ZB", Bk.V("segIdx")),
          dele("ZC", Bk.V("segIdx")),
          dele("ZS", Bk.V("segIdx")),
          # GSEG-Indizes > segIdx um 1 verringern (Liste gerueckt)
          setv("k", Bk.T("1")),
          ("control_repeat",
           {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["GSEG", LIDS["GSEG"]]})),
            "SUBSTACK": substack_of(None, [
                ("control_if",
                 {"CONDITION": [2, Bk.gt_(Bk.item("GSEG", Bk.V("k")), Bk.V("segIdx"))],
                  "SUBSTACK": substack_of(None, [
                      repl("GSEG", Bk.V("k"),
                           Bk.e_text(Bk.sub_(Bk.item("GSEG", Bk.V("k")), Bk.N(1)))),
                  ])}, None),
                incr("k"),
            ])}, None),
          # GI-Indizes (Constraint-Nummern) > klebIdx ebenfalls um 1 verringern,
          # sonst zeigen uebrig gebliebene Klebungen nach dem Loeschen ins Leere
          setv("k", Bk.T("1")),
          ("control_repeat",
           {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["GI", LIDS["GI"]]})),
            "SUBSTACK": substack_of(None, [
                ("control_if",
                 {"CONDITION": [2, Bk.gt_(Bk.item("GI", Bk.V("k")), Bk.V("klebIdx"))],
                  "SUBSTACK": substack_of(None, [
                      repl("GI", Bk.V("k"),
                           Bk.e_text(Bk.sub_(Bk.item("GI", Bk.V("k")), Bk.N(1)))),
                  ])}, None),
                incr("k"),
            ])}, None),
      ]),
      "SUBSTACK2": substack_of(None, [            # ---- FESTMACHEN ----
      ] + seil_search_steps() + [
          ("control_if",
           {"CONDITION": [2, Bk.and_(
                Bk.and_(Bk.gt_(Bk.V("greifIndex"), Bk.N(0)), Bk.gt_(Bk.V("seilIdx"), Bk.N(0))),
                Bk.not_(Bk.eq_(Bk.V("seilIdx"), Bk.V("greifIndex"))))],
            "SUBSTACK": substack_of(None, (lambda sx, sy: [
                addto("CA", Bk.V("seilIdx")),
                addto("CB", Bk.V("greifIndex")),
                addto("CR", Bk.e_num(Bk.sqrt_(Bk.add_(Bk.mul_(sx, sx), Bk.mul_(sy, sy))))),
                addto("ZA", Bk.V("seilIdx")),
                addto("ZB", Bk.V("greifIndex")),
                addto("ZC", Bk.T("#9aa0a6")),
                addto("ZS", Bk.N(3)),
                addto("GA", Bk.V("seilIdx")),
                addto("GB", Bk.V("greifIndex")),
                addto("GI", Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["CA", LIDS["CA"]]}))),
                addto("GSEG", Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["ZA", LIDS["ZA"]]}))),
            ])(Bk.sub_(Bk.item("X", Bk.V("seilIdx")), Bk.item("X", Bk.V("greifIndex"))),
               Bk.sub_(Bk.item("Y", Bk.V("seilIdx")), Bk.item("Y", Bk.V("greifIndex")))))}, None),
      ])}, None),
]

# ---- Spawn-Zweig ----
spawn_branch = [setv("greifIndex", Bk.N(0))] + _clamp_spawn_x_steps()
for name, fn in SPAWNS:
    spawn_branch += [
        ("control_if",
         {"CONDITION": [2, Bk.eq_(Bk.V("Werkzeug"), Bk.T(name))],
          "SUBSTACK": substack_of(None, fn())}, None),
    ]
spawn_branch += [setv("Werkzeug", Bk.T(""))]

# Flanke: Spawn hat Vorrang, sonst Greifen + Doppelklick-Logik
flank_steps += [
    ("control_if_else",
     {"CONDITION": [2, Bk.not_(Bk.eq_(Bk.V("Werkzeug"), Bk.T("")))],
      "SUBSTACK": substack_of(None, spawn_branch),
      "SUBSTACK2": substack_of(None, [
          ("control_if_else",
           {"CONDITION": [2, Bk.lt_(Bk.timer(), Bk.N(0.35))],
            "SUBSTACK": substack_of(None, glue_steps),
            "SUBSTACK2": substack_of(None, [])}, None),
      ])}, None),
    ("sensing_resettimer", None, None),
]

physik("control_if",
       {"CONDITION": [2, Bk.and_(Bk.eq_(Bk.V("Ziehen"), Bk.N(1)), Bk.eq_(Bk.V("alteZiehen"), Bk.N(0)))],
        "SUBSTACK": substack_of(None, flank_steps)}, None)

# 5) Flanke merken, Klebungszaehler, Loeschen der Buehne
physik(*setv("alteZiehen", Bk.V("Ziehen")))
physik(*setv("klebB", Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["GI", LIDS["GI"]]}))))
physik("pen_clear")
physik(*incr("wf"))          # Frame-Zaehler fuer Wellenanimation

# 6) Integration (Verlet) ueber ALLE Punkte
physik(*setv("i", Bk.T("1")))
physik("control_repeat",
       {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]})),
        "SUBSTACK": substack_of(None, [
            setv("vx", Bk.e_text(Bk.mul_(Bk.sub_(Bk.item("X", Bk.V("i")), Bk.item("alte X", Bk.V("i"))), Bk.N(0.985)))),
            setv("vy", Bk.e_text(Bk.sub_(Bk.mul_(Bk.sub_(Bk.item("Y", Bk.V("i")), Bk.item("alte Y", Bk.V("i"))), Bk.N(0.985)), Bk.N(0.35)))),
            # Terminale Fallgeschwindigkeit (verhindert Tunneln durch Box-Kanten)
            ("control_if", {"CONDITION": [2, Bk.lt_(Bk.V("vy"), Bk.N(-10))],
                            "SUBSTACK": substack_of(None, [setv("vy", Bk.N(-10))])}, None),
            repl("alte X", Bk.V("i"), Bk.e_text(Bk.item("X", Bk.V("i")))),
            repl("alte Y", Bk.V("i"), Bk.e_text(Bk.item("Y", Bk.V("i")))),
            repl("X", Bk.V("i"), Bk.e_text(Bk.add_(Bk.item("X", Bk.V("i")), Bk.V("vx")))),
            repl("Y", Bk.V("i"), Bk.e_text(Bk.add_(Bk.item("Y", Bk.V("i")), Bk.V("vy")))),
            incr("i"),
        ])}, None)

# 6b) Raketen-Schub: Beschleunigung entlang der Achse (Heck-Mitte -> Nase)
physik(*setv("j", Bk.T("1")))
_thrust_pts = [Bk.item("RN", Bk.V("j")),
               Bk.e_num(Bk.add_(Bk.item("RN", Bk.V("j")), Bk.N(1))),
               Bk.e_num(Bk.add_(Bk.item("RN", Bk.V("j")), Bk.N(2)))]
_thrust_body = [
    setv("dx", Bk.e_text(Bk.sub_(Bk.item("X", _thrust_pts[0]),
                                 Bk.div_(Bk.add_(Bk.item("X", _thrust_pts[1]), Bk.item("X", _thrust_pts[2])), Bk.N(2))))),
    setv("dy", Bk.e_text(Bk.sub_(Bk.item("Y", _thrust_pts[0]),
                                 Bk.div_(Bk.add_(Bk.item("Y", _thrust_pts[1]), Bk.item("Y", _thrust_pts[2])), Bk.N(2))))),
    setv("d", Bk.e_text(Bk.sqrt_(Bk.add_(Bk.mul_(Bk.V("dx"), Bk.V("dx")), Bk.mul_(Bk.V("dy"), Bk.V("dy")))))),
    setv("ux", Bk.e_text(Bk.div_(Bk.V("dx"), Bk.add_(Bk.V("d"), Bk.N(0.001))))),
    setv("uy", Bk.e_text(Bk.div_(Bk.V("dy"), Bk.add_(Bk.V("d"), Bk.N(0.001))))),
]
for _pi, _p in enumerate(_thrust_pts):
    _pidx = _p if _pi > 0 else Bk.e_num(_thrust_pts[0])
    _thrust_body += [
        repl("alte X", _pidx, Bk.e_text(Bk.sub_(Bk.item("alte X", _p), Bk.mul_(Bk.V("ux"), Bk.N(0.9))))),
        repl("alte Y", _pidx, Bk.e_text(Bk.sub_(Bk.item("alte Y", _p), Bk.mul_(Bk.V("uy"), Bk.N(0.9))))),
    ]
_thrust_body += [
    repl("RFUEL", Bk.V("j"), Bk.e_text(Bk.sub_(Bk.item("RFUEL", Bk.V("j")), Bk.N(0.4)))),
    ("control_if", {"CONDITION": [2, Bk.lt_(Bk.item("RFUEL", Bk.V("j")), Bk.N(0))],
                    "SUBSTACK": substack_of(None, [repl("RON", Bk.V("j"), Bk.N(0))])}, None),
]
physik("control_repeat",
       {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["RN", LIDS["RN"]]})),
        "SUBSTACK": substack_of(None, [
            ("control_if",
             {"CONDITION": [2, Bk.eq_(Bk.item("RON", Bk.V("j")), Bk.N(1))],
              "SUBSTACK": substack_of(None, _thrust_body)}, None),
            incr("j"),
        ])}, None)

# 6c) Wasser: Auftrieb (tiefenabhaengig) + Wasserwiderstand fuer alle Punkte
#      in einem Becken. Auftrieb b = 0,035 * Tiefe (max. 20 px) -> Gleichgewicht
#      bei ~10 px Submersion (bobbing an der Oberflaeche), Widerstand 0,85.
#      Verlet: vy' = (Y - alteY) - ...; alteY kleiner -> vy groesser (nach oben).
physik(*setv("k", Bk.T("1")))
_wasser_outer = [
    setv("i", Bk.T("1")),
    ("control_repeat",
     {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]})),
      "SUBSTACK": substack_of(None, [
          ("control_if",
           {"CONDITION": [2, Bk.and_(Bk.gt_(Bk.item("X", Bk.V("i")), Bk.item("WA", Bk.V("k"))),
                                     Bk.and_(Bk.lt_(Bk.item("X", Bk.V("i")), Bk.item("WB", Bk.V("k"))),
                                             Bk.lt_(Bk.item("Y", Bk.V("i")), Bk.item("WS", Bk.V("k")))))],
            "SUBSTACK": substack_of(None, [
                setv("d", Bk.e_text(Bk.sub_(Bk.item("WS", Bk.V("k")), Bk.item("Y", Bk.V("i"))))),
                ("control_if", {"CONDITION": [2, Bk.gt_(Bk.V("d"), Bk.N(20))],
                                "SUBSTACK": substack_of(None, [setv("d", Bk.N(20))])}, None),
                # senkrecht: vy' = vy*0,85 + 0,035*Tiefe (Auftrieb)
                repl("alte Y", Bk.V("i"),
                     Bk.e_text(Bk.sub_(Bk.item("Y", Bk.V("i")),
                                       Bk.add_(Bk.mul_(Bk.sub_(Bk.item("Y", Bk.V("i")), Bk.item("alte Y", Bk.V("i"))), Bk.N(0.85)),
                                               Bk.mul_(Bk.N(0.035), Bk.V("d")))))),
                # horizontal: vx' = vx*0,85 (Wasserwiderstand)
                repl("alte X", Bk.V("i"),
                     Bk.e_text(Bk.sub_(Bk.item("X", Bk.V("i")),
                                       Bk.mul_(Bk.sub_(Bk.item("X", Bk.V("i")), Bk.item("alte X", Bk.V("i"))), Bk.N(0.85))))),
            ])}, None),
          incr("i"),
      ])}, None),
    incr("k"),
]
physik("control_repeat",
       {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["WA", LIDS["WA"]]})),
        "SUBSTACK": substack_of(None, _wasser_outer)}, None)

# 7) Constraints: 10 Iterationen ueber die generische Constraint-Tabelle
def cons_pass_steps():
    return [
        setv("ca", Bk.e_text(Bk.item("CA", Bk.V("k")))),
        setv("cb", Bk.e_text(Bk.item("CB", Bk.V("k")))),
        setv("cr", Bk.e_text(Bk.item("CR", Bk.V("k")))),
        setv("dx", Bk.e_text(Bk.sub_(Bk.item("X", Bk.V("cb")), Bk.item("X", Bk.V("ca"))))),
        setv("dy", Bk.e_text(Bk.sub_(Bk.item("Y", Bk.V("cb")), Bk.item("Y", Bk.V("ca"))))),
        setv("d", Bk.e_text(Bk.sqrt_(Bk.add_(Bk.mul_(Bk.V("dx"), Bk.V("dx")), Bk.mul_(Bk.V("dy"), Bk.V("dy")))))),
        setv("diff", Bk.e_text(Bk.div_(Bk.sub_(Bk.V("d"), Bk.V("cr")), Bk.mul_(Bk.add_(Bk.V("d"), Bk.N(0.001)), Bk.N(2))))),
        # Explosionsschutz: Korrektur pro Iteration begrenzen (bei d ~ 0 wuerde
        # diff gegen -Unendlich gehen und die Punkte wegteleportieren)
        ("control_if", {"CONDITION": [2, Bk.gt_(Bk.V("diff"), Bk.N(0.4))],
                        "SUBSTACK": substack_of(None, [setv("diff", Bk.N(0.4))])}, None),
        ("control_if", {"CONDITION": [2, Bk.lt_(Bk.V("diff"), Bk.N(-0.4))],
                        "SUBSTACK": substack_of(None, [setv("diff", Bk.N(-0.4))])}, None),
        repl("X", Bk.V("ca"), Bk.e_text(Bk.add_(Bk.item("X", Bk.V("ca")), Bk.mul_(Bk.V("dx"), Bk.V("diff"))))),
        repl("Y", Bk.V("ca"), Bk.e_text(Bk.add_(Bk.item("Y", Bk.V("ca")), Bk.mul_(Bk.V("dy"), Bk.V("diff"))))),
        repl("X", Bk.V("cb"), Bk.e_text(Bk.sub_(Bk.item("X", Bk.V("cb")), Bk.mul_(Bk.V("dx"), Bk.V("diff"))))),
        repl("Y", Bk.V("cb"), Bk.e_text(Bk.sub_(Bk.item("Y", Bk.V("cb")), Bk.mul_(Bk.V("dy"), Bk.V("diff"))))),
        incr("k"),
    ]

def pin_steps():
    """Alle gepinnten Punkte (Seilanker, Tuch-Oberkante) auf ihre Position setzen."""
    return [
        setv("j", Bk.T("1")),
        ("control_repeat",
         {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["PINS", LIDS["PINS"]]})),
          "SUBSTACK": substack_of(None, [
              setv("ca", Bk.e_text(Bk.item("PINS", Bk.V("j")))),
              repl("X", Bk.V("ca"), Bk.e_text(Bk.item("PINX", Bk.V("j")))),
              repl("Y", Bk.V("ca"), Bk.e_text(Bk.item("PINY", Bk.V("j")))),
              incr("j"),
          ])}, None),
    ]

cons_iter_steps = [
    setv("k", Bk.T("1")),
    ("control_repeat",
     {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["CA", LIDS["CA"]]})),
      "SUBSTACK": substack_of(None, cons_pass_steps())}, {}),
] + pin_steps() + [
    # Gegriffener Punkt an die Maus kleben (nur solange gezogen wird)
    ("control_if",
     {"CONDITION": [2, Bk.and_(Bk.eq_(Bk.V("Ziehen"), Bk.N(1)), Bk.gt_(Bk.V("greifIndex"), Bk.N(0)))],
      "SUBSTACK": substack_of(None, [
          repl("X", Bk.V("greifIndex"), Bk.e_text(Bk.mouse("x"))),
          repl("Y", Bk.V("greifIndex"), Bk.e_text(Bk.mouse("y"))),
      ])}, None),
]
physik("control_repeat", {"TIMES": Bk.N(10), "SUBSTACK": substack_of(None, cons_iter_steps)}, {})

# Helfer fuer die Kollisions-Mathe (vermeiden Klammer-Nester im Generator)
def _len2_of(a, b):
    """|v|^2 + 0.001 als e_text-Payload."""
    return Bk.e_text(Bk.add_(Bk.add_(Bk.mul_(a, a), Bk.mul_(b, b)), Bk.N(0.001)))

def _proj_t(ix, iy, ax, ay, vx, vy, len2v):
    """Projektionsparameter t = dot(p-a, v)/|v|^2 als e_text-Payload."""
    return Bk.e_text(Bk.div_(Bk.add_(Bk.mul_(Bk.sub_(ix, ax), vx), Bk.mul_(Bk.sub_(iy, ay), vy)), len2v))

# 8) Objekt-Kollisionen: alle Punkte vs. Ball-Kreise und Box-Kanten
#    Wenn etwas am Seil geklebt ist (klebB > 0), kollidieren Seilpunkte nicht mehr
#    mit den Objekten (ropHit = Punkt gehoert zu einem Seil).
physik(*setv("i", Bk.T("1")))
ball_push_steps = [
    setv("j", Bk.T("1")),
    ("control_repeat",
     {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["BALLS", LIDS["BALLS"]]})),
      "SUBSTACK": substack_of(None, [
          setv("ca", Bk.e_text(Bk.item("BALLS", Bk.V("j")))),
          setv("cb", Bk.e_text(Bk.item("SPOKE", Bk.V("j")))),
          ("control_if",
           {"CONDITION": [2, Bk.not_(Bk.or_(Bk.eq_(Bk.V("i"), Bk.V("ca")),
                                            Bk.eq_(Bk.V("i"), Bk.V("cb"))))],
            "SUBSTACK": substack_of(None, [
                setv("dx", Bk.e_text(Bk.sub_(Bk.item("X", Bk.V("i")), Bk.item("X", Bk.V("ca"))))),
                setv("dy", Bk.e_text(Bk.sub_(Bk.item("Y", Bk.V("i")), Bk.item("Y", Bk.V("ca"))))),
                setv("d", Bk.e_text(Bk.sqrt_(Bk.add_(Bk.mul_(Bk.V("dx"), Bk.V("dx")), Bk.mul_(Bk.V("dy"), Bk.V("dy")))))),
                ("control_if",
                 {"CONDITION": [2, Bk.lt_(Bk.V("d"), Bk.N(BALL_R + 2))],
                  "SUBSTACK": substack_of(None, [
                      repl("X", Bk.V("i"),
                           Bk.e_text(Bk.add_(Bk.item("X", Bk.V("ca")),
                                             Bk.mul_(Bk.div_(Bk.V("dx"), Bk.add_(Bk.V("d"), Bk.N(0.001))), Bk.N(BALL_R + 2))))),
                      repl("Y", Bk.V("i"),
                           Bk.e_text(Bk.add_(Bk.item("Y", Bk.V("ca")),
                                             Bk.mul_(Bk.div_(Bk.V("dy"), Bk.add_(Bk.V("d"), Bk.N(0.001))), Bk.N(BALL_R + 2))))),
                  ])}, None),
            ])}, None),
          incr("j"),
      ])}, None),
]
box_push_steps = [
    # Marge: Ball-Mitte braucht den Ball-Radius Abstand, sonst sinkt er in die Box
    setv("marg", Bk.N(10)),
    setv("j", Bk.T("1")),
    ("control_repeat",
     {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["BALLS", LIDS["BALLS"]]})),
      "SUBSTACK": substack_of(None, [
          ("control_if", {"CONDITION": [2, Bk.eq_(Bk.V("i"), Bk.item("BALLS", Bk.V("j")))],
                          "SUBSTACK": substack_of(None, [setv("marg", Bk.N(BALL_R + 1))])}, None),
          incr("j"),
      ])}, None),
    setv("j", Bk.T("1")),
    ("control_repeat",
     {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["BOXSEG", LIDS["BOXSEG"]]})),
      "SUBSTACK": substack_of(None, [
          setv("k", Bk.e_text(Bk.item("BOXSEG", Bk.V("j")))),
          setv("ca", Bk.e_text(Bk.item("CA", Bk.V("k")))),
          setv("cb", Bk.e_text(Bk.item("CB", Bk.V("k")))),
          ("control_if",
           {"CONDITION": [2, Bk.not_(Bk.or_(Bk.eq_(Bk.V("i"), Bk.V("ca")),
                                            Bk.eq_(Bk.V("i"), Bk.V("cb"))))],
            "SUBSTACK": substack_of(None, [
                setv("vx", Bk.e_text(Bk.sub_(Bk.item("X", Bk.V("cb")), Bk.item("X", Bk.V("ca"))))),
                setv("vy", Bk.e_text(Bk.sub_(Bk.item("Y", Bk.V("cb")), Bk.item("Y", Bk.V("ca"))))),
                setv("len2", _len2_of(Bk.V("vx"), Bk.V("vy"))),
                # Projektionsparameter t auf der Kante, geclampt auf 0..1
                setv("ang", _proj_t(Bk.item("X", Bk.V("i")), Bk.item("Y", Bk.V("i")),
                                    Bk.item("X", Bk.V("ca")), Bk.item("Y", Bk.V("ca")),
                                    Bk.V("vx"), Bk.V("vy"), Bk.V("len2"))),
                ("control_if", {"CONDITION": [2, Bk.lt_(Bk.V("ang"), Bk.N(0))],
                                "SUBSTACK": substack_of(None, [setv("ang", Bk.N(0))])}, None),
                ("control_if", {"CONDITION": [2, Bk.gt_(Bk.V("ang"), Bk.N(1))],
                                "SUBSTACK": substack_of(None, [setv("ang", Bk.N(1))])}, None),
                # naechster Punkt auf der Kante
                setv("za", Bk.e_text(Bk.add_(Bk.item("X", Bk.V("ca")), Bk.mul_(Bk.V("ang"), Bk.V("vx"))))),
                setv("zb", Bk.e_text(Bk.add_(Bk.item("Y", Bk.V("ca")), Bk.mul_(Bk.V("ang"), Bk.V("vy"))))),
                setv("dx", Bk.e_text(Bk.sub_(Bk.item("X", Bk.V("i")), Bk.V("za")))),
                setv("dy", Bk.e_text(Bk.sub_(Bk.item("Y", Bk.V("i")), Bk.V("zb")))),
                setv("d", Bk.e_text(Bk.sqrt_(Bk.add_(Bk.mul_(Bk.V("dx"), Bk.V("dx")), Bk.mul_(Bk.V("dy"), Bk.V("dy")))))),
                ("control_if",
                 {"CONDITION": [2, Bk.lt_(Bk.V("d"), Bk.V("marg"))],
                  "SUBSTACK": substack_of(None, [
                      repl("X", Bk.V("i"),
                           Bk.e_text(Bk.add_(Bk.V("za"), Bk.mul_(Bk.div_(Bk.V("dx"), Bk.add_(Bk.V("d"), Bk.N(0.001))), Bk.V("marg"))))),
                      repl("Y", Bk.V("i"),
                           Bk.e_text(Bk.add_(Bk.V("zb"), Bk.mul_(Bk.div_(Bk.V("dy"), Bk.add_(Bk.V("d"), Bk.N(0.001))), Bk.V("marg"))))),
                  ])}, None),
            ])}, None),
          incr("j"),
      ])}, None),
]
physik("control_repeat",
       {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]})),
        "SUBSTACK": substack_of(None, [
            # gehoert der Punkt zu einem Seil? (fuer Klebungs-Ausnahme)
            setv("ropHit", Bk.N(0)),
            setv("j", Bk.T("1")),
            ("control_repeat",
             {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["ROPESTART", LIDS["ROPESTART"]]})),
              "SUBSTACK": substack_of(None, [
                  ("control_if",
                   {"CONDITION": [2, Bk.and_(
                        Bk.gt_(Bk.V("i"), Bk.sub_(Bk.item("ROPESTART", Bk.V("j")), Bk.N(1))),
                        Bk.lt_(Bk.V("i"), Bk.add_(Bk.item("ROPESTART", Bk.V("j")), Bk.N(N_ROPE))))],
                    "SUBSTACK": substack_of(None, [setv("ropHit", Bk.N(1))])}, None),
                  incr("j"),
              ])}, None),
            ("control_if",
             {"CONDITION": [2, Bk.not_(Bk.and_(Bk.gt_(Bk.V("klebB"), Bk.N(0)), Bk.eq_(Bk.V("ropHit"), Bk.N(1))))],
              "SUBSTACK": substack_of(None, ball_push_steps + box_push_steps)}, None),
            incr("i"),
        ])}, None)

# 9) Ball-Rotation (kinematisch), generisch ueber alle Baelle:
#    Am Boden: Rollbedingung  w = -Weg / Radius  -> Speiche dreht exakt mit dem Weg
#    In der Luft: letzte Drehgeschwindigkeit bleibt erhalten (Wurfdrall)
physik(*setv("j", Bk.T("1")))
_roll_ball = Bk.item("BALLS", Bk.V("j"))
_roll_spoke = Bk.item("SPOKE", Bk.V("j"))
_roll_ball_idx = Bk.e_num(_roll_ball)
_roll_spoke_idx = Bk.e_num(_roll_spoke)
_roll_body = [
    ("control_if",
     {"CONDITION": [2, Bk.lt_(Bk.item("Y", _roll_ball), Bk.N(GROUND + BALL_R + 0.5))],
      "SUBSTACK": substack_of(None, [
          repl("W", Bk.V("j"),
               Bk.e_text(Bk.mul_(Bk.div_(Bk.sub_(Bk.item("X", _roll_ball), Bk.item("alte X", _roll_ball)),
                                         Bk.N(BALL_R)), Bk.N(-57.2958)))),
          # Drall begrenzen (verhindert Karussell-Artefakte nach heissem Wurf)
          ("control_if", {"CONDITION": [2, Bk.gt_(Bk.item("W", Bk.V("j")), Bk.N(25))],
                          "SUBSTACK": substack_of(None, [repl("W", Bk.V("j"), Bk.N(25))])}, None),
          ("control_if", {"CONDITION": [2, Bk.lt_(Bk.item("W", Bk.V("j")), Bk.N(-25))],
                          "SUBSTACK": substack_of(None, [repl("W", Bk.V("j"), Bk.N(-25))])}, None),
          # Rollwiderstand: Ball wird am Boden langsam abgebremst
          repl("alte X", _roll_ball_idx,
               Bk.e_text(Bk.sub_(Bk.item("X", _roll_ball),
                                 Bk.mul_(Bk.sub_(Bk.item("X", _roll_ball), Bk.item("alte X", _roll_ball)), Bk.N(0.97))))),
      ])}, None),
    # Speiche um die Ball-Mitte rotieren (Erhalt der Drehung auch beim Fliegen)
    setv("dx", Bk.e_text(Bk.sub_(Bk.item("X", _roll_spoke), Bk.item("X", _roll_ball)))),
    setv("dy", Bk.e_text(Bk.sub_(Bk.item("Y", _roll_spoke), Bk.item("Y", _roll_ball)))),
    setv("w", Bk.e_text(Bk.item("W", Bk.V("j")))),
    setv("za", Bk.e_text(Bk.sub_(Bk.mul_(Bk.V("dx"), Bk.cos_(Bk.V("w"))), Bk.mul_(Bk.V("dy"), Bk.sin_(Bk.V("w")))))),
    setv("zb", Bk.e_text(Bk.add_(Bk.mul_(Bk.V("dx"), Bk.sin_(Bk.V("w"))), Bk.mul_(Bk.V("dy"), Bk.cos_(Bk.V("w")))))),
    # Speiche kinematisch auf exakt BALL_R skalieren (statt Constraint):
    # Das Zentrum spuert dadurch KEINE Kraft -> kein Zittern, kein Haengenbleiben
    setv("d", Bk.e_text(Bk.sqrt_(Bk.add_(Bk.add_(Bk.mul_(Bk.V("za"), Bk.V("za")), Bk.mul_(Bk.V("zb"), Bk.V("zb"))), Bk.N(0.001))))),
    setv("za", Bk.e_text(Bk.mul_(Bk.div_(Bk.V("za"), Bk.V("d")), Bk.N(BALL_R)))),
    setv("zb", Bk.e_text(Bk.mul_(Bk.div_(Bk.V("zb"), Bk.V("d")), Bk.N(BALL_R)))),
    repl("X", _roll_spoke_idx, Bk.e_text(Bk.add_(Bk.item("X", _roll_ball), Bk.V("za")))),
    repl("Y", _roll_spoke_idx, Bk.e_text(Bk.add_(Bk.item("Y", _roll_ball), Bk.V("zb")))),
    incr("j"),
]
physik("control_repeat",
       {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["BALLS", LIDS["BALLS"]]})),
        "SUBSTACK": substack_of(None, _roll_body)}, None)

# 10) Bodenkollision + Waende + Decke (alle Punkte)
#     Boden: Reibung horizontal; Waende/Decke: Abprallen (Restitution 0.4)
physik(*setv("i", Bk.T("1")))
physik("control_repeat",
       {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]})),
        "SUBSTACK": substack_of(None, [
            ("control_if",
             {"CONDITION": [2, Bk.lt_(Bk.item("Y", Bk.V("i")), Bk.N(GROUND + 0.5))],
              "SUBSTACK": substack_of(None, [
                  repl("Y", Bk.V("i"), Bk.N(GROUND)),
                  repl("alte Y", Bk.V("i"), Bk.N(GROUND)),
                  # Reibung: 50 % der Horizontalgeschwindigkeit bleibt
                  repl("alte X", Bk.V("i"),
                       Bk.e_text(Bk.sub_(Bk.item("X", Bk.V("i")),
                                         Bk.mul_(Bk.sub_(Bk.item("X", Bk.V("i")), Bk.item("alte X", Bk.V("i"))), Bk.N(0.5))))),
              ])}, None),
            # Decke: abprallen nach unten
            ("control_if",
             {"CONDITION": [2, Bk.gt_(Bk.item("Y", Bk.V("i")), Bk.N(CEIL))],
              "SUBSTACK": substack_of(None, [
                  repl("Y", Bk.V("i"), Bk.N(CEIL)),
                  repl("alte Y", Bk.V("i"),
                       Bk.e_text(Bk.add_(Bk.N(CEIL),
                                         Bk.mul_(Bk.sub_(Bk.N(CEIL), Bk.item("alte Y", Bk.V("i"))), Bk.N(0.4))))),
              ])}, None),
            # linke Wand: abprallen nach rechts
            ("control_if",
             {"CONDITION": [2, Bk.lt_(Bk.item("X", Bk.V("i")), Bk.N(WALL_L))],
              "SUBSTACK": substack_of(None, [
                  repl("X", Bk.V("i"), Bk.N(WALL_L)),
                  repl("alte X", Bk.V("i"),
                       Bk.e_text(Bk.add_(Bk.N(WALL_L),
                                         Bk.mul_(Bk.sub_(Bk.N(WALL_L), Bk.item("alte X", Bk.V("i"))), Bk.N(0.4))))),
              ])}, None),
            # rechte Wand: abprallen nach links
            ("control_if",
             {"CONDITION": [2, Bk.gt_(Bk.item("X", Bk.V("i")), Bk.N(WALL_R))],
              "SUBSTACK": substack_of(None, [
                  repl("X", Bk.V("i"), Bk.N(WALL_R)),
                  repl("alte X", Bk.V("i"),
                       Bk.e_text(Bk.add_(Bk.N(WALL_R),
                                         Bk.mul_(Bk.sub_(Bk.N(WALL_R), Bk.item("alte X", Bk.V("i"))), Bk.N(0.4))))),
              ])}, None),
            incr("i"),
        ])}, None)

# 11) Ball: liegt mit Radius auf dem Boden und springt (Restitution 0.4)
#     KEINE horizontale Reibung an der Mitte - sonst rollt der Ball nicht!
physik(*setv("j", Bk.T("1")))
_gb_idx = Bk.e_num(Bk.item("BALLS", Bk.V("j")))
_gb_y = Bk.item("Y", Bk.e_num(Bk.item("BALLS", Bk.V("j"))))
_gb_ay = Bk.item("alte Y", Bk.e_num(Bk.item("BALLS", Bk.V("j"))))
physik("control_repeat",
       {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["BALLS", LIDS["BALLS"]]})),
        "SUBSTACK": substack_of(None, [
            ("control_if",
             {"CONDITION": [2, Bk.lt_(Bk.item("Y", Bk.e_num(Bk.item("BALLS", Bk.V("j")))), Bk.N(GROUND + BALL_R))],
              "SUBSTACK": substack_of(None, [
                  repl("Y", _gb_idx, Bk.N(GROUND + BALL_R)),
                  repl("alte Y", _gb_idx,
                       Bk.e_text(Bk.add_(_gb_y,
                                         Bk.mul_(Bk.sub_(_gb_y, _gb_ay), Bk.N(0.4))))),
              ])}, None),
            # Decke: Ball-Mitte bleibt BALL_R unter der Buehnenoberkante
            ("control_if",
             {"CONDITION": [2, Bk.gt_(_gb_y, Bk.N(CEIL - BALL_R))],
              "SUBSTACK": substack_of(None, [
                  repl("Y", _gb_idx, Bk.N(CEIL - BALL_R)),
                  repl("alte Y", _gb_idx,
                       Bk.e_text(Bk.add_(Bk.N(CEIL - BALL_R),
                                         Bk.mul_(Bk.sub_(Bk.N(CEIL - BALL_R), _gb_ay), Bk.N(0.4))))),
              ])}, None),
            # Waende: Ball-Mitte bleibt BALL_R von der Buehnenkante weg
            ("control_if",
             {"CONDITION": [2, Bk.lt_(Bk.item("X", _gb_idx), Bk.N(WALL_L + BALL_R))],
              "SUBSTACK": substack_of(None, [
                  repl("X", _gb_idx, Bk.N(WALL_L + BALL_R)),
                  repl("alte X", _gb_idx,
                       Bk.e_text(Bk.add_(Bk.N(WALL_L + BALL_R),
                                         Bk.mul_(Bk.sub_(Bk.N(WALL_L + BALL_R),
                                                         Bk.item("alte X", _gb_idx)), Bk.N(0.4))))),
              ])}, None),
            ("control_if",
             {"CONDITION": [2, Bk.gt_(Bk.item("X", _gb_idx), Bk.N(WALL_R - BALL_R))],
              "SUBSTACK": substack_of(None, [
                  repl("X", _gb_idx, Bk.N(WALL_R - BALL_R)),
                  repl("alte X", _gb_idx,
                       Bk.e_text(Bk.add_(Bk.N(WALL_R - BALL_R),
                                         Bk.mul_(Bk.sub_(Bk.N(WALL_R - BALL_R),
                                                         Bk.item("alte X", _gb_idx)), Bk.N(0.4))))),
              ])}, None),
            incr("j"),
        ])}, None)

# 12) Zeichnen: generische Segmentliste (Farbe/Staerke aus ZC/ZS) + Kreise + Flammen
seg_draw_steps = [
    ("pen_setPenSizeTo", {"SIZE": Bk.e_num(Bk.item("ZS", Bk.V("k")))}, None),
    ("pen_setPenColorToColor", {"COLOR": Bk.e_text(Bk.item("ZC", Bk.V("k")))}, None),
    setv("za", Bk.e_text(Bk.item("ZA", Bk.V("k")))),
    setv("zb", Bk.e_text(Bk.item("ZB", Bk.V("k")))),
    ("motion_gotoxy", {"X": Bk.e_num(Bk.item("X", Bk.V("za"))), "Y": Bk.e_num(Bk.item("Y", Bk.V("za")))}, None),
    ("pen_penDown", None, None),
    ("motion_gotoxy", {"X": Bk.e_num(Bk.item("X", Bk.V("zb"))), "Y": Bk.e_num(Bk.item("Y", Bk.V("zb")))}, None),
    ("pen_penUp", None, None),
    incr("k"),
]
physik("pen_penUp", None, None)

# 12a) Wasser zeichnen: halbtransparente Fuellung + animierte Wellenoberflaeche
_wasser_fill = [
    setv("m", Bk.N(0)),
    ("control_repeat",
     {"TIMES": Bk.e_num(Bk.math_("floor", Bk.div_(Bk.sub_(Bk.item("WS", Bk.V("k")), Bk.N(GROUND)), Bk.N(8)))),
      "SUBSTACK": substack_of(None, [
          setv("d", Bk.e_text(Bk.sub_(Bk.item("WS", Bk.V("k")), Bk.add_(Bk.mul_(Bk.V("m"), Bk.N(8)), Bk.N(4))))),
          ("pen_penUp", None, None),
          ("motion_gotoxy", {"X": Bk.e_num(Bk.item("WA", Bk.V("k"))), "Y": Bk.V("d")}, None),
          ("pen_penDown", None, None),
          ("motion_gotoxy", {"X": Bk.e_num(Bk.item("WB", Bk.V("k"))), "Y": Bk.V("d")}, None),
          ("pen_penUp", None, None),
          incr("m"),
      ])}, None),
]
_wasser_surf = [
    ("pen_setPenColorToColor", {"COLOR": [1, [9, "#8fd8ff"]]}, None),
    ("pen_setPenColorParamTo", {"VALUE": Bk.N(30)}, {"COLOR_PARAM": ["transparency", None]}),
    ("pen_setPenSizeTo", {"SIZE": Bk.N(5)}, None),
    setv("m", Bk.N(0)),
    # Stift an der linken Oberflaeche mit Welle absetzen
    ("pen_penUp", None, None),
    ("motion_gotoxy",
     {"X": Bk.e_num(Bk.item("WA", Bk.V("k"))),
      "Y": Bk.e_num(Bk.add_(Bk.item("WS", Bk.V("k")),
                            Bk.mul_(Bk.N(2.5), Bk.sin_(Bk.add_(Bk.mul_(Bk.item("WA", Bk.V("k")), Bk.N(9)),
                                                               Bk.mul_(Bk.V("wf"), Bk.N(2)))))))}, None),
    ("pen_penDown", None, None),
    ("control_repeat",
     {"TIMES": Bk.e_num(Bk.math_("floor", Bk.div_(Bk.sub_(Bk.item("WB", Bk.V("k")), Bk.item("WA", Bk.V("k"))), Bk.N(8)))),
      "SUBSTACK": substack_of(None, [
          setv("d", Bk.e_text(Bk.add_(Bk.mul_(Bk.V("m"), Bk.N(8)), Bk.N(4)))),
          ("motion_gotoxy",
           {"X": Bk.e_num(Bk.add_(Bk.item("WA", Bk.V("k")), Bk.V("d"))),
            "Y": Bk.e_num(Bk.add_(Bk.item("WS", Bk.V("k")),
                                  Bk.mul_(Bk.N(2.5), Bk.sin_(Bk.add_(Bk.mul_(Bk.add_(Bk.item("WA", Bk.V("k")), Bk.V("d")), Bk.N(9)),
                                                                     Bk.mul_(Bk.V("wf"), Bk.N(2)))))))}, None),
          incr("m"),
      ])}, None),
    ("pen_penUp", None, None),
]
_wasser_head = [
    ("pen_setPenColorToColor", {"COLOR": [1, [9, "#3aa0ff"]]}, None),
    ("pen_setPenColorParamTo", {"VALUE": Bk.N(55)}, {"COLOR_PARAM": ["transparency", None]}),
    ("pen_setPenSizeTo", {"SIZE": Bk.N(8)}, None),
]
physik(*setv("k", Bk.T("1")))
physik("control_repeat",
       {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["WA", LIDS["WA"]]})),
        "SUBSTACK": substack_of(None, _wasser_head + _wasser_fill + _wasser_surf + [incr("k")])}, None)

physik(*setv("k", Bk.T("1")))
physik("control_repeat",
       {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["ZA", LIDS["ZA"]]})),
        "SUBSTACK": substack_of(None, seg_draw_steps)}, None)

def circle_steps(idx_payload, r, color):
    """Zeichnet einen 12-Eck-Kreis um den Punkt mit Index idx_payload."""
    return [
        ("pen_setPenSizeTo", {"SIZE": Bk.N(3)}, None),
        ("pen_setPenColorToColor", {"COLOR": [1, [9, color]]}, None),
        ("pen_penUp", None, None),
        ("motion_gotoxy",
         {"X": Bk.e_num(Bk.add_(Bk.item("X", idx_payload), Bk.N(r))), "Y": Bk.e_num(Bk.item("Y", idx_payload))}, None),
        ("pen_penDown", None, None),
        setv("m", Bk.N(1)),
        ("control_repeat",
         {"TIMES": Bk.N(12),
          "SUBSTACK": substack_of(None, [
              setv("ang", Bk.e_text(Bk.mul_(Bk.V("m"), Bk.N(30)))),
              ("motion_gotoxy",
               {"X": Bk.e_num(Bk.add_(Bk.item("X", idx_payload), Bk.mul_(Bk.N(r), Bk.cos_(Bk.V("ang"))))),
                "Y": Bk.e_num(Bk.add_(Bk.item("Y", idx_payload), Bk.mul_(Bk.N(r), Bk.sin_(Bk.V("ang")))))}, None),
              incr("m"),
          ])}, None),
        ("pen_penUp", None, None),
    ]

# Baelle (rot)
physik(*setv("j", Bk.T("1")))
physik("control_repeat",
       {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["CIRC", LIDS["CIRC"]]})),
        "SUBSTACK": substack_of(None, circle_steps(Bk.item("CIRC", Bk.V("j")), BALL_R, "#ff5252") + [incr("j")])}, None)
# Koepfe (blau)
physik(*setv("j", Bk.T("1")))
physik("control_repeat",
       {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["HEADS", LIDS["HEADS"]]})),
        "SUBSTACK": substack_of(None, circle_steps(Bk.item("HEADS", Bk.V("j")), HEAD_R, "#4a90d9") + [incr("j")])}, None)

# Raketen-Flammen (orange, wenn Schub an)
physik(*setv("j", Bk.T("1")))
_fl_n = Bk.item("RN", Bk.V("j"))
_fl_n1 = Bk.e_num(Bk.add_(Bk.item("RN", Bk.V("j")), Bk.N(1)))
_fl_n2 = Bk.e_num(Bk.add_(Bk.item("RN", Bk.V("j")), Bk.N(2)))
flame_inner = [
    setv("za", Bk.e_text(Bk.div_(Bk.add_(Bk.item("X", _fl_n1), Bk.item("X", _fl_n2)), Bk.N(2)))),
    setv("zb", Bk.e_text(Bk.div_(Bk.add_(Bk.item("Y", _fl_n1), Bk.item("Y", _fl_n2)), Bk.N(2)))),
    setv("dx", Bk.e_text(Bk.sub_(Bk.item("X", _fl_n), Bk.V("za")))),
    setv("dy", Bk.e_text(Bk.sub_(Bk.item("Y", _fl_n), Bk.V("zb")))),
    setv("d", Bk.e_text(Bk.sqrt_(Bk.add_(Bk.mul_(Bk.V("dx"), Bk.V("dx")), Bk.mul_(Bk.V("dy"), Bk.V("dy")))))),
    setv("ux", Bk.e_text(Bk.div_(Bk.V("dx"), Bk.add_(Bk.V("d"), Bk.N(0.001))))),
    setv("uy", Bk.e_text(Bk.div_(Bk.V("dy"), Bk.add_(Bk.V("d"), Bk.N(0.001))))),
    ("pen_setPenSizeTo", {"SIZE": Bk.N(5)}, None),
    ("pen_setPenColorToColor", {"COLOR": [1, [9, "#ff9f43"]]}, None),
    ("motion_gotoxy", {"X": Bk.V("za"), "Y": Bk.V("zb")}, None),
    ("pen_penDown", None, None),
    ("motion_gotoxy",
     {"X": Bk.e_num(Bk.sub_(Bk.V("za"), Bk.mul_(Bk.V("ux"), Bk.N(20)))),
      "Y": Bk.e_num(Bk.sub_(Bk.V("zb"), Bk.mul_(Bk.V("uy"), Bk.N(20))))}, None),
    ("pen_penUp", None, None),
]
physik("control_repeat",
       {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["RN", LIDS["RN"]]})),
        "SUBSTACK": substack_of(None, [
            ("control_if",
             {"CONDITION": [2, Bk.eq_(Bk.item("RON", Bk.V("j")), Bk.N(1))],
              "SUBSTACK": substack_of(None, flame_inner)}, None),
            incr("j"),
        ])}, None)
physik("pen_penUp")   # Stift am Ende hoch, damit keine Linie zur Startposition entsteht

# Forever-Loop ruft genau diesen Custom-Block auf
fc, _ = chain(None)
call_block = fc("procedures_call")
Bk.d[call_block]["mutation"] = {"tagName": "mutation", "children": [], "proccode": PROC_CODE,
                                "argumentids": "[]"}
s("control_forever", {"SUBSTACK": [2, call_block]})

# ---------- Parent-Fixup (jeder referenzierte Block bekommt parent) ----------
for bid, b in Bk.d.items():
    for inp in b["inputs"].values():
        for elem in inp[1:]:
            if isinstance(elem, str) and elem in Bk.d:
                Bk.d[elem]["parent"] = bid

# ---------- Dedupe: geteilte Block-Instanzen klonen ----------
# WICHTIG: scratch-vm cached BlockCached-Objekte pro Block-ID. Wird derselbe
# Reporter (gleiche ID) von mehreren Eltern-Blocks referenziert, schreibt er
# seinen Rueckgabewert nur in den Argument-Slot des ZULETZT gecachten Elterns
# (Felder _parentKey/_parentValues werden ueberschrieben). Symptom war z. B.
# "alte Y = 0" beim Ball-Bounce. In echten Scratch-Projekten hat jeder
# Reporter eine eigene Instanz. Deshalb: jede mehrfach referenzierte Block-
# Instanz wird pro Referenz geclont, bis jede Instanz genau einen Elternteil hat.
from collections import Counter

def _refs_of(b):
    out = []
    for v in b["inputs"].values():
        if isinstance(v, list):
            for pos in range(1, len(v)):
                e = v[pos]
                if isinstance(e, str) and e in Bk.d:
                    out.append(e)
    if isinstance(b["next"], str) and b["next"] in Bk.d:
        out.append(b["next"])
    return out

def _count_refs():
    cnt = Counter()
    for b in Bk.d.values():
        for r in _refs_of(b):
            cnt[r] += 1
    return cnt

_next_id = [len(Bk.d) + 1]

def _new_id():
    while True:
        nid = "b%04d" % _next_id[0]
        _next_id[0] += 1
        if nid not in Bk.d:
            return nid

def _clone_subtree(root):
    """Tiefe Kopie des Block-Teilbaums (inputs + next-Kette) mit neuen IDs.
    Jede Referenzstelle bekommt ihren EIGENEN Klon (kein Memo!), sonst
    wuerden innerhalb des Klons wieder IDs geteilt."""
    onpath = set()
    def cl(bid):
        if bid in onpath:               # Zyklus-Schutz (sollte nicht vorkommen)
            return bid
        onpath.add(bid)
        nid = _new_id()
        nb = json.loads(json.dumps(Bk.d[bid]))
        nb["topLevel"] = False
        Bk.d[nid] = nb
        for v in nb["inputs"].values():
            if isinstance(v, list):
                for pos in range(1, len(v)):
                    e = v[pos]
                    if isinstance(e, str) and e in Bk.d:
                        v[pos] = cl(e)
        if isinstance(nb["next"], str) and nb["next"] in Bk.d:
            nb["next"] = cl(nb["next"])
        for v in nb["inputs"].values():
            if isinstance(v, list):
                for e in v[1:]:
                    if isinstance(e, str) and e in Bk.d:
                        Bk.d[e]["parent"] = nid
        if isinstance(nb["next"], str) and nb["next"] in Bk.d:
            Bk.d[nb["next"]]["parent"] = nid
        onpath.discard(bid)
        return nid
    return cl(root)

_total_clones = 0
for _pass in range(100):
    _cnt = _count_refs()
    _shared = [bid for bid, c in _cnt.items() if c > 1]
    if not _shared:
        break
    for bid in _shared:
        holders = []
        for hid, b in Bk.d.items():
            for iname, v in b["inputs"].items():
                if isinstance(v, list):
                    for pos in range(1, len(v)):
                        if v[pos] == bid:
                            holders.append((hid, iname, pos))
            if b["next"] == bid:
                holders.append((hid, "__next__", None))
        for hid, iname, pos in holders[1:]:          # erste Referenz bleibt
            newid = _clone_subtree(bid)
            if iname == "__next__":
                Bk.d[hid]["next"] = newid
            else:
                Bk.d[hid]["inputs"][iname][pos] = newid
            Bk.d[newid]["parent"] = hid
            _total_clones += 1
print(f"Dedupe: {_total_clones} Block-Klone erzeugt (geteilte Reporter-Instanzen).")

# ---------- Validierung ----------
problems = []
for bid, b in Bk.d.items():
    if not b["topLevel"] and b["parent"] is None:
        problems.append(f"{bid} ({b['opcode']}): kein parent")
    for iname, ival in b["inputs"].items():
        if not isinstance(ival, list):
            problems.append(f"{bid} ({b['opcode']}) Input {iname}: kein Payload (raw={ival!r})")
        elif ival[0] == 3 and isinstance(ival[1], list) and len(ival[1]) > 0 and ival[1][0] == 3:
            problems.append(f"{bid} ({b['opcode']}) Input {iname}: verschachtelter Payload")
if problems:
    raise SystemExit("VALIDIERUNG FEHLGESCHLAGEN:\n" + "\n".join(problems[:10]))
print(f"OK: {len(Bk.d)} Bloecke, alle referenziert.")

# ---------- Kostueme ----------
backdrop_svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="480" height="360"><rect width="480" height="360" fill="#101820"/></svg>'
rope_svg     = b'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"><circle cx="8" cy="8" r="6" fill="#ff5252"/></svg>'
bd_md5 = hashlib.md5(backdrop_svg).hexdigest() + ".svg"
sp_md5 = hashlib.md5(rope_svg).hexdigest() + ".svg"

def costume(name, md5ext, rc):
    return {"name": name, "md5ext": md5ext, "dataFormat": "svg",
            "assetId": md5ext.split(".")[0], "rotationCenterX": rc[0], "rotationCenterY": rc[1]}

variables = {vid: [name, 0] for name, vid in VIDS.items()}
variables["var_Werkzeug"] = ["Werkzeug", ""]
lists     = {lid: [name, []] for name, lid in LIDS.items()}

stage = {
    "isStage": True, "name": "Stage", "variables": variables, "lists": lists,
    "broadcasts": {}, "blocks": {}, "comments": {}, "currentCostume": 0,
    "costumes": [costume("dunkel", bd_md5, [240, 180])], "sounds": [], "volume": 100,
    "layerOrder": 0, "tempo": 60, "videoTransparency": 50, "videoState": "on",
    "textToSpeechLanguage": None,
}
sprite = {
    "isStage": False, "name": "Physik", "variables": {}, "lists": {}, "broadcasts": {},
    "blocks": Bk.d, "comments": {}, "currentCostume": 0,
    "costumes": [costume("Anker", sp_md5, [8, 8])], "sounds": [], "volume": 100,
    "layerOrder": 1, "visible": True, "x": 0, "y": 0, "size": 100, "direction": 90,
    "draggable": False, "rotationStyle": "all around",
}
monitors = [
    {"id": lid, "mode": "list", "opcode": "data_listcontents",
     "params": {"LIST_NAME": name, "LIST_ID": lid}, "spriteName": None, "value": [],
     "width": 0, "height": 0, "x": 5 + k * 100, "y": 5, "visible": name in ("X", "Y"),
     "sliderMin": 0, "sliderMax": 100, "isDiscrete": True}
    for k, (name, lid) in enumerate(LIDS.items())
] + [
    {"id": "var_Werkzeug", "mode": "default", "opcode": "data_variable",
     "params": {"VARIABLE": "Werkzeug", "VARIABLE_ID": "var_Werkzeug"}, "spriteName": None,
     "value": "", "width": 0, "height": 0, "x": 130, "y": 160, "visible": True,
     "sliderMin": 0, "sliderMax": 100, "isDiscrete": True},
    {"id": "var_Ziehen", "mode": "default", "opcode": "data_variable",
     "params": {"VARIABLE": "Ziehen", "VARIABLE_ID": "var_Ziehen"}, "spriteName": None,
     "value": 0, "width": 0, "height": 0, "x": 5, "y": 160, "visible": True,
     "sliderMin": 0, "sliderMax": 1, "isDiscrete": True},
    {"id": "var_klebB", "mode": "default", "opcode": "data_variable",
     "params": {"VARIABLE": "klebB", "VARIABLE_ID": "var_klebB"}, "spriteName": None,
     "value": 0, "width": 0, "height": 0, "x": 5, "y": 185, "visible": True,
     "sliderMin": 0, "sliderMax": 100, "isDiscrete": True},
]
project = {
    "targets": [stage, sprite],
    "monitors": monitors,
    "extensions": ["pen"],
    "meta": {"semver": "3.0.0", "vm": "0.2.0-prerelease.20220222132735", "agent": "python-sb3-generator"},
}

with zipfile.ZipFile("Rope Physik.sb3", "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("project.json", json.dumps(project))
    z.writestr(bd_md5, backdrop_svg)
    z.writestr(sp_md5, rope_svg)
print("Rope Physik.sb3 geschrieben.")
