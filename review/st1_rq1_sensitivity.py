"""Review stress test 1 (RQ1): is the word-level lexical verdict robust to
normalisation, OCR filtering, field composition and the choice of baseline?

    cd /home/user/sinhala-nlp && python review/st1_rq1_sensitivity.py

Every variant is applied IDENTICALLY to the register and to every baseline.
Statistic: V and P = V1/N at N/2 by document subsampling (as in rq1.py,
fewer reps).  Verdict: register's upper bound below each baseline's lower bound.
Writes review/out/st1_rq1.json.  Reads only; never modifies research/.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from research import baselines as B          # noqa: E402
from research import common as C             # noqa: E402
from research import corpus as K             # noqa: E402
from research import lnre as L               # noqa: E402
from research import rq1                     # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)
N_REP = 60
rng = np.random.default_rng(424242)


# ------------------------------------------------------------ normalisers
def tok_base(text):
    return C.lex_tokens(text)


ZW = str.maketrans("", "", "‍‌​")
FOLD = str.maketrans({"ණ": "න", "ළ": "ල"})


def tok_zwj(text):
    return [t.translate(ZW) for t in C.lex_tokens(text)]


def tok_fold(text):
    # ZWJ/ZWNJ removed and the two commonest na/ṇa, la/ḷa spelling variants folded
    return [t.translate(ZW).translate(FOLD) for t in C.lex_tokens(text)]


def tok_wellformed(text):
    # drop orthographically malformed tokens (OCR signature) -- symmetric
    return [t for t in C.lex_tokens(text) if K._malformed(t) == 0]


# --------------------------------------------------------------- corpora
def register_docs(fields=K.FIELDS, drop_qty=False):
    rows = C.read_jsonl(C.RDATA / "formulas.jsonl")
    docs = [K.formula_text(r, fields) for r in rows]
    if drop_qty:
        from research.ner_data import QTY_WORDS
        docs = [" ".join(w for w in d.split() if w not in QTY_WORDS) for d in docs]
    return [d for d in docs if d.strip()]


def commons_register_docs(reg_name, select=None, cap=1_500_000):
    import pyarrow.parquet as pq
    tb = pq.read_table(ROOT / "data/baselines/commons/web/train-minuri_diverse-00000.parquet",
                       columns=["text"], filters=[("register", "=", reg_name)])
    sents = tb.column("text").to_pylist()
    if select:
        sents = [s for s in sents if select(s)]
    order = np.random.default_rng(7).permutation(len(sents))
    toks, n = [], 0
    for i in order:
        t = C.tokenize(sents[i])
        toks += t + ["."]
        n += len(t)
        if n >= cap:
            break
    return [" ".join(toks[i:i + 400]) for i in range(0, len(toks), 400)], len(sents)


def ayurveda_web_selector():
    """Health-register sentences that look like remedies: >= 2 single-word
    ingredient reference-list surfaces.  Selecting by register vocabulary can
    only make this baseline look MORE like the register (conservative)."""
    ing = {s for s in json.load(open(C.RDATA / "ingredient_list.json"))["surfaces"] if " " not in s}
    ing = {s for s in ing if len(C.aksharas(s)) >= 2}

    def sel(s):
        return sum(t in ing for t in C.lex_tokens(s)) >= 2
    return sel


# -------------------------------------------------------------- statistics
def interval(doc_tokens, n_target):
    sub = rq1.subsample_interval(doc_tokens, n_target, N_REP, rng)
    return {k: rq1._pct(v) for k, v in sub.items() if v}


def symmetric_rare_filter(doc_tokens, n_sample, ref_vocab):
    """Take a random document sample of ~n_sample tokens, then drop types that
    are hapax IN THAT SAMPLE and absent from a common external reference
    vocabulary.  Same rule for every corpus (the register's own OCR-suspect
    rule used Wikipedia+news+reference lists, which only the register gets)."""
    order = rng.permutation(len(doc_tokens))
    pick, n = [], 0
    for i in order:
        pick.append(doc_tokens[i]); n += len(doc_tokens[i])
        if n >= n_sample:
            break
    c = Counter(t for d in pick for t in d)
    bad = {t for t, v in c.items() if v == 1 and t not in ref_vocab}
    return [[t for t in d if t not in bad] for d in pick], len(bad) / len(c)


def main():
    res = {"settings": {"n_rep": N_REP, "statistic": "doc-subsample 95% interval at N/2"}}
    baselines = {"wiki": B.wiki_docs(), "news": B.news_docs()}
    print("loading commons registers ...", flush=True)
    ayur, n_ayur = commons_register_docs("Health", ayurveda_web_selector())
    gov_legal, _ = commons_register_docs("Government & Legal")
    agri, _ = commons_register_docs("Agriculture")
    baselines.update({"ayurveda_web": ayur, "commons_gov_legal": gov_legal, "commons_agriculture": agri})
    res["settings"]["ayurveda_web_sentences"] = n_ayur
    res["settings"]["baseline_lexical_tokens"] = {b: sum(len(C.lex_tokens(d)) for d in docs)
                                                  for b, docs in baselines.items()}
    print(res["settings"], flush=True)

    variants = {
        "base": (tok_base, register_docs()),
        "zwj_removed": (tok_zwj, register_docs()),
        "zwj+na/la_folded": (tok_fold, register_docs()),
        "wellformed_tokens_only": (tok_wellformed, register_docs()),
        "register_prose_only(no constituent lists)": (tok_base, register_docs(
            ["name", "preparation", "indication", "vehicle", "dosage"])),
        "register_without_quantity_words": (tok_base, register_docs(drop_qty=True)),
    }
    out = {}
    for vname, (tok, rdocs) in variants.items():
        reg = [tok(d) for d in rdocs]
        N = sum(map(len, reg))
        half = N // 2
        cell = {"N_register": N, "register": interval(reg, half), "baselines": {}, "verdict": {}}
        for b, docs in baselines.items():
            bt = [tok(d) for d in docs]
            if sum(map(len, bt)) < 0.9 * N:   # N/2 subsampling needs well under N
                cell["baselines"][b] = "too small"; continue
            cell["baselines"][b] = interval(bt, half)
            cell["verdict"][b] = {m: bool(cell["register"][m][1] < cell["baselines"][b][m][0]) for m in ("V", "P", "beta")}
        out[vname] = cell
        print(vname, N, {k: [round(x, 4) for x in v] for k, v in cell["register"].items() if k in ("V", "P")},
              {b: {m: [round(x, 4) for x in cell['baselines'][b][m]] for m in ('V', 'P')}
               for b in cell["baselines"] if isinstance(cell["baselines"][b], dict)}, flush=True)
    res["word_level"] = out

    # symmetric rare-type (OCR-suspect-style) filter at matched sample size
    print("symmetric rare filter ...", flush=True)
    ref = set(t for d in B.commons_web_docs() for t in C.lex_tokens(d))
    reg = [tok_base(d) for d in register_docs()]
    N = sum(map(len, reg))
    sym = {}
    for name, docs in [("register", reg)] + [(b, [tok_base(d) for d in baselines[b]]) for b in ("wiki", "news", "ayurveda_web")]:
        filt, share = symmetric_rare_filter(docs, N, ref)
        n_f = sum(map(len, filt))
        sym[name] = {"dropped_type_share": share, "N_after": n_f, "ci_at_20000": interval(filt, 20000)}
        print(name, round(share, 3), n_f, {m: [round(x, 4) for x in sym[name]["ci_at_20000"][m]] for m in ("V", "P")}, flush=True)
    res["symmetric_rare_filter"] = sym

    # akshara-level P (the measure that failed against news), base vs ZWJ-removed
    print("akshara ...", flush=True)
    ak = {}
    for vname, tok in (("base", tok_base), ("zwj_removed", tok_zwj)):
        reg = [[a for t in tok(d) for a in C.aksharas(t)] for d in register_docs()]
        N = sum(map(len, reg))
        cell = {"register": interval(reg, N // 2)}
        for b in ("news", "ayurveda_web", "commons_gov_legal"):
            bt = [[a for t in tok(d) for a in C.aksharas(t)] for d in baselines[b]]
            if sum(map(len, bt)) >= N:
                cell[b] = interval(bt, N // 2)
        ak[vname] = cell
        print(vname, {k: [round(x, 5) for x in v["P"]] for k, v in cell.items()}, flush=True)
    res["akshara_P"] = ak

    # order-paper control: how duplicated is it?
    t = (C.DATA / "baselines" / "gov_sinhala.txt").read_text(encoding="utf-8", errors="replace")
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    w = t.split()
    g = Counter(" ".join(w[i:i + 8]) for i in range(len(w) - 8))
    rw = [x for r in C.read_jsonl(C.RDATA / "formulas.jsonl") for x in C.lex_tokens(K.formula_text(r))]
    gr = Counter(" ".join(rw[i:i + 8]) for i in range(len(rw) - 8))
    res["order_paper_duplication"] = {
        "lines": len(lines), "unique_lines": len(set(lines)),
        "share_8grams_repeated": sum(v for v in g.values() if v > 1) / sum(g.values()),
        "register_share_8grams_repeated": sum(v for v in gr.values() if v > 1) / sum(gr.values())}
    print(res["order_paper_duplication"])
    C.dump(res, OUT / "st1_rq1.json")


if __name__ == "__main__":
    main()
