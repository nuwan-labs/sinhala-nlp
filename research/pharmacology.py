"""Test every traditional TREATS claim against modern pharmacology.

    python -m research.pharmacology
        -> research/out/pharmacology_summary.json        (aggregate numbers only; commit-safe)
        -> research/kg/pharmacology_claims.json          (per-claim results, gene-level, no compound detail; commit-safe)
        -> research/kg/pharmacology_claims_private.json  (adds IMPPAT compound ids per path; git-ignored, CC BY-NC-ND)
        cache: data/external/opentargets/*.json          (every Open Targets API response)

Path.  A TREATS edge  formula F -> indication I  is testable when I has an ICD-11 TM2 code whose
biomedical counterpart (tm2_bio_map.json: MONDO / HPO) resolves to an Open Targets (OT) disease D.
F reaches D when an identified ingredient of F (identity_map tier confirmed or curated; `candidate`
added only in a sensitivity run) has IMPPAT 3 phytochemicals (plant part matched to the part named on
the formula->ingredient edge when IMPPAT has that part, otherwise all parts, flagged part_matched=False)
whose reported human targets (Ensembl genes, IMPPAT target table: ChEMBL / BindingDB / NPASS) include a
gene g with OT association score(g, D) >= t.  OT scores are the indirect (ontology-propagated)
target-disease associations, restricted to the 1,941 genes that appear in the IMPPAT target table.
Three score variants: `overall` (OT harmonic sum), `nolit` (max over non-literature datatypes, so
pure Europe PMC text-mining cannot make a path) and `clinical` (the `clinical` datatype: the gene is the
target of a drug in clinical use or trial for D).  Thresholds t in {0.1, 0.3, 0.5}.  The best path per
edge (ingredient, compound, gene, score) is recorded.

Null model.  Ingredients hit hundreds of genes, so "a path exists" is near-trivial for broad diseases.
The in-scope (formula, disease) claim pairs form a bipartite graph; the null permutes the disease labels
across pairs (formula and disease degrees preserved), N_PERM times, and recomputes the path count.
Per disease and overall: observed path rate, null mean rate, enrichment = observed / null, empirical
one-sided p = (1 + #null >= observed) / (1 + N_PERM), Benjamini-Hochberg q across diseases.  The same
permutation is applied to the mean best-path score (a threshold-free statistic).  A claim
"has mechanistic support" only if its disease beats the null (q < 0.05), not merely if a path exists.

Ingredient-indication pairs.  Over the formulas with at least one in-scope claim (N), ingredient i and
disease D co-occur in k formulas; over-representation is a hypergeometric test (N, n_i, n_D, k), BH
corrected.  Mechanistic specificity of i for D is a gene-set test: of i's x target genes, how many have
score >= 0.3 for D, against the 1,941-gene IMPPAT target universe (hypergeometric, BH corrected).
Supported pair: co-occurrence q < 0.1 and gene-set q < 0.05.  Untested hypothesis: co-occurrence q < 0.1
with k >= 3 but no path (no target gene with score >= 0.3) or a path that is not specific (gene q >= 0.1).
Pairs whose ingredient has no identity or no IMPPAT targets are listed separately as untestable.
"""
from __future__ import annotations

import csv
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import requests
from scipy.stats import hypergeom

from . import common as C
from .bridge_compounds import PART
from .translit import to_iast

KG = C.ROOT / "research" / "kg"
IMP = C.DATA / "external" / "imppat"
CACHE = C.DATA / "external" / "opentargets"
OT_URL = "https://api.platform.opentargets.org/api/v4/graphql"
H = {"User-Agent": "AcademicKGBuilder/0.1 (low-volume academic research; python-requests)"}
THRESH = (0.1, 0.3, 0.5)
VARIANTS = ("overall", "nolit", "clinical")
N_PERM = 10000
GS_T = 0.3
U_SIZE = [0]
SUPPORT_KEYS = ("overall@0.3", "overall@score", f"geneset@{GS_T}")   # a disease beats the null on any (BH q < 0.05)
ING_TYPES = ("CONTAINS", "TAKEN_WITH", "USES_IN_PREPARATION")
MAIN_TIERS = ("confirmed", "curated")
NON_BOTANICAL = {"ing:ජලය"}   # water (vehicle); minerals and animal products are flagged by node category


