"""Shared paths, seed, normalisation and tokenisation for the research package.

One tokeniser is applied to the register and to every baseline so that counts
are comparable: NFC, punctuation split off, then *lexical* tokens are the
whitespace tokens that contain at least one Sinhala letter.
"""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import numpy as np
import regex as re

SEED = 20261129
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RDATA = Path(__file__).resolve().parent / "data"
OUT = Path(__file__).resolve().parent / "out"
RDATA.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)

ZWJ = "‍"
VIRAMA = "්"
SIN_LETTER = re.compile(r"[අ-ෆ]")       # independent vowels + consonants
SIN_ANY = re.compile(r"[඀-෿]")
PUNCT = re.compile(r"([.,;:!?()\[\]{}\"'“”‘’\-–—/|।॥])")
GRAPHEME = re.compile(r"\X")


def rng(offset: int = 0):
    return np.random.default_rng(SEED + offset)


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


def tokenize(text: str) -> list[str]:
    """All tokens, punctuation split off."""
    return PUNCT.sub(r" \1 ", nfc(text)).split()


def lex_tokens(text: str) -> list[str]:
    """Lexical tokens: contain a Sinhala letter.  Digits / latin / punctuation dropped."""
    return [t for t in tokenize(text) if SIN_LETTER.search(t)]


def graphemes(text: str) -> list[str]:
    return GRAPHEME.findall(text)


def aksharas(word: str) -> list[str]:
    """Orthographic syllables: grapheme clusters, merging a cluster that ends in
    virama(+ZWJ) with the next, so conjuncts form one unit."""
    out, buf = [], ""
    for g in graphemes(word):
        buf += g
        if g.rstrip(ZWJ).endswith(VIRAMA):
            continue
        out.append(buf)
        buf = ""
    if buf:
        out.append(buf)
    return out


# ---- light, rule-based Sinhala stemmer (for the 'stem' unit of RQ1) --------
# Longest-match strip of common nominal case/number endings and the
# definite/emphatic clitics.  It is a *unit*, not a morphological analyser:
# the same rule is applied to register and baselines, which is all RQ1 needs.
_SUFFIXES = sorted("""
යන්ගෙන් යන්ගේ යන්ට යන්හි යන්නට යන්නේ යන්ගෙ යෙකු යෙක් යකට යකින් යකි යක්
යෙහි යෙන් යට යේ යන් යා ය යි
වලින් වලට වල ගෙන් ගේ ට හි එහි ෙන් ින් ින ට ක් ද ත් ම
""".split(), key=len, reverse=True)


def stem(tok: str) -> str:
    for s in _SUFFIXES:
        if tok.endswith(s) and len(aksharas(tok[: -len(s)])) >= 2:
            return tok[: -len(s)]
    return tok


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def dump(obj, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, default=float)
