"""Erzeugt eine echte Scratch-3-Datei (rope.sb3) mit Verlet-Seil-Physik."""
import json, hashlib, zipfile

# ---------- IDs für Variablen & Listen ----------
VIDS = {n: f"var_{n}" for n in ["i", "j", "vx", "vy", "dx", "dy", "d", "diff",
                                 "Ziehen", "alteZiehen", "greifIndex", "greifDist"]}
LIDS = {n: f"list_{n}" for n in ["X", "Y", "alte X", "alte Y"]}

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
    def and_(self, a, b): return self.add("operator_and", {"OPERAND1": self.b_(a), "OPERAND2": self.b_(b)})
    def mousedown(self): return self.add("sensing_mousedown")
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
    def sqrt_(self, a):   return self.op("operator_mathop", a, fields={"OPERATOR": ["sqrt", None]})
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

# ============================================================
# HAUPTSKRIPT: Fahne -> Setup -> Physics-Loop
# ============================================================
flag = Bk.add("event_whenflagclicked", top=True)
s, _ = chain(flag)
s("pen_clear")
for name in LIDS:
    s("data_deletealloflist", None, {"LIST": [name, LIDS[name]]})
s("data_setvariableto", {"VALUE": Bk.T("0")}, {"VARIABLE": ["i", VIDS["i"]]})
s("data_setvariableto", {"VALUE": Bk.N(0)}, {"VARIABLE": ["Ziehen", VIDS["Ziehen"]]})
s("data_setvariableto", {"VALUE": Bk.N(0)}, {"VARIABLE": ["alteZiehen", VIDS["alteZiehen"]]})
s("data_setvariableto", {"VALUE": Bk.N(0)}, {"VARIABLE": ["greifIndex", VIDS["greifIndex"]]})

# --- Setup: 30 Punkte anlegen ---
setup_steps = [
    # Seil startet VERTIKAL haengend unter dem Anker (0, 180):
    #   X = 0, Y = 180 - (i-1)*14  -> Ruheposition, kein Pendel-Schwung beim Start
    ("data_addtolist",    {"ITEM": Bk.N(0)}, {"LIST": ["X", LIDS["X"]]}),
    ("data_addtolist",    {"ITEM": Bk.e_num(Bk.sub_(Bk.N(180), Bk.mul_(Bk.sub_(Bk.V("i"), Bk.N(1)), Bk.N(14))))}, {"LIST": ["Y", LIDS["Y"]]}),
    ("data_addtolist",    {"ITEM": Bk.N(0)}, {"LIST": ["alte X", LIDS["alte X"]]}),
    ("data_addtolist",    {"ITEM": Bk.e_num(Bk.sub_(Bk.N(180), Bk.mul_(Bk.sub_(Bk.V("i"), Bk.N(1)), Bk.N(14))))}, {"LIST": ["alte Y", LIDS["alte Y"]]}),
    ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["i", VIDS["i"]]}),
]
s("control_repeat", {"TIMES": Bk.N(20), "SUBSTACK": substack_of(None, setup_steps)})  # 20 Punkte = 19×14 = 266 px → hängt nicht bis zum Bühnenrand

s("pen_setPenSizeTo", {"SIZE": Bk.N(4)})
s("pen_setPenColorToColor", {"COLOR": [1, [9, "#e8c170"]]})

# --- FOREVER ---
integ_steps = [
    ("data_setvariableto", {"VALUE": Bk.e_text(Bk.mul_(Bk.sub_(Bk.item("X", Bk.V("i")), Bk.item("alte X", Bk.V("i"))), Bk.N(0.985)))}, {"VARIABLE": ["vx", VIDS["vx"]]}),
    ("data_setvariableto", {"VALUE": Bk.e_text(Bk.sub_(Bk.mul_(Bk.sub_(Bk.item("Y", Bk.V("i")), Bk.item("alte Y", Bk.V("i"))), Bk.N(0.985)), Bk.N(0.35)))}, {"VARIABLE": ["vy", VIDS["vy"]]}),
    ("data_replaceitemoflist", {"INDEX": Bk.V("i"), "ITEM": Bk.e_text(Bk.item("X", Bk.V("i")))}, {"LIST": ["alte X", LIDS["alte X"]]}),
    ("data_replaceitemoflist", {"INDEX": Bk.V("i"), "ITEM": Bk.e_text(Bk.item("Y", Bk.V("i")))}, {"LIST": ["alte Y", LIDS["alte Y"]]}),
    ("data_replaceitemoflist", {"INDEX": Bk.V("i"), "ITEM": Bk.e_text(Bk.add_(Bk.item("X", Bk.V("i")), Bk.V("vx")))}, {"LIST": ["X", LIDS["X"]]}),
    ("data_replaceitemoflist", {"INDEX": Bk.V("i"), "ITEM": Bk.e_text(Bk.add_(Bk.item("Y", Bk.V("i")), Bk.V("vy")))}, {"LIST": ["Y", LIDS["Y"]]}),
    ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["i", VIDS["i"]]}),
]
integ_block = ("control_repeat",
               {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]})),
                "SUBSTACK": substack_of(None, integ_steps)}, {})

