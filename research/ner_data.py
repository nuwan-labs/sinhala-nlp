"""The extraction task shared by RQ2, RQ3 and RQ4.

    python -m research.ner_data      # writes research/data/ner.jsonl + summary

Each formula becomes one marker-free word sequence.  Its fields are
concatenated in a per-formula random order (seeded) with no field labels, so
an entity's type cannot be read off a marker or an absolute position.

Distant supervision from field position (Mintz et al. 2009; Ratner et al. 2017):
  constituents field  -> every substance named on a constituent line is ING
                         (the layout guarantees it); quantities are O.
                         Fully labelled (mask = 1).
  indication field    -> every list item in a clause closed by a recognised
                         predicate is IND; the closer and separators are O.
                         Clauses with no recognised closer are prose and are
                         left unlabelled (mask = 0).
  other fields        -> reference-list matches only (ingredient list -> ING,
                         closed indication set -> IND); punctuation/digits O;
                         every other token is unlabelled (mask = 0), not
                         negative (Peng et al. 2019; Meng et al. 2021).

Every gold entity carries:
  in_list : ING surface in the ingredient reference list / IND normal form in
            the corpus-defined closed indication set
  home    : whether it sits in its home field (field-position control)
"""
from __future__ import annotations

import json
from collections import Counter

from . import common as C
from . import corpus as K

LABELS = ["O", "B-ING", "I-ING", "B-IND", "I-IND"]
SEPS = {",", "හා", "සහ", "හෝ", "ද", "යන", "ආදී", "ආදි", "මේවා", "යන මේවා", ";", "-", "සහිත"}
QTY_WORDS = {"කර්ෂ", "කළඳ", "කලං", "කලන්", "පලම්", "පල", "ග්‍රෑම්", "ග්‍රෑ", "මි", "ලීටර්", "සේරු",
             "තුලා", "මද", "මදට", "පත", "ප්‍රස්ථ", "බැගින්", "බැඟින්", "කොටස", "කොටස්", "යි", "ගත", "යුතු",
             "ය", "ගෙන", "සම", "සමව", "ප්‍රමාණ", "ප්‍රමාණය", "පමණ"}


def _is_neg(tok):
    return not C.SIN_LETTER.search(tok)


def _spans_from_pieces(toks, piece_ok):
    """Split a token run at separators; return [(start, end)] of pieces passing piece_ok."""
    spans, start = [], None
    for i, t in enumerate(toks + [","]):
        if t in SEPS or _is_neg(t):
            if start is not None:
                if piece_ok(toks[start:i]):
                    spans.append((start, i))
                start = None
        elif start is None:
            start = i
    return spans


def constituent_segment(line, ing_list):
    toks = C.tokenize(line)
    # mention = leading run of Sinhala words before any quantity word / digit / '('
    end = 0
    while end < len(toks) and not _is_neg(toks[end]) and toks[end] not in QTY_WORDS:
        end += 1
    labels = ["O"] * len(toks)
    ents = []
    head = toks[:end]
    for s, e in _spans_from_pieces(head, lambda p: len(p) >= 1):
        labels[s] = "B-ING"
        for j in range(s + 1, e):
            labels[j] = "I-ING"
        surf = " ".join(toks[s:e])
        ents.append({"type": "ING", "start": s, "end": e, "surface": surf,
                     "in_list": surf in ing_list, "home": True})
    # parenthetical synonyms and quantity tail are O (fully labelled line)
    return toks, labels, [1] * len(toks), ents


def indication_segment(text, closed):
    toks = C.tokenize(text)
    labels = ["O"] * len(toks)
    mask = [0] * len(toks)
    ents = []
    # clause boundaries at '.'
    bounds, s = [], 0
    for i, t in enumerate(toks + ["."]):
        if t == ".":
            bounds.append((s, i)); s = i + 1
    for cs, ce in bounds:
        clause = toks[cs:ce]
        # drop parentheticals from the run (they are glosses)
        txt = " ".join(clause)
        closer = next((c for c in K.CLOSERS if txt.endswith(c)), None)
        if closer is None:
            if ce < len(toks):
                mask[ce] = 1   # the full stop itself is a sure O
            continue           # prose clause: unlabelled
        n_close = len(closer.split())
        run = clause[: len(clause) - n_close]
        for i in range(cs, ce + (1 if ce < len(toks) else 0)):
            mask[i] = 1
        depth = 0
        flat = []
        for t in run:            # blank out parenthetical glosses
            if t == "(":
                depth += 1
            flat.append("," if depth else t)
            if t == ")":
                depth = max(0, depth - 1)
        ok = lambda p: 1 <= len(p) <= 4 and K.norm_term(" ".join(p)) not in K.DROP
        for ps, pe in _spans_from_pieces(flat, ok):
            a, b = cs + ps, cs + pe
            labels[a] = "B-IND"
            for j in range(a + 1, b):
                labels[j] = "I-IND"
            norm = K.norm_term(" ".join(toks[a:b]))
            ents.append({"type": "IND", "start": a, "end": b, "surface": " ".join(toks[a:b]),
                         "norm": norm, "in_list": norm in closed, "home": True})
    return toks, labels, mask, ents


