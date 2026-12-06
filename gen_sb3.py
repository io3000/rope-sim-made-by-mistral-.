"""Erzeugt eine echte Scratch-3-Datei (Rope Physik.sb3):
Verlet-Seil + rotierende Box + springender Ball + klotzige Ragdoll-Figur.

Alle Objekte teilen sich EIN Punktsystem (Listen X/Y/alte X/alte Y) und eine
generische Constraint-Tabelle (Listen CA/CB/CR = Punkt a, Punkt b, Ruhelänge).
Ziehen/Loslassen funktioniert generisch am nächsten Punkt (60 px Reichweite).
"""
import json, hashlib, zipfile

# ---------- IDs für Variablen & Listen ----------
VIDS = {n: f"var_{n}" for n in ["i", "j", "k", "m", "vx", "vy", "dx", "dy", "d", "diff",
                                "ang", "ca", "cb", "cr", "za", "zb", "bcx", "bcy", "len2", "marg", "w",
                                "seilIdx", "klebA", "klebB", "klebIdx",
                                "Ziehen", "alteZiehen", "greifIndex", "greifDist"]}
LIDS = {n: f"list_{n}" for n in ["X", "Y", "alte X", "alte Y", "CA", "CB", "CR", "ZA", "ZB"]}

# ---------- Objekt-Layout (Punkt-Indizes) ----------
N_ROPE = 20                       # Punkte 1..20 (Punkt 1 = Anker oben Mitte)
BOX    = [21, 22, 23, 24]         # 4 Ecken
BALL   = 25                       # Ball-Mittelpunkt
PERSON = list(range(26, 37))      # 11 Gelenke (Kopf, Nacken, Hüfte, Arme, Beine)
BALL_RIM = 37                     # Ball-Randpunkt ("Speiche") -> macht Rotation sichtbar
N_ALL  = 37
GROUND = -179                     # Bühnenunterkante
BALL_R = 15
HEAD_R = 8

BOX_PTS = [(130, 150), (180, 150), (180, 100), (130, 100)]
BALL_PTS = [(-150, 120), (-150, 105)]   # Mitte + Randpunkt (Speiche zeigt nach oben)
# Kopf, Nacken, Hüfte, EllbogenL, HandL, EllbogenR, HandR, KnieL, FußL, KnieR, FußR
PERSON_PTS = [(60, 165), (60, 148), (60, 115), (42, 132), (36, 100),
              (78, 132), (84, 100), (50, 82), (46, 52), (70, 82), (74, 52)]

CONS = []   # (Punkt a, Punkt b, Ruhelänge)
for i in range(1, N_ROPE):        # Seil: benachbarte Punkte
    CONS.append((i, i + 1, 14))
for a, b in [(0, 1), (1, 2), (2, 3), (3, 0)]:     # Box-Kanten
    CONS.append((BOX[a], BOX[b], 50))
for a, b in [(0, 2), (1, 3)]:                     # Box-Diagonalen (Versteifung)
    CONS.append((BOX[a], BOX[b], 70.7))
# Person: Kopf-Nacken, Nacken-Hüfte, Arme, Beine (+ Kopf-Hüfte zur Versteifung)
for a, b, r in [(0, 1, 17), (1, 2, 33), (1, 3, 24), (3, 4, 33), (1, 5, 24),
                (5, 6, 33), (2, 7, 34), (7, 8, 30), (2, 9, 34), (9, 10, 30),
                (0, 2, 50)]:
    CONS.append((PERSON[a], PERSON[b], r))
CONS.append((BALL, BALL_RIM, BALL_R))            # Ball-Speiche (Mitte-Rand) -> Rollen

SEGS = []   # (Punkt a, Punkt b) – gezeichnete Linien
for i in range(1, N_ROPE):
    SEGS.append((i, i + 1))
for a, b in [(0, 1), (1, 2), (2, 3), (3, 0)]:
    SEGS.append((BOX[a], BOX[b]))
