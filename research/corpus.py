"""Phase 1a: compile the structured register corpus and its reference lists.

    python -m research.corpus

Writes (research/data/):
  formulas.jsonl        one record per formula, six fields + page + OCR flag
  indication_terms.json corpus-defined indication inventory (closed set + tail)
  ingredient_list.json  reference list of ingredient surfaces (materia medica
                        + gazetteer), the distant-supervision lexicon
  corpus_stats.json     headline counts quoted in the dissertation
"""
from __future__ import annotations

import sys
from collections import Counter, defaultdict

from analysis import common as AC
from . import common as C
from .common import re

# ---------------------------------------------------------------- formulas
FIELDS = ["name", "constituents", "preparation", "indication", "vehicle", "dosage"]


def _malformed(text: str) -> int:
    """Orthographically impossible sequences: a Sinhala dependent sign
    (virama / vowel sign, U+0DCA-U+0DF3) not preceded by a consonant, a ZWJ, or
    another dependent sign -- the signature of an OCR split or misread."""
    bad = 0
    t = C.nfc(text)
    for i, ch in enumerate(t):
        if "\u0dca" <= ch <= "\u0df3":
            prev = t[i - 1] if i else " "
            if not ("\u0d9a" <= prev <= "\u0dc6" or "\u0dca" <= prev <= "\u0df3"
                    or prev in ("\u200d", "\u0d82", "\u0d83")):
                bad += 1
    return bad


def build_formulas():
    rows = []
    for i, e in enumerate(AC.load_formulas("name_page")):
        d = AC.formula_field_texts(e)
        cons = [C.nfc(x) for x in AC.constituent_lines(e)]
        rec = {
            "fid": f"F{i:04d}",
            "number": e.get("අංකය"),
            "page": e.get("source_page"),
            "name": C.nfc(d["name"]),
            "constituents": cons,
            "preparation": C.nfc(d["preparation"]),
            "indication": C.nfc(d["indication"]),
            "vehicle": C.nfc(d["vehicle"]),
            "dosage": C.nfc(d["dosage"]),
        }
        full = " ".join([rec["name"], *cons, rec["preparation"], rec["indication"],
                         rec["vehicle"], rec["dosage"]])
        rec["n_malformed"] = _malformed(full)
        rec["ocr_clean"] = rec["n_malformed"] == 0
        rows.append(rec)
    return rows


def formula_text(r, fields=FIELDS) -> str:
    parts = []
    for f in fields:
        v = r[f]
        parts.append(" ".join(v) if isinstance(v, list) else v)
    return " ".join(p for p in parts if p)


# ------------------------------------------------- indication term inventory
# The indication field is "a run of disease terms closed by a Sinhala
# predicate".  We cut each clause at its closing predicate, split the run on
# list separators, and normalise each term by stripping case endings.
CLOSERS = sorted("""
නස යි|නසයි|නසන්නේ ය|නසන්නේ යි|නාශක යි|නාශකයි|නාශක ය|නාශක වේ|හිත යි|හිතයි|හිත ය|විශේෂ යි|විශේෂයි|
යෝග්‍ය වේ|යෝග්‍ය යි|සඳහා යෙදේ|සඳහා ය|සඳහා යොදති|යෙදේ|යොදති|යොදනු ලැබේ|යොදන්නේ ය|සුව කෙරේ|සුව වේ|
ශ්‍රේෂ්ඨ යි|ශ්‍රේෂ්ඨ ය|ශ්‍රේෂ්ඨයි|විශිෂ්ට යි|විශිෂ්ට ය|ප්‍රත්‍යක්ෂ යි|නසා ලයි|දුරු කරයි|දුරු කෙරේ|
ගුණ යි|ගුණ දෙයි|මනා ය|හිතවති|හිතකර යි
""".replace("\n", "").split("|"), key=len, reverse=True)
CLOSERS = [C.nfc(c.strip()) for c in CLOSERS if c.strip()]
LIST_SEP = re.compile(r"\s*(?:,|\bහා\b|\bසහ\b|\bහෝ\b|\bද\b|\bයන\b|\bආදී\b|\bආදි\b|\bයන මේවා\b|\bමේවා\b)\s*")
TERM_ENDINGS = sorted("""
රෝගයන්හි රෝගයන් රෝගයට රෝගය රෝගවලට රෝගවල රෝග යන්හි යන්ට යෙහි යනට යන් යට යේ ය ට හි
""".split(), key=len, reverse=True)
# DROP: function words and, after inspection of the >=5 list, three non-terms
# (පාන 'drinking' from "පානය කළ යුතු"; OCR fragments නස්‍ and අභ්‍යග).
DROP = set("""පාන නස්‍ අභ්‍යග රෝග මේ සියලු සියළු සියළුම සියලුම විවිධ නානාවිධ නොයෙක් ආදී ආදි යන ද හා සහ හෝ
විශේෂයෙන් ශීඝ්‍රයෙන් ඉක්මනින් සහිත""".split())


