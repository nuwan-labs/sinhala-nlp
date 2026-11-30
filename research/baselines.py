"""Baseline corpora as lists of documents of raw text, same tokeniser as the register.

  wiki : Sinhala Wikipedia articles (general domain, encyclopaedic)   -- primary
  news : NLPC-UOM POS-tagged news, cut into 400-token pseudo-documents -- primary
  gov  : parliamentary order papers (restricted administrative register) -- control,
         smaller than the register, so register is interpolated *down* to it.
"""
from __future__ import annotations

import json
from functools import lru_cache

import numpy as np

from . import common as C

WIKI_TOKEN_CAP = 1_500_000


@lru_cache(maxsize=None)
def wiki_docs():
    p = C.DATA / "baselines" / "siwiki_docs.jsonl"
    docs = [json.loads(l)["text"] for l in open(p, encoding="utf-8")]
    order = C.rng(1).permutation(len(docs))
    out, n = [], 0
    for i in order:
        out.append(docs[i])
        n += len(docs[i].split())
        if n >= WIKI_TOKEN_CAP:
            break
    return tuple(out)


def _blocks(tokens, size=400):
    return tuple(" ".join(tokens[i:i + size]) for i in range(0, len(tokens), size))


@lru_cache(maxsize=None)
def news_docs():
    toks = (C.DATA / "baselines" / "news_tokens.txt").read_text(encoding="utf-8").split()
    return _blocks(toks)


@lru_cache(maxsize=None)
def gov_docs():
    t = (C.DATA / "baselines" / "gov_sinhala.txt").read_text(encoding="utf-8", errors="replace")
    # order papers repeat boilerplate lines verbatim (1,133 lines, 512 unique): keep each line once (review fix)
    lines = list(dict.fromkeys(l.strip() for l in t.splitlines() if l.strip()))
    return _blocks(" ".join(lines).split())


COMMONS = C.DATA / "baselines" / "commons"


@lru_cache(maxsize=None)
def _commons_blocks(name):
    """sinhala-commons sentences (no document structure) shuffled with a fixed
    seed, capped at WIKI_TOKEN_CAP tokens, and cut into 400-token blocks.
    Blocks of unrelated sentences are more topically mixed than real documents,
    which can only make these baselines look *less* restricted."""
    if name == "health":
        sents = json.load(open(COMMONS / "minuri_by_register.json", encoding="utf-8"))["Health"]
    else:
        import pandas as pd
        d = pd.read_parquet(COMMONS / "web" / "test-sanitized_crawl-00000.parquet")
        sents = d.loc[d.register == "web", "text"].tolist()
    order = C.rng(2).permutation(len(sents))
    toks, n = [], 0
    for i in order:
        t = C.tokenize(sents[i])
        n += len(t)
        if t and t[-1] not in (".", "?", "!", "।"):
            t.append(".")              # many commons sentences lack final punctuation: keep the boundary
        toks += t
        if n >= WIKI_TOKEN_CAP:
            break
    return _blocks(toks)


def commons_web_docs():
    return _commons_blocks("web")


def commons_health_docs():
    return _commons_blocks("health")


BASELINES = {"wiki": wiki_docs, "news": news_docs, "gov": gov_docs}
PRIMARY = ("wiki", "news")
# robustness baselines from heymeowcat/sinhala-commons (added after the RQ1 run;
# reported separately in out/rq1_commons.json, verdicts on PRIMARY unchanged)
EXTRA = {"commons_web": commons_web_docs, "commons_health": commons_health_docs}


def sentences(docs):
    """Sentence split on full stops / newlines (for construction baselines)."""
    out = []
    for d in docs:
        for s in C.re.split(r"(?<=[.?!।])\s+|\n+", d):
            s = s.strip()
            if s:
                out.append(s)
    return out
