"""Model-proposed candidates for the unmatched indication tail (hand-checked).

    python -m research.longtail propose     # CPU; writes research/kg/longtail_candidates.json
    python -m research.longtail apply       # after the hand-check: accepted tiers -> indication_map

Two candidate generators, both scored by cosine similarity with BAAI/bge-m3:
  E  Sinhala term -> nearest canonical concept (Sinhala surface)
  G  Sinhala term -> English gloss (facebook/nllb-200-distilled-600M, sin_Sinh -> eng_Latn)
     -> nearest ICD-11 TM2 disorder title
  S  sanskrit5-multitask lemmatised compound split (s5_split)
None is trusted on its own: a stratified sample is hand-checked per score band
(longtail_handcheck.json), and only bands with precision >= 0.9 are applied.
"""
from __future__ import annotations

import json
import sys

import numpy as np

from . import common as C
from .indication_norm import IndCanon

KG = C.ROOT / "research" / "kg"


def unmatched_terms():
    mp = json.load(open(KG / "indication_map.json"))["map"]
    nodes = {n["norm"]: n["n_formulas"] for n in C.read_jsonl(KG / "nodes.jsonl") if n["type"] == "Indication"}
    return sorted([(t, nodes.get(t, 1)) for t, m in mp.items() if m["method"] == "unmatched"], key=lambda x: -x[1])


def embed(texts, model):
    v = model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
    return np.asarray(v)


def translate(texts, bs=32):
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    mid = "facebook/nllb-200-distilled-600M"
    tok = AutoTokenizer.from_pretrained(mid, src_lang="sin_Sinh")
    m = AutoModelForSeq2SeqLM.from_pretrained(mid).eval()
    out = []
    for i in range(0, len(texts), bs):
        enc = tok(texts[i:i + bs], return_tensors="pt", padding=True)
        with torch.no_grad():
            g = m.generate(**enc, forced_bos_token_id=tok.convert_tokens_to_ids("eng_Latn"), max_new_tokens=24, num_beams=4)
        out += tok.batch_decode(g, skip_special_tokens=True)
        print(f"  nllb {i + len(texts[i:i + bs])}/{len(texts)}", flush=True)
    return out


def propose():
    from sentence_transformers import SentenceTransformer
    ic = IndCanon()
    terms = unmatched_terms()
    T = [t for t, _ in terms]
    concepts = sorted(ic.concepts)
    d = json.load(open(C.DATA / "lexicons" / "icd11_tm2_cache.json"))
    tm2 = [(v["code"], v["title"].replace(" (TM2)", "").replace(" disorder", ""), v["uri"]) for v in d.values()
           if v.get("code") and not v["code"].endswith(("Y", "Z")) and "disorder" in v["title"].lower()]
    model = SentenceTransformer("BAAI/bge-m3", device="cpu")
    eT, eC = embed(T, model), embed(concepts, model)
    gl = translate(T)
    eG, eM = embed(gl, model), embed([t for _, t, _ in tm2], model)
    sE, sG = eT @ eC.T, eG @ eM.T
    out = []
    for i, (t, n) in enumerate(terms):
        j, k = int(sE[i].argmax()), int(sG[i].argmax())
        out.append({"term": t, "n_formulas": n, "gloss": gl[i],
                    "E": {"concept": concepts[j], "score": float(sE[i, j])},
                    "G": {"code": tm2[k][0], "title": tm2[k][1], "uri": tm2[k][2], "score": float(sG[i, k])}})
    C.dump(out, KG / "longtail_candidates.json")
    print(len(out), "candidates")


DOSHA_LEMMAS = {"vāta", "pitta", "kapha", "śleṣman", "śleṣma", "sannipāta", "tridoṣa", "rakta", "doṣa", "roga",
                "ja", "jāta", "pradhāna"}


def s5_split():
    """S  chronbmm/sanskrit5-multitask ('L' = lemmatise + split compounds) on the
    IAST form of each unmatched term; parts are looked up as canonical concepts
    (IAST key) or TM2 Ayurveda index terms.  Doṣa parts become attributes."""
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    from .indication_norm import _iast_key, _tm2_key
    from .translit import to_iast
    ic = IndCanon()
    ckey = {}
    for c in ic.concepts:
        ckey.setdefault(_iast_key(c), c)
    terms = unmatched_terms()
    mid = "chronbmm/sanskrit5-multitask"
    tok = AutoTokenizer.from_pretrained(mid); m = AutoModelForSeq2SeqLM.from_pretrained(mid).eval()
    X = ["L" + to_iast(t).replace(" ", "") for t, _ in terms]
    out = []
    for i in range(0, len(X), 16):
        enc = tok(X[i:i + 16], return_tensors="pt", padding=True)
        with torch.no_grad():
            g = m.generate(**enc, max_new_tokens=80)
        out += tok.batch_decode(g, skip_special_tokens=True)
        print(f"  s5 {i + 16}/{len(X)}", flush=True)
    res = []
    for (t, n), y in zip(terms, out):
        parts = [p for p in y.replace(" ", "_").split("_") if p]
        conc, dosh, miss = [], [], []
        for p in parts:
            if p in DOSHA_LEMMAS:
                dosh.append(p); continue
            k = _tm2_key(p)
            hit = ckey.get(k) or ckey.get(k + "a") or (k if (k in ic.tm2 or k + "a" in ic.tm2) else None)
            (conc if hit else miss).append(hit or p)
        res.append({"term": t, "n_formulas": n, "iast": to_iast(t), "lemmas": parts,
                    "concepts": conc, "doshas": dosh, "unmapped_parts": miss,
                    "complete": bool(conc) and not miss})
    C.dump(res, KG / "longtail_s5.json")
    print(sum(r["complete"] for r in res), "fully mapped by S5 split")


if __name__ == "__main__":
    {"propose": propose, "s5": s5_split}[sys.argv[1]]()
