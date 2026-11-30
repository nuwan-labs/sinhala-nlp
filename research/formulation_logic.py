"""Can the formulation logic of the Pharmacopoeia be rediscovered from its formulas alone?

    python -m research.formulation_logic       # -> research/out/formulation_logic.json,
                                                 #    research/kg/formulation_rules.json

Data: the KG (701 formulas; CONTAINS edges = constituents, gold where annotated, model
elsewhere with confidence >= 0.5; TREATS edges -> indication concepts and doṣa qualifiers).
Answer keys come from *other* sections of the same book, never seen by the mining:
  * mahākaṣāya: 50 gaṇas x 10 substances (pp. 82-90), data/lexicons/mahakashaya_groups.json
  * pratinidhi: 143 substitution rules (pp. 77-81), data/lexicons/pratinidhi_lookup.json

A  Mahākaṣāya co-membership: do same-gaṇa pairs co-occur (PMI) or share contexts (cosine of
   co-occurrence profiles) more than other pairs of gaṇa members?  AUC + permutation p.
B  Indication gaṇas (kāsahara, jvarahara ...): are their members enriched in formulas that
   treat that indication?  Per gaṇa log-odds + AUC of ingredient-indication lift.
C  Pratinidhi: substitutes should be paradigmatic (similar contexts) but not syntagmatic
   (rarely together).  Rank every candidate for each rule's left-hand side; MRR / Hits@k of
   the listed substitute under context similarity vs co-occurrence PMI vs popularity.
D  Doṣa: lift of doṣa qualifiers with indication concepts and with ingredients.
E  Rule learning + completion: rules X->Z, X^Y->Z, treats(D)->Z and the classical prior
   shared_gana(X,Z)^X->Z are mined on training folds; a logistic ranker combines them; a
   hidden ingredient of each held-out formula is predicted (5-fold CV over formulas,
   leave-one-out within formula).  Baselines: popularity, item-kNN.
"""
from __future__ import annotations

import json
import math
import random
import re
from collections import Counter, defaultdict
from itertools import combinations

import numpy as np

from . import common as C
from .indication_norm import IndCanon
from .ingredient_norm import Canon, okey
from .translit import to_iast

KG = C.ROOT / "research" / "kg"
LEX = C.DATA / "lexicons"
MIN_CONF = 0.5
BULK = {"ing:ජලය", "ing:වතුර", "ing:මී පැණි", "ing:ගිතෙල්", "ing:සීනි", "ing:කිරි", "ing:දිය"}

# indication gaṇas -> indication concept (Sinhala surface as in the KG concept inventory)
GANA_IND = {"කාසහර": ["කාස"], "ශ්වාසහර": ["ශ්වාස"], "ශෝථහර": ["ශෝථ"], "ජ්වරහර": ["ජ්වර"],
            "අර්ගෝස්න": ["අර්ශස්"], "කුෂ්ඨස්න": ["කුෂ්ඨ"], "කණ්ඩුස්න": ["කණ්ඩු"], "ක්‍රිමිස්න": ["කෘමි"],
            "විෂස්න": ["විෂ"], "ඡර්දිනිග්‍රහණ": ["ඡර්දි", "වමන"], "තෘෂ්ණානිග්‍රහණ": ["තෘෂ්ණා"],
            "හික්කානිග්‍රහණ": ["හික්කා"], "දාහ ප්‍රශමන": ["දාහ"], "උදර්ද ප්‍රශමන": ["උදර්ද"],
            "ශූල ප්‍රශමන": ["ශූල"], "අංගමර්දප්‍රශමන": ["අංගමර්ද"], "පුරීෂ සංග්‍රහණීය": ["අතීසාර"]}


