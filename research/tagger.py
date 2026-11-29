"""Segmenters + a from-scratch BiLSTM tagger + entity-level evaluation.

The tagger is deliberately small and trained from scratch so that the
*segmentation* is the only thing that varies across the RQ2 sweep (a
pre-trained encoder fixes its own tokenizer).  Word labels are read from the
first unit of each word; the loss is masked wherever the distant labels say
"unlabelled".
"""
from __future__ import annotations

import io
import math
import time
from collections import Counter

import numpy as np
import sentencepiece as spm
import torch
import torch.nn as nn

from . import common as C
from .ner_data import LABELS

L2I = {l: i for i, l in enumerate(LABELS)}
torch.set_num_threads(4)
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


# ------------------------------------------------------------- segmenters
class Segmenter:
    name = "base"

    def word_units(self, word):
        raise NotImplementedError

    def encode(self, words):
        return [self.word_units(w) or ["<unk>"] for w in words]


class FixedSegmenter(Segmenter):
    def __init__(self, level):
        self.name = level
        self.level = level

    def word_units(self, w):
        if self.level == "byte":
            return [f"{b:02x}" for b in w.encode()]
        if self.level == "codepoint":
            return list(w)
        if self.level == "grapheme":
            return C.graphemes(w)
        if self.level == "akshara":
            return C.aksharas(w)
        if self.level == "word":
            return [w]
        raise ValueError(self.level)


class SPSegmenter(Segmenter):
    def __init__(self, model_type, vocab_size, train_lines, tag=""):
        self.name = f"{model_type}-{vocab_size}{tag}"
        buf = io.BytesIO()
        spm.SentencePieceTrainer.train(
            sentence_iterator=iter(train_lines), model_writer=buf, model_type=model_type,
            vocab_size=vocab_size, character_coverage=1.0, hard_vocab_limit=False,
            split_digits=True, num_threads=1, minloglevel=2,
            max_sentence_length=20000)
        self.sp = spm.SentencePieceProcessor(model_proto=buf.getvalue())
        self._cache = {}

    def word_units(self, w):
        u = self._cache.get(w)
        if u is None:
            u = [p for p in self.sp.encode(w, out_type=str) if p != "▁"] or [w]
            self._cache[w] = u
        return u


# ------------------------------------------------------ intrinsic measures
def renyi_efficiency(counts, alpha=2.5):
    p = np.array(list(counts.values()), float)
    p /= p.sum()
    V = len(p)
    if V < 2:
        return 0.0
    if alpha == 1:
        H = -(p * np.log(p)).sum()
    else:
        H = np.log((p ** alpha).sum()) / (1 - alpha)
    return float(H / math.log(V))


def unit_stats(seg, word_lists):
    c = Counter()
    n_words = 0
    for ws in word_lists:
        for u in seg.encode(ws):
            c.update(u)
        n_words += len(ws)
    n_units = sum(c.values())
    return {"vocab_realised": len(c), "units_per_word": n_units / n_words,
            "renyi_2.5": renyi_efficiency(c, 2.5), "shannon_eff": renyi_efficiency(c, 1)}


# --------------------------------------------------------------- the model
class BiLSTMTagger(nn.Module):
    def __init__(self, n_vocab, emb=128, hid=192, n_layers=2, n_labels=len(LABELS), drop=0.3):
        super().__init__()
        self.emb = nn.Embedding(n_vocab, emb, padding_idx=0)
        self.lstm = nn.LSTM(emb, hid, n_layers, batch_first=True, bidirectional=True,
                            dropout=drop)
        self.drop = nn.Dropout(drop)
        self.out = nn.Linear(2 * hid, n_labels)

    def forward(self, x):
        h, _ = self.lstm(self.drop(self.emb(x)))
        return self.out(self.drop(h))


