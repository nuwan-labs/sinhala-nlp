"""Review stress test 5 (annotation): guideline compliance, cross-set
consistency, distant-label/gold coupling, and how far a plausible human
revision of the single-pass LLM gold could move the RQ3 headline.

    cd /home/user/sinhala-nlp && python review/st5_annotation_audit.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from research import common as C                       # noqa: E402
from research import evalkit as E                      # noqa: E402
from research.annotation import ADIR, gold_ner, read_tsv  # noqa: E402
from research.annotation_qa import qa                  # noqa: E402
from research.tagger import spans                      # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
rng = np.random.default_rng(99991)


def distant_vs_gold(gold_path):
    gold = read_tsv(gold_path)
    ner = {d["fid"]: d for d in C.read_jsonl(C.RDATA / "ner.jsonl")}
    c = Counter()
    for fid, labs in gold.items():
        d = ner[fid]
        g = set(spans([labs[i] for i in range(len(d["tokens"]))]))
        ds = set(spans(d["labels"]))
        m = d["mask"]
        home = {"ING": "constituents", "IND": "indication"}
        for s in g:
            if not all(m[s[1]:s[2]]):
                continue
            w = "home" if d["fields"][s[1]] == home[s[0]] else "away"
            c[(s[0], w, "g")] += 1; c[(s[0], w, "tp")] += s in ds
        for s in ds:
            if all(m[s[1]:s[2]]):
                w = "home" if d["fields"][s[1]] == home[s[0]] else "away"
                c[(s[0], w, "p")] += 1
    out = {}
    for t in ("ING", "IND"):
        for w in ("home", "away"):
            g, p, tp = c[(t, w, "g")], c[(t, w, "p")], c[(t, w, "tp")]
            P = tp / p if p else float("nan"); R = tp / g if g else float("nan")
            out[f"{t}|{w}"] = {"F": 2 * P * R / (P + R) if p and g and P + R else float("nan"), "n_gold": g}
    return out


def cross_set_consistency():
    """Surfaces that receive different decisions in dev vs test gold."""
    _, nd = gold_ner(ADIR / "gold_claude_A.tsv")
    dev = read_tsv(ADIR / "gold_claude_A.tsv"); tst = read_tsv(ADIR / "gold_claude_TEST.tsv")
    def table(gold, ner):
        typ = defaultdict(Counter)
        for fid in gold:
            d = ner[fid]
            labs = [gold[fid][i] for i in range(len(d["tokens"]))]
            inside = set()
            for t, s, e in spans(labs):
                typ[" ".join(d["tokens"][s:e])][t] += 1
                inside.update(range(s, e))
            for i, tok in enumerate(d["tokens"]):
                if i not in inside and C.SIN_LETTER.search(tok) and d["fields"][i] != "name":
                    typ[tok]["O"] += 1
        return typ
    _, nt = gold_ner(ADIR / "gold_claude_TEST.tsv")
    A, B = table(dev, nd), table(tst, nt)
    conflict = []
    for s in set(A) & set(B):
        a, b = A[s].most_common(1)[0][0], B[s].most_common(1)[0][0]
        if a != b and (a != "O" or b != "O"):
            conflict.append((s, dict(A[s]), dict(B[s])))
    within = [(s, dict(v)) for s, v in B.items() if len([k for k in v if k != "O"]) > 1]
    shared = [s for s in set(A) & set(B) if any(k != "O" for k in A[s]) or any(k != "O" for k in B[s])]
    return {"shared_entity_surfaces": len(shared), "majority_decision_differs": len(conflict),
            "examples": conflict[:15], "test_surfaces_with_two_entity_types": within[:15]}


def perturb_gold(ner, test, share, only=None):
    """Return a copy of ner where a random `share` of gold spans (of type `only`
    if given) have one boundary moved by one token (extend into an adjacent
    Sinhala-letter O token, or shrink a multi-token span)."""
    new = {}
    for f in test:
        d = dict(ner[f]); toks = d["tokens"]
        ents = [dict(e) for e in d["entities"]]
        occupied = set(i for e in ents for i in range(e["start"], e["end"]))
        for e in ents:
            if (only and e["type"] != only) or rng.random() >= share:
                continue
            opts = []
            if e["end"] - e["start"] > 1:
                opts += ["shrink_l", "shrink_r"]
            if e["start"] > 0 and e["start"] - 1 not in occupied and C.SIN_LETTER.search(toks[e["start"] - 1]):
                opts.append("ext_l")
            if e["end"] < len(toks) and e["end"] not in occupied and C.SIN_LETTER.search(toks[e["end"]]):
                opts.append("ext_r")
            if not opts:
                continue
            o = opts[rng.integers(len(opts))]
            for i in range(e["start"], e["end"]):
                occupied.discard(i)
            if o == "shrink_l": e["start"] += 1
            elif o == "shrink_r": e["end"] -= 1
            elif o == "ext_l": e["start"] -= 1
            else: e["end"] += 1
            occupied.update(range(e["start"], e["end"]))
            e["surface"] = " ".join(toks[e["start"]:e["end"]])
        d["entities"] = ents
        new[f] = d
    out = dict(ner); out.update(new)
    return out


def rq3_delta(ner, runs, cell="out|unseen"):
    pr = [E.per_formula_counts({"preds": r["preds"]["30"], "fold_of": r["fold_of"]}, ner) for r in runs]
    tot = E.pooled(c for r in pr for c in r.values())
    return (E.f_from(tot, "IND", cell)["F"] - E.f_from(tot, "ING", cell)["F"],
            E.f_from(tot, "ING", "all")["F"], E.f_from(tot, "IND", "all")["F"])


def main():
    res = {}
    for name in ("gold_claude_A.tsv", "gold_claude_TEST.tsv"):
        issues, incons = qa(ADIR / name)
        res[f"qa|{name}"] = {"issue_counts": {k: len(v) for k, v in issues.items()},
                             "examples": {k: v[:5] for k, v in issues.items()},
                             "same_surface_entity_and_O": incons[:15], "n_inconsistent_surfaces": len(incons)}
        res[f"distant_vs_gold|{name}"] = distant_vs_gold(ADIR / name)
    res["cross_set_consistency"] = cross_set_consistency()

    runs = E.load_runs("proto_rq3")
    _, ner = gold_ner(ADIR / "gold_claude_TEST.tsv")
    test = sorted(f for f, k in runs[0]["fold_of"].items() if k == 0)
    d0 = rq3_delta(ner, runs)
    sim = {"unperturbed": {"delta_out_unseen": d0[0], "F_ING_all": d0[1], "F_IND_all": d0[2]}}
    for only in (None, "IND"):
        for share in (0.05, 0.10, 0.20):
            vals = [rq3_delta(perturb_gold(ner, test, share, only), runs) for _ in range(15)]
            v = np.array(vals)
            sim[f"{only or 'both'}|{share}"] = {
                "delta_out_unseen_range": [float(v[:, 0].min()), float(v[:, 0].max())],
                "delta_out_unseen_mean": float(v[:, 0].mean()),
                "F_ING_all_mean": float(v[:, 1].mean()), "F_IND_all_mean": float(v[:, 2].mean())}
            print(only, share, sim[f"{only or 'both'}|{share}"], flush=True)
    res["gold_boundary_perturbation"] = sim

    # a review sample for the human check: 25 random test IND spans with context
    sample = []
    for f in rng.choice(test, 25, replace=True):
        d = ner[f]
        inds = [e for e in d["entities"] if e["type"] == "IND"]
        if not inds:
            continue
        e = inds[rng.integers(len(inds))]
        sample.append({"fid": f, "span": e["surface"],
                       "context": " ".join(d["tokens"][max(0, e["start"] - 4):e["end"] + 4])})
    res["human_check_sample_IND"] = sample
    C.dump(res, OUT / "st5_annotation.json")
    print(json.dumps({k: v for k, v in res.items() if not k.startswith("human")}, indent=1, ensure_ascii=False, default=str)[:6000])


if __name__ == "__main__":
    main()