# ------------------------------------------------------------------ data
def load():
    nodes = {n["id"]: n for n in C.read_jsonl(KG / "nodes.jsonl")}
    F = defaultdict(set); T = defaultdict(set); DOS = defaultdict(set)
    ic = IndCanon()
    imap = json.load(open(KG / "indication_map.json"))["map"]
    for e in C.read_jsonl(KG / "edges.jsonl"):
        ok = e["method"] == "gold" or (e.get("confidence") or 0) >= MIN_CONF
        if not ok:
            continue
        if e["type"] == "CONTAINS":
            F[e["src"]].add(e["dst"])
        elif e["type"] == "TREATS":
            n = nodes.get(e["dst"], {})
            norm = n.get("norm") or ""
            m = imap.get(norm) or ic.map(norm)
            for c in m.get("concepts", []):
                T[e["src"]].add(c)
            for d in (e.get("doshas") or []) + m.get("doshas", []):
                DOS[e["src"]].add(dosha_norm(d))
            for c in m.get("concepts", []):
                if dosha_norm(c) in DOSHAS:
                    DOS[e["src"]].add(dosha_norm(c))
    fids = sorted(nodes[k]["id"] for k in nodes if nodes[k]["type"] == "Formula")
    return nodes, fids, F, T, DOS


DOSHAS = {"vāta", "pitta", "kapha", "sannipāta", "rakta"}


def dosha_norm(d):
    i = to_iast(d).replace(" ", "")
    for k, ks in (("sannipāta", ("sanni", "tridoṣa", "trido")), ("vāta", ("vāt", "vā", "vāy")), ("pitta", ("pit",)),
                  ("kapha", ("kaph", "śleṣm", "slesm", "sem")), ("rakta", ("rakt",))):
        if any(i.startswith(x) for x in ks):
            return k
    return i


def node_index(nodes):
    """surface / variant / folded key -> ingredient node id"""
    idx, fold = {}, {}
    for n in nodes.values():
        if n["type"] != "Ingredient":
            continue
        for s in [n["surface"]] + n.get("variants", []):
            idx.setdefault(C.nfc(s).strip(), n["id"]); fold.setdefault(okey(C.nfc(s)), n["id"])
    return idx, fold


def to_node(s, idx, fold, canon):
    s = C.nfc(re.sub(r"\(.*?\)", "", s or "")).strip(" .,-")
    if not s:
        return None
    if s in idx:
        return idx[s]
    c = canon.map(s).get("canonical")
    if c and C.nfc(c) in idx:
        return idx[C.nfc(c)]
    return fold.get(okey(s))


def find_all(text, idx):
    """greedy longest-match of known ingredient surfaces inside a free-text substitute field"""
    text = C.nfc(text or "")
    keys = sorted((k for k in idx if len(k) >= 3), key=len, reverse=True)
    out, used = [], [False] * len(text)
    for k in keys:
        start = 0
        while True:
            i = text.find(k, start)
            if i < 0:
                break
            j = i + len(k)
            left_ok = i == 0 or not C.SIN_LETTER.match(text[i - 1])
            right_ok = j == len(text) or not C.SIN_LETTER.match(text[j]) or text[j] in "ේෙ"
            if left_ok and right_ok and not any(used[i:j]):
                out.append(idx[k]); used[i:j] = [True] * (j - i)
            start = j
    return list(dict.fromkeys(out))


# ------------------------------------------------------------------ statistics
def cooc(F, fids):
    c1, c2 = Counter(), Counter()
    for f in fids:
        s = sorted(F.get(f, ()))
        c1.update(s)
        c2.update(combinations(s, 2))
    return c1, c2


def pmi(a, b, c1, c2, N):
    k = c2.get((a, b) if a < b else (b, a), 0)
    if not k:
        return -1.0
    return math.log(k * N / (c1[a] * c1[b])) / -math.log(k / N)          # normalised PMI


def profiles(F, T, fids, items):
    """context vectors: co-occurring ingredients + treated indications (for paradigmatic similarity)"""
    feats = defaultdict(Counter)
    for f in fids:
        s = F.get(f, set())
        for a in s:
            if a in items:
                for b in s:
                    if b != a:
                        feats[a]["i:" + b] += 1
                for d in T.get(f, ()):
                    feats[a]["d:" + d] += 1
    return feats


def cos(u, v, drop=()):
    keys = (set(u) & set(v)) - set(drop)
    num = sum(u[k] * v[k] for k in keys)
    nu = math.sqrt(sum(x * x for k, x in u.items() if k not in drop))
    nv = math.sqrt(sum(x * x for k, x in v.items() if k not in drop))
    return num / (nu * nv) if nu and nv else 0.0