def _vectorise(seg, data, vocab=None, window=512):
    """Encode records into windows of <= `window` units that break only at word
    boundaries, so no word is ever truncated away (a single word longer than
    the window keeps its first `window` units).  Each window is
    (unit_ids, first_pos, word_idx, labels, mask, record_idx)."""
    build = vocab is None
    vocab = vocab or {"<pad>": 0, "<unk>": 1}
    wins = []
    for di, d in enumerate(data):
        cur, first, widx = [], [], []
        for wi, us in enumerate(seg.encode(d["tokens"])):
            ids = []
            for u in us:
                if build and u not in vocab:
                    vocab[u] = len(vocab)
                ids.append(vocab.get(u, 1))
            ids = ids[:window]
            if cur and len(cur) + len(ids) > window:
                wins.append((cur, first, widx, di)); cur, first, widx = [], [], []
            first.append(len(cur)); widx.append(wi); cur += ids
        if cur:
            wins.append((cur, first, widx, di))
    out = []
    for cur, first, widx, di in wins:
        d = data[di]
        y = [L2I[d["labels"][w]] for w in widx]
        m = [d["mask"][w] for w in widx]
        lab_pos = torch.tensor([f for f, mm in zip(first, m) if mm], dtype=torch.long)
        lab_y = torch.tensor([yy for yy, mm in zip(y, m) if mm], dtype=torch.long)
        out.append({"x": torch.tensor(cur, dtype=torch.long), "first": torch.tensor(first, dtype=torch.long),
                    "widx": widx, "di": di, "pos": lab_pos, "y": lab_y})
    return out, vocab


def _bucketed(wins, bs, rng=None):
    """Batches of similar-length windows (less padding); batch order shuffled."""
    order = sorted(range(len(wins)), key=lambda i: len(wins[i]["x"]))
    batches = [order[s:s + bs] for s in range(0, len(order), bs)]
    if rng is not None:
        rng.shuffle(batches)
    return batches


def _pad(wins, idx):
    T = max(len(wins[i]["x"]) for i in idx)
    x = torch.zeros(len(idx), T, dtype=torch.long)
    for r, i in enumerate(idx):
        x[r, :len(wins[i]["x"])] = wins[i]["x"]
    return x, T


def _predict(model, wins, data, bs):
    preds = [["O"] * len(d["tokens"]) for d in data]
    model.eval()
    with torch.no_grad(), torch.autocast(DEVICE.type, dtype=torch.float16, enabled=DEVICE.type == "cuda"):
        for idx in _bucketed(wins, bs * 2):
            x, T = _pad(wins, idx)
            lg = model(x.to(DEVICE)).float().argmax(-1).cpu()
            for r, i in enumerate(idx):
                w = wins[i]
                for wi, k in zip(w["widx"], lg[r, w["first"]].tolist()):
                    preds[w["di"]][wi] = LABELS[k]
    model.train()
    return preds


def train_eval_curve(seg, train, test, epochs=20, eval_at=None, bs=32, lr=2e-3, seed=0,
                     window=512, word_dropout=0.1):
    """Train once; return ({epoch: test predictions}, info).  `eval_at` lists
    the epochs at which to predict (default: only the last)."""
    eval_at = sorted(set(eval_at or [epochs]))
    torch.manual_seed(C.SEED + seed)
    rng = np.random.default_rng(C.SEED + seed)
    tr, vocab = _vectorise(seg, train, window=window)
    te, _ = _vectorise(seg, test, vocab, window=window)
    model = BiLSTMTagger(len(vocab)).to(DEVICE)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    use_amp = DEVICE.type == "cuda"
    scaler = torch.amp.GradScaler(enabled=use_amp)
    lossf = nn.CrossEntropyLoss()
    out, t0, ep_times = {}, time.time(), []
    for ep in range(1, max(eval_at) + 1):
        te0 = time.time()
        for idx in _bucketed(tr, bs, rng):
            x, T = _pad(tr, idx)
            x = x.to(DEVICE)
            if word_dropout:
                x = x.masked_fill((torch.rand(x.shape, device=DEVICE) < word_dropout) & (x > 0), 1)
            flat = torch.cat([tr[i]["pos"] + r * T for r, i in enumerate(idx)]).to(DEVICE)
            y = torch.cat([tr[i]["y"] for i in idx]).to(DEVICE)
            if len(y) == 0:
                continue
            with torch.autocast(DEVICE.type, dtype=torch.float16, enabled=use_amp):
                logits = model(x)
            loss = lossf(logits.float().reshape(-1, logits.shape[-1])[flat], y)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            scaler.step(opt); scaler.update()
        ep_times.append(time.time() - te0)
        if ep in eval_at:
            out[ep] = _predict(model, te, test, bs)
    info = {"seconds": time.time() - t0, "sec_per_epoch": float(np.mean(ep_times)), "vocab": len(vocab),
            "n_train_windows": len(tr), "max_window": max(len(w["x"]) for w in tr)}
    return out, info


