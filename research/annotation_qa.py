"""Guideline-consistency QA of a gold TSV (no model output is consulted).

    python -m research.annotation_qa annotation/gold_claude_A.tsv
"""
from __future__ import annotations

import sys
from collections import Counter, defaultdict

from . import common as C
from .annotation import read_tsv
from .ner_data import IND_LEAD_DROP, IND_TRAIL_DROP, QTY_WORDS
from .tagger import spans

CONNECT = {"හා", "සහ", "හෝ", "ද", "යන", "සහිත", ",", ".", ";", "(", ")"}
UNIT_ONLY = {"කර්ෂ", "කළඳ", "කලං", "කලන්", "පලම්", "පල", "ග්‍රෑම්", "ග්‍රෑ", "මි", "ලීටර්", "සේරු", "තුලා",
             "බැගින්", "බැඟින්", "බෝතල්", "නැලිය", "නැලි", "රාත්තල්", "කුරුණි", "අවුන්ස", "තෝලා", "රක්තිකා",
             "මංචාඩි", "ගුංජා", "මාෂක"}


def qa(path):
    gold = read_tsv(path)
    ner = {d["fid"]: d for d in C.read_jsonl(C.RDATA / "ner.jsonl")}
    issues = defaultdict(list)
    ent_tokens = Counter(); o_tokens = Counter(); where = defaultdict(set)
    for fid, labs in gold.items():
        d = ner[fid]; t = d["tokens"]; f = d["fields"]
        L = [labs[i] for i in range(len(t))]
        for typ, s, e in spans(L):
            toks = t[s:e]
            if len({f[i] for i in range(s, e)}) > 1:
                issues["span crosses fields"].append((fid, s, typ, " ".join(toks)))
            if f[s] == "name":
                issues["entity inside formula name"].append((fid, s, typ, " ".join(toks)))
            if any(x in CONNECT for x in toks):
                issues["connective/punctuation inside span"].append((fid, s, typ, " ".join(toks)))
            if typ == "IND" and (toks[0] in IND_LEAD_DROP or toks[-1] in IND_TRAIL_DROP or toks[0].endswith("ගේ")):
                issues["IND span keeps quantifier/particle/patient group"].append((fid, s, typ, " ".join(toks)))
            if typ == "ING" and any(x in UNIT_ONLY or not C.SIN_LETTER.search(x) for x in toks):
                issues["ING span contains unit/number"].append((fid, s, typ, " ".join(toks)))
            if len(toks) > 5:
                issues["very long span (>5 tokens)"].append((fid, s, typ, " ".join(toks)))
            for x in toks:
                ent_tokens[(x, typ)] += 1; where[(x, typ)].add(fid)
        for i, (x, l) in enumerate(zip(t, L)):
            if l == "O" and C.SIN_LETTER.search(x) and f[i] != "name":
                o_tokens[x] += 1
    # the same single-token surface used as an entity >= 3 times but left O >= 2 times outside names
    incons = []
    for (x, typ), n in ent_tokens.items():
        if n >= 3 and o_tokens[x] >= 2 and x not in QTY_WORDS:
            incons.append((x, typ, n, o_tokens[x]))
    return issues, sorted(incons, key=lambda r: -r[3])


if __name__ == "__main__":
    issues, incons = qa(sys.argv[1])
    for k, v in issues.items():
        print(f"\n## {k}: {len(v)}")
        for r in v[:40]:
            print("  ", r)
    print(f"\n## token labelled entity >=3x but O >=2x elsewhere: {len(incons)}")
    for r in incons[:40]:
        print("  ", r)