def auc(pos, neg):
    if not pos or not neg:
        return None
    allv = sorted([(x, 1) for x in pos] + [(x, 0) for x in neg])
    r, s, i = 0.0, 0, 0
    ranks = {}
    while i < len(allv):
        j = i
        while j < len(allv) and allv[j][0] == allv[i][0]:
            j += 1
        for k in range(i, j):
            ranks.setdefault(k, (i + j + 1) / 2)
        i = j
    rp = sum(ranks[k] for k, (_, l) in enumerate(allv) if l)
    return (rp - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


# ------------------------------------------------------------------ A, B: mahākaṣāya
def gana_tests(nodes, fids, F, T, rng):
    g = json.load(open(LEX / "mahakashaya_groups.json"))
    idx, fold = node_index(nodes); canon = Canon()
    c1, c2 = cooc(F, fids); N = len(fids)
    ganas = []
    for vg in g["vargas"]:
        for x in vg["ganas"]:
            mem = [to_node(s, idx, fold, canon) for s in x["substances"]]
            mem = sorted({m for m in mem if m and c1[m] >= 2})
            ganas.append({"name": C.nfc(x["gana_name_si"]), "iast": to_iast(x["gana_name_si"]), "members": mem,
                          "n_listed": len(x["substances"])})
    members = sorted({m for gg in ganas for m in gg["members"]})
    same = {tuple(sorted(p)) for gg in ganas for p in combinations(gg["members"], 2)}
    allp = list(combinations(members, 2))
    prof = profiles(F, T, fids, set(members))
    S_pmi = {p: pmi(*p, c1, c2, N) for p in allp}
    S_cos = {p: cos(prof[p[0]], prof[p[1]], drop=("i:" + p[0], "i:" + p[1])) for p in allp}
    res = {"n_ganas": len(ganas), "n_members_in_kg": len(members), "n_same_pairs": len(same), "n_pairs": len(allp),
           "mapped_per_gana_median": float(np.median([len(gg["members"]) for gg in ganas]))}
    for name, S in (("cooccurrence_npmi", S_pmi), ("context_cosine", S_cos)):
        pos = [S[p] for p in allp if p in same]; neg = [S[p] for p in allp if p not in same]
        a = auc(pos, neg)
        perm = []
        lab = [p in same for p in allp]
        vals = [S[p] for p in allp]
        for _ in range(200):
            rng.shuffle(lab)
            perm.append(auc([v for v, l in zip(vals, lab) if l], [v for v, l in zip(vals, lab) if not l]))
        res[name] = {"auc_same_gana": a, "perm_mean": float(np.mean(perm)),
                     "p_perm": (1 + sum(x >= a for x in perm)) / 201,
                     "mean_same": float(np.mean(pos)), "mean_other": float(np.mean(neg))}
    # B: indication gaṇas
    ic = IndCanon()
    by_ind = []
    for gg in ganas:
        if gg["name"] not in GANA_IND or len(gg["members"]) < 2:
            continue
        concepts = set()
        for s in GANA_IND[gg["name"]]:
            concepts |= set(ic.map(s).get("concepts", [])) | {s}
        tf = [f for f in fids if T.get(f, set()) & concepts]
        if len(tf) < 5:
            continue
        of = [f for f in fids if f not in set(tf)]
        lifts = {}
        for z in [k for k, v in c1.items() if v >= 3]:
            a = sum(z in F.get(f, ()) for f in tf); b = sum(z in F.get(f, ()) for f in of)
            lifts[z] = math.log(((a + .5) / (len(tf) - a + .5)) / ((b + .5) / (len(of) - b + .5)))
        mem = [m for m in gg["members"] if m in lifts]
        a_ = auc([lifts[m] for m in mem], [v for k, v in lifts.items() if k not in mem])
        top = sorted(lifts, key=lambda z: -lifts[z])[:10]
        by_ind.append({"gana": gg["name"], "gana_iast": gg["iast"], "indication": sorted(concepts)[:3],
                       "n_formulas_treating": len(tf), "members_tested": len(mem),
                       "auc_members_by_indication_lift": a_,
                       "members_mean_logodds": float(np.mean([lifts[m] for m in mem])) if mem else None,
                       "top_enriched_ingredients": [(nodes[z]["surface"], round(lifts[z], 2), z in mem) for z in top]})
    aucs = [x["auc_members_by_indication_lift"] for x in by_ind if x["auc_members_by_indication_lift"] is not None]
    res["indication_ganas"] = {"n_tested": len(by_ind), "mean_auc": float(np.mean(aucs)) if aucs else None,
                               "n_auc_gt_0_5": sum(a > .5 for a in aucs), "by_gana": by_ind}
    return res, ganas


# ------------------------------------------------------------------ C: pratinidhi
def pratinidhi_test(nodes, fids, F, T):
    p = json.load(open(LEX / "pratinidhi_lookup.json"))
    idx, fold = node_index(nodes); canon = Canon()
    c1, c2 = cooc(F, fids); N = len(fids)
    cand = sorted(k for k, v in c1.items() if v >= 2)
    prof = profiles(F, T, fids, set(cand))
    rules = []
    for e in p["entries"]:
        lhs = to_node(e["lhs_si"], idx, fold, canon) or (to_node(e.get("lhs_alt_si"), idx, fold, canon) if e.get("lhs_alt_si") else None)
        rhs = [r for r in find_all(e["rhs_si"], idx) if r != lhs]
        if lhs and lhs in prof and any(r in prof for r in rhs):
            rules.append((e["num"], lhs, [r for r in rhs if r in prof]))
    out = {"n_rules": len(p["entries"]), "n_testable": len(rules)}
    scorers = {
        "context_cosine": lambda a, b: cos(prof[a], prof[b], drop=("i:" + a, "i:" + b)),
        "cooccurrence_npmi": lambda a, b: pmi(a, b, c1, c2, N),
        "popularity": lambda a, b: c1[b],
    }
    for name, sc in scorers.items():
        rr, h1, h10 = [], 0, 0
        for _, a, rhs in rules:
            scores = sorted(((sc(a, b), b) for b in cand if b != a), key=lambda x: -x[0])
            ranks = [i + 1 for i, (_, b) in enumerate(scores) if b in rhs]
            r = min(ranks); rr.append(1 / r); h1 += r == 1; h10 += r <= 10
        out[name] = {"MRR": float(np.mean(rr)), "Hits@1": h1 / len(rules), "Hits@10": h10 / len(rules)}
    out["random_MRR"] = float(np.mean([sum(1 / k for k in range(1, len(cand))) / len(cand)]))
    obs = [c2.get(tuple(sorted((a, r))), 0) for _, a, rhs in rules for r in rhs]
    exp = [c1[a] * c1[r] / N for _, a, rhs in rules for r in rhs]
    out["substitutes_cooccur"] = {"observed": int(sum(obs)), "expected_if_independent": round(float(sum(exp)), 1),
                                  "pairs_never_together": sum(o == 0 for o in obs), "n_pairs": len(obs)}
    out["examples"] = []
    for num, a, rhs in rules[:200]:
        sc = scorers["context_cosine"]
        top = sorted(((sc(a, b), b) for b in cand if b != a), key=lambda x: -x[0])[:5]
        out["examples"].append({"rule": num, "lhs": nodes[a]["surface"], "listed_substitutes": [nodes[r]["surface"] for r in rhs],
                                "top5_by_context": [nodes[b]["surface"] for _, b in top],
                                "rank_of_listed": min(i + 1 for i, (_, b) in enumerate(
                                    sorted(((sc(a, b), b) for b in cand if b != a), key=lambda x: -x[0])) if b in rhs)})
    return out


# ------------------------------------------------------------------ D: doṣa
def dosha_assoc(nodes, fids, F, T, DOS):
    out = {"formulas_with_dosha": sum(1 for f in fids if DOS.get(f)), "dosha_counts": Counter(d for f in fids for d in DOS.get(f, ()))}
    N = len(fids)
    for kind, getter, minc in (("indication", lambda f: T.get(f, ()), 5), ("ingredient", lambda f: F.get(f, ()), 8)):
        cnt = Counter(x for f in fids for x in getter(f))
        tab = {}
        for d in DOSHAS:
            fd = [f for f in fids if d in DOS.get(f, ())]
            if len(fd) < 8:
                continue
            rows = []
            for x, n in cnt.items():
                if n < minc or (kind == "indication" and (dosha_norm(x) in DOSHAS or x in ("පිත්ත", "කඵ", "වාත", "සන්නි", "රක්ත"))):
                    continue
                a = sum(x in getter(f) for f in fd)
                lift = (a / len(fd)) / (n / N)
                if a >= 3:
                    rows.append((x if kind == "indication" else nodes[x]["surface"], round(lift, 2), a))
            tab[d] = sorted(rows, key=lambda r: -r[1])[:12]
        out[kind] = tab
    out["dosha_counts"] = dict(out["dosha_counts"])
    return out


# ------------------------------------------------------------------ E: rules + completion
def train_stats(F, T, train):
    inv = defaultdict(set)
    for f in train:
        for z in F.get(f, ()):
            inv[z].add(f)
    indinv = defaultdict(set)
    for f in train:
        for d in T.get(f, ()):
            indinv[d].add(f)
    return inv, indinv


def candidates_features(S, D, inv, indinv, Fsets, gana_of, pop, N, items):
    """features of every candidate z (not in S) for a partial formula S treating D"""
    feat = defaultdict(lambda: np.zeros(8))
    for x in S:
        fx = inv.get(x, set())
        if len(fx) < 2:
            continue
        cnt = Counter(z for f in fx for z in Fsets[f])
        for z, k in cnt.items():
            if z in S or k < 2:
                continue
            c = k / len(fx)
            v = feat[z]; v[0] = max(v[0], c); v[1] = 1 - (1 - v[1]) * (1 - c)
    for x, y in combinations(sorted(S), 2):
        fxy = inv.get(x, set()) & inv.get(y, set())
        if len(fxy) < 3:
            continue
        cnt = Counter(z for f in fxy for z in Fsets[f])
        for z, k in cnt.items():
            if z in S or k < 2:
                continue
            c = k / len(fxy); v = feat[z]; v[2] = max(v[2], c); v[3] = 1 - (1 - v[3]) * (1 - c)
    for d in D:
        fd = indinv.get(d, set())
        if len(fd) < 3:
            continue
        cnt = Counter(z for f in fd for z in Fsets[f])
        for z, k in cnt.items():
            if z in S or k < 2:
                continue
            c = k / len(fd); v = feat[z]; v[4] = max(v[4], c); v[5] = 1 - (1 - v[5]) * (1 - c)
    gS = Counter(g for x in S for g in gana_of.get(x, ()))
    for z in items:
        if z in S:
            continue
        sh = sum(gS[g] for g in gana_of.get(z, ()))
        if sh or z in feat:
            v = feat[z]; v[6] = math.log1p(sh); v[7] = math.log((pop.get(z, 0) + 1) / N)
    for z in feat:
        feat[z][7] = math.log((pop.get(z, 0) + 1) / N)
    return feat


def completion(nodes, fids, F, T, ganas, rng, exclude_bulk):
    from sklearn.linear_model import LogisticRegression
    gana_of = defaultdict(set)
    for i, g in enumerate(ganas):
        for m in g["members"]:
            gana_of[m].add(i)
    usable = [f for f in fids if len(F.get(f, ())) >= 3]
    order = usable[:]; rng.shuffle(order)
    folds = [order[k::5] for k in range(5)]
    systems = ["popularity", "item_kNN", "rules_pair", "rules_pair+triple", "rules+indication", "rules+indication+gana", "learned_ranker"]
    ranks = {s: [] for s in systems}
    learned_coef = []
    for k in range(5):
        test = set(folds[k]); train = [f for f in fids if f not in test]
        Fsets = {f: F.get(f, set()) for f in train}
        inv, indinv = train_stats(F, T, train)
        pop = {z: len(v) for z, v in inv.items()}
        items = [z for z, v in pop.items() if v >= 2]
        itemset = set(items)
        # item-kNN vectors (binary formula incidence, cosine)
        def knn_score(S):
            sc = Counter()
            for x in S:
                fx = inv.get(x, set())
                if not fx:
                    continue
                cnt = Counter(z for f in fx for z in Fsets[f])
                for z, kk in cnt.items():
                    if z not in S:
                        sc[z] += kk / math.sqrt(len(fx) * pop[z])
            return sc
        # learned ranker: training samples from leave-one-out on (a sample of) training formulas
        X, y = [], []
        tr_sample = [f for f in train if len(F.get(f, ())) >= 3]
        rng.shuffle(tr_sample)
        for f in tr_sample[:250]:
            Sf = F[f]
            for z in rng.sample(sorted(Sf), min(2, len(Sf))):
                if z not in itemset:
                    continue
                S = Sf - {z}
                inv2 = {a: (b - {f}) for a, b in inv.items()}           # remove f itself (no leakage)
                ind2 = {a: (b - {f}) for a, b in indinv.items()}
                feats = candidates_features(S, T.get(f, set()), inv2, ind2, Fsets, gana_of, pop, len(train), items)
                if z in feats:
                    X.append(feats[z]); y.append(1)
                negs = [c for c in feats if c != z]
                for c in rng.sample(negs, min(10, len(negs))):
                    X.append(feats[c]); y.append(0)
        clf = LogisticRegression(max_iter=2000, C=1.0).fit(np.array(X), np.array(y))
        learned_coef.append(clf.coef_[0].tolist())
        for f in test:
            Sf = F[f]
            for z in sorted(Sf):
                if z not in itemset or (exclude_bulk and z in BULK):
                    continue
                S = Sf - {z}; D = T.get(f, set())
                feats = candidates_features(S, D, inv, indinv, Fsets, gana_of, pop, len(train), items)
                cands = [c for c in items if c not in S]

                def rank(scorefn):
                    sz = scorefn(z)
                    return 1 + sum(1 for c in cands if c != z and scorefn(c) > sz) + 0.5 * sum(
                        1 for c in cands if c != z and scorefn(c) == sz)
                zero = np.zeros(8)
                fv = lambda c: feats.get(c, zero)
                kn = knn_score(S)
                ranks["popularity"].append(rank(lambda c: pop.get(c, 0)))
                ranks["item_kNN"].append(rank(lambda c: kn.get(c, 0) + 1e-6 * pop.get(c, 0)))
                ranks["rules_pair"].append(rank(lambda c: fv(c)[1] + 1e-6 * pop.get(c, 0)))
                ranks["rules_pair+triple"].append(rank(lambda c: 1 - (1 - fv(c)[1]) * (1 - fv(c)[3]) + 1e-6 * pop.get(c, 0)))
                ranks["rules+indication"].append(rank(lambda c: 1 - (1 - fv(c)[1]) * (1 - fv(c)[3]) * (1 - fv(c)[5]) + 1e-6 * pop.get(c, 0)))
                ranks["rules+indication+gana"].append(rank(lambda c: 1 - (1 - fv(c)[1]) * (1 - fv(c)[3]) * (1 - fv(c)[5]) * (1 - 0.2 * min(fv(c)[6], 2)) + 1e-6 * pop.get(c, 0)))
                M = np.array([fv(c) if c in feats else np.r_[zero[:7], math.log((pop.get(c, 0) + 1) / len(train))] for c in cands])
                s = dict(zip(cands, clf.decision_function(M)))
                ranks["learned_ranker"].append(rank(lambda c: s[c]))
    out = {}
    for s, r in ranks.items():
        r = np.array(r)
        out[s] = {"n_queries": int(len(r)), "MRR": float(np.mean(1 / r)), "Hits@1": float(np.mean(r <= 1)),
                  "Hits@5": float(np.mean(r <= 5)), "Hits@10": float(np.mean(r <= 10)), "median_rank": float(np.median(r))}
    out["learned_coefficients_mean"] = dict(zip(["pair_max", "pair_noisyor", "triple_max", "triple_noisyor",
                                                 "indication_max", "indication_noisyor", "shared_gana", "log_popularity"],
                                                np.mean(learned_coef, 0).round(3).tolist()))
    # paired bootstrap: learned ranker vs item-kNN and vs rules without gana
    rr = {s: 1 / np.array(ranks[s]) for s in systems}
    bs = {}
    for a, b in (("learned_ranker", "item_kNN"), ("rules+indication", "item_kNN"), ("rules+indication+gana", "rules+indication")):
        d = rr[a] - rr[b]; boot = [np.mean(d[rng_np.integers(0, len(d), len(d))]) for _ in range(2000)]
        bs[f"{a} - {b}"] = [round(float(d.mean()), 4)] + np.percentile(boot, [2.5, 97.5]).round(4).tolist()
    out["paired_bootstrap_MRR"] = bs
    return out


def top_rules(nodes, fids, F, T, k=40):
    c1, c2 = cooc(F, fids); N = len(fids)
    rules = []
    for (a, b), n in c2.items():
        if n < 8:
            continue
        for x, z in ((a, b), (b, a)):
            conf = n / c1[x]; lift = conf / (c1[z] / N)
            if conf >= 0.6 and lift >= 3 and z not in BULK and x not in BULK:
                rules.append({"rule": f"contains(F,{nodes[x]['surface']}) -> contains(F,{nodes[z]['surface']})",
                              "iast": f"{to_iast(nodes[x]['surface'])} -> {to_iast(nodes[z]['surface'])}",
                              "support": n, "confidence": round(conf, 3), "lift": round(lift, 2)})
    dcnt = Counter(d for f in fids for d in T.get(f, ()))
    ind = []
    for d, nd in dcnt.items():
        if nd < 10:
            continue
        fd = [f for f in fids if d in T.get(f, ())]
        cz = Counter(z for f in fd for z in F.get(f, ()))
        for z, n in cz.items():
            conf = n / nd; lift = conf / (c1[z] / N)
            if n >= 6 and lift >= 2.5 and z not in BULK:
                ind.append({"rule": f"treats(F,{d}) -> contains(F,{nodes[z]['surface']})",
                            "iast": f"{to_iast(d)} -> {to_iast(nodes[z]['surface'])}",
                            "support": n, "confidence": round(conf, 3), "lift": round(lift, 2)})
    return {"ingredient_rules": sorted(rules, key=lambda r: -r["lift"] * r["support"])[:k],
            "indication_rules": sorted(ind, key=lambda r: -r["lift"] * r["support"])[:k]}


rng_np = np.random.default_rng(0)


def main():
    rng = random.Random(42)
    nodes, fids, F, T, DOS = load()
    res = {"n_formulas": len(fids), "formulas_with_ingredients": sum(1 for f in fids if F.get(f)),
           "mean_ingredients": float(np.mean([len(F.get(f, ())) for f in fids])),
           "formulas_with_indication_concepts": sum(1 for f in fids if T.get(f))}
    print("A/B mahākaṣāya ...", flush=True)
    res["A_B_mahakashaya"], ganas = gana_tests(nodes, fids, F, T, rng)
    print("C pratinidhi ...", flush=True)
    res["C_pratinidhi"] = pratinidhi_test(nodes, fids, F, T)
    print("D doṣa ...", flush=True)
    res["D_dosha"] = dosha_assoc(nodes, fids, F, T, DOS)
    print("E completion ...", flush=True)
    res["E_completion_all"] = completion(nodes, fids, F, T, ganas, random.Random(7), exclude_bulk=False)
    res["E_completion_no_bulk"] = completion(nodes, fids, F, T, ganas, random.Random(7), exclude_bulk=True)
    C.dump(res, C.OUT / "formulation_logic.json")
    C.dump(top_rules(nodes, fids, F, T), KG / "formulation_rules.json")
    s = {k: v for k, v in res.items() if not isinstance(v, dict)}
    print(json.dumps(s, ensure_ascii=False))


if __name__ == "__main__":
    main()
