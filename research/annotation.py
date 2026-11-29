"""Hand-annotated evaluation set: export, agreement, scoring.

    python -m research.annotation export [--n 80]
        -> research/annotation/sample_A.tsv, sample_B.tsv (identical pre-filled
           copies, one per annotator) + sample_ids.json
    python -m research.annotation agreement A.tsv B.tsv
        -> raw percent agreement + Gwet's AC1 (token level, BIO tags)
    python -m research.annotation adjudicate A.tsv B.tsv > gold.tsv
        -> disagreements marked '??' for the adjudicator
    python -m research.annotation score gold.tsv
        -> rescores every saved run (rq2/rq3/rq4) against the gold labels on
           the sampled formulas (their CV predictions already exist, since each
           formula is a test item in exactly one fold)

TSV format: one token per line `fid<TAB>i<TAB>field<TAB>token<TAB>label`,
blank line between formulas.  Annotators edit only the label column (O,
B-ING, I-ING, B-IND, I-IND).  The pre-filled label is the distant label; '?'
marks tokens the distant labels leave unlabelled -- every '?' must be resolved.
Sample: stratified by page band so that every part of the pharmacopoeia is
represented, sampled once with the project seed.
"""
from __future__ import annotations

import json
import sys
from collections import Counter

import numpy as np

from pathlib import Path

from . import common as C

ADIR = Path(__file__).resolve().parent / "annotation"
ADIR.mkdir(exist_ok=True)
TAGS = ["O", "B-ING", "I-ING", "B-IND", "I-IND"]


