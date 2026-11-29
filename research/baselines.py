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
    return _blocks(t.split())


BASELINES = {"wiki": wiki_docs, "news": news_docs, "gov": gov_docs}
PRIMARY = ("wiki", "news")


def sentences(docs):
    """Sentence split on full stops / newlines (for construction baselines)."""
    out = []
    for d in docs:
        for s in C.re.split(r"(?<=[.?!।])\s+|\n+", d):
            s = s.strip()
            if s:
                out.append(s)
    return out
