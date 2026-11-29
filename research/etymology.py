"""Sanskrit / non-Sanskrit etymology label for every gold entity (RQ4 split).

    python -m research.etymology       # needs data/external/xml/mw.xml

An entity is *Sanskrit-derived* (primary label) iff it contains no
Sinhala-only sound and every content word resolves to a Monier-Williams
headword, directly, after stripping a Sinhala nominal ending, or as a
2-3 part dictionary compound with parts of >= 4 SLP1 characters
(words shorter than 4 SLP1 characters are never counted as resolved)
(the same logic as resolvers/sanskrit_resolver.py, Tier 1-2, re-implemented
on the MW XML because pycdsl's downloader no longer works).

A *strict* label additionally requires the phonological tatsama signal of the
repo resolver's router (aspirate, sibilant ś/ṣ, jñ, vocalic r, visarga or a
word-initial conjunct), which native Sinhala words lack.  RQ4 reports the
interaction under both labels.  The resolver cannot see Tamil or Arabic
strata, so both labels can only *under*-assign the Sanskrit class.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from functools import lru_cache

from . import common as C
from .translit import to_slp1

MW_XML = C.DATA / "external" / "xml" / "mw.xml"
MIN_PART = 4          # SLP1 chars; shorter MW hits are mostly accidental (ala, tip)
SIN_SUFFIX_SLP1 = ["aya", "ya", "yA", "va", "M", "H", "yi", "ti", "ta"]
MAHAPRANA = set("ඛඝඡඣඨඪථධඵභශෂඥඍඎෘෲඃ")
INIT_CONJ = re.compile(r"^[ක-ෆ]්‍?[ක-ෆ]")


@lru_cache(maxsize=1)
def mw_headwords():
    keys = set(re.findall(r"<key1>([^<]+)</key1>", MW_XML.read_text(encoding="utf-8")))
    return frozenset(k.replace("-", "") for k in keys)


def _direct(s, mw):
    if s in mw:
        return True
    for suf in SIN_SUFFIX_SLP1:
        if s.endswith(suf) and len(s) - len(suf) >= 3 and s[: -len(suf)] in mw:
            return True
    # Sinhala drops final -a of stems inconsistently; try adding it
    return (s + "a") in mw if len(s) >= 3 else False


@lru_cache(maxsize=200_000)
def _compound(s, depth=3):
    mw = mw_headwords()
    if len(s) >= MIN_PART and _direct(s, mw):
        return True
    if depth <= 1 or len(s) < 2 * MIN_PART:
        return False
    for i in range(len(s) - MIN_PART, MIN_PART - 1, -1):
        if s[:i] in mw and _compound(s[i:], depth - 1):
            return True
    return False


def word_is_sanskrit(w: str) -> bool:
    s = to_slp1(w)
    if s is None or len(s) < MIN_PART:
        return False
    return _compound(s)


def tatsama_signal(w: str) -> bool:
    return any(c in MAHAPRANA for c in w) or bool(INIT_CONJ.match(w))


def label(surface: str):
    words = [w for w in surface.split() if C.SIN_LETTER.search(w) and len(C.aksharas(w)) >= 2]
    if not words:
        return {"sanskrit": False, "sanskrit_strict": False}
    skt = all(word_is_sanskrit(w) for w in words)
    return {"sanskrit": skt, "sanskrit_strict": skt and any(tatsama_signal(w) for w in words)}


def main():
    data = C.read_jsonl(C.RDATA / "ner.jsonl")
    surfaces = {e["surface"] for d in data for e in d["entities"]}
    lab = {s: label(s) for s in sorted(surfaces)}
    C.dump(lab, C.RDATA / "etymology.json")
    c = Counter()
    for d in data:
        for e in d["entities"]:
            l = lab[e["surface"]]
            c[(e["type"], l["sanskrit"], l["sanskrit_strict"])] += 1
    summ = {f"{t}|skt={a}|strict={b}": n for (t, a, b), n in sorted(c.items())}
    for t in ("ING", "IND"):
        tot = sum(n for (tt, *_), n in c.items() if tt == t)
        summ[f"{t}_sanskrit_share"] = sum(n for (tt, a, _), n in c.items() if tt == t and a) / tot
        summ[f"{t}_sanskrit_strict_share"] = sum(n for (tt, _, b), n in c.items() if tt == t and b) / tot
    C.dump(summ, C.OUT / "etymology_summary.json")
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
