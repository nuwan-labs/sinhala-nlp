"""Review stress test 3c (RQ3): the rq3.py docstring says every out-of-list
gold entity sits in its home field, so the out-of-list contrast is
position-matched.  On the test gold this is false (103 out-of-list ING and 8
IND are away from home).  Recompute the contrast on home-field entities only.

    cd /home/user/sinhala-nlp && python review/st3c_home_field.py
"""
import json, sys
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from research import common as C, evalkit as E
from research.annotation import ADIR, gold_ner
from research.corpus import norm_term

runs = E.load_runs("proto_rq3")
_, ner = gold_ner(ADIR / "gold_claude_TEST.tsv")
HOME = {"ING": "constituents", "IND": "indication"}
ing, closed = E.reference_lists()

def cells(rec, typ, surface, gold, seen, lists):
    inl = gold["in_list"] if gold else (surface in ing if typ == "ING" else norm_term(surface) in closed)
    li = "in" if inl else "out"; se = "seen" if seen else "unseen"
    # position of the span: home if its first token lies in the type's home field
    if gold:
        start = gold["start"]
    else:
        toks = rec["tokens"]; start = None
        n = len(surface.split())
        for i in range(len(toks) - n + 1):
            if " ".join(toks[i:i + n]) == surface:
                start = i; break
    pos = "home" if start is not None and rec["fields"][start] == HOME[typ] else "away"
    return [f"{li}|{se}", f"{li}|{se}|{pos}", f"{li}|{pos}"]

per_run = [E.per_formula_counts({"preds": r["preds"]["30"], "fold_of": r["fold_of"]}, ner, cells) for r in runs]
res = {}
for cell in ("out|unseen", "out|unseen|home", "out|home", "out|unseen|away"):
    pt, ci, _ = E.paired_bootstrap(per_run, lambda c, cell=cell: E.f_from(c, "IND", cell)["F"] - E.f_from(c, "ING", cell)["F"], n_boot=2000)
    tot = E.pooled(c for r in per_run for c in r.values())
    res[cell] = {"delta": pt, "ci": ci, "F_ING": E.f_from(tot, "ING", cell)["F"], "F_IND": E.f_from(tot, "IND", cell)["F"],
                 "n_gold_ING": tot[("ING", cell, "gold")] // len(runs), "n_gold_IND": tot[("IND", cell, "gold")] // len(runs)}
C.dump(res, Path(__file__).resolve().parent / "out" / "st3c_home.json")
print(json.dumps(res, indent=1))