# Constraint-Innerloop (j von 1 bis Länge-1)
def _dx(o): return Bk.sub_(Bk.item("X", Bk.add_(Bk.V("j"), Bk.N(1))), Bk.item("X", Bk.V("j")))
def _dy(o): return Bk.sub_(Bk.item("Y", Bk.add_(Bk.V("j"), Bk.N(1))), Bk.item("Y", Bk.V("j")))
_d    = lambda o: Bk.sqrt_(Bk.add_(Bk.mul_(Bk.V("dx"), Bk.V("dx")), Bk.mul_(Bk.V("dy"), Bk.V("dy"))))
_diff = lambda o: Bk.div_(Bk.sub_(Bk.V("d"), Bk.N(14)), Bk.mul_(Bk.add_(Bk.V("d"), Bk.N(0.001)), Bk.N(2)))

def _ix(o): return Bk.add_(Bk.V("j"), Bk.N(1))   # Index j+1
cons_steps = [
    ("data_setvariableto", {"VALUE": Bk.e_text(_dx(None))}, {"VARIABLE": ["dx", VIDS["dx"]]}),
    ("data_setvariableto", {"VALUE": Bk.e_text(_dy(None))}, {"VARIABLE": ["dy", VIDS["dy"]]}),
    ("data_setvariableto", {"VALUE": Bk.e_text(_d(None))},  {"VARIABLE": ["d",  VIDS["d"]]}),
    ("data_setvariableto", {"VALUE": Bk.e_text(_diff(None))}, {"VARIABLE": ["diff", VIDS["diff"]]}),
    ("data_replaceitemoflist", {"INDEX": Bk.V("j"), "ITEM": Bk.e_text(Bk.add_(Bk.item("X", Bk.V("j")), Bk.mul_(Bk.V("dx"), Bk.V("diff"))))}, {"LIST": ["X", LIDS["X"]]}),
    ("data_replaceitemoflist", {"INDEX": Bk.V("j"), "ITEM": Bk.e_text(Bk.add_(Bk.item("Y", Bk.V("j")), Bk.mul_(Bk.V("dy"), Bk.V("diff"))))}, {"LIST": ["Y", LIDS["Y"]]}),
    ("data_replaceitemoflist", {"INDEX": Bk.e_num(_ix(None)), "ITEM": Bk.e_text(Bk.sub_(Bk.item("X", _ix(None)), Bk.mul_(Bk.V("dx"), Bk.V("diff"))))}, {"LIST": ["X", LIDS["X"]]}),
    ("data_replaceitemoflist", {"INDEX": Bk.e_num(_ix(None)), "ITEM": Bk.e_text(Bk.sub_(Bk.item("Y", _ix(None)), Bk.mul_(Bk.V("dy"), Bk.V("diff"))))}, {"LIST": ["Y", LIDS["Y"]]}),
    ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["j", VIDS["j"]]}),
]
cons_inner = ("control_repeat",
              {"TIMES": Bk.e_num(Bk.sub_(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]}), Bk.N(1))),
               "SUBSTACK": substack_of(None, cons_steps)}, {})
cons_iter_steps = [
    ("data_setvariableto", {"VALUE": Bk.T("1")}, {"VARIABLE": ["j", VIDS["j"]]}),
    cons_inner,
    # Anker: Punkt 1 hängt IMMER oben in der Mitte (0, 180) – kein Ruck beim Loslassen
    ("data_replaceitemoflist", {"INDEX": Bk.N(1), "ITEM": Bk.N(0)}, {"LIST": ["X", LIDS["X"]]}),
    ("data_replaceitemoflist", {"INDEX": Bk.N(1), "ITEM": Bk.N(180)}, {"LIST": ["Y", LIDS["Y"]]}),
    # Greif-Punkt an die Maus kleben (nur solange gezogen wird)
    ("control_if",
     {"CONDITION": [2, Bk.and_(Bk.eq_(Bk.V("Ziehen"), Bk.N(1)), Bk.gt_(Bk.V("greifIndex"), Bk.N(0)))],
      "SUBSTACK": substack_of(None, [
          ("data_replaceitemoflist", {"INDEX": Bk.V("greifIndex"), "ITEM": Bk.e_text(Bk.mouse("x"))}, {"LIST": ["X", LIDS["X"]]}),
          ("data_replaceitemoflist", {"INDEX": Bk.V("greifIndex"), "ITEM": Bk.e_text(Bk.mouse("y"))}, {"LIST": ["Y", LIDS["Y"]]}),
      ])}, None),
]
cons_block = ("control_repeat", {"TIMES": Bk.N(10), "SUBSTACK": substack_of(None, cons_iter_steps)}, {})