def export(n=80, bands=8):
    data = C.read_jsonl(C.RDATA / "ner.jsonl")
    rng = C.rng(77)
    pages = np.array([d["page"] for d in data])
    edges = np.quantile(pages, np.linspace(0, 1, bands + 1))
    pick = []
    for b in range(bands):
        idx = [i for i, p in enumerate(pages) if edges[b] <= p <= edges[b + 1] and i not in pick]
        pick += list(rng.choice(idx, size=min(len(idx), n // bands), replace=False))
    pick = sorted(int(i) for i in pick)
    lines = []
    for i in pick:
        d = data[i]
        for j, (t, l, m, f) in enumerate(zip(d["tokens"], d["labels"], d["mask"], d["fields"])):
            lines.append(f"{d['fid']}\t{j}\t{f}\t{t}\t{l if m else '?'}")
        lines.append("")
    for who in ("A", "B"):
        (ADIR / f"sample_{who}.tsv").write_text("\n".join(lines), encoding="utf-8")
    C.dump({"fids": [data[i]["fid"] for i in pick], "n_tokens": sum(len(data[i]["tokens"]) for i in pick)},
           ADIR / "sample_ids.json")
    print(f"exported {len(pick)} formulas -> {ADIR}")


def export_test(n=60, bands=6):
    """Fresh held-out TEST sample, disjoint from the dev sample (the first 80,
    used for decisions).  Sampled once; annotated blind; scored once."""
    data = C.read_jsonl(C.RDATA / "ner.jsonl")
    dev = set(json.load(open(ADIR / "sample_ids.json"))["fids"])
    rng = C.rng(99)
    pool = [i for i, d in enumerate(data) if d["fid"] not in dev]
    pages = np.array([data[i]["page"] for i in pool])
    edges = np.quantile(pages, np.linspace(0, 1, bands + 1))
    pick = []
    for b in range(bands):
        idx = [pool[k] for k, p in enumerate(pages) if edges[b] <= p <= edges[b + 1] and pool[k] not in pick]
        pick += list(rng.choice(idx, size=min(len(idx), n // bands), replace=False))
    pick = sorted(int(i) for i in pick)
    C.dump({"fids": [data[i]["fid"] for i in pick], "role": "held-out test; never used for decisions"},
           ADIR / "test_ids.json")
    print(f"test sample: {len(pick)} formulas")


def split_ids():
    """(dev_fids, test_fids); test is empty until export_test has run."""
    dev = set(json.load(open(ADIR / "sample_ids.json"))["fids"])
    p = ADIR / "test_ids.json"
    test = set(json.load(open(p))["fids"]) if p.exists() else set()
    return dev, test


def read_tsv(path):
    out = {}
    for ln in Path(path).read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        fid, i, field, tok, lab = ln.split("\t")
        out.setdefault(fid, {})[int(i)] = lab.strip()
    return out


def gwet_ac1(a, b, cats=TAGS):
    """Gwet (2008) AC1 for two raters, Q categories."""
    n = len(a)
    pa = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pi = {q: (ca[q] + cb[q]) / (2 * n) for q in cats}
    Q = len(cats)
    pe = sum(p * (1 - p) for p in pi.values()) / (Q - 1)
    return pa, (pa - pe) / (1 - pe)


def agreement(pa_path, pb_path):
    A, B = read_tsv(pa_path), read_tsv(pb_path)
    a, b = [], []
    for fid in A:
        for i in A[fid]:
            a.append(A[fid][i]); b.append(B[fid][i])
    unresolved = sum(x == "?" for x in a + b)
    pa, ac1 = gwet_ac1(a, b)
    # entity-level span agreement (F of A against B)
    from .tagger import spans
    sa = {(fid,) + s for fid in A for s in spans([A[fid][i] for i in sorted(A[fid])])}
    sb = {(fid,) + s for fid in B for s in spans([B[fid][i] for i in sorted(B[fid])])}
    f = 2 * len(sa & sb) / (len(sa) + len(sb)) if sa or sb else float("nan")
    res = {"tokens": len(a), "unresolved_?": unresolved, "raw_agreement": pa, "gwet_ac1": ac1,
           "entity_span_F_AvsB": f}
    print(json.dumps(res, indent=1))
    return res


def adjudicate(pa_path, pb_path):
    A, B = read_tsv(pa_path), read_tsv(pb_path)
    for ln in Path(pa_path).read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            print(); continue
        fid, i, field, tok, lab = ln.split("\t")
        lb = B[fid][int(i)]
        print(f"{fid}\t{i}\t{field}\t{tok}\t{lab if lab == lb else '??'}")


def gold_ner(gold_path):
    """ner records keyed by fid, with the gold formulas' labels, mask and
    entities replaced by the gold annotation (fully labelled)."""
    from . import evalkit as E
    from .tagger import spans
    from .corpus import norm_term
    gold = read_tsv(gold_path)
    ner = E.ner_by_fid()
    ing, closed = E.reference_lists()
    for fid, labs in gold.items():
        d = ner[fid]
        d["labels"] = [labs[i] for i in range(len(d["tokens"]))]
        d["mask"] = [1] * len(d["tokens"])
        d["entities"] = []
        for typ, s, e in spans(d["labels"]):
            surf = " ".join(d["tokens"][s:e])
            inl = surf in ing if typ == "ING" else norm_term(surf) in closed
            d["entities"].append({"type": typ, "start": s, "end": e, "surface": surf, "in_list": inl,
                                  "home": d["fields"][s] == ("constituents" if typ == "ING" else "indication")})
    return gold, ner


def score(gold_path):
    """Rescore every saved run against gold on the sampled formulas."""
    from . import evalkit as E
    gold, ner = gold_ner(gold_path)
    res = {}
    for exp in ("rq2", "rq3", "rq4"):
        for run in E.load_runs(exp):
            run = dict(run, preds={f: p for f, p in run["preds"].items() if f in gold})
            c = E.pooled(E.per_formula_counts(run, ner).values())
            key = f"{exp}:{run['config']['name']}:s{run['seed']}"
            res[key] = {t: {cell: E.f_from(c, t, cell) for cell in ("all", "out", "out|unseen")}
                        for t in ("ING", "IND")}
    C.dump(res, C.OUT / "gold_scores.json")
    print(f"scored {len(res)} runs on {len(gold)} gold formulas -> out/gold_scores.json")


def from_spans(spans_path, out_path, ids_file="sample_ids.json"):
    """Convert compact span notation ("FID | ING 3-4,7 | IND 9") to the TSV
    format; validates coverage, index range and overlaps."""
    data = {d["fid"]: d for d in C.read_jsonl(C.RDATA / "ner.jsonl")}
    ids = json.load(open(ADIR / ids_file))["fids"]
    ann = {}
    for ln in Path(spans_path).read_text(encoding="utf-8").splitlines():
        if ln.startswith("#") or not ln.strip():
            continue
        fid, ing, ind = [x.strip() for x in ln.split("|")]
        ann[fid] = {}
        for typ, part in (("ING", ing), ("IND", ind)):
            sp = []
            for p in filter(None, (x.strip() for x in part[3:].split(","))):
                a, b = (p.split("-") + [p])[:2]
                sp.append((int(a), int(b)))
            ann[fid][typ] = sp
    assert set(ann) == set(ids), (set(ids) - set(ann), set(ann) - set(ids))
    lines = []
    for fid in ids:
        d = data[fid]
        n = len(d["tokens"])
        lab = ["O"] * n
        for typ, sp in ann[fid].items():
            for a, b in sp:
                assert 0 <= a <= b < n, (fid, a, b)
                assert all(lab[i] == "O" for i in range(a, b + 1)), (fid, a, b, "overlap")
                lab[a] = "B-" + typ
                for i in range(a + 1, b + 1):
                    lab[i] = "I-" + typ
        lines += [f"{fid}\t{i}\t{f}\t{t}\t{lab[i]}" for i, (t, f) in enumerate(zip(d["tokens"], d["fields"]))]
        lines.append("")
    Path(out_path).write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {out_path}: {len(ids)} formulas")


def review(tsv_path, out_path):
    """Human-readable rendering for checking: fields in original order, spans
    bracketed as [text]ING / [text]IND."""
    from .tagger import spans
    gold = read_tsv(tsv_path)
    data = {d["fid"]: d for d in C.read_jsonl(C.RDATA / "ner.jsonl")}
    order = ["name", "constituents", "preparation", "indication", "vehicle", "dosage"]
    si = {"name": "නාමය", "constituents": "යෝගය", "preparation": "සංස්කරණය",
          "indication": "ප්‍රයෝග", "vehicle": "අනුපාන", "dosage": "මාත්‍රාව"}
    out = ["# Gold annotation for review", "",
           f"Source: `{Path(tsv_path).name}`. **ING** = `⟦…⟧ᴵ`, **IND** = `⟦…⟧ᴰ`. "
           "Fields are shown in their original order. Report a correction as "
           "`FID token_index new_label`, or edit the TSV directly.", ""]
    for fid in gold:
        d = data[fid]
        labs = [gold[fid][i] for i in range(len(d["tokens"]))]
        start = {s[1]: s for s in spans(labs)}
        out.append(f"### {fid} (p. {d['page']})")
        for f in order:
            idx = [i for i, x in enumerate(d["fields"]) if x == f]
            if not idx:
                continue
            words, i = [], 0
            idxset = set(idx)
            j = 0
            while j < len(idx):
                i = idx[j]
                if i in start and all(k in idxset for k in range(start[i][1], start[i][2])):
                    typ, a, b = start[i]
                    words.append("⟦" + " ".join(d["tokens"][a:b]) + "⟧" + ("ᴵ" if typ == "ING" else "ᴰ"))
                    j += b - a
                else:
                    words.append(f"{d['tokens'][i]}")
                    j += 1
            out.append(f"- **{si[f]}** ({idx[0]}–{idx[-1]}): " + " ".join(words))
        out.append("")
    Path(out_path).write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {out_path}")


def distant_quality(gold_path):
    """How good are the distant labels?  Entity-level P/R/F of distant spans
    against gold, (a) inside regions the distant labeller claims as labelled
    (mask = 1) and (b) over whole formulas (unlabelled tokens counted as O),
    by type and by field kind (home vs away)."""
    from .tagger import spans
    gold = read_tsv(gold_path)
    ner = {d["fid"]: d for d in C.read_jsonl(C.RDATA / "ner.jsonl")}
    cnt = Counter()
    tok_agree = tok_n = 0
    for fid, labs in gold.items():
        d = ner[fid]
        g = [labs[i] for i in range(len(d["tokens"]))]
        m = d["mask"]
        for i in range(len(g)):
            if m[i]:
                tok_n += 1
                tok_agree += g[i] == d["labels"][i]
        gs = set(spans(g))
        ds = set(spans(d["labels"]))
        home = {"ING": "constituents", "IND": "indication"}
        for scope in ("masked", "whole"):
            if scope == "masked":
                gsc = {s for s in gs if all(m[s[1]:s[2]])}
                dsc = {s for s in ds if all(m[s[1]:s[2]])}
            else:
                gsc, dsc = gs, ds
            for s in gsc:
                where = "home" if d["fields"][s[1]] == home[s[0]] else "away"
                for key in ((s[0], "all"), (s[0], where)):
                    cnt[(scope,) + key + ("gold",)] += 1
                    if s in dsc:
                        cnt[(scope,) + key + ("tp",)] += 1
            for s in dsc:
                where = "home" if d["fields"][s[1]] == home[s[0]] else "away"
                for key in ((s[0], "all"), (s[0], where)):
                    cnt[(scope,) + key + ("pred",)] += 1
    res = {"token_accuracy_in_labelled_regions": tok_agree / tok_n, "labelled_tokens": tok_n}
    for scope in ("masked", "whole"):
        for typ in ("ING", "IND"):
            for where in ("all", "home", "away"):
                tp = cnt[(scope, typ, where, "tp")]; g = cnt[(scope, typ, where, "gold")]
                pr = cnt[(scope, typ, where, "pred")]
                P = tp / pr if pr else float("nan"); R = tp / g if g else float("nan")
                F = 2 * P * R / (P + R) if pr and g and P + R else float("nan")
                res[f"{scope}|{typ}|{where}"] = {"P": P, "R": R, "F": F, "n_gold": g, "n_distant": pr}
    C.dump(res, C.OUT / "distant_label_quality.json")
    print(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "export-test":
        export_test()
    elif cmd == "export":
        export(int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 80)
    elif cmd == "agreement":
        agreement(sys.argv[2], sys.argv[3])
    elif cmd == "adjudicate":
        adjudicate(sys.argv[2], sys.argv[3])
    elif cmd == "from-spans":
        from_spans(sys.argv[2], sys.argv[3], *(sys.argv[4:5] or []))
    elif cmd == "review":
        review(sys.argv[2], sys.argv[3])
    elif cmd == "distant":
        distant_quality(sys.argv[2])
    elif cmd == "score":
        score(sys.argv[2])
