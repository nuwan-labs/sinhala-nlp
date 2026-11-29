"""LLM few-shot extraction baseline, scored on DEV gold only (test untouched).

    python -m research.llm_baseline prompts                      # CPU: build prompts
    python -m research.llm_baseline generate --model google/gemma-4-12B-it   # GPU
    python -m research.llm_baseline score                        # CPU: all models

Setup, chosen to favour the LLM:
  * the system prompt carries the full annotation guidelines (ING / IND sections
    and every rule added during annotation);
  * K=4 gold dev formulas are fixed exemplars and removed from the evaluation,
    so all systems are scored on the same 76 dev formulas;
  * the formula is shown with its fields in printed order and labelled
    (the trained models see marker-free, field-shuffled tokens).
The LLM returns every mention, in order, as exact copies of the text.  Strings
are aligned back to token spans left to right; a string that does not occur in
the text counts as a false positive.  Scores: strict span P/R/F (same as the
trained models) and a lenient bag-of-surfaces F per formula.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter

from . import common as C
from .annotation import ADIR, gold_ner, split_ids
from .tagger import spans

ORDER = ["name", "constituents", "preparation", "indication", "vehicle", "dosage"]
LDIR = C.OUT / "llm"
K = 4


def guideline_text():
    g = (ADIR / "GUIDELINES.md").read_text(encoding="utf-8")
    a = g.index("## ING: ingredient"); b = g.index("## Tie-breaks")
    return g[a:b].strip()


def view(d):
    """fields in printed order -> (display text, flat token list, token index map)"""
    lines, toks, idx = [], [], []
    for f in ORDER:
        ii = [i for i, x in enumerate(d["fields"]) if x == f]
        if ii:
            lines.append(f"[{f}] " + " ".join(d["tokens"][i] for i in ii))
            toks += [d["tokens"][i] for i in ii]; idx += ii
    return "\n".join(lines), toks, idx


def answer(d, labels):
    out = {"ING": [], "IND": []}
    _, _, idx = view(d)
    pos = {i: k for k, i in enumerate(idx)}
    for t, s, e in sorted(spans(labels), key=lambda x: pos[x[1]]):
        out[t].append(" ".join(d["tokens"][s:e]))
    return json.dumps({"ingredients": out["ING"], "indications": out["IND"]}, ensure_ascii=False)


SYSTEM = """You are an expert annotator of Sinhala Ayurvedic pharmacopoeia text.
Extract every INGREDIENT (ING) mention and every INDICATION (IND) mention from one formula,
following these annotation guidelines exactly:

{guide}