for a, b in [(0, 1), (1, 2), (1, 3), (3, 4), (1, 5), (5, 6), (2, 7), (7, 8), (2, 9), (9, 10)]:
    SEGS.append((PERSON[a], PERSON[b]))
N_ROPE_SEG = N_ROPE - 1                       # 19
N_BOX_SEG = 4

class B:
    def __init__(self):
        self.d = {}
        self.c = 0
    def add(self, opcode, inputs=None, fields=None, parent=None, top=False, shadow=False):
        self.c += 1
        bid = "b%04d" % self.c
        b = {"opcode": opcode, "next": None, "parent": parent,
             "inputs": inputs or {}, "fields": fields or {},
             "shadow": shadow, "topLevel": top}
        if top:
            b["x"], b["y"] = 60, 60
        self.d[bid] = b
        return bid
    # ---- Reporter-Helfer (geben Input-Payloads zurück) ----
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
            if parent is not None:               # Hauptkette direkt an den Hat hängen
                Bk.d[parent]["next"] = bid
        else:
            Bk.d[state["cur"]]["next"] = bid
        state["cur"] = bid
        return bid
    return append, state

def substack_of(parent, steps):
    """Baut einen SUBSTACK (steps = list of (opcode, inputs, fields)), gibt [2, firstId] zurück."""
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
s(*setv("klebA", Bk.N(0)))
s(*setv("klebB", Bk.N(0)))
s(*setv("klebIdx", Bk.N(0)))
s("sensing_resettimer")        # Doppelklick-Erkennung startet sauber

# --- Punkte anlegen ---
# Seil: vertikal hängend unter dem Anker (0, 180) -> Ruheposition, kein Pendelschwung
s("control_repeat", {"TIMES": Bk.N(N_ROPE), "SUBSTACK": substack_of(None, [
    addto("X", Bk.N(0)),
    addto("Y", Bk.e_num(Bk.sub_(Bk.N(180), Bk.mul_(Bk.V("i"), Bk.N(14))))),
    addto("alte X", Bk.N(0)),
    addto("alte Y", Bk.e_num(Bk.sub_(Bk.N(180), Bk.mul_(Bk.V("i"), Bk.N(14))))),
    ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["i", VIDS["i"]]}),
])})
for x, y in BOX_PTS + BALL_PTS + PERSON_PTS:
    s(*addto("X", Bk.N(x)))
    s(*addto("Y", Bk.N(y)))
    s(*addto("alte X", Bk.N(x)))
    s(*addto("alte Y", Bk.N(y)))

# --- Constraint-Tabelle anlegen ---
s(*setv("i", Bk.N(1)))
s("control_repeat", {"TIMES": Bk.N(N_ROPE - 1), "SUBSTACK": substack_of(None, [
    addto("CA", Bk.V("i")),
    addto("CB", Bk.e_num(Bk.add_(Bk.V("i"), Bk.N(1)))),
    addto("CR", Bk.N(14)),
    ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["i", VIDS["i"]]}),
])})
for a, b, r in CONS[N_ROPE - 1:]:
    s(*addto("CA", Bk.N(a)))
    s(*addto("CB", Bk.N(b)))
    s(*addto("CR", Bk.N(r)))

# --- Zeichnen-Segmente anlegen ---
s(*setv("i", Bk.N(1)))
s("control_repeat", {"TIMES": Bk.N(N_ROPE_SEG), "SUBSTACK": substack_of(None, [
    addto("ZA", Bk.V("i")),
    addto("ZB", Bk.e_num(Bk.add_(Bk.V("i"), Bk.N(1)))),
    ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["i", VIDS["i"]]}),
])})
for a, b in SEGS[N_ROPE_SEG:]:
    s(*addto("ZA", Bk.N(a)))
    s(*addto("ZB", Bk.N(b)))

# ============================================================
# Custom-Block "Physik" (warp = ohne Bildschirmaktualisierung)
# Im Scratch-Normalmodus läuft "wiederhole" nur 1x pro Frame! Nur ein warp-Block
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