# ---------------------------------------------------------------- Open Targets
def ot_post(query, variables, key):
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f"{key}.json"
    if p.exists():
        return json.loads(p.read_text())
    for attempt in range(5):
        try:
            r = requests.post(OT_URL, json={"query": query, "variables": variables}, headers=H, timeout=120)
            if r.status_code == 200 and "errors" not in r.json():
                p.write_text(json.dumps(r.json()))
                time.sleep(0.4)
                return r.json()
            err = r.text[:300]
        except requests.RequestException as e:
            err = str(e)
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Open Targets failed for {key}: {err}")


Q_DIS = "query($id:String!){disease(efoId:$id){id name}}"
Q_SEARCH = "query($q:String!){search(queryString:$q,entityNames:[\"disease\"],page:{index:0,size:5}){hits{id name}}}"
Q_ASSOC = """query($id:String!,$bs:[String!],$i:Int!){disease(efoId:$id){id name
 associatedTargets(Bs:$bs,page:{index:$i,size:1000}){count rows{target{id approvedSymbol} score
 datatypeScores{id score}}}}}"""


# Hand-chosen OT stand-ins for MONDO/HP ids absent from OT and with no exact-name search hit
# (OT search results inspected by hand; relation to the original term in the comment).
MANUAL_OT = {"HP:0002019": "MONDO_0002203",    # Constipation -> constipation disorder (exact)
             "HP:0000709": "MONDO_0005485",    # Psychosis -> psychotic disorder (exact)
             "HP:0010628": "MONDO_0005665",    # Facial palsy -> Bell's palsy (narrower)
             "HP:0000473": "MONDO_0000481",    # Torticollis -> cervical dystonia (close)
             "HP:0000964": "MONDO_0004980",    # Eczematoid dermatitis -> atopic eczema (narrower)
             "MONDO:0004920": "EFO_1001859",   # hydrocele -> testicular hydrocele (narrower)
             "MONDO:0015766": "MONDO_0007014", # cholera -> vibrio infectious disease (broader)
             "HP:0040311": "MONDO_0008383"}    # Symmetric polyarthritis -> rheumatoid arthritis (related)


def resolve_disease(curie, label):
    """MONDO:0005027 -> MONDO_0005027 if OT knows it, else the OT search hit whose name equals the label,
    else a hand-checked stand-in (MANUAL_OT), else unresolved."""
    oid = curie.replace(":", "_")
    d = ot_post(Q_DIS, {"id": oid}, f"disease_{oid}")["data"]["disease"]
    if d:
        return d["id"], d["name"], "direct"
    hits = ot_post(Q_SEARCH, {"q": label}, f"search_{oid}")["data"]["search"]["hits"]
    for h in hits:
        if h["name"].lower() == label.lower():
            return h["id"], h["name"], "search_exact"
    if curie in MANUAL_OT:
        m = MANUAL_OT[curie]
        d = ot_post(Q_DIS, {"id": m}, f"disease_{m}")["data"]["disease"]
        if d:
            return d["id"], d["name"], "manual_standin"
    return None, None, "unresolved"


def associations(did, genes):
    """gene -> {overall, nolit, clinical, datatypes} for genes in the IMPPAT universe."""
    out = {}
    genes = sorted(genes)
    for c in range(0, len(genes), 1000):
        bs = genes[c:c + 1000]
        i = 0
        while True:
            d = ot_post(Q_ASSOC, {"id": did, "bs": bs, "i": i}, f"assoc_{did}_{c // 1000}_{i}")["data"]["disease"]
            rows = d["associatedTargets"]["rows"]
            for r in rows:
                dt = {x["id"]: x["score"] for x in r["datatypeScores"]}
                out[r["target"]["id"]] = {"overall": r["score"],
                                          "nolit": max([v for k, v in dt.items() if k != "literature"], default=0.0),
                                          "clinical": dt.get("clinical", 0.0), "datatypes": dt}
            if len(rows) < 1000:
                break
            i += 1
    return out


# ---------------------------------------------------------------- helpers
def tsv(name):
    with open(IMP / name, encoding="utf-8") as fh:
        yield from csv.DictReader(fh, delimiter="\t")