Output format: a single JSON object {{"ingredients": [...], "indications": [...]}}.
Each list holds every mention in the order it appears, including repeats.
Copy each mention EXACTLY as it appears in the text, token for token (tokens are separated by spaces),
with its case ending, and without quantities, units or brackets. Output only the JSON."""


def build_prompts():
    dev, _ = split_ids()
    _, gold = gold_ner(ADIR / "gold_claude_A.tsv")
    dev = sorted(dev)
    # exemplars: median-length formulas with both entity types, fixed seed
    cand = [f for f in dev if {t for t, _, _ in spans(gold[f]["labels"])} == {"ING", "IND"}]
    cand.sort(key=lambda f: len(gold[f]["tokens"]))
    mid = cand[len(cand) // 4: 3 * len(cand) // 4]
    ex = sorted(C.rng(7).choice(mid, K, replace=False).tolist())
    msgs = [{"role": "system", "content": SYSTEM.format(guide=guideline_text())}]
    for f in ex:
        msgs += [{"role": "user", "content": view(gold[f])[0]}, {"role": "assistant", "content": answer(gold[f], gold[f]["labels"])}]
    evalset = [f for f in dev if f not in ex]
    LDIR.mkdir(parents=True, exist_ok=True)
    C.write_jsonl(LDIR / "prompts.jsonl",
                  [{"fid": f, "messages": msgs + [{"role": "user", "content": view(gold[f])[0]}]} for f in evalset])
    C.dump({"exemplars": ex, "eval_fids": evalset}, LDIR / "split.json")
    print(len(evalset), "prompts; exemplars", ex)


def build_prod_prompts():
    """Same system prompt + exemplars as the dev evaluation, for every non-gold formula."""
    dev, test = split_ids()
    ev = C.read_jsonl(LDIR / "prompts.jsonl")[0]["messages"][:-1]
    recs = C.read_jsonl(C.RDATA / "ner.jsonl")
    rows = [{"fid": d["fid"], "messages": ev + [{"role": "user", "content": view(d)[0]}]}
            for d in recs if d["fid"] not in dev and d["fid"] not in test]
    C.write_jsonl(LDIR / "prompts_prod.jsonl", rows)
    print(len(rows), "production prompts (dev and test excluded)")


def generate(model_id, bs, max_new, quant, prompts="prompts.jsonl", tag=""):
    import torch
    from transformers import AutoProcessor, AutoTokenizer
    rows = C.read_jsonl(LDIR / prompts)
    try:
        proc = AutoProcessor.from_pretrained(model_id); tok = getattr(proc, "tokenizer", proc)
    except Exception:
        proc = tok = AutoTokenizer.from_pretrained(model_id)
    tok.padding_side = "left"
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    kw = {"dtype": torch.bfloat16, "device_map": "cuda"}
    if quant == "4bit":
        from transformers import BitsAndBytesConfig
        kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                                       bnb_4bit_compute_dtype=torch.bfloat16)
    model = None
    for cls in ("AutoModelForCausalLM", "AutoModelForImageTextToText"):
        try:
            import transformers
            model = getattr(transformers, cls).from_pretrained(model_id, **kw); break
        except Exception as e:
            print(cls, "failed:", repr(e)[:300], flush=True)
    model.eval()

    def render(m):
        for extra in ({"enable_thinking": False}, {}):
            try:
                return tok.apply_chat_template(m, tokenize=False, add_generation_prompt=True, **extra)
            except Exception:
                continue
        # templates without a system role: fold it into the first user turn
        m2 = [dict(m[1], content=m[0]["content"] + "\n\n" + m[1]["content"])] + m[2:]
        return tok.apply_chat_template(m2, tokenize=False, add_generation_prompt=True)

    out_p = LDIR / f"{tag}gen_{model_id.replace('/', '__')}.jsonl"
    done = {r["fid"] for r in C.read_jsonl(out_p)} if out_p.exists() else set()
    todo = [r for r in rows if r["fid"] not in done]
    import time
    for i in range(0, len(todo), bs):
        batch = todo[i:i + bs]
        texts = [render(r["messages"]) for r in batch]
        enc = tok(texts, return_tensors="pt", padding=True, add_special_tokens=False).to("cuda")
        t0 = time.time()
        with torch.no_grad():
            g = model.generate(**enc, max_new_tokens=max_new, do_sample=False)
        for r, seq in zip(batch, g[:, enc["input_ids"].shape[1]:]):
            with open(out_p, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"fid": r["fid"], "model": model_id,
                                     "output": tok.decode(seq, skip_special_tokens=True)}, ensure_ascii=False) + "\n")
        print(f"{i + len(batch)}/{len(todo)} prompt_len={enc['input_ids'].shape[1]} {time.time() - t0:.0f}s", flush=True)


def parse(text):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return None
    try:
        j = json.loads(m.group(0))
    except Exception:
        return None
    return {"ING": [str(x) for x in j.get("ingredients", []) or []], "IND": [str(x) for x in j.get("indications", []) or []]}


def align(d, pred):
    """mention strings -> token spans in original indices, left to right per type"""
    _, toks, idx = view(d)
    used, out, miss = set(), set(), 0
    for t in ("ING", "IND"):
        cur = 0
        for s in pred[t]:
            q = C.tokenize(s) or s.split()
            n = len(q)
            hits = [k for k in range(len(toks) - n + 1) if toks[k:k + n] == q]
            hits = [k for k in hits if not any(j in used for j in range(k, k + n))]
            nxt = [k for k in hits if k >= cur] or hits
            if not nxt or n == 0:
                miss += 1; continue
            k = nxt[0]; used |= set(range(k, k + n)); cur = k + n
            # contiguous in view; map back (fields are contiguous in original too)
            out.add((t, idx[k], idx[k + n - 1] + 1))
    return out, miss


def prf(tp, np_, ng):
    P = tp / np_ if np_ else 0.0; R = tp / ng if ng else 0.0
    return {"P": P, "R": R, "F": 2 * P * R / (P + R) if P + R else 0.0}


def score_sets(G, Pd):
    r = {"micro": prf(len(G & Pd), len(Pd), len(G))}
    for t in ("ING", "IND"):
        g = {x for x in G if x[1] == t}; p = {x for x in Pd if x[1] == t}
        r[t] = prf(len(g & p), len(p), len(g))
    return r


def lenient(gold_bags, pred_bags):
    tp = npred = ngold = 0
    for f in gold_bags:
        g, p = gold_bags[f], pred_bags.get(f, Counter())
        tp += sum((g & p).values()); npred += sum(p.values()); ngold += sum(g.values())
    return prf(tp, npred, ngold)


def score():
    sp = json.load(open(LDIR / "split.json")); fids = sp["eval_fids"]
    _, gold = gold_ner(ADIR / "gold_claude_A.tsv")
    G = {(f,) + s for f in fids for s in spans(gold[f]["labels"])}
    gbag = {f: Counter((t, " ".join(gold[f]["tokens"][s:e])) for t, s, e in spans(gold[f]["labels"])) for f in fids}
    systems = {}
    from .calibrate import load_crossfit
    xf = load_crossfit()
    if all(f in xf for f in fids):
        systems["byt5-base (trained, cross-fit)"] = {f: set(spans(xf[f]["labels"])) for f in fids}
    bil = {r["fid"]: r for r in C.read_jsonl(C.OUT / "extractions.jsonl")}
    systems["akshara-BiLSTM (trained, cross-fit)"] = {f: {(e["type"], e["start"], e["end"]) for e in bil[f]["entities"]} for f in fids}
    res = {"n_eval_formulas": len(fids), "exemplars": sp["exemplars"], "systems": {}}
    for p in sorted(LDIR.glob("gen_*.jsonl")):
        rows = {r["fid"]: r for r in C.read_jsonl(p)}
        name = next(iter(rows.values()))["model"] + " (few-shot K=4)"
        pred, stats = {}, Counter()
        for f in fids:
            j = parse(rows[f]["output"]) if f in rows else None
            if j is None:
                stats["unparseable"] += 1; pred[f] = set(); continue
            pred[f], miss = align(gold[f], j); stats["unaligned_mentions"] += miss
            stats["mentions"] += len(j["ING"]) + len(j["IND"])
        systems[name] = pred
        res.setdefault("llm_output_stats", {})[name] = dict(stats, missing=len([f for f in fids if f not in rows]))
    for name, pred in systems.items():
        Pd = {(f,) + s for f in fids for s in pred[f]}
        pbag = {f: Counter((t, " ".join(gold[f]["tokens"][s:e])) for t, s, e in pred[f]) for f in fids}
        res["systems"][name] = {"strict": score_sets(G, Pd), "lenient_bag_micro": lenient(gbag, pbag)}
        print(f"{name:45s} strict F={res['systems'][name]['strict']['micro']['F']:.3f} "
              f"ING={res['systems'][name]['strict']['ING']['F']:.3f} IND={res['systems'][name]['strict']['IND']['F']:.3f}")
    C.dump(res, C.OUT / "llm_baseline.json")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["prompts", "prod-prompts", "generate", "score"])
    ap.add_argument("--prompts", default="prompts.jsonl"); ap.add_argument("--tag", default="")
    ap.add_argument("--model"); ap.add_argument("--bs", type=int, default=4)
    ap.add_argument("--max-new", type=int, default=1024); ap.add_argument("--quant", default="bf16")
    a = ap.parse_args()
    {"prompts": build_prompts, "prod-prompts": build_prod_prompts, "score": score}.get(
        a.cmd, lambda: generate(a.model, a.bs, a.max_new, a.quant, a.prompts, a.tag))()