def lexicon_segment(text, ing_list, closed, max_len=4):
    toks = C.tokenize(text)
    labels = ["O"] * len(toks)
    mask = [1 if _is_neg(t) else 0 for t in toks]
    ents = []
    i = 0
    while i < len(toks):
        hit = None
        for L_ in range(min(max_len, len(toks) - i), 0, -1):
            cand = toks[i:i + L_]
            if any(_is_neg(t) for t in cand):
                continue
            surf = " ".join(cand)
            if surf in ing_list:
                hit = ("ING", L_, surf, True, None); break
            if L_ <= 2 and K.norm_term(surf) in closed:
                hit = ("IND", L_, surf, True, K.norm_term(surf)); break
        if hit:
            typ, L_, surf, inl, norm = hit
            labels[i] = "B-" + typ
            for j in range(i + 1, i + L_):
                labels[j] = "I-" + typ
            for j in range(i, i + L_):
                mask[j] = 1
            e = {"type": typ, "start": i, "end": i + L_, "surface": surf, "in_list": inl, "home": False}
            if norm:
                e["norm"] = norm
            ents.append(e)
            i += L_
        else:
            i += 1
    return toks, labels, mask, ents


def build(seed_offset=7):
    rows = C.read_jsonl(C.RDATA / "formulas.jsonl")
    ing_list = set(json.load(open(C.RDATA / "ingredient_list.json"))["surfaces"])
    closed = set(json.load(open(C.RDATA / "indication_terms.json"))["closed"])
    rng = C.rng(seed_offset)
    out = []
    for r in rows:
        segs = []
        if r["name"]:
            segs.append(("name",) + lexicon_segment(r["name"], ing_list, closed))
        cons = [constituent_segment(l, ing_list) for l in r["constituents"]]
        if cons:
            toks, labs, mask, ents = [], [], [], []
            for t, l, m, e in cons:
                off = len(toks)
                ents += [dict(x, start=x["start"] + off, end=x["end"] + off) for x in e]
                toks += t + [","]; labs += l + ["O"]; mask += m + [1]
            segs.append(("constituents", toks[:-1], labs[:-1], mask[:-1], ents))
        if r["indication"]:
            segs.append(("indication",) + indication_segment(r["indication"], closed))
        for f in ("preparation", "vehicle", "dosage"):
            if r[f]:
                segs.append((f,) + lexicon_segment(r[f], ing_list, closed))
        order = rng.permutation(len(segs))
        toks, labs, mask, ents, fields = [], [], [], [], []
        for k in order:
            f, t, l, m, e = segs[k]
            off = len(toks)
            ents += [dict(x, start=x["start"] + off, end=x["end"] + off, field=f) for x in e]
            toks += t; labs += l; mask += m; fields += [f] * len(t)
        out.append({"fid": r["fid"], "page": r["page"], "tokens": toks, "labels": labs,
                    "mask": mask, "fields": fields, "entities": ents})
    return out


def summary(data):
    ents = [e for d in data for e in d["entities"]]
    c = Counter((e["type"], e["in_list"], e["home"]) for e in ents)
    ntok = sum(len(d["tokens"]) for d in data)
    return {
        "n_formulas": len(data), "n_tokens": ntok,
        "labelled_token_share": sum(sum(d["mask"]) for d in data) / ntok,
        "entities": {f"{t}|{'in' if i else 'out'}_list|{'home' if h else 'away'}": n
                     for (t, i, h), n in sorted(c.items())},
        "ING_types": len({e["surface"] for e in ents if e["type"] == "ING"}),
        "IND_types": len({e.get("norm") for e in ents if e["type"] == "IND"}),
    }


def main():
    data = build()
    C.write_jsonl(C.RDATA / "ner.jsonl", data)
    s = summary(data)
    C.dump(s, C.OUT / "ner_summary.json")
    print(json.dumps(s, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