# 2) Steigende Flanke (0->1): nächstgelegenen Punkt greifen (nur in 60 px Reichweite)
physik("control_if",
       {"CONDITION": [2, Bk.and_(Bk.eq_(Bk.V("Ziehen"), Bk.N(1)), Bk.eq_(Bk.V("alteZiehen"), Bk.N(0)))],
        "SUBSTACK": substack_of(None, [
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
                  ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["i", VIDS["i"]]}),
              ])}, None),
            # ---- DOPPELKLICK: Objekt-Punkt am Seil festmachen / lösen ----
            # Zwei Klicks innerhalb von 0,35 s. Beim festhalten eines Objekt-Punkts
            # (greifIndex > 20) in Seilnähe wird eine neue Constraint eingefügt.
            ("control_if_else",
             {"CONDITION": [2, Bk.lt_(Bk.timer(), Bk.N(0.35))],
              "SUBSTACK": substack_of(None, [
                  ("control_if_else",
                   {"CONDITION": [2, Bk.and_(Bk.gt_(Bk.V("klebB"), Bk.N(0)),
                                             Bk.or_(Bk.eq_(Bk.V("greifIndex"), Bk.V("klebB")),
                                                    Bk.eq_(Bk.V("greifIndex"), Bk.V("klebA"))))],
                    "SUBSTACK": substack_of(None, [          # LÖSEN
                        ("data_deleteoflist", {"INDEX": Bk.V("klebIdx")}, {"LIST": ["CA", LIDS["CA"]]}),
                        ("data_deleteoflist", {"INDEX": Bk.V("klebIdx")}, {"LIST": ["CB", LIDS["CB"]]}),
                        ("data_deleteoflist", {"INDEX": Bk.V("klebIdx")}, {"LIST": ["CR", LIDS["CR"]]}),
                        ("data_deleteoflist", {"INDEX": Bk.N(34)}, {"LIST": ["ZA", LIDS["ZA"]]}),
                        ("data_deleteoflist", {"INDEX": Bk.N(34)}, {"LIST": ["ZB", LIDS["ZB"]]}),
                        setv("klebA", Bk.N(0)),
                        setv("klebB", Bk.N(0)),
                    ]),
                    "SUBSTACK2": substack_of(None, [          # FESTMACHEN
                        ("control_if",
                         {"CONDITION": [2, Bk.and_(Bk.gt_(Bk.V("greifIndex"), Bk.N(20)), Bk.eq_(Bk.V("klebB"), Bk.N(0)))],
                          "SUBSTACK": substack_of(None, [
                              setv("seilIdx", Bk.N(0)),
                              setv("greifDist", Bk.N(50)),
                              setv("i", Bk.T("1")),
                              ("control_repeat",
                               {"TIMES": Bk.N(N_ROPE),
                                "SUBSTACK": substack_of(None, [
                                    setv("dx", Bk.e_text(Bk.sub_(Bk.mouse("x"), Bk.item("X", Bk.V("i"))))),
                                    setv("dy", Bk.e_text(Bk.sub_(Bk.mouse("y"), Bk.item("Y", Bk.V("i"))))),
                                    setv("d", Bk.e_text(Bk.sqrt_(Bk.add_(Bk.mul_(Bk.V("dx"), Bk.V("dx")), Bk.mul_(Bk.V("dy"), Bk.V("dy")))))),
                                    ("control_if",
                                     {"CONDITION": [2, Bk.gt_(Bk.V("greifDist"), Bk.V("d"))],
                                      "SUBSTACK": substack_of(None, [
                                          setv("greifDist", Bk.V("d")),
                                          setv("seilIdx", Bk.V("i")),
                                      ])}, None),
                                    ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["i", VIDS["i"]]}),
                                ])}, None),
                              ("control_if",
                               {"CONDITION": [2, Bk.gt_(Bk.V("seilIdx"), Bk.N(0))],
                                "SUBSTACK": substack_of(None, (lambda sx, sy: [
                                    addto("CA", Bk.V("seilIdx")),
                                    addto("CB", Bk.V("greifIndex")),
                                    addto("CR", Bk.e_num(Bk.sqrt_(Bk.add_(Bk.mul_(sx, sx), Bk.mul_(sy, sy))))),
                                    setv("klebIdx", Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["CA", LIDS["CA"]]}))),
                                    setv("klebA", Bk.V("seilIdx")),
                                    setv("klebB", Bk.V("greifIndex")),
                                    addto("ZA", Bk.V("seilIdx")),
                                    addto("ZB", Bk.V("greifIndex")),
                                ])(Bk.sub_(Bk.item("X", Bk.V("seilIdx")), Bk.item("X", Bk.V("greifIndex"))),
                                   Bk.sub_(Bk.item("Y", Bk.V("seilIdx")), Bk.item("Y", Bk.V("greifIndex")))))}, None),
                          ])}, None),
                    ])}, None),
              ]),
              "SUBSTACK2": substack_of(None, [])}, None),
            ("sensing_resettimer", None, None),
        ])}, None)