draw_steps = [
    ("motion_gotoxy", {"X": Bk.e_num(Bk.item("X", Bk.N(1))), "Y": Bk.e_num(Bk.item("Y", Bk.N(1)))}, None),
    ("pen_penDown", None, None),
    ("data_setvariableto", {"VALUE": Bk.T("1")}, {"VARIABLE": ["i", VIDS["i"]]}),
    ("control_repeat", {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]})),
                        "SUBSTACK": substack_of(None, [
                            ("motion_gotoxy", {"X": Bk.e_num(Bk.item("X", Bk.V("i"))), "Y": Bk.e_num(Bk.item("Y", Bk.V("i")))}, None),
                            ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["i", VIDS["i"]]}),
                        ])}, None),
]
# ---------- Custom-Block "Physik" (warp = ohne Bildschirmaktualisierung) ----------
# Im Scratch-Normalmodus läuft "wiederhole" nur 1x pro Frame! Nur ein warp-Block
# macht alle ~350 Iterationen atomar in einem Frame.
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
        "SUBSTACK": substack_of(None, [
            ("data_setvariableto", {"VALUE": Bk.N(1)}, {"VARIABLE": ["Ziehen", VIDS["Ziehen"]]}),
        ]),
        "SUBSTACK2": substack_of(None, [
            ("data_setvariableto", {"VALUE": Bk.N(0)}, {"VARIABLE": ["Ziehen", VIDS["Ziehen"]]}),
        ])}, None)
# 2) Steigende Flanke (0→1): nächstgelegenen Punkt greifen (nur in 60 px Reichweite)
physik("control_if",
       {"CONDITION": [2, Bk.and_(Bk.eq_(Bk.V("Ziehen"), Bk.N(1)), Bk.eq_(Bk.V("alteZiehen"), Bk.N(0)))],
        "SUBSTACK": substack_of(None, [
            ("data_setvariableto", {"VALUE": Bk.N(0)}, {"VARIABLE": ["greifIndex", VIDS["greifIndex"]]}),
            ("data_setvariableto", {"VALUE": Bk.N(60)}, {"VARIABLE": ["greifDist", VIDS["greifDist"]]}),
            ("data_setvariableto", {"VALUE": Bk.T("1")}, {"VARIABLE": ["i", VIDS["i"]]}),
            ("control_repeat",
             {"TIMES": Bk.e_num(Bk.add("data_lengthoflist", None, {"LIST": ["X", LIDS["X"]]})),
              "SUBSTACK": substack_of(None, [
                  ("data_setvariableto", {"VALUE": Bk.e_text(Bk.sub_(Bk.mouse("x"), Bk.item("X", Bk.V("i"))))}, {"VARIABLE": ["dx", VIDS["dx"]]}),
                  ("data_setvariableto", {"VALUE": Bk.e_text(Bk.sub_(Bk.mouse("y"), Bk.item("Y", Bk.V("i"))))}, {"VARIABLE": ["dy", VIDS["dy"]]}),
                  ("data_setvariableto", {"VALUE": Bk.e_text(Bk.sqrt_(Bk.add_(Bk.mul_(Bk.V("dx"), Bk.V("dx")), Bk.mul_(Bk.V("dy"), Bk.V("dy")))))}, {"VARIABLE": ["d", VIDS["d"]]}),
                  ("control_if",
                   {"CONDITION": [2, Bk.gt_(Bk.V("greifDist"), Bk.V("d"))],
                    "SUBSTACK": substack_of(None, [
                        ("data_setvariableto", {"VALUE": Bk.V("d")}, {"VARIABLE": ["greifDist", VIDS["greifDist"]]}),
                        ("data_setvariableto", {"VALUE": Bk.V("i")}, {"VARIABLE": ["greifIndex", VIDS["greifIndex"]]}),
                    ])}, None),
                  ("data_changevariableby", {"VALUE": Bk.N(1)}, {"VARIABLE": ["i", VIDS["i"]]}),
              ])}, None),
        ])}, None)
# 3) Flanke merken
physik("data_setvariableto", {"VALUE": Bk.V("Ziehen")}, {"VARIABLE": ["alteZiehen", VIDS["alteZiehen"]]})
physik("pen_clear")
physik("data_setvariableto", {"VALUE": Bk.T("1")}, {"VARIABLE": ["i", VIDS["i"]]})
physik(*integ_block)
physik(*cons_block)
for op, ins, f in draw_steps:
    physik(op, ins, f)
physik("pen_penUp")   # Stift am Ende hoch, damit keine Linie zurück zur Maus/Anker-Startposition entsteht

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
    "isStage": False, "name": "Seil", "variables": {}, "lists": {}, "broadcasts": {},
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
