"""Quantity attachment for CONTAINS edges (KG item 7).

Works on the marker-free token sequence of each formula's constituents field,
in its original order.  For every ingredient span it attaches, in priority:
  own        the quantity expression that follows it before the next ingredient
             ("අරළු , 4 යි . ( ග්‍රෑ : 240 )")
  each       a distributive quantity ("කර්ෂ 2 බැගින්", "එකකින් පලම බැගිනි") that
             closes a group of ingredients without their own amounts
  equal      "සමභාගව" / "සමව" (equal parts) stated for the group or in the
             preparation text
Metric values are taken only from the metric equivalents the book prints
("( ග්‍රෑ : 240 )", "( ග්‍රෑම් 15 )", "( මි : ග්‍රෑ : 250 )", "( මි : ලී : 15 )").
Limitation: the OCR table extraction separated many quantity cells from their
ingredient rows; formulas whose amounts were lost upstream get no quantity.
"""
from __future__ import annotations

import re

from . import common as C

TRAD_UNITS = ["කර්ෂය", "කර්ෂ", "කළඳ", "කලං", "කලන්", "පලම්", "පලම", "පල", "තෝලා", "රක්තිකා", "මංචාඩි", "ගුංජා",
              "මාෂක", "මාෂ", "කුඩුව", "කුරුණි", "නැලිය", "නැලි", "සේරු", "තුලා", "මනා", "බෝතල්", "රාත්තල්",
              "ප්‍රස්ථ", "ද්‍රෝණ", "පත", "අවුන්ස"]
EACH = {"බැගින්", "බැඟින්", "බැගිනි", "බැගින", "එකකින්", "එකින්", "ප්‍රත්‍යෙකව"}
EQUAL = {"සමභාගව", "සමව", "සමාන"}
NUM = re.compile(r"^\d+(?:\.\d+)?$")
BOUNDARY = {".", "මේවා"}          # sentence end / "these" closes a group
WEIGHT_UNITS = {"කර්ෂය", "කර්ෂ", "කළඳ", "කලං", "කලන්", "පලම්", "පලම", "පල", "තෝලා", "රක්තිකා", "මංචාඩි", "ගුංජා",
                "මාෂක", "මාෂ"}
BULK = {"ජලය", "වතුර", "මී පැණි", "ශර්කරා", "සීනි", "ගුඩ", "උක්පැණි", "දිය"}   # never weighed in karṣa


def _metric(tokens):
    """first metric equivalent in a token window -> (value, unit 'g'|'ml')"""
    t = " ".join(tokens)
    for rx, unit, mult in ((r"මි\s*[:.]?\s*ග්‍රෑ(?:ම්)?\s*:?\s*(\d+(?:\s*\.\s*\d+)?)", "g", 0.001),
                           (r"මි\s*[:.]?\s*ලි[ී]?\s*:?\s*(\d+(?:\s*\.\s*\d+)?)", "ml", 1.0),
                           (r"ග්‍රෑම්(?:ස්)?\s*:?\s*(\d+(?:\s*\.\s*\d+)?)", "g", 1.0),
                           (r"ග්‍රෑ\s*:\s*,?\s*(\d+(?:\s*\.\s*\d+)?)", "g", 1.0)):
        m = re.search(rx, t)
        if m:
            return round(float(m.group(1).replace(" ", "")) * mult, 4), unit
    return None


def _traditional(tokens):
    for i, t in enumerate(tokens):
        if t in TRAD_UNITS:
            for j in (i + 1, i - 1):
                if 0 <= j < len(tokens) and NUM.match(tokens[j]):
                    return f"{t} {tokens[j]}"
            return t
    # bare "N යි" amounts (units given in a column header)
    for i, t in enumerate(tokens[:-1]):
        if NUM.match(t) and tokens[i + 1] == "යි":
            return t
    return None


def attach(tokens, fields, ing_spans, prep_text=""):
    """tokens/fields: one formula's ner sequence; ing_spans: [(start, end)] of
    ING spans in the constituents field, in order.  -> {(start, end): record}"""
    cons = sorted([s for s in ing_spans if fields[s[0]] == "constituents"])
    out = {}
    pending = []
    for k, (s, e) in enumerate(cons):
        nxt = cons[k + 1][0] if k + 1 < len(cons) else len(tokens)
        window = [t for t, f in zip(tokens[e:nxt], fields[e:nxt]) if f == "constituents"]
        met, trad = _metric(window), _traditional(window)
        each = any(t in EACH for t in window)
        equal = any(t in EQUAL for t in window)
        pending.append((s, e))
        if each and not (met or trad):
            # "මේවා එකින්" = "these, each": amount not in the extracted text -> equal amounts
            equal = True
        if met or trad or equal:
            rec = {"traditional": trad, "metric": met[0] if met else None, "metric_unit": met[1] if met else None}
            weight = bool(trad) and trad.split()[0] in WEIGHT_UNITS
            if each and len(pending) > 1 and (met or trad):
                for p in pending:
                    surf = " ".join(tokens[p[0]:p[1]])
                    if weight and surf in BULK:
                        continue                 # water/honey/sugar amounts are never per-karṣa
                    out[p] = dict(rec, basis="each")
            elif equal:
                for p in pending:
                    out[p] = {"traditional": None, "metric": None, "metric_unit": None, "basis": "equal parts"}
            else:
                out[(s, e)] = dict(rec, basis="own")
            pending = []
        elif any(t in BOUNDARY for t in window):
            pending = []                         # group closed with its amount lost upstream: attach nothing
    if pending and any(w in EQUAL for w in C.tokenize(prep_text)):
        for p in pending:
            out.setdefault(p, {"traditional": None, "metric": None, "metric_unit": None,
                               "basis": "equal parts (preparation text)"})
    return out