# 3) Flanke merken
physik(*setv("alteZiehen", Bk.V("Ziehen")))
physik("pen_clear")

# 4) Integration (Verlet) über ALLE Punkte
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
            ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["i", VIDS["i"]]}),
        ])}, None)

# 5) Constraints: 10 Iterationen über die generische Constraint-Tabelle
def cons_pass_steps():
    return [
        setv("ca", Bk.e_text(Bk.item("CA", Bk.V("k")))),
        setv("cb", Bk.e_text(Bk.item("CB", Bk.V("k")))),
        setv("cr", Bk.e_text(Bk.item("CR", Bk.V("k")))),
        setv("dx", Bk.e_text(Bk.sub_(Bk.item("X", Bk.V("cb")), Bk.item("X", Bk.V("ca"))))),
        setv("dy", Bk.e_text(Bk.sub_(Bk.item("Y", Bk.V("cb")), Bk.item("Y", Bk.V("ca"))))),
        setv("d", Bk.e_text(Bk.sqrt_(Bk.add_(Bk.mul_(Bk.V("dx"), Bk.V("dx")), Bk.mul_(Bk.V("dy"), Bk.V("dy")))))),
        setv("diff", Bk.e_text(Bk.div_(Bk.sub_(Bk.V("d"), Bk.V("cr")), Bk.mul_(Bk.add_(Bk.V("d"), Bk.N(0.001)), Bk.N(2))))),
        repl("X", Bk.V("ca"), Bk.e_text(Bk.add_(Bk.item("X", Bk.V("ca")), Bk.mul_(Bk.V("dx"), Bk.V("diff"))))),
        repl("Y", Bk.V("ca"), Bk.e_text(Bk.add_(Bk.item("Y", Bk.V("ca")), Bk.mul_(Bk.V("dy"), Bk.V("diff"))))),
        repl("X", Bk.V("cb"), Bk.e_text(Bk.sub_(Bk.item("X", Bk.V("cb")), Bk.mul_(Bk.V("dx"), Bk.V("diff"))))),
        repl("Y", Bk.V("cb"), Bk.e_text(Bk.sub_(Bk.item("Y", Bk.V("cb")), Bk.mul_(Bk.V("dy"), Bk.V("diff"))))),
        ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["k", VIDS["k"]]}),
    ]

cons_iter_steps = [
    setv("k", Bk.T("1")),
    ("control_repeat",
     {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["CA", LIDS["CA"]]})),
      "SUBSTACK": substack_of(None, cons_pass_steps())}, {}),
    # Anker: Punkt 1 hängt IMMER oben in der Mitte (0, 180) – kein Ruck beim Loslassen
    repl("X", Bk.N(1), Bk.N(0)),
    repl("Y", Bk.N(1), Bk.N(180)),
    # Gegriffener Punkt an die Maus kleben (nur solange gezogen wird)
    ("control_if",
     {"CONDITION": [2, Bk.and_(Bk.eq_(Bk.V("Ziehen"), Bk.N(1)), Bk.gt_(Bk.V("greifIndex"), Bk.N(0)))],
      "SUBSTACK": substack_of(None, [
          repl("X", Bk.V("greifIndex"), Bk.e_text(Bk.mouse("x"))),
          repl("Y", Bk.V("greifIndex"), Bk.e_text(Bk.mouse("y"))),
      ])}, None),
]
physik("control_repeat", {"TIMES": Bk.N(10), "SUBSTACK": substack_of(None, cons_iter_steps)}, {})