def bh(p):
    p = np.asarray(p, float)
    if len(p) == 0:
        return p
    o = np.argsort(p)
    q = p[o] * len(p) / np.arange(1, len(p) + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty_like(q)
    out[o] = np.minimum(q, 1.0)
    return out


def r3(x):
    return None if x is None else round(float(x), 4)


# ---------------------------------------------------------------- build profiles
def load():
    nodes = {n["id"]: n for n in C.read_jsonl(KG / "nodes.jsonl")}
    edges = list(C.read_jsonl(KG / "edges.jsonl"))
    idm = {r["id"]: r for r in json.load(open(KG / "identity_map.json"))["map"]}
    bio = json.load(open(KG / "tm2_bio_map.json"))["map"]
    return nodes, edges, idm, bio


def imppat_tables(plant_ids):
    assoc = defaultdict(lambda: defaultdict(set))
    for r in tsv("IMPPAT_Phytochemical_Plant_Association.tsv"):
        if r["Plant_identifier"] in plant_ids:
            assoc[r["Plant_identifier"]][r["Plant_part"] or "unspecified"].add(r["IMPPAT_Phytochemical_identifier"])
    targets, sym, universe = defaultdict(set), {}, set()
    for r in tsv("Target_IMPPAT_Phytochemicals.tsv"):
        g = r["Gene_identifier"]
        if not g.startswith("ENSG"):
            continue
        universe.add(g)
        sym[g] = r["HGNC_Symbol"]
        targets[r["IMPPAT_Phytochemical_identifier"]].add(g)
    return assoc, targets, sym, universe


def formula_profiles(edges, idm, tiers, assoc, targets):
    """formula -> gene -> list of (ingredient, compound, part_matched);  ingredient -> gene set (all its uses)."""
    prof = defaultdict(lambda: defaultdict(list))
    ing_genes = defaultdict(set)
    stats = Counter()
    form_has_ident, form_has_targets = set(), set()
    for e in edges:
        if e["type"] not in ING_TYPES:
            continue
        r = idm.get(e["dst"])
        if not r or r["tier"] not in tiers or not r.get("imppat"):
            continue
        form_has_ident.add(e["src"])
        d = assoc.get(r["imppat"], {})
        if not d:
            continue
        want = set().union(*[PART.get(p, set()) for p in (e.get("part") or [])])
        hit = set().union(*[d[p] for p in want if p in d]) if want else set()
        matched = bool(hit)
        phy = hit or set().union(*d.values())
        for c in phy:
            for g in targets.get(c, ()):
                prof[e["src"]][g].append((e["dst"], c, matched))
                ing_genes[e["dst"]].add(g)
        if any(targets.get(c) for c in phy):
            form_has_targets.add(e["src"])
    return prof, ing_genes, form_has_ident, form_has_targets


def best_path(gene_prov, scores, variant):
    best, bg = 0.0, None
    for g in gene_prov:
        s = scores.get(g)
        if s and s[variant] > best:
            best, bg = s[variant], g
    if bg is None:
        return 0.0, None, None
    prov = sorted(gene_prov[bg], key=lambda x: (not x[2], x[0], x[1]))
    return best, bg, prov


# ---------------------------------------------------------------- null model
def permutation_test(fi, di, M, n_d, rng):
    """fi, di: claim pairs (formula index, disease index); M[f, d]: statistic (0/1 or score).
    Returns observed sum per disease, null mean, empirical p (per disease), plus overall."""
    obs = np.bincount(di, weights=M[fi, di], minlength=n_d)
    ge = np.zeros(n_d)
    nsum = np.zeros(n_d)
    tot_obs = obs.sum()
    tot_null = np.empty(N_PERM)
    for k in range(N_PERM):
        dp = di[rng.permutation(len(di))]
        s = np.bincount(dp, weights=M[fi, dp], minlength=n_d)
        nsum += s
        ge += s >= obs - 1e-12
        tot_null[k] = s.sum()
    p = (1 + ge) / (1 + N_PERM)
    p_tot = (1 + (tot_null >= tot_obs - 1e-12).sum()) / (1 + N_PERM)
    return obs, nsum / N_PERM, p, tot_obs, tot_null, p_tot


def run_scope(edges, nodes, idm, tiers, assoc, targets, dis_of_ind, scores, dlist, label, rng, treats_filter=None):
    """Path test for one configuration.  Returns (summary dict, per-edge, per-disease, M matrices, context)."""
    prof, ing_genes, f_ident, f_targ = formula_profiles(edges, idm, tiers, assoc, targets)
    treats = [e for e in edges if e["type"] == "TREATS" and (treats_filter is None or treats_filter(e))]
    funnel = Counter()
    for e in treats:
        funnel["treats_edges"] += 1
        d = dis_of_ind.get(e["dst"])
        if not d:
            continue
        funnel["indication_has_ot_disease"] += 1
        if e["src"] not in f_ident:
            continue
        funnel["formula_has_identified_ingredient"] += 1
        if e["src"] not in f_targ:
            continue
        funnel["ingredient_has_imppat_targets"] += 1
    forms = sorted(f_targ)
    fidx = {f: i for i, f in enumerate(forms)}
    didx = {d: i for i, d in enumerate(dlist)}
    genes = sorted({g for f in forms for g in prof[f]})
    gidx = {g: i for i, g in enumerate(genes)}
    FG = np.zeros((len(forms), len(genes)), bool)
    for f in forms:
        FG[fidx[f], [gidx[g] for g in prof[f]]] = True
    M = {}
    for v in VARIANTS:
        S = np.array([[scores[d].get(g, {}).get(v, 0.0) for d in dlist] for g in genes])   # genes x diseases
        M[v] = np.stack([(FG * S[:, j]).max(1) for j in range(len(dlist))], 1)
    # gene-set specificity: -log10 hypergeometric p that F's targets are enriched for D's genes (overall >= 0.3)
    HI = np.array([[scores[d].get(g, {}).get("overall", 0.0) >= GS_T for d in dlist] for g in genes], float)
    m_d = np.array([sum(1 for s in scores[d].values() if s["overall"] >= GS_T) for d in dlist])
    X = FG.astype(float) @ HI
    k_f = FG.sum(1)
    GS = np.zeros_like(X)
    for j in range(len(dlist)):
        GS[:, j] = -hypergeom.logsf(X[:, j] - 1, U_SIZE[0], m_d[j], k_f) / np.log(10)
    GS[X == 0] = 0.0

    class Best(dict):
        def __missing__(self, key):
            f, d, v = key
            self[key] = best_path(prof[f], scores[d], v)
            return self[key]
    best = Best()
    pairs = sorted({(e["src"], dis_of_ind[e["dst"]]) for e in treats
                    if dis_of_ind.get(e["dst"]) and e["src"] in fidx})
    fi = np.array([fidx[f] for f, _ in pairs])
    di = np.array([didx[d] for _, d in pairs])
    funnel["distinct_formula_disease_pairs"] = len(pairs)
    res = {"label": label, "tiers": list(tiers), "funnel": dict(funnel), "overall": {}, "per_disease": {}}
    per_d = defaultdict(dict)
    n_d = len(dlist)
    cnt = np.bincount(di, minlength=n_d)
    stats = [(f"{v}@{t}", M[v] if t == "score" else (M[v] >= t).astype(float))
             for v in VARIANTS for t in THRESH + ("score",)]
    stats.append((f"geneset@{GS_T}", GS))
    stats.append((f"geneset_p05@{GS_T}", (GS >= -np.log10(0.05)).astype(float)))
    for key, Mx in stats:
            obs, nmean, p, to, tn, pt = permutation_test(fi, di, Mx, n_d, rng)
            res["overall"][key] = {"observed_rate": r3(to / len(pairs)), "null_rate": r3(tn.mean() / len(pairs)),
                                   "null_95ci": [r3(np.percentile(tn, 2.5) / len(pairs)), r3(np.percentile(tn, 97.5) / len(pairs))],
                                   "enrichment": r3(to / tn.mean()) if tn.mean() else None, "p_empirical": r3(pt),
                                   "background_rate_all_formulas": r3(Mx[:, di].mean())}
            q = np.ones(n_d)
            tested = np.where(cnt > 0)[0]
            q[tested] = bh(p[tested])
            for j in tested:
                per_d[dlist[j]][key] = {"observed": r3(obs[j] / cnt[j]), "null": r3(nmean[j] / cnt[j]),
                                        "enrichment": r3(obs[j] / nmean[j]) if nmean[j] else None,
                                        "p": r3(p[j]), "q": r3(q[j])}
            res["overall"][key]["n_diseases_q05"] = int(sum(1 for j in tested if q[j] < 0.05))
            res["overall"][key]["n_diseases_tested"] = int(len(tested))
    for j in np.where(cnt > 0)[0]:
        per_d[dlist[j]]["n_formulas"] = int(cnt[j])
    res["per_disease"] = dict(per_d)
    ctx = {"GS": GS, "prof": prof, "ing_genes": ing_genes, "forms": forms, "fidx": fidx, "didx": didx, "M": M,
           "best": best, "pairs": pairs, "treats": treats, "f_targ": f_targ}
    return res, ctx


# ---------------------------------------------------------------- main
def main():
    rng = C.rng(7)
    nodes, edges, idm, bio = load()
    all_tier_plants = {r["imppat"] for r in idm.values() if r["imppat"] and r["tier"] in ("confirmed", "curated", "candidate")}
    assoc, targets, sym, universe = imppat_tables(all_tier_plants)
    U_SIZE[0] = len(universe)

    # indications -> OT disease
    ind_nodes = {k: n for k, n in nodes.items() if n["type"] == "Indication"}
    resolved, dis_of_ind, dis_meta = {}, {}, {}
    for k, n in ind_nodes.items():
        code = (n.get("icd11_tm2") or {}).get("code")
        b = bio.get(code or "", {})
        if not b.get("target"):
            continue
        if b["target"] not in resolved:
            resolved[b["target"]] = resolve_disease(b["target"], b["label"])
        oid, oname, how = resolved[b["target"]]
        if oid:
            dis_of_ind[k] = oid
            m = dis_meta.setdefault(oid, {"ot_name": oname, "source_id": b["target"], "label": b["label"],
                                          "relation": b["relation"], "resolved_by": how, "tm2": set(), "indications": []})
            m["tm2"].add(code)
            m["indications"].append(k)
    dlist = sorted(dis_meta)
    print(f"{len(resolved)} MONDO/HP targets; {len(dlist)} resolved to OT; {len(dis_of_ind)} indication nodes in scope")
    scores = {}
    for d in dlist:
        scores[d] = associations(d, universe)
    for d in dlist:
        for t in THRESH:
            dis_meta[d][f"n_universe_genes_overall@{t}"] = sum(1 for s in scores[d].values() if s["overall"] >= t)

    main_res, ctx = run_scope(edges, nodes, idm, MAIN_TIERS, assoc, targets, dis_of_ind, scores, dlist, "main", rng)
    sens_cand, _ = run_scope(edges, nodes, idm, MAIN_TIERS + ("candidate",), assoc, targets, dis_of_ind, scores, dlist,
                             "with_candidate_tier", rng)
    sens_gold, _ = run_scope(edges, nodes, idm, MAIN_TIERS, assoc, targets, dis_of_ind, scores, dlist, "gold_treats_only",
                             rng, treats_filter=lambda e: e["method"] == "gold")

    # TREATS mass out of scope
    treats_all = [e for e in edges if e["type"] == "TREATS"]
    f_with_treats = {e["src"] for e in treats_all}
    no_tm2 = sum(1 for e in treats_all if not (ind_nodes.get(e["dst"], {}).get("icd11_tm2")))
    tm2_no_bio = sum(1 for e in treats_all if ind_nodes.get(e["dst"], {}).get("icd11_tm2") and e["dst"] not in dis_of_ind)

    # ---------------- per-edge claims
    M, fidx, best = ctx["M"], ctx["fidx"], ctx["best"]
    per_d = main_res["per_disease"]
    claims, claims_priv = [], []
    for e in treats_all:
        d = dis_of_ind.get(e["dst"])
        rec = {"formula": e["src"], "formula_name": nodes[e["src"]]["name"], "indication": e["dst"],
               "indication_norm": ind_nodes.get(e["dst"], {}).get("norm"), "method": e["method"],
               "confidence": r3(e.get("confidence")), "ot_disease": d}
        if not d:
            rec["status"] = "out_of_scope_no_biomedical_counterpart"
            claims.append(rec); claims_priv.append(rec)
            continue
        rec["disease_label"] = dis_meta[d]["ot_name"]
        if e["src"] not in fidx:
            rec["status"] = "untestable_no_identified_ingredient_with_targets"
            claims.append(rec); claims_priv.append(rec)
            continue
        priv = dict(rec)
        for v in VARIANTS:
            s, g, prov = best[(e["src"], d, v)]
            rec[f"best_{v}"] = r3(s)
            rec[f"path_{v}"] = {str(t): bool(s >= t) for t in THRESH}
            if g:
                ings = sorted({p[0] for p in prov})
                rec[f"best_path_{v}"] = {"gene": g, "symbol": sym.get(g), "score": r3(s), "ingredients": ings,
                                         "part_matched": bool(prov[0][2])}
                priv[f"best_path_{v}"] = rec[f"best_path_{v}"] | {
                    "ingredient": prov[0][0], "compound": prov[0][1],
                    "compounds": sorted({p[1] for p in prov})[:10]}
            priv[f"best_{v}"], priv[f"path_{v}"] = rec[f"best_{v}"], rec[f"path_{v}"]
        pdd = per_d.get(d, {})
        rec["disease_beats_null"] = {k: bool(pdd.get(k, {}).get("q", 1) < 0.05) for k in SUPPORT_KEYS}
        rec["geneset_minus_log10_p"] = r3(ctx["GS"][fidx[e["src"]], ctx["didx"][d]])
        rec["status"] = ("supported" if rec["path_overall"]["0.3"] and any(rec["disease_beats_null"].values())
                         else "path_not_above_null" if rec["path_overall"]["0.3"] else "no_path@0.3")
        priv.update({k: rec[k] for k in ("disease_beats_null", "geneset_minus_log10_p", "status")})
        claims.append(rec); claims_priv.append(priv)

    # ---------------- disease-level table
    disease_rows = []
    for d in dlist:
        pd_ = per_d.get(d)
        m = dis_meta[d]
        n_edges = sum(1 for e in treats_all if dis_of_ind.get(e["dst"]) == d)
        n_forms_any = len({e["src"] for e in treats_all if dis_of_ind.get(e["dst"]) == d})
        row = {"ot_disease": d, "label": m["ot_name"], "source_id": m["source_id"], "source_label": m["label"], "relation": m["relation"], "resolved_by": m["resolved_by"],
               "tm2": sorted(m["tm2"]), "indications": [{"id": i, "norm": ind_nodes[i]["norm"],
                                                          "iast": to_iast(ind_nodes[i]["norm"])} for i in m["indications"]],
               "n_treats_edges": n_edges, "n_formulas_claiming": n_forms_any,
               "universe_genes_at": {str(t): m[f"n_universe_genes_overall@{t}"] for t in THRESH}}
        if pd_:
            row["n_formulas_tested"] = pd_["n_formulas"]
            row["tests"] = {k: v for k, v in pd_.items() if k != "n_formulas"}
            # most frequent best-path genes among this disease's formulas
            gc = Counter()
            for f, dd in ctx["pairs"]:
                if dd == d:
                    s, g, _ = best[(f, d, "overall")]
                    if g and s >= 0.3:
                        gc[sym.get(g, g)] += 1
            row["top_best_path_genes@0.3"] = gc.most_common(5)
        disease_rows.append(row)

    def supported_d(r):
        t = r.get("tests", {})
        return any(t.get(k, {}).get("q", 1) < 0.05 for k in SUPPORT_KEYS)

    # ---------------- ingredient-indication pairs
    pair_forms = defaultdict(set)
    for e in treats_all:
        d = dis_of_ind.get(e["dst"])
        if d:
            pair_forms[d].add(e["src"])
    N_set = set().union(*pair_forms.values())
    N = len(N_set)
    ing_forms = defaultdict(set)
    for e in edges:
        if e["type"] in ING_TYPES and e["src"] in N_set:
            ing_forms[e["dst"]].add(e["src"])
    U = len(universe)
    ing_genes = ctx["ing_genes"]
    prs = []
    for d, fd in pair_forms.items():
        high = {g for g, s in scores[d].items() if s["overall"] >= 0.3}
        for i, fi_ in ing_forms.items():
            k = len(fd & fi_)
            if k < 2:
                continue
            n_i = len(fi_)
            p_co = hypergeom.sf(k - 1, N, n_i, len(fd))
            r = idm.get(i) or {}
            row = {"ingredient": i, "surface": nodes[i]["surface"], "iast": to_iast(nodes[i]["surface"]),
                   "taxon": r.get("taxon"), "tier": r.get("tier"), "ot_disease": d, "disease_label": dis_meta[d]["ot_name"],
                   "k_formulas": k, "n_ingredient_formulas": n_i, "n_disease_formulas": len(fd),
                   "expected": r3(n_i * len(fd) / N), "co_enrichment": r3(k / (n_i * len(fd) / N)), "p_cooccur": float(p_co)}
            G = ing_genes.get(i)
            if r.get("tier") in MAIN_TIERS and G:
                x = len(G & high)
                best_s = max((scores[d][g]["overall"] for g in G if g in scores[d]), default=0.0)
                bg = max((g for g in G if g in scores[d]), key=lambda g: scores[d][g]["overall"], default=None)
                row.update({"n_target_genes": len(G), "n_genes_score>=0.3": x, "n_universe_genes_score>=0.3": len(high),
                            "best_score": r3(best_s), "best_gene": sym.get(bg) if bg else None,
                            "p_gene": float(hypergeom.sf(x - 1, U, len(high), len(G))) if x else 1.0,
                            "testable": True})
            else:
                row["testable"] = False
                cat = nodes[i].get("category") or r.get("category")
                row["why_untestable"] = (f"non-botanical ({cat})" if cat in ("mineral", "animal_origin") or i in NON_BOTANICAL
                                         else "candidate tier only" if r.get("tier") == "candidate"
                                         else "no identity" if r.get("tier") not in MAIN_TIERS
                                         else "no IMPPAT compounds with targets")
            prs.append(row)
    qc = bh([r["p_cooccur"] for r in prs])
    for r, q in zip(prs, qc):
        r["q_cooccur"] = float(q)
    tst = [r for r in prs if r["testable"]]
    qg = bh([r["p_gene"] for r in tst])
    for r, q in zip(tst, qg):
        r["q_gene"] = float(q)
    for r in prs:
        enriched = r["q_cooccur"] < 0.1
        if not r["testable"]:
            r["status"] = "untestable" + ("_enriched" if enriched else "")
        elif enriched and r["q_gene"] < 0.05:
            r["status"] = "supported"
        elif enriched and r["k_formulas"] >= 3 and r["n_genes_score>=0.3"] == 0:
            r["status"] = "untested_hypothesis_no_path"
        elif enriched and r["k_formulas"] >= 3 and r["q_gene"] >= 0.1:
            r["status"] = "untested_hypothesis_path_not_specific"
        elif r["q_gene"] < 0.05:
            r["status"] = "mechanism_without_corpus_enrichment"
        else:
            r["status"] = "other"
        for kk in ("p_cooccur", "q_cooccur", "p_gene", "q_gene"):
            if kk in r:
                r[kk] = float(f"{r[kk]:.3g}")
    prs.sort(key=lambda r: (r["q_cooccur"], -r["k_formulas"]))

    # ---------------- rankings
    dis_sorted = sorted([r for r in disease_rows if r.get("tests")], key=lambda r: -r["n_formulas_tested"])
    untested_dis = [r for r in dis_sorted if not supported_d(r)]
    supported_dis = sorted([r for r in dis_sorted if supported_d(r)],
                           key=lambda r: (min(r["tests"][k]["q"] for k in SUPPORT_KEYS), -r["n_formulas_tested"]))
    sup_pairs = sorted([r for r in prs if r["status"] == "supported"], key=lambda r: (r["q_gene"], -r["k_formulas"]))
    unt_pairs = sorted([r for r in prs if r["status"].startswith("untested_hypothesis")],
                       key=lambda r: (-r["k_formulas"], r["q_cooccur"]))
    untestable_pairs = sorted([r for r in prs if r["status"] == "untestable_enriched" and r["k_formulas"] >= 3
                               and not r["why_untestable"].startswith("non-botanical")],
                              key=lambda r: (-r["k_formulas"], r["q_cooccur"]))

    def dshort(r):
        t = r.get("tests", {})
        return {"disease": r["label"], "ot": r["ot_disease"], "indications": [x["iast"] for x in r["indications"]],
                "sinhala": [x["norm"] for x in r["indications"]], "n_formulas": r.get("n_formulas_tested"),
                "obs@0.3": t.get("overall@0.3", {}).get("observed"), "null@0.3": t.get("overall@0.3", {}).get("null"),
                "q@0.3": t.get("overall@0.3", {}).get("q"), "score_obs": t.get("overall@score", {}).get("observed"),
                "score_null": t.get("overall@score", {}).get("null"), "q_score": t.get("overall@score", {}).get("q"),
                "q_nolit@0.3": t.get("nolit@0.3", {}).get("q"), "q_clinical@0.1": t.get("clinical@0.1", {}).get("q"),
                "geneset_obs": t.get("geneset@0.3", {}).get("observed"), "geneset_null": t.get("geneset@0.3", {}).get("null"),
                "geneset_enrichment": t.get("geneset@0.3", {}).get("enrichment"), "q_geneset": t.get("geneset@0.3", {}).get("q")}

    def pshort(r):
        return {k: r.get(k) for k in ("surface", "iast", "taxon", "disease_label", "k_formulas", "expected",
                                      "co_enrichment", "q_cooccur", "best_gene", "best_score", "n_genes_score>=0.3",
                                      "n_target_genes", "q_gene", "status", "why_untestable")}

    tested_pairs = main_res["funnel"]["distinct_formula_disease_pairs"]
    summary = {
        "method": "see research/pharmacology.py docstring; Open Targets Platform GraphQL (indirect associations), IMPPAT 3 targets",
        "n_perm": N_PERM, "thresholds": THRESH, "score_variants": VARIANTS,
        "diseases": {"mondo_hp_targets": len(resolved), "resolved_in_open_targets": len(dlist),
                     "unresolved": [k for k, v in resolved.items() if not v[0]],
                     "indication_nodes_in_scope": len(dis_of_ind), "imppat_target_gene_universe": U},
        "treats_mass": {"treats_edges": len(treats_all), "no_icd11_tm2": no_tm2, "tm2_but_no_ot_disease": tm2_no_bio,
                        "with_ot_disease": len(treats_all) - no_tm2 - tm2_no_bio,
                        "share_out_of_scope": r3((no_tm2 + tm2_no_bio) / len(treats_all)),
                        "formulas_with_treats": len(f_with_treats), "formulas_with_in_scope_claim": N},
        "main": main_res | {"per_disease": None},
        "sensitivity": {"with_candidate_tier": sens_cand | {"per_disease": None},
                        "gold_treats_only": sens_gold | {"per_disease": None}},
        "edge_status": dict(Counter(c["status"] for c in claims)),
        "diseases_beating_null": {"overall@0.3_q<0.05": sum(1 for r in dis_sorted if r["tests"]["overall@0.3"]["q"] < 0.05),
                                  "overall@score_q<0.05": sum(1 for r in dis_sorted if r["tests"]["overall@score"]["q"] < 0.05),
                                  "geneset@0.3_q<0.05": sum(1 for r in dis_sorted if r["tests"]["geneset@0.3"]["q"] < 0.05),
                                  "either": len(supported_dis), "tested": len(dis_sorted)},
        "pair_status": dict(Counter(r["status"] for r in prs)),
        "untestable_enriched_reasons": dict(Counter(r["why_untestable"] for r in prs if r["status"] == "untestable_enriched")),
        "n_pairs_k>=2": len(prs),
        "top_supported_diseases": [dshort(r) for r in supported_dis[:15]],
        "top_untested_diseases": [dshort(r) for r in untested_dis[:20]],
        "top_supported_pairs": [pshort(r) for r in sup_pairs[:20]],
        "top_untested_pairs": [pshort(r) for r in unt_pairs[:30]],
        "top_untestable_pairs": [pshort(r) for r in untestable_pairs[:20]],
        "part_matching": {"best_paths@0.3": sum(1 for c in claims if c.get("path_overall", {}).get("0.3")),
                          "part_matched": sum(1 for c in claims if c.get("path_overall", {}).get("0.3")
                                              and c.get("best_path_overall", {}).get("part_matched"))},
        "licence": "IMPPAT 3 CC BY-NC-ND 4.0: compound-level detail only in pharmacology_claims_private.json (git-ignored)",
    }
    summary["main"]["tested_pairs"] = tested_pairs
    summary["sensitivity_diseases_beating_null"] = {
        lab: {k: sum(1 for d in s["per_disease"].values() if d.get(k, {}).get("q", 1) < 0.05)
              for k in ("overall@0.3", "overall@score", "nolit@0.3", "clinical@0.1", "geneset@0.3", "geneset_p05@0.3")}
        for lab, s in (("main", main_res), ("with_candidate_tier", sens_cand), ("gold_treats_only", sens_gold))}
    for r in disease_rows:
        r["supported"] = supported_d(r) if r.get("tests") else None
    out = {"summary_ref": "research/out/pharmacology_summary.json", "diseases": disease_rows,
           "ingredient_indication_pairs": prs, "treats_edges": claims}
    C.dump(summary, C.OUT / "pharmacology_summary.json")
    C.dump(out, KG / "pharmacology_claims.json")
    C.dump(out | {"treats_edges": claims_priv}, KG / "pharmacology_claims_private.json")
    print(json.dumps({k: summary[k] for k in ("diseases", "treats_mass", "edge_status", "diseases_beating_null",
                                              "pair_status", "sensitivity_diseases_beating_null")}, indent=1, ensure_ascii=False))
    print(json.dumps(main_res["funnel"], indent=1))
    for k, v in main_res["overall"].items():
        print(k, v)


if __name__ == "__main__":
    main()
