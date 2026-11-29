"""RQ1 -- is the formula register restricted in the way a sublanguage is?

    python -m research.rq1 [--fast]

Three dimensions, each measured against size-matched general-domain Sinhala
(Wikipedia, news) and an administrative control (order papers):

  A  lexical:  vocabulary size V(N), Baayen's productivity P = V1/N, the Heaps
     exponent of the order-free growth curve, the ZM-LNRE shape alpha, and
     morphological closure (word forms per stem), at three units
     (word, stem, akshara).  Baselines are reduced to the register's N by
     binomial interpolation (never extrapolated).
     Two intervals per estimate: (i) parametric bootstrap from the fitted LNRE
     model at full N, (ii) document subsampling (without replacement) at N/2,
     which respects that tokens within a formula are not independent.
     Verdict on a measure: restricted iff the register's interval lies clear
     of (below) every primary baseline's interval, under both interval kinds,
     at every unit.  Reported per measure, not as one binary.
  B  constructional: concentration of the clause-final predicates that close
     indications, and of the non-finite process verbs that chain preparations,
     each against baseline sentences at matched count.
  C  semantic-class separation: Jensen-Shannon divergence between the
     ingredient and indication vocabularies, above a layout-preserving
     span-permutation null and above a topic-split baseline in Wikipedia.
  D  every lexical estimate recomputed on an OCR-clean subset.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from collections import Counter

import numpy as np

from . import baselines as B
from . import common as C
from . import corpus as K
from . import lnre as L

UNITS = ("word", "stem", "akshara")
LOWER_IS_RESTRICTED = ("V", "P", "beta", "alpha", "forms_per_stem")


def units_of(text, unit):
    w = C.lex_tokens(text)
    if unit == "word":
        return w
    if unit == "stem":
        return [C.stem(t) for t in w]
    if unit == "akshara":
        return [a for t in w for a in C.aksharas(t)]
    raise ValueError(unit)


def register_docs(rows=None):
    rows = rows if rows is not None else C.read_jsonl(C.RDATA / "formulas.jsonl")
    return [K.formula_text(r) for r in rows]


def _pct(a):
    a = np.asarray(a, float)
    a = a[np.isfinite(a)]
    return [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))] if len(a) else [math.nan] * 2


# --------------------------------------------------------------- A lexical
def lexical_point(freqs, n):
    return {"V": L.interp_V(freqs, n), "P": L.interp_V1(freqs, n) / n,
            "beta": L.heaps_beta_interp(freqs, n)}


def _token_subsample(tokens, n, rng):
    idx = rng.choice(len(tokens), size=n, replace=False)
    return [tokens[i] for i in idx]


def _se_ci(point, sims):
    """Interval centred on the observed point with the simulation SE.  The
    fitted LNRE model need not reproduce the observed growth curvature exactly,
    so percentile intervals of the simulations can miss the point estimate."""
    a = np.asarray(sims, float)
    se = float(np.std(a[np.isfinite(a)], ddof=1))
    return [point - 1.96 * se, point + 1.96 * se]


def parametric_interval(freqs, n, n_boot, rng):
    """Fit ZM at size n, simulate n tokens n_boot times, recompute V, P, beta;
    return SE-based intervals centred on the observed values."""
    model, chi2, df = L.fit_zm(freqs)
    sims = {"V": [], "P": [], "beta": []}
    for _ in range(n_boot):
        f = L.spectrum(model.sample_tokens(n, rng))
        sims["V"].append(len(f)); sims["P"].append(np.sum(f == 1) / n)
        sims["beta"].append(L.heaps_beta_interp(f, n, n_points=12))
    pt = lexical_point(freqs, n)
    return model, chi2, df, {k: _se_ci(pt[k], v) for k, v in sims.items()}


def subsample_interval(docs_units, n_target, n_rep, rng, stems=None):
    """Draw documents without replacement until >= n_target units, interpolate
    the sample down to exactly n_target.  Returns per-rep stats."""
    out = {"V": [], "P": [], "beta": [], "forms_per_stem": []}
    lens = np.array([len(d) for d in docs_units])
    for _ in range(n_rep):
        order = rng.permutation(len(docs_units))
        cum = np.cumsum(lens[order])
        k = int(np.searchsorted(cum, n_target)) + 1
        pick = order[:k]
        toks = [t for i in pick for t in docs_units[i]]
        f = L.spectrum(toks)
        out["V"].append(L.interp_V(f, n_target))
        out["P"].append(L.interp_V1(f, n_target) / n_target)
        out["beta"].append(L.heaps_beta_interp(f, n_target, n_points=12))
        if stems is not None:
            st = [t for i in pick for t in stems[i]]
            out["forms_per_stem"].append(L.interp_V(f, n_target) / L.interp_V(L.spectrum(st), n_target))
    return out


def lexical_dimension(reg_docs, base_docs, n_boot, n_rep, rng, log):
    res = {"units": {}}
    for unit in UNITS:
        t0 = time.time()
        reg_u = [units_of(d, unit) for d in reg_docs]
        reg_tok = [t for d in reg_u for t in d]
        N = len(reg_tok)
        reg_f = L.spectrum(reg_tok)
        stems_reg = [units_of(d, "stem") for d in reg_docs] if unit == "word" else None
        cell = {"N_register": N, "register": {}, "baselines": {}}

        # register at full N
        pt = lexical_point(reg_f, N)
        model, chi2, df, pint = parametric_interval(reg_f, N, n_boot, rng)
        pt["alpha"] = model.alpha
        cell["register"]["full_N"] = {"point": pt, "parametric_ci": pint,
                                      "zm": {"a": model.a, "b": model.b, "chi2": chi2, "df": df}}
        half = N // 2
        sub = subsample_interval(reg_u, half, n_rep, rng, stems_reg)
        cell["register"]["half_N"] = {"n": half, "median": {k: float(np.median(v)) for k, v in sub.items() if v},
                                      "subsample_ci": {k: _pct(v) for k, v in sub.items() if v}}

        for bname, fn in B.BASELINES.items():
            bdocs = fn()
            b_u = [units_of(d, unit) for d in bdocs]
            b_tok = [t for d in b_u for t in d]
            Nb = len(b_tok)
            bc = {"N_available": Nb}
            if Nb >= N:
                b_f = L.spectrum(b_tok)
                bpt = lexical_point(b_f, N)
                # LNRE fit on a random size-N token sample (alpha comparable at same N)
                samp_f = L.spectrum(_token_subsample(b_tok, N, rng))
                bm, bchi, bdf, bint = parametric_interval(samp_f, N, n_boot, rng)
                bpt["alpha"] = bm.alpha
                bc["full_N"] = {"point": bpt, "parametric_ci": bint,
                                "zm": {"a": bm.a, "b": bm.b, "chi2": bchi, "df": bdf}}
                stems_b = [units_of(d, "stem") for d in bdocs] if unit == "word" else None
                bsub = subsample_interval(b_u, half, n_rep, rng, stems_b)
                bc["half_N"] = {"n": half, "median": {k: float(np.median(v)) for k, v in bsub.items() if v},
                                "subsample_ci": {k: _pct(v) for k, v in bsub.items() if v}}
            else:
                # control smaller than register: interpolate register DOWN to Nb
                b_f = L.spectrum(b_tok)
                bc["at_control_N"] = {"n": Nb, "control": lexical_point(b_f, Nb),
                                      "register": lexical_point(reg_f, Nb)}
            cell["baselines"][bname] = bc
        cell["verdict"] = _lexical_verdict(cell)
        res["units"][unit] = cell
        log(f"  RQ1-A unit={unit:8s} N={N:,}  ({time.time()-t0:.0f}s)  verdict={cell['verdict']}")
    # overall per measure: restricted only if restricted at every unit
    meas = ["V", "P", "beta", "alpha", "forms_per_stem"]
    res["verdict_by_measure"] = {
        m: all(res["units"][u]["verdict"].get(m) is True for u in UNITS if m in res["units"][u]["verdict"])
        for m in meas}
    return res


def _lexical_verdict(cell):
    out = {}
    reg = cell["register"]
    for m in ("V", "P", "beta"):
        ok = True
        for b in B.PRIMARY:
            bc = cell["baselines"][b]
            if "full_N" not in bc:
                continue
            par = reg["full_N"]["parametric_ci"][m][1] < bc["full_N"]["parametric_ci"][m][0]
            sub = reg["half_N"]["subsample_ci"][m][1] < bc["half_N"]["subsample_ci"][m][0]
            ok = ok and par and sub
        out[m] = bool(ok)
    # alpha: point comparison only (interval would need refits); flagged as such
    out["alpha"] = bool(all(reg["full_N"]["point"]["alpha"] < cell["baselines"][b]["full_N"]["point"]["alpha"]
                            for b in B.PRIMARY if "full_N" in cell["baselines"][b]))
    if "forms_per_stem" in reg["half_N"]["subsample_ci"]:
        out["forms_per_stem"] = bool(all(
            reg["half_N"]["subsample_ci"]["forms_per_stem"][1]
            < cell["baselines"][b]["half_N"]["subsample_ci"]["forms_per_stem"][0]
            for b in B.PRIMARY))
    return out


# ---------------------------------------------------------- B constructions
# Non-verb -ā forms, curated from the 60 most frequent -ā tokens of each
# source (register preparations, Wikipedia, news) and applied to all of them.
NOT_VERB_A = set("""
සඳහා සදහා නිසා දක්වා මහා වඩා ඉතා ඒවා මේවා හා කුඩා පවා හරහා පුරා විනා ලා බා ගා එදා පෙරේදා
වැනිදා තමා ලංකා භාවිතා වාර්තා කතා කථා උපමා භාෂා ක්‍රීඩා හමුදා සේවා විද්‍යා ක්‍රියා කලා සිල්වා
දිනා වගා යෝජනා අවස්ථා ළමා රචනා ආරක්ෂා සභා සීමා සබඳතා සම්බන්ධතා සාකච්ඡා කාන්තා ගංගා ජනතා
චෝදනා රැකියා විරෝධතා පෙරේරා අමෙරිකා සෝනියා කයිඩා ගන්නා පවත්නා කරගන්නා කළා වේලා
රක්තිකා රත්තිකා භාවනා පරිභාෂා ගුංජා ගුඤජා ද්විගංජා කෝමාරිකා ශර්කරා සිතශර්කරා ගුටිකා ගුඩිකා
ආඩතෝඩා සුරා සාදික්කා ත්‍රිඵලා තෝලා කංසා මදුරුතලා හිංමදුරුතලා සැවැන්දරා මුරුංගා කරපිංචා
චක්‍රිකා විජයා
""".split())
NONFINITE_EXTRA = {"ගෙන", "කර", "කොට", "සිඳ", "දී", "වී", "තබා", "දමා", "ඇඹරූ", "පෙරූ"}


def is_nonfinite(tok, nounish):
    """Conjunctive-participle heuristic: Sinhala past conjunctive participles
    end in -ā (කොටා, අඹරා, තම්බා, පෙරා, මිරිකා) plus a few irregulars.
    Tokens in the ingredient / indication lists are excluded (ත්‍රිඵලා, කාමලා)."""
    if tok in nounish or tok in NOT_VERB_A or tok.endswith(("නවා", "යා")):
        return False   # -නවා colloquial finite; -යා animate nouns / finite past
    return (tok.endswith("ා") and len(C.aksharas(tok)) >= 2) or tok in NONFINITE_EXTRA


def clause_split(text):
    return [s.strip() for s in C.re.split(r"\s\.\s?|\.$|\n", text) if s.strip()]


def final_predicate(clause, k=1):
    toks = C.lex_tokens(clause)
    return " ".join(toks[-k:]) if len(toks) >= k else None


def _concentration(items, top):
    c = Counter(items)
    n = sum(c.values())
    cov = sum(v for _, v in c.most_common(top)) / n
    p = np.array(list(c.values()), float) / n
    H = float(-(p * np.log2(p)).sum())
    return cov, H / math.log2(len(c)) if len(c) > 1 else 0.0, len(c)


def _boot_conc(items, top, n_rep, rng):
    arr = np.array(items, dtype=object)
    covs, nes = [], []
    for _ in range(n_rep):
        s = arr[rng.integers(0, len(arr), len(arr))].tolist()
        c, ne, _ = _concentration(s, top)
        covs.append(c); nes.append(ne)
    c0, ne0, _ = _concentration(items, top)
    return _se_ci(c0, covs), _se_ci(ne0, nes)


def constructional_dimension(rows, n_rep, rng, top=10):
    ing = set(json.load(open(C.RDATA / "ingredient_list.json"))["surfaces"])
    inv = json.load(open(C.RDATA / "indication_terms.json"))
    nounish = ing | set(inv["all_df"])
    out = {}
    # ---- (i) closing predicates of indication clauses
    reg_cl = [c for r in rows for c in clause_split(r["indication"])]
    base_sents = {b: B.sentences(B.BASELINES[b]()) for b in B.PRIMARY}
    for k in (1, 2):
        reg_p = [p for p in (final_predicate(c, k) for c in reg_cl) if p]
        M = len(reg_p)
        cov, ne, ntypes = _concentration(reg_p, top)
        cci, neci = _boot_conc(reg_p, top, n_rep, rng)
        cell = {"n_clauses": M, "register": {"topk_coverage": cov, "cov_ci": cci, "norm_entropy": ne,
                                              "ne_ci": neci, "n_types": ntypes,
                                              "top": Counter(reg_p).most_common(top)},
                "baselines": {}}
        verdict = True
        for b, sents in base_sents.items():
            # matched count: M sentences drawn at random, repeated n_rep times
            arr = np.array([p for p in (final_predicate(s, k) for s in sents) if p], dtype=object)
            covs, nes = [], []
            for _ in range(n_rep):
                s = arr[rng.choice(len(arr), M, replace=False)].tolist()
                c_, ne_, _ = _concentration(s, top)
                covs.append(c_); nes.append(ne_)
            cell["baselines"][b] = {"topk_coverage_ci": _pct(covs), "norm_entropy_ci": _pct(nes),
                                    "top": Counter(arr.tolist()).most_common(5)}
            verdict = verdict and (cci[0] > _pct(covs)[1])
        cell["restricted"] = bool(verdict)
        out[f"closing_predicate_k{k}"] = cell

    # ---- (ii) process-verb chains in preparations
    prep_sents = [s for r in rows for s in clause_split(r["preparation"])]
    def chain_stats(sents):
        lens, verbs = [], []
        for s in sents:
            v = [t for t in C.lex_tokens(s) if is_nonfinite(t, nounish)]
            lens.append(len(v)); verbs += v
        return np.array(lens), verbs
    reg_len, reg_verbs = chain_stats(prep_sents)
    M = len(prep_sents)
    rc_cov, rc_ne, rc_n = _concentration(reg_verbs, 20)
    rcci, _ = _boot_conc(reg_verbs, 20, n_rep, rng)
    share3 = [float(np.mean(reg_len[rng.integers(0, M, M)] >= 3)) for _ in range(n_rep)]
    cell = {"n_sentences": M, "register": {
        "share_3plus_nonfinite": float(np.mean(reg_len >= 3)), "share3_ci": _pct(share3),
        "mean_chain": float(reg_len.mean()), "verb_tokens": len(reg_verbs),
        "verb_inventory_types": rc_n, "top20_coverage": rc_cov, "top20_cov_ci": rcci,
        "top": Counter(reg_verbs).most_common(20)}, "baselines": {}}
    verdict = True
    for b, sents in base_sents.items():
        s3, covs = [], []
        for _ in range(n_rep):
            pick = [sents[i] for i in rng.choice(len(sents), M, replace=False)]
            bl, bv = chain_stats(pick)
            s3.append(float(np.mean(bl >= 3)))
            covs.append(_concentration(bv, 20)[0] if bv else 0.0)
        cell["baselines"][b] = {"share3_ci": _pct(s3), "top20_cov_ci": _pct(covs)}
        verdict = verdict and _pct(share3)[0] > _pct(s3)[1] and rcci[0] > _pct(covs)[1]
    cell["restricted"] = bool(verdict)
    out["process_verb_chains"] = cell
    return out


# ------------------------------------------------- C semantic separation
def _jsd(c1: Counter, c2: Counter):
    keys = set(c1) | set(c2)
    n1, n2 = sum(c1.values()), sum(c2.values())
    p = np.array([c1[k] / n1 for k in keys]); q = np.array([c2[k] / n2 for k in keys])
    m = (p + q) / 2
    def kl(a, b):
        nz = a > 0
        return float(np.sum(a[nz] * np.log2(a[nz] / b[nz])))
    return 0.5 * kl(p, m) + 0.5 * kl(q, m)


def semantic_dimension(rows, n_rep, rng):
    ing_spans = [C.lex_tokens(l) for r in rows for l in r["constituents"]]
    ind_spans = [C.lex_tokens(r["indication"]) for r in rows if r["indication"]]
    ing_spans = [s for s in ing_spans if s]; ind_spans = [s for s in ind_spans if s]
    ci, cd = Counter(t for s in ing_spans for t in s), Counter(t for s in ind_spans for t in s)
    obs = _jsd(ci, cd)
    type_overlap = len(set(ci) & set(cd)) / len(set(cd))
    # layout-preserving null: whole spans reassigned between the two fields,
    # preserving the number of spans per field and every span's length/content
    spans = ing_spans + ind_spans
    n_ing = len(ing_spans)
    null = []
    for _ in range(n_rep):
        perm = rng.permutation(len(spans))
        a = Counter(t for i in perm[:n_ing] for t in spans[i])
        b = Counter(t for i in perm[n_ing:] for t in spans[i])
        null.append(_jsd(a, b))
    # topic-split baseline: two disjoint random sets of Wikipedia articles with
    # the same token totals -- how far apart two unrelated slices of general
    # Sinhala are by topic alone
    wdocs = [C.lex_tokens(d) for d in B.wiki_docs()[:4000]]
    nA, nB = sum(map(len, ing_spans)), sum(map(len, ind_spans))
    topic = []
    for _ in range(n_rep):
        order = rng.permutation(len(wdocs)); a, b = Counter(), Counter(); na = nb = 0
        for i in order:
            if na < nA:
                a.update(wdocs[i]); na += len(wdocs[i])
            elif nb < nB:
                b.update(wdocs[i]); nb += len(wdocs[i])
            else:
                break
        topic.append(_jsd(a, b))
    # interval for observed JSD: formula-level subsampling (half the formulas)
    obs_sub = []
    for _ in range(n_rep):
        pick = rng.choice(len(rows), len(rows) // 2, replace=False)
        a = Counter(t for i in pick for l in rows[i]["constituents"] for t in C.lex_tokens(l))
        b = Counter(t for i in pick for t in C.lex_tokens(rows[i]["indication"]))
        obs_sub.append(_jsd(a, b))
    # other field pairs for context
    def fjsd(f1, f2):
        a = Counter(t for r in rows for t in C.lex_tokens(K.formula_text(r, [f1])))
        b = Counter(t for r in rows for t in C.lex_tokens(K.formula_text(r, [f2])))
        return _jsd(a, b)
    return {
        "jsd_ingredient_indication": obs, "jsd_half_sample_ci": _pct(obs_sub),
        "indication_types_also_in_ingredient_field": type_overlap,
        "layout_null_ci": _pct(null), "topic_split_wiki_ci": _pct(topic),
        "context_pairs": {"preparation~indication": fjsd("preparation", "indication"),
                          "constituents~preparation": fjsd("constituents", "preparation"),
                          "vehicle~dosage": fjsd("vehicle", "dosage")},
        "separated_beyond_layout": bool(_pct(obs_sub)[0] > _pct(null)[1]),
        "separated_beyond_topic": bool(_pct(obs_sub)[0] > _pct(topic)[1]),
    }


# --------------------------------------------------------------- D OCR-clean
def ocr_suspects(rows):
    """Token-level OCR suspicion: a register hapax that is absent from the
    Wikipedia vocabulary (1.5M tokens) and from every reference list."""
    import json
    wiki_vocab = set(t for d in B.wiki_docs() for t in C.lex_tokens(d))
    news_vocab = set(t for d in B.news_docs() for t in C.lex_tokens(d))
    refs = set(json.load(open(C.RDATA / "ingredient_list.json"))["surfaces"])
    refs |= set(json.load(open(C.RDATA / "indication_terms.json"))["all_df"])
    for f in ("prose_lexicon.json", "names_lexicon.json", "ingredients_lexicon.json"):
        refs |= {C.nfc(k) for k in json.load(open(C.DATA / "lexicons" / f))}
    c = Counter(t for r in rows for t in C.lex_tokens(K.formula_text(r)))
    return {t for t, n in c.items() if n == 1 and t not in wiki_vocab and t not in news_vocab and t not in refs}


def ocr_dimension(rows, n_rep, rng, log):
    sus = ocr_suspects(rows)
    per = []
    for r in rows:
        toks = C.lex_tokens(K.formula_text(r))
        per.append(sum(t in sus for t in toks) / max(1, len(toks)))
    clean_rows = [r for r, p in zip(rows, per) if p == 0]
    docs = register_docs(clean_rows)
    toks = [t for d in docs for t in C.lex_tokens(d)]
    N = len(toks)
    f = L.spectrum(toks)
    out = {"n_suspect_types": len(sus), "suspect_type_share_of_vocab":
           len(sus) / len(set(t for r in rows for t in C.lex_tokens(K.formula_text(r)))),
           "n_clean_formulas": len(clean_rows), "N_clean": N,
           "register_clean": lexical_point(f, N), "baselines": {}}
    reg_u = [C.lex_tokens(d) for d in docs]
    sub = subsample_interval(reg_u, N // 2, n_rep, rng)
    out["register_clean_half_ci"] = {k: _pct(v) for k, v in sub.items() if v}
    ok = {m: True for m in ("V", "P", "beta")}
    for b in B.PRIMARY:
        b_u = [C.lex_tokens(d) for d in B.BASELINES[b]()]
        bf = L.spectrum([t for d in b_u for t in d])
        bsub = subsample_interval(b_u, N // 2, n_rep, rng)
        out["baselines"][b] = {"point": lexical_point(bf, N),
                               "half_ci": {k: _pct(v) for k, v in bsub.items() if v}}
        for m in ok:
            ok[m] = ok[m] and out["register_clean_half_ci"][m][1] < out["baselines"][b]["half_ci"][m][0]
    out["restricted_on_clean"] = ok
    log(f"  RQ1-D clean formulas={len(clean_rows)} N={N:,} restricted={ok}")
    return out


# ------------------------------------------------------------------- main
def run(fast=False, log=print):
    n_boot, n_rep = (40, 40) if fast else (200, 200)
    rng = C.rng(10)
    rows = C.read_jsonl(C.RDATA / "formulas.jsonl")
    reg = register_docs(rows)
    t0 = time.time()
    res = {"settings": {"n_boot_parametric": n_boot, "n_rep_subsample": n_rep, "seed": C.SEED,
                        "baselines": {b: len(fn()) for b, fn in B.BASELINES.items()}}}
    log("RQ1-B constructions ..."); res["B_constructional"] = constructional_dimension(rows, n_rep, rng)
    log("RQ1-C semantic separation ..."); res["C_semantic"] = semantic_dimension(rows, n_rep, rng)
    log("RQ1-D OCR-clean ..."); res["D_ocr_clean"] = ocr_dimension(rows, n_rep, rng, log)
    log("RQ1-A lexical (slow: LNRE fits) ..."); res["A_lexical"] = lexical_dimension(reg, None, n_boot, n_rep, rng, log)
    res["summary"] = {
        "lexical_by_measure": res["A_lexical"]["verdict_by_measure"],
        "closing_predicates_restricted": res["B_constructional"]["closing_predicate_k2"]["restricted"],
        "process_chains_restricted": res["B_constructional"]["process_verb_chains"]["restricted"],
        "semantic_separation_beyond_layout": res["C_semantic"]["separated_beyond_layout"],
        "semantic_separation_beyond_topic": res["C_semantic"]["separated_beyond_topic"],
        "lexical_on_ocr_clean": res["D_ocr_clean"]["restricted_on_clean"],
        "runtime_s": time.time() - t0,
    }
    C.dump(res, C.OUT / ("rq1_fast.json" if fast else "rq1.json"))
    log(str(res["summary"]))
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true")
    run(**vars(ap.parse_args()))