def norm_term(t: str) -> str:
    t = C.nfc(t).strip(" .,;:()-")
    for s in TERM_ENDINGS:
        if t.endswith(s) and len(C.aksharas(t[: -len(s)].strip())) >= 2:
            t = t[: -len(s)].strip()
            break
    return t


def indication_clauses(text: str):
    """Yield (term_run, closer) for clauses closed by a recognised predicate."""
    for cl in re.split(r"\s\.\s?|\.$", C.nfc(text)):
        cl = re.sub(r"\([^)]*\)", " ", cl).strip()
        if not cl:
            continue
        for c in CLOSERS:
            if cl.endswith(c):
                yield cl[: -len(c)].strip(), c
                break
        else:
            yield None, cl.split()[-1] if cl.split() else ""


def indication_terms(text: str) -> list[str]:
    out = []
    for run, closer in indication_clauses(text):
        if not run:
            continue
        for piece in LIST_SEP.split(run):
            piece = piece.strip()
            if not piece or len(piece.split()) > 4:
                continue      # long pieces are prose, not a term
            t = norm_term(piece)
            if t and t not in DROP and C.SIN_LETTER.search(t):
                out.append(t)
    return out


def build_indication_inventory(rows, min_formulas=5):
    df = Counter()
    for r in rows:
        df.update(set(indication_terms(r["indication"])))
    closed = sorted([t for t, n in df.items() if n >= min_formulas], key=lambda t: -df[t])
    icd = AC.load_json("indication_icd11_tm2.json")
    icd_by_si = {C.nfc(v["sinhala_surface"]): (k, v.get("tm2_code")) for k, v in icd.items()
                 if v.get("sinhala_surface")}
    anchored = {t: icd_by_si[t] for t in closed if t in icd_by_si}
    return {
        "definition": f"indication terms realised in >= {min_formulas} formulas",
        "min_formulas": min_formulas,
        "closed": closed,
        "closed_df": {t: df[t] for t in closed},
        "tail_n_types": sum(1 for t, n in df.items() if n < min_formulas),
        "all_df": dict(df.most_common()),
        "icd11_tm2_anchor": anchored,
        "icd11_coverage_of_closed": len(anchored) / max(1, len(closed)),
    }


# ------------------------------------------------- ingredient reference list
QTY = re.compile(r"\b(?:කර්ෂ|කළඳ|කලං|කලන්|පලම්|පල|ග්‍රෑම්|ග්‍රෑ|මි|ලීටර්|සේරු|තුලා|මදට|මද|පත|ප්‍රස්ථ|"
                 r"කුඩුව|කොටස|කොටස්|බැගින්|බැඟින්|සම)\b.*$")


def ingredient_mention(line: str) -> str:
    """Strip quantities / parentheticals / trailing numerals from a constituent line."""
    s = re.sub(r"\([^)]*\)", " ", C.nfc(line))
    s = QTY.sub(" ", s)
    s = re.sub(r"[\d.,:;\-–]+", " ", s)
    return " ".join(w for w in s.split() if C.SIN_LETTER.search(w))


