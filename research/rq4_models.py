"""RQ4 training runner: pre-trained encoders on the shared extraction task (GPU).

    python -m research.rq4_models --cond all --seeds 3

Conditions (encoder @ input script):
  byt5skt@iast     buddhist-nlp/byt5-sanskrit encoder (Nehrdich et al. 2024), IAST input
  byt5@iast        google/byt5-base encoder: same architecture *and size* as
                   ByT5-Sanskrit (d_model 1536, 18 layers) and same input, generic
                   multilingual pre-training -> isolates *Sanskrit* pre-training
                   from the byte-level architecture
  sinbert@sinhala  NLPC-UOM/SinBERT-large (Dhananjaya et al. 2022), native script
  sinbert@iast     SinBERT on the bridged script, as the proposal specifies

A linear head reads each word's first unit; loss is masked where the distant
labels are unlabelled.  Same 5 contiguous folds as the BiLSTM runs; predictions
are written to research/out/runs/rq4/<cond>__s<seed>.json in the same format,
so the analysis code (research.rq4) treats every condition alike.
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import torch
import torch.nn as nn

from . import common as C
from .experiments import RUNS, folds
from .ner_data import LABELS
from .translit import to_iast

L2I = {l: i for i, l in enumerate(LABELS)}
DEV = torch.device("cuda" if torch.cuda.is_available() else "cpu")

CONDS = {
    "byt5skt@iast": ("buddhist-nlp/byt5-sanskrit", "byt5", "iast", 3e-4),
    "byt5@iast": ("google/byt5-base", "byt5", "iast", 3e-4),
    "sinbert@sinhala": ("NLPC-UOM/SinBERT-large", "bert", "sinhala", 3e-5),
    "sinbert@iast": ("NLPC-UOM/SinBERT-large", "bert", "iast", 3e-5),
}


# smoke tests: RQ4_SMOKE=1 swaps in tiny random models with the same code paths
import os
if os.environ.get("RQ4_SMOKE"):
    CONDS = {k: (("hf-internal-testing/tiny-random-T5Model" if v[1] == "byt5"
                  else "hf-internal-testing/tiny-random-RobertaModel"),) + v[1:]
             for k, v in CONDS.items()}


def word_forms(tokens, script):
    if script == "sinhala":
        return list(tokens)
    return [to_iast(t) if C.SIN_ANY.search(t) else t for t in tokens]


class Encoder(nn.Module):
    def __init__(self, model_id, kind):
        super().__init__()
        from transformers import AutoModel, AutoTokenizer, T5EncoderModel
        self.kind = kind
        if kind == "byt5":
            self.enc = T5EncoderModel.from_pretrained(model_id)
            self.tok = AutoTokenizer.from_pretrained("google/byt5-small")
            self.max_len = 1024
        else:
            self.enc = AutoModel.from_pretrained(model_id)
            self.tok = AutoTokenizer.from_pretrained(model_id, add_prefix_space=True)
            # RoBERTa reserves padding_idx + 1 position slots
            self.max_len = min(512, self.enc.config.max_position_embeddings - 2)
        self.enc.gradient_checkpointing_enable()     # fits byt5-base (18 layers) on a 22 GB L4
        self.head = nn.Linear(self.enc.config.hidden_size if kind == "bert" else self.enc.config.d_model,
                              len(LABELS))

    # -- turn a word list into (chunks of input ids, first-unit index per word)
    def encode_words(self, words):
        chunks = []          # list of (ids, word_index_list, first_pos_list)
        if self.kind == "byt5":
            ids, wi, fp = [], [], []
            for i, w in enumerate(words):
                b = [x + 3 for x in (w + " ").encode("utf-8")]
                if len(ids) + len(b) + 1 > self.max_len and ids:
                    chunks.append((ids + [1], wi, fp)); ids, wi, fp = [], [], []
                wi.append(i); fp.append(len(ids)); ids += b[: self.max_len - 1]
            if ids:
                chunks.append((ids + [1], wi, fp))
            return chunks
        # BERT-style: tokenise words, pack into windows of max_len - 2
        pieces = [self.tok.tokenize(w) or [self.tok.unk_token] for w in words]
        cur, wi, fp = [], [], []
        for i, p in enumerate(pieces):
            p = p[: self.max_len - 2]
            if len(cur) + len(p) > self.max_len - 2 and cur:
                chunks.append(([self.tok.cls_token_id] + self.tok.convert_tokens_to_ids(cur)
                               + [self.tok.sep_token_id], wi, [x + 1 for x in fp]))
                cur, wi, fp = [], [], []
            wi.append(i); fp.append(len(cur)); cur += p
        if cur:
            chunks.append(([self.tok.cls_token_id] + self.tok.convert_tokens_to_ids(cur)
                           + [self.tok.sep_token_id], wi, [x + 1 for x in fp]))
        return chunks

    def forward(self, ids, attn):
        h = self.enc(input_ids=ids, attention_mask=attn).last_hidden_state
        return self.head(h)


def _collate(items, pad_id):
    T = max(len(x[0]) for x in items)
    ids = torch.full((len(items), T), pad_id, dtype=torch.long)
    attn = torch.zeros((len(items), T), dtype=torch.long)
    for i, (x, *_r) in enumerate(items):
        ids[i, :len(x)] = torch.tensor(x); attn[i, :len(x)] = 1
    return ids.to(DEV), attn.to(DEV)


def run_fold(model_id, kind, script, lr, train, test, seed, epochs, bs, micro=2, return_probs=False):
    torch.manual_seed(C.SEED + seed)
    rng = np.random.default_rng(C.SEED + seed)
    model = Encoder(model_id, kind).to(DEV)
    pad_id = model.tok.pad_token_id or 0

    def items(data, with_labels):
        out = []
        for di, d in enumerate(data):
            words = word_forms(d["tokens"], script)
            for ids, wi, fp in model.encode_words(words):
                y = [L2I[d["labels"][i]] for i in wi]
                m = [d["mask"][i] for i in wi]
                out.append((ids, wi, fp, y, m, di))
        return out

    tr, te = items(train, True), items(test, False)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    steps = epochs * -(-len(tr) // bs)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=steps, pct_start=0.1)
    lossf_sum = nn.CrossEntropyLoss(reduction="sum")
    # T5 overflows in fp16; byte models run in bf16 where supported, else fp32
    bf16 = DEV.type == "cuda" and torch.cuda.is_bf16_supported()
    use_amp = DEV.type == "cuda" and (bf16 or kind == "bert")
    amp_dtype = torch.bfloat16 if bf16 else torch.float16
    scaler = torch.amp.GradScaler(enabled=use_amp and amp_dtype == torch.float16)
    t_start = time.time()
    for ep in range(epochs):
        model.train()
        order = rng.permutation(len(tr))
        for s in range(0, len(order), bs):
            batch = [tr[i] for i in order[s:s + bs]]
            # micro-batches with gradient accumulation: effective batch stays `bs`
            n_lab = sum(sum(1 for m_ in b[4] if m_) for b in batch)
            if n_lab == 0:
                continue
            opt.zero_grad(set_to_none=True)
            for ms in range(0, len(batch), micro):
                mb = batch[ms:ms + micro]
                ids, attn = _collate(mb, pad_id)
                with torch.autocast(DEV.type, dtype=amp_dtype, enabled=use_amp):
                    logits = model(ids, attn)
                sel, ys = [], []
                for bi, (_, wi, fp, y, m, _) in enumerate(mb):
                    keep = [k for k in range(len(fp)) if m[k]]
                    if keep:
                        sel.append(logits[bi, [fp[k] for k in keep]].float())
                        ys.append(torch.tensor([y[k] for k in keep], device=DEV))
                if not sel:
                    continue
                # token-weighted mean over the whole effective batch
                loss = lossf_sum(torch.cat(sel), torch.cat(ys)) / n_lab
                scaler.scale(loss).backward()
            scaler.unscale_(opt)
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt); scaler.update(); sched.step()
        print(f"    epoch {ep + 1}/{epochs} done ({time.time() - t_start:.0f}s)", flush=True)
    model.eval()
    preds = [["O"] * len(d["tokens"]) for d in test]
    probs = [[[1.0, 0.0, 0.0, 0.0, 0.0] for _ in d["tokens"]] for d in test]
    with torch.no_grad():
        for s in range(0, len(te), micro * 2):
            batch = te[s:s + micro * 2]
            ids, attn = _collate(batch, pad_id)
            with torch.autocast(DEV.type, dtype=amp_dtype, enabled=use_amp):
                logits = model(ids, attn).float().cpu()
            for bi, (_, wi, fp, _, _, di) in enumerate(batch):
                for k, w in enumerate(wi):
                    v = logits[bi, fp[k]]
                    preds[di][w] = LABELS[int(v.argmax())]
                    probs[di][w] = [round(x, 4) for x in torch.softmax(v, -1).tolist()]
    del model
    torch.cuda.empty_cache()
    return (preds, probs) if return_probs else preds


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cond", default="all")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--seed-list", default=None, help="explicit seeds, e.g. 1,2 (overrides --seeds)")
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--bs", type=int, default=8, help="effective batch size")
    ap.add_argument("--micro", type=int, default=2, help="micro-batch (gradient accumulation)")
    ap.add_argument("--limit", type=int, default=None, help="first N formulas only (smoke tests)")
    ap.add_argument("--cv", action="store_true",
                    help="5-fold CV on silver labels (secondary); default is the final protocol: "
                         "train on all non-TEST formulas, predict the held-out TEST set")
    a = ap.parse_args()
    conds = list(CONDS) if a.cond == "all" else a.cond.split(",")
    ner = C.read_jsonl(C.RDATA / "ner.jsonl")[: a.limit]
    out = RUNS / ("rq4" if a.cv else "proto_rq4")
    out.mkdir(parents=True, exist_ok=True)
    if not a.cv:
        from .annotation import split_ids
        _, test_ids = split_ids()
        assert test_ids, "test_ids.json missing"
        train = [d for d in ner if d["fid"] not in test_ids]
        test = [d for d in ner if d["fid"] in test_ids]
        fold_of = {d["fid"]: 1 for d in train} | {d["fid"]: 0 for d in test}
        for cond in conds:
            model_id, kind, script, lr = CONDS[cond]
            seeds = [int(x) for x in a.seed_list.split(",")] if a.seed_list else range(a.seeds)
            for seed in seeds:
                f = out / f"{cond}__s{seed}.json"
                if f.exists():
                    print("skip", f.name); continue
                t0 = time.time()
                p = run_fold(model_id, kind, script, lr, train, test, seed, a.epochs, a.bs, a.micro)
                f.write_text(json.dumps({"config": {"name": cond, "model": model_id, "script": script,
                                                    "lr": lr, "epochs": a.epochs}, "seed": seed,
                                         "protocol": "test", "preds": {d["fid"]: pp for d, pp in zip(test, p)},
                                         "fold_of": fold_of, "seconds": time.time() - t0, "device": str(DEV)},
                                        ensure_ascii=False))
                print(f"wrote {f.name} ({time.time()-t0:.0f}s)", flush=True)
        return
    for cond in conds:
        model_id, kind, script, lr = CONDS[cond]
        for seed in range(a.seeds):
            f = out / f"{cond}__s{seed}.json"
            if f.exists():
                print("skip", f.name); continue
            t0 = time.time()
            preds, fold_of = {}, {}
            for k, idx in enumerate(folds(len(ner))):
                ts = set(idx)
                train = [d for i, d in enumerate(ner) if i not in ts]
                test = [ner[i] for i in idx]
                p = run_fold(model_id, kind, script, lr, train, test, seed * 100 + k, a.epochs, a.bs, a.micro)
                for d, pp in zip(test, p):
                    preds[d["fid"]] = pp; fold_of[d["fid"]] = k
                print(f"  {cond} seed={seed} fold={k} {time.time()-t0:.0f}s", flush=True)
            f.write_text(json.dumps({"config": {"name": cond, "model": model_id, "script": script,
                                                "lr": lr, "epochs": a.epochs}, "seed": seed,
                                     "preds": preds, "fold_of": fold_of,
                                     "seconds": time.time() - t0, "device": str(DEV)},
                                    ensure_ascii=False))
            print("wrote", f.name, flush=True)


if __name__ == "__main__":
    main()