# Helfer für die Kollisions-Mathe (vermeiden Klammer-Nester im Generator)
def _len2_of(a, b):
    """|v|^2 + 0.001 als e_text-Payload."""
    return Bk.e_text(Bk.add_(Bk.add_(Bk.mul_(a, a), Bk.mul_(b, b)), Bk.N(0.001)))

def _proj_t(ix, iy, ax, ay, vx, vy, len2v):
    """Projektionsparameter t = dot(p-a, v)/|v|^2 als e_text-Payload."""
    return Bk.e_text(Bk.div_(Bk.add_(Bk.mul_(Bk.sub_(ix, ax), vx), Bk.mul_(Bk.sub_(iy, ay), vy)), len2v))

# 5b) Objekt-Kollisionen: alle Punkte vs. Ball-Kreis und Box-Kanten
#     -> Person/Seil können auf Box und Ball liegen, Box kann auf dem Ball liegen
# Box-Mitte vorgerechnen (Ecken 21 und 23 sind gegenüberliegend)
physik(*setv("bcx", Bk.e_text(Bk.div_(Bk.add_(Bk.item("X", Bk.N(21)), Bk.item("X", Bk.N(23))), Bk.N(2)))))
physik(*setv("bcy", Bk.e_text(Bk.div_(Bk.add_(Bk.item("Y", Bk.N(21)), Bk.item("Y", Bk.N(23))), Bk.N(2)))))
physik(*setv("i", Bk.T("1")))
physik("control_repeat",
       {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]})),
        "SUBSTACK": substack_of(None, [
            # --- Kreis-Kollision (Ball): alle Punkte außer Ball-Mitte (25) und Rand (37)
            ("control_if",
             {"CONDITION": [2, Bk.not_(Bk.or_(Bk.eq_(Bk.V("i"), Bk.N(BALL)), Bk.eq_(Bk.V("i"), Bk.N(BALL_RIM))))],
              "SUBSTACK": substack_of(None, [
                  setv("dx", Bk.e_text(Bk.sub_(Bk.item("X", Bk.V("i")), Bk.item("X", Bk.N(BALL))))),
                  setv("dy", Bk.e_text(Bk.sub_(Bk.item("Y", Bk.V("i")), Bk.item("Y", Bk.N(BALL))))),
                  setv("d", Bk.e_text(Bk.sqrt_(Bk.add_(Bk.mul_(Bk.V("dx"), Bk.V("dx")), Bk.mul_(Bk.V("dy"), Bk.V("dy")))))) ,
                  ("control_if",
                   {"CONDITION": [2, Bk.lt_(Bk.V("d"), Bk.N(BALL_R + 2))],
                    "SUBSTACK": substack_of(None, [
                        repl("X", Bk.V("i"),
                             Bk.e_text(Bk.add_(Bk.item("X", Bk.N(BALL)),
                                               Bk.mul_(Bk.div_(Bk.V("dx"), Bk.add_(Bk.V("d"), Bk.N(0.001))), Bk.N(BALL_R + 2))))),
                        repl("Y", Bk.V("i"),
                             Bk.e_text(Bk.add_(Bk.item("Y", Bk.N(BALL)),
                                               Bk.mul_(Bk.div_(Bk.V("dy"), Bk.add_(Bk.V("d"), Bk.N(0.001))), Bk.N(BALL_R + 2))))),
                    ])}, None),
              ])}, None),
            # --- Box-Kanten-Kollision: nur Punkte nahe der Box, nicht die Box-Ecken selbst
            ("control_if",
             {"CONDITION": [2, Bk.and_(
                  Bk.and_(Bk.lt_(Bk.abs_(Bk.sub_(Bk.item("X", Bk.V("i")), Bk.V("bcx"))), Bk.N(80)),
                          Bk.lt_(Bk.abs_(Bk.sub_(Bk.item("Y", Bk.V("i")), Bk.V("bcy"))), Bk.N(80))),
                  Bk.or_(Bk.lt_(Bk.V("i"), Bk.N(21)), Bk.gt_(Bk.V("i"), Bk.N(24))))],
              "SUBSTACK": substack_of(None, [
                  # Marge: Ball-Mitte (25) braucht den Ball-Radius Abstand, sonst sinkt er in die Box
                  ("control_if_else",
                   {"CONDITION": [2, Bk.eq_(Bk.V("i"), Bk.N(BALL))],
                    "SUBSTACK": substack_of(None, [setv("marg", Bk.N(BALL_R + 1))]),
                    "SUBSTACK2": substack_of(None, [setv("marg", Bk.N(10))])}, None),
                  setv("k", Bk.N(20)),          # Box-Kanten = Constraints 20..23
                  ("control_repeat",
                   {"TIMES": Bk.N(N_BOX_SEG),
                    "SUBSTACK": substack_of(None, [
                        setv("ca", Bk.e_text(Bk.item("CA", Bk.V("k")))),
                        setv("cb", Bk.e_text(Bk.item("CB", Bk.V("k")))),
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
                        # nächster Punkt auf der Kante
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
                        ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["k", VIDS["k"]]}),
                    ])}, None),
              ])}, None),
            ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["i", VIDS["i"]]}),
        ])}, None)