def train_and_predict(seg, train, test, epochs=20, seed=0, log=None, **kw):
    out, info = train_eval_curve(seg, train, test, epochs=epochs, seed=seed, **kw)
    if log:
        log(f"    trained {seg.name} in {info['seconds']:.0f}s (vocab {info['vocab']})")
    return out[epochs]


# ---------------------------------------------------------- evaluation
def spans(labels):
    out, cur = [], None
    for i, l in enumerate(labels + ["O"]):
        if l.startswith("B-") or l == "O" or (l.startswith("I-") and (cur is None or cur[0] != l[2:])):
            if cur:
                out.append((cur[0], cur[1], i))
            cur = (l[2:], i) if l != "O" else None
            if l.startswith("I-"):   # orphan I- starts a span
                cur = (l[2:], i)
    return out


def _tags(in_list, seen, home):
    li = f"list={'in' if in_list else 'out'}"
    se = f"seen={'yes' if seen else 'no'}"
    return [("all",), (li,), (se,), (li, se), (f"home={'yes' if home else 'no'}",)]


def reference_lists():
    import json
    ing = frozenset(json.load(open(C.RDATA / "ingredient_list.json"))["surfaces"])
    closed = frozenset(json.load(open(C.RDATA / "indication_terms.json"))["closed"])
    return ing, closed


def evaluate(test, preds, train_surfaces=None, ing_list=None, closed=None):
    """Entity-level exact-match evaluation restricted to fully-labelled regions
    (a predicted span counts only if every token in it is labelled).
    Every gold and predicted span is tagged by list membership (ING surface in
    the reference list / IND normal form in the closed set), by whether its
    surface was an entity in training (retention vs extraction; Taille et al.
    2021) and by home field, so P, R and F exist for every cell."""
    from .corpus import norm_term
    if ing_list is None or closed is None:
        ing_list, closed = reference_lists()
    train_surfaces = train_surfaces or set()
    cells = Counter()
    for d, p in zip(test, preds):
        m = d["mask"]
        gold = {(e["type"], e["start"], e["end"]): e for e in d["entities"]}
        ps = pred_set(p, m)
        for key, e in gold.items():
            for t in _tags(e["in_list"], e["surface"] in train_surfaces, e["home"]):
                cells[(e["type"], t, "gold")] += 1
                if key in ps:
                    cells[(e["type"], t, "tp")] += 1
        for s in ps:
            typ = s[0]
            surf = " ".join(d["tokens"][s[1]:s[2]])
            inl = surf in ing_list if typ == "ING" else norm_term(surf) in closed
            home = d["fields"][s[1]] == ("constituents" if typ == "ING" else "indication")
            for t in _tags(inl, surf in train_surfaces, home):
                cells[(typ, t, "pred")] += 1
    return cells


def pred_set(p, m):
    return {s for s in spans(p) if all(m[s[1]:s[2]])}


def prf(cells, typ, tag=("all",)):
    tp, g, pp = cells[(typ, tag, "tp")], cells[(typ, tag, "gold")], cells[(typ, tag, "pred")]
    r = tp / g if g else float("nan")
    pr = tp / pp if pp else float("nan")
    f = 2 * pr * r / (pr + r) if (pr + r) and not math.isnan(pr + r) else 0.0
    return {"P": pr, "R": r, "F": f, "n_gold": g, "n_pred": pp}