# Excluded by hand: adjective / generic part-word / disease homograph.
LIST_EXCLUDE = {"අමු": "adjective 'raw', only part of names", "මල්": "generic 'flower(s)', a part-word",
                "වෘද්ධි": "mostly the disease (hernia) in this text"}


def build_ingredient_list(rows=None):
    g = AC.load_json("gazetteer.json")["by_surface"]
    mm = AC.load_json("materia_medica.json")["by_sinhala"]
    surf = {}
    for s, info in g.items():
        if info.get("primary") == "Ingredient":
            surf[C.nfc(s)] = info.get("subtype") or "ingredient"
    for s, info in mm.items():
        surf.setdefault(C.nfc(s), (info.get("section") if isinstance(info, dict) else None) or "plant")
    # Data-driven exclusion: a single-word entry used >= 10 times outside
    # constituent lists and > 5x as often there as inside them is a function
    # word or homograph in this register (catches වේ 'is', තලා 'crushing', උණ 'fever').
    dropped = dict(LIST_EXCLUDE)
    if rows is not None:
        inside, outside = Counter(), Counter()
        for r in rows:
            for l in r["constituents"]:
                inside.update(C.tokenize(l))
            for f in ("name", "preparation", "indication", "vehicle", "dosage"):
                outside.update(C.tokenize(r[f]))
        for s_ in list(surf):
            if " " not in s_ and outside[s_] >= 10 and outside[s_] > 5 * max(1, inside[s_]):
                dropped[s_] = f"used {outside[s_]}x outside constituent lists vs {inside[s_]}x inside"
    for s_ in dropped:
        surf.pop(s_, None)
    return {"n": len(surf), "surfaces": dict(sorted(surf.items())), "excluded": dropped}


# ------------------------------------------------------------------ main
def main():
    rows = build_formulas()
    C.write_jsonl(C.RDATA / "formulas.jsonl", rows)
    inv = build_indication_inventory(rows)
    C.dump(inv, C.RDATA / "indication_terms.json")
    ing = build_ingredient_list(rows)
    C.dump(ing, C.RDATA / "ingredient_list.json")

    toks = [t for r in rows for t in C.tokenize(formula_text(r))]
    lex = [t for r in rows for t in C.lex_tokens(formula_text(r))]
    mentions = [ingredient_mention(l) for r in rows for l in r["constituents"]]
    mentions = [m for m in mentions if m]
    m_types = Counter(mentions)
    in_list = sum(1 for m in mentions if m in ing["surfaces"])
    field_presence = {f: sum(1 for r in rows if r[f]) / len(rows) for f in FIELDS}
    prep_verbs = [len(re.findall(r"\S+ා(?=\s|,|$)", r["preparation"])) for r in rows if r["preparation"]]
    lc = Counter(lex)
    stats = {
        "n_formulas": len(rows),
        "pages": [min(r["page"] for r in rows), max(r["page"] for r in rows)],
        "n_tokens_all": len(toks),
        "n_lexical_tokens": len(lex),
        "n_lexical_types": len(lc),
        "hapax_type_share": sum(1 for v in lc.values() if v == 1) / len(lc),
        "bytes_per_lexical_word": sum(len(t.encode()) for t in lex) / len(lex),
        "field_presence": field_presence,
        "ingredient_mentions": len(mentions),
        "ingredient_mention_types": len(m_types),
        "mentions_per_formula": len(mentions) / len(rows),
        "mention_in_reference_list_share": in_list / len(mentions),
        "indication_closed_size": len(inv["closed"]),
        "indication_tail_types": inv["tail_n_types"],
        "indication_closed_icd_coverage": inv["icd11_coverage_of_closed"],
        "ocr_clean_formulas": sum(r["ocr_clean"] for r in rows),
        "prep_fields_with_3plus_nonfinite": sum(1 for n in prep_verbs if n >= 3) / max(1, len(prep_verbs)),
    }
    C.dump(stats, C.OUT / "corpus_stats.json")
    for k, v in stats.items():
        print(f"{k:38s} {v}")
    print("closed indication set:", inv["closed"][:60])


if __name__ == "__main__":
    sys.exit(main())