# 6a) Ball-Rotation (kinematisch):
#     Am Boden: Rollbedingung  w = -Weg / Radius  -> Speiche dreht exakt mit dem Weg
#     In der Luft: letzte Drehgeschwindigkeit bleibt erhalten (Wurfdrall)
physik("control_if",
       {"CONDITION": [2, Bk.lt_(Bk.item("Y", Bk.N(BALL)), Bk.N(GROUND + BALL_R + 0.5))],
        "SUBSTACK": substack_of(None, [
            setv("w", Bk.e_text(Bk.mul_(Bk.div_(Bk.sub_(Bk.item("X", Bk.N(BALL)), Bk.item("alte X", Bk.N(BALL))),
                                                Bk.N(BALL_R)), Bk.N(-57.2958)))),
            # Rollwiderstand: Ball wird am Boden langsam abgebremst
            repl("alte X", Bk.N(BALL),
                 Bk.e_text(Bk.sub_(Bk.item("X", Bk.N(BALL)),
                                   Bk.mul_(Bk.sub_(Bk.item("X", Bk.N(BALL)), Bk.item("alte X", Bk.N(BALL))), Bk.N(0.97))))),
        ])}, None)
# Speiche um die Ball-Mitte rotieren (Erhalt der Drehung auch beim Fliegen)
physik(*setv("dx", Bk.e_text(Bk.sub_(Bk.item("X", Bk.N(BALL_RIM)), Bk.item("X", Bk.N(BALL))))))
physik(*setv("dy", Bk.e_text(Bk.sub_(Bk.item("Y", Bk.N(BALL_RIM)), Bk.item("Y", Bk.N(BALL))))))
physik(*setv("za", Bk.e_text(Bk.sub_(Bk.mul_(Bk.V("dx"), Bk.cos_(Bk.V("w"))), Bk.mul_(Bk.V("dy"), Bk.sin_(Bk.V("w")))))))
physik(*setv("zb", Bk.e_text(Bk.add_(Bk.mul_(Bk.V("dx"), Bk.sin_(Bk.V("w"))), Bk.mul_(Bk.V("dy"), Bk.cos_(Bk.V("w")))))))
physik(*repl("X", Bk.N(BALL_RIM), Bk.e_text(Bk.add_(Bk.item("X", Bk.N(BALL)), Bk.V("za")))))
physik(*repl("Y", Bk.N(BALL_RIM), Bk.e_text(Bk.add_(Bk.item("Y", Bk.N(BALL)), Bk.V("zb")))))

