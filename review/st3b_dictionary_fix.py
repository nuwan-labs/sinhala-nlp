"""Review stress test 3b (RQ3): the dictionary-lookup baseline's IND path
absorbs neighbouring punctuation (", ශ්වාස" normalises to ශ්වාස via
norm_term's strip(" .,;:()-") and wins the longest-match), so most in-list
indications are predicted with a wrong boundary.  Re-score with the one-line
fix used by ner_data.lexicon_segment (skip windows containing a token with no
Sinhala letter) and recompute the model's gain over the dictionary.

    cd /home/user/sinhala-nlp && python review/st3b_dictionary_fix.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from research import common as C                       # noqa: E402
from research import evalkit as E                      # noqa: E402
from research.annotation import ADIR, gold_ner          # noqa: E402
from research.corpus import norm_term                  # noqa: E402
from research.rq3 import dictionary_run                # noqa: E402

OUT = Path(__file__).resolve().parent / "out"


def dictionary_run_fixed(ner, fold_of, max_len=4):
    ing, closed = E.reference_lists()
    tsurf = {}
    for k in set(fold_of.values()):
        s = {}
        for fid, d in ner.items():
            if fold_of.get(fid) != k:
                for e in d["entities"]:
                    s.setdefault(e["surface"], e["type"])
        tsurf[k] = s
    preds = {}
    for fid, k in fold_of.items():
        toks = ner[fid]["tokens"]
        lab = ["O"] * len(toks)
        i = 0
        while i < len(toks):
            hit = None
            for L in range(min(max_len, len(toks) - i), 0, -1):
                cand = toks[i:i + L]
                if any(not C.SIN_LETTER.search(t) for t in cand):      # the fix
                    continue
                surf = " ".join(cand)
                typ = tsurf[k].get(surf) or ("ING" if surf in ing else
                                             "IND" if L <= 2 and norm_term(surf) in closed else None)
                if typ:
                    hit = (typ, L); break
            if hit:
                lab[i] = "B-" + hit[0]
                for j in range(i + 1, i + hit[1]):
                    lab[j] = "I-" + hit[0]
                i += hit[1]
            else:
                i += 1
        preds[fid] = lab
    return {"preds": preds, "fold_of": fold_of}


def main():
    runs = E.load_runs("proto_rq3")
    _, ner = gold_ner(ADIR / "gold_claude_TEST.tsv")
    fo = runs[0]["fold_of"]
    test = {f for f, k in fo.items() if k == 0}
    model = [E.per_formula_counts({"preds": r["preds"]["30"], "fold_of": fo}, ner) for r in runs]
    res = {}
    for name, fn in (("reported_dictionary", dictionary_run), ("fixed_dictionary", dictionary_run_fixed)):
        d = fn(ner, fo)
        d["preds"] = {f: p for f, p in d["preds"].items() if f in test}
        dc = E.per_formula_counts(d, ner)
        tot = E.pooled(dc.values())
        res[name] = {f"{t}|{c}": E.f_from(tot, t, c)["F"] for t in ("ING", "IND") for c in ("all", "in", "out", "out|seen")}
        gains = {}
        for typ in ("ING", "IND"):
            both = [{fid: Counter({("M",) + k: v for k, v in r[fid].items()}) +
                     Counter({("D",) + k: v for k, v in dc[fid].items()}) for fid in r} for r in model]

            def g(c, typ=typ):
                m = Counter({k[1:]: v for k, v in c.items() if k[0] == "M"})
                dd = Counter({k[1:]: v for k, v in c.items() if k[0] == "D"})
                return E.f_from(m, typ, "out")["F"] - E.f_from(dd, typ, "out")["F"]
            pt, ci, _ = E.paired_bootstrap(both, g, n_boot=500)
            gains[typ] = {"model_minus_dict_F_out": pt, "ci": ci}
        res[name]["gain_out"] = gains
    C.dump(res, OUT / "st3b_dictionary.json")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