# 6) Bodenkollision (alle Punkte): y >= -179, Reibung horizontal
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
            ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["i", VIDS["i"]]}),
        ])}, None)

# 7) Ball: liegt mit Radius auf dem Boden und springt (Restitution 0.4)
#    KEINE horizontale Reibung an der Mitte - sonst rollt der Ball nicht!
#    (Rollwiderstand entsteht stattdessen ueber die Reibung am Randpunkt)
physik("control_if",
       {"CONDITION": [2, Bk.lt_(Bk.item("Y", Bk.N(BALL)), Bk.N(GROUND + BALL_R))],
        "SUBSTACK": substack_of(None, [
            repl("Y", Bk.N(BALL), Bk.N(GROUND + BALL_R)),
            repl("alte Y", Bk.N(BALL),
                 Bk.e_text(Bk.add_(Bk.item("Y", Bk.N(BALL)),
                                   Bk.mul_(Bk.sub_(Bk.item("Y", Bk.N(BALL)), Bk.item("alte Y", Bk.N(BALL))), Bk.N(0.4))))),
        ])}, None)

# 8) Zeichnen: Seil (gold), Box (braun), Person (blau) + Kreise (Ball, Kopf)
def draw_seg_loop(k_start, count, color, size):
    steps = [
        ("pen_setPenSizeTo", {"SIZE": Bk.N(size)}, None),
        ("pen_setPenColorToColor", {"COLOR": [1, [9, color]]}, None),
        setv("k", Bk.N(k_start)),
        ("control_repeat",
         {"TIMES": Bk.N(count),
          "SUBSTACK": substack_of(None, [
              setv("za", Bk.e_text(Bk.item("ZA", Bk.V("k")))),
              setv("zb", Bk.e_text(Bk.item("ZB", Bk.V("k")))),
              ("motion_gotoxy", {"X": Bk.e_num(Bk.item("X", Bk.V("za"))), "Y": Bk.e_num(Bk.item("Y", Bk.V("za")))}, None),
              ("pen_penDown", None, None),
              ("motion_gotoxy", {"X": Bk.e_num(Bk.item("X", Bk.V("zb"))), "Y": Bk.e_num(Bk.item("Y", Bk.V("zb")))}, None),
              ("pen_penUp", None, None),
              ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["k", VIDS["k"]]}),
          ])}, None),
    ]
    return steps

def circle(cx_fn, cy_fn, r, color):
    """Zeichnet einen 12-Eck-Kreis. cx_fn/cy_fn liefern item()-Block-IDs für den Mittelpunkt."""
    steps = [
        ("pen_setPenSizeTo", {"SIZE": Bk.N(3)}, None),
        ("pen_setPenColorToColor", {"COLOR": [1, [9, color]]}, None),
        ("pen_penUp", None, None),
        ("motion_gotoxy",
         {"X": Bk.e_num(Bk.add_(cx_fn(), Bk.N(r))), "Y": Bk.e_num(cy_fn())}, None),
        ("pen_penDown", None, None),
        setv("m", Bk.N(1)),
        ("control_repeat",
         {"TIMES": Bk.N(12),
          "SUBSTACK": substack_of(None, [
              setv("ang", Bk.e_text(Bk.mul_(Bk.V("m"), Bk.N(30)))),
              ("motion_gotoxy",
               {"X": Bk.e_num(Bk.add_(cx_fn(), Bk.mul_(Bk.N(r), Bk.cos_(Bk.V("ang"))))),
                "Y": Bk.e_num(Bk.add_(cy_fn(), Bk.mul_(Bk.N(r), Bk.sin_(Bk.V("ang")))))}, None),
              ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["m", VIDS["m"]]}),
          ])}, None),
        ("pen_penUp", None, None),
    ]
    return steps

for st in draw_seg_loop(1, N_ROPE_SEG, "#e8c170", 4):
    physik(*st)
for st in draw_seg_loop(N_ROPE_SEG + 1, N_BOX_SEG, "#b5651d", 6):
    physik(*st)
for st in draw_seg_loop(N_ROPE_SEG + N_BOX_SEG + 1, len(SEGS) - N_ROPE_SEG - N_BOX_SEG, "#4a90d9", 5):
    physik(*st)
for st in circle(lambda: Bk.item("X", Bk.N(BALL)), lambda: Bk.item("Y", Bk.N(BALL)), BALL_R, "#ff5252"):
    physik(*st)
# Ball-Speiche: Linie Mitte -> Randpunkt, macht die Rotation sichtbar (Rollen!)
for st in [
    ("pen_setPenSizeTo", {"SIZE": Bk.N(3)}, None),
    ("pen_setPenColorToColor", {"COLOR": [1, [9, "#ff8888"]]}, None),
    ("motion_gotoxy", {"X": Bk.e_num(Bk.item("X", Bk.N(BALL))), "Y": Bk.e_num(Bk.item("Y", Bk.N(BALL)))}, None),
    ("pen_penDown", None, None),
    ("motion_gotoxy", {"X": Bk.e_num(Bk.item("X", Bk.N(BALL_RIM))), "Y": Bk.e_num(Bk.item("Y", Bk.N(BALL_RIM)))}, None),
    ("pen_penUp", None, None),
]:
    physik(*st)
for st in circle(lambda: Bk.item("X", Bk.N(PERSON[0])), lambda: Bk.item("Y", Bk.N(PERSON[0])), HEAD_R, "#4a90d9"):
    physik(*st)
# Geklebte Verbindung (Seil <-> Objekt) zeichnen: Segment 34.. (nur wenn vorhanden)
for st in [
    ("pen_setPenSizeTo", {"SIZE": Bk.N(3)}, None),
    ("pen_setPenColorToColor", {"COLOR": [1, [9, "#9aa0a6"]]}, None),
    setv("k", Bk.N(34)),
    ("control_repeat",
     {"TIMES": Bk.e_num(Bk.sub_(Bk.add("data_lengthoflist", None, {"LIST": ["ZA", LIDS["ZA"]]}), Bk.N(33))),
      "SUBSTACK": substack_of(None, [
          setv("za", Bk.e_text(Bk.item("ZA", Bk.V("k")))),
          setv("zb", Bk.e_text(Bk.item("ZB", Bk.V("k")))),
          ("motion_gotoxy", {"X": Bk.e_num(Bk.item("X", Bk.V("za"))), "Y": Bk.e_num(Bk.item("Y", Bk.V("za")))}, None),
          ("pen_penDown", None, None),
          ("motion_gotoxy", {"X": Bk.e_num(Bk.item("X", Bk.V("zb"))), "Y": Bk.e_num(Bk.item("Y", Bk.V("zb")))}, None),
          ("pen_penUp", None, None),
          ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["k", VIDS["k"]]}),
      ])}, None),
]:
    physik(*st)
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

# ---------- Validierung ----------
problems = []
for bid, b in Bk.d.items():
    if not b["topLevel"] and b["parent"] is None:
        problems.append(f"{bid} ({b['opcode']}): kein parent")
if problems:
    raise SystemExit("VALIDIERUNG FEHLGESCHLAGEN:\n" + "\n".join(problems[:10]))
print(f"OK: {len(Bk.d)} Blöcke, alle referenziert.")

# ---------- Kostüme ----------
backdrop_svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="480" height="360"><rect width="480" height="360" fill="#101820"/></svg>'
rope_svg     = b'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"><circle cx="8" cy="8" r="6" fill="#ff5252"/></svg>'
bd_md5 = hashlib.md5(backdrop_svg).hexdigest() + ".svg"
sp_md5 = hashlib.md5(rope_svg).hexdigest() + ".svg"

def costume(name, md5ext, rc):
    return {"name": name, "md5ext": md5ext, "dataFormat": "svg",
            "assetId": md5ext.split(".")[0], "rotationCenterX": rc[0], "rotationCenterY": rc[1]}

variables = {vid: [name, 0] for name, vid in VIDS.items()}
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
