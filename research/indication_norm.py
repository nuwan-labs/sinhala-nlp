"""Indication concept normalisation + compound splitting (KG items 5 and 4).

    python -m research.indication_norm      # report + samples for manual checking

Canonical inventory: the 84-term corpus-defined closed core, de-duplicated by a
small documented synonym table (Sinhala <-> Sanskrit doublets and spelling
variants), plus the ICD-11 TM2 lexicon's disease concepts.

Tiers (first success wins; recorded per mapping):
  N0 exact      the term (after synonym folding) is a canonical concept
  N1 affix      strip qualifiers (severity / chronicity: දරුණු, පුරාණ, තරුණ, අසාධ්‍ය ...),
                doṣa / locus qualifiers (වාතජ, පිත්තජ, ඌර්ධවගත ...) and generic heads
                (රෝග, රෝගය, දෝෂ, ව්‍යාධි); kept as `qualifiers` / `doshas`
  N2 orthographic  same, after orthographic folding (as for ingredients)
  N3 fuzzy      one compatible akshara substitution, unique match (as for ingredients)
  N4 compound   sandhi-aware segmentation into doṣa terms + >= 1 canonical concept
                (ජ්වරාතීසාර = jvara + atīsāra; පිත්තශ්ලේෂ්මජ්වර = pitta + śleṣma + jvara);
                the term links to every disease component, doṣas become attributes
  N6 curator    the curator queue (research/kg/curator_queue.tsv): 'y' = same concept,
                'broader' = the term is a narrower kind of the concept (linked, flagged)
  N5 TM2        the base term is itself an Ayurvedic disorder name in the ICD-11
                TM2 index ('(a)' labels of the 648 cached TM2 leaves)
  unmatched / junk (routes of administration, bare 'disease', OCR fragments)
"""
from __future__ import annotations

import json
from collections import Counter

import re

from . import common as C
from .ingredient_norm import okey, _compatible
from .translit import to_iast

# Sinhala/Sanskrit doublets and spellings of the same concept -> one canonical form
SYNONYMS = {
    "උණ": "ජ්වර", "කැස්ස": "කාස", "ඇදුම": "ශ්වාස", "රත්පිත්": "රක්තපිත්ත", "රත්පිත": "රක්තපිත්ත",
    "රක්ත පිත්ත": "රක්තපිත්ත", "වාත රක්ත": "වාතරක්ත", "මූත්‍ර කෘ": "මූත්‍රකෘ", "අග්නිමාද්‍": "මන්දාග්නි",
    "අග්නිමාන්ඩ්‍": "මන්දාග්නි", "අග්නිමාද්‍ය": "මන්දාග්නි", "අග්නිමාන්ද්‍ය": "මන්දාග්නි",
    "ක්‍රිමි": "කෘමි", "හෘද්": "හෘදය", "හෘද": "හෘදය", "ඡර්දි": "වමන", "පිපාසා": "තෘෂ්ණා", "පිපාස": "තෘෂ්ණා",
    "අරෝචක": "අරුචි", "මේහ": "ප්‍රමේහ", "රාජයෂ්මාව": "රාජයක්ෂ්ම", "යක්ෂ්ම": "රාජයක්ෂ්ම", "ග්‍රහණී": "ග්‍රහණි",
    "ප්‍රතිශ්‍යා": "ප්‍රතිශ්‍යාය", "සෙම්": "කඵ", "ශ්ලේෂ්ම": "කඵ", "පිත්": "පිත්ත", "සන්නිපාත": "සන්නි",
}
# a doṣa named ALONE in an indication list denotes that doṣa's disorders
# (වාත = vāta-roga); inside compounds the same words are qualifiers
STANDALONE_DOSHA = {"වාත", "පිත්ත", "කඵ", "සන්නි"}
QUALIFIERS = {"දරුණු", "උග්‍ර", "තද", "පුරාණ", "පුරාතණ", "ජීර්ණ", "තරුණ", "අසාධ්‍ය", "සාධ්‍ය", "අධික",
              "චිරකාලීන", "ප්‍රබල", "බරපතල", "නව", "පැරණි"}
DOSHA_QUAL = {"වාතජ", "පිත්තජ", "කඵජ", "ශ්ලේෂ්මජ", "සන්නිපාත", "සන්නිපාතජ", "ත්‍රිදෝෂ", "ත්‍රිදෝෂජ",
              "ඌර්ධවගත", "අධෝගත", "වාත", "පිත්ත", "පිත්", "කඵ", "සෙම්", "ශ්ලේෂ්ම", "රක්ත", "රක්තජ"}
GENERIC_HEADS = {"රෝග", "රෝගය", "රෝගයන්", "දෝෂ", "ව්‍යාධි", "විකාර", "අවස්ථා", "උපද්‍රව"}
# segments allowed inside compounds besides canonical concepts
DOSHA_SEG = ["ත්‍රිදෝෂ", "සන්නිපාත", "ශ්ලේෂ්ම", "පිත්ත", "වාත", "කඵ", "රක්ත", "ආම"]
JUNK = {"රෝග", "පාන", "නස්‍ය", "නස්‍", "අභ්‍යග", "අභ්‍යංග", "වස්ති", "ලවණ", "ගුඩ", "ආසව", "පාචන", "අෂ්ටාංග"}
# ICD-11 lexicon entries that are not disease concepts (from the earlier enricher)
ICD_BLOCK = {"prabala": "adjective 'strong'", "śānti": "'pacification'", "roga": "generic 'disease'",
             "śleṣmahara": "'phlegm-removing' (an action)", "śvāsakuṭhāra": "a formula name",
             "śvitrahara": "'curing leucoderma' (an action)", "mūtra": "'urine'", "śvasana": "'breathing'",
             "kapha": "a dosha, not a disorder", "tridoṣa": "the three doshas, not a disorder",
             "mūtradoṣa": "vague 'urinary fault'"}


def _iast_key(s):
    k = to_iast(s).replace(" ", "")
    for suf in ("aya", "ya", "yi"):
        if k.endswith(suf) and len(k) > len(suf) + 3:
            k = k[: -len(suf)]
            break
    return k


# TM2 links rejected in the hand-check (research/kg/icd_tm2_handcheck.md)
TM2_BLOCK = {"kapāla": "'skull/scalp' alone; TM2 inclusion term is a skin disease",
             "srāva": "'discharge' in general, not lacrimation",
             "vāta vṛddhi": "Sinhala usage: vāta-type scrotal swelling, not the TM2 'vata aggravation' pattern"}


def _tm2_key(s):
    s = s.lower().replace("-", "").replace(" ", "").replace("’", "").replace("'", "")
    return re.sub(r"(ḥ|ṃ|m)$", "", s)


def tm2_index():
    """Ayurvedic Sanskrit index terms of every ICD-11 TM2 leaf ('(a) ...' labels).
    -> key -> [{code, title, uri, label, primary}]; primary = the leaf's own
    Ayurvedic label (first '(a)' term), not a secondary inclusion term."""
    d = json.load(open(C.DATA / "lexicons" / "icd11_tm2_cache.json"))
    idx = {}
    for v in d.values():
        code = v.get("code") or ""
        if not code or code.endswith(("Y", "Z")):          # 'other specified' / 'unspecified'
            continue
        first = True
        for t in v["indexTerms"]:
            for m in re.finditer(r"\(a\)\s*(.+?)(?=\s*\([bc]\)|$)", t):
                for alt in re.split(r"\s*[;,/]\s*", m.group(1)):
                    rec = {"code": code, "title": v["title"], "uri": v["uri"], "label": alt.strip(), "primary": first}
                    idx.setdefault(_tm2_key(alt), []).append(rec)
                first = False
    return idx


class IndCanon:
    def __init__(self):
        inv = json.load(open(C.RDATA / "indication_terms.json"))
        icd = json.load(open(C.DATA / "lexicons" / "indication_icd11_tm2.json"))
        self.icd = {k: v for k, v in icd.items() if k not in ICD_BLOCK and v.get("tm2_code")}
        concepts = {SYNONYMS.get(C.nfc(t), C.nfc(t)) for t in inv["closed"]}
        concepts |= {C.nfc(v["sinhala_surface"]) for v in self.icd.values() if v.get("sinhala_surface")}
        concepts = ({SYNONYMS.get(c, c) for c in concepts} - JUNK - DOSHA_QUAL - set(SYNONYMS)) | STANDALONE_DOSHA
        self.concepts = concepts
        self.by_key = {}
        for c in concepts:
            self.by_key.setdefault(okey(c), c)
        self.icd_by_iast = {k: v for k, v in self.icd.items()}
        self.tm2 = tm2_index()
        # curator queue: the human 'accept' column wins; otherwise annotator A's pre-fill
        self.curated = {}
        qp = C.ROOT / "research" / "kg" / "curator_queue.tsv"
        if qp.exists():
            import csv
            for r in csv.DictReader(open(qp, encoding="utf-8"), delimiter="\t"):
                d = (r.get("accept(y/n/broader)") or "").strip() or r.get("prefill_annotatorA", "").strip()
                if d in ("y", "broader"):
                    self.curated[C.nfc(r["term"])] = (C.nfc(r["suggested_concept"]), d,
                                                       "human" if (r.get("accept(y/n/broader)") or "").strip() else "prefill")
        self.seg_vocab = sorted(set(concepts) | set(DOSHA_SEG) | set(SYNONYMS) | QUALIFIERS, key=len, reverse=True)

    # ---- single-term lookup ---------------------------------------------
    def _lookup(self, t):
        t = SYNONYMS.get(t, t)
        if t in self.concepts:
            return t, "N0"
        k = okey(t)
        if k in self.by_key:
            return self.by_key[k], "N2"
        syn = {okey(a): b for a, b in SYNONYMS.items()}
        if k in syn:
            return syn[k], "N2"
        return None, None

    def _fuzzy(self, t):
        A = C.aksharas(okey(t))
        if len(A) < 4:
            return None
        hits = []
        for k, c in self.by_key.items():
            B = C.aksharas(k)
            if len(B) == len(A):
                diff = [(a, b) for a, b in zip(A, B) if a != b]
                if len(diff) == 1 and _compatible(*diff[0]):
                    hits.append(c)
        return hits[0] if len(set(hits)) == 1 else None

    # ---- compound segmentation -------------------------------------------
    def _segment(self, w, depth=0):
        """Split one word into vocabulary segments, allowing a+a/ā sandhi
        (a right part starting with the vowel sign ා stands for අ/ආ)."""
        if not w:
            return []
        if depth > 5:
            return None
        for seg in self.seg_vocab:
            if w.startswith(seg):
                rest = w[len(seg):]
                if rest.endswith("ජ") and len(rest) == 1:       # -ja 'born of'
                    return [seg]
                for r in ([rest] + (["අ" + rest[1:], "ආ" + rest[1:]] if rest.startswith("ා") else [])):
                    tail = self._segment(r, depth + 1)
                    if tail is not None:
                        return [seg] + tail
        return None

    def map(self, term):
        t = C.nfc(term).strip()
        if not t or t in JUNK or not C.SIN_LETTER.search(t):
            return {"concepts": [], "method": "junk", "qualifiers": [], "doshas": []}
        hit, how = self._lookup(t)
        if hit:
            return {"concepts": [hit], "method": how, "qualifiers": [], "doshas": []}
        if t in self.curated:
            c, d, who = self.curated[t]
            return {"concepts": [c], "method": "N6" if d == "y" else "N6-broader", "qualifiers": [], "doshas": [],
                    "curation": who}
        if " " in t and self._tm2_lookup(t):        # multi-word TM2 names (රක්ත ප්‍රදර) before stripping
            return {"concepts": [t], "method": "N5", "qualifiers": [], "doshas": []}
        toks = t.split()
        quals, doshas = [], []
        while len(toks) > 1 and (toks[0] in QUALIFIERS or toks[0] in DOSHA_QUAL):
            (quals if toks[0] in QUALIFIERS else doshas).append(toks.pop(0))
        while len(toks) > 1 and toks[-1] in GENERIC_HEADS:
            toks.pop()
        base = " ".join(toks)
        hit, how = self._lookup(base)
        if hit:
            return {"concepts": [hit], "method": "N1" if how == "N0" else "N1+N2", "qualifiers": quals, "doshas": doshas}
        hit = self._fuzzy(base)
        if hit:
            return {"concepts": [hit], "method": "N3", "qualifiers": quals, "doshas": doshas}
        # compound: segment the (space-joined) base
        segs = self._segment(base.replace(" ", ""))
        if segs:
            segs = [SYNONYMS.get(s, s) for s in segs]
            diseases = [s for s in segs if s in self.concepts and s not in DOSHA_QUAL and s not in STANDALONE_DOSHA]
            ds = [s for s in segs if s in DOSHA_SEG or s in DOSHA_QUAL]
            qs = [s for s in segs if s in QUALIFIERS]
            if diseases:
                return {"concepts": list(dict.fromkeys(diseases)), "method": "N4", "qualifiers": quals + qs,
                        "doshas": doshas + ds}
        if self._tm2_lookup(base):
            # a disorder named in the ICD-11 TM2 Ayurveda index becomes its own concept
            return {"concepts": [base], "method": "N5", "qualifiers": quals, "doshas": doshas}
        return {"concepts": [], "method": "unmatched", "qualifiers": quals, "doshas": doshas}

    def _tm2_lookup(self, concept):
        if concept in STANDALONE_DOSHA or concept in DOSHA_QUAL or to_iast(concept) in TM2_BLOCK:
            return None
        ks = {_iast_key(concept), _tm2_key(to_iast(concept))}
        for k in list(ks):
            ks |= {k + "a", k[:-1]} if k.endswith("a") else {k + "a"}
        recs = [r for k in ks if len(k) >= 3 for r in self.tm2.get(k, [])]
        if not recs:
            return None
        prim = [r for r in recs if r["primary"]] or recs
        codes = list(dict.fromkeys(r["code"] for r in prim))
        r = prim[0]
        return {"concept": r["label"], "code": r["code"], "title": r["title"], "uri": r["uri"],
                "via": "TM2 index term" + ("" if r["primary"] else " (inclusion)"),
                "alternatives": codes[1:]}

    def icd_for(self, concept):
        """ICD-11 TM2 record for a canonical concept, via Sinhala surface or IAST key."""
        for k, v in self.icd.items():
            if C.nfc(v.get("sinhala_surface") or "") == concept:
                return {"concept": k, "code": v["tm2_code"], "title": v.get("tm2_title_en")}
        ik = _iast_key(concept)
        for k, v in self.icd.items():
            if k.replace("-", "") == ik or k.replace("-", "") == ik + "a":
                return {"concept": k, "code": v["tm2_code"], "title": v.get("tm2_title_en")}
        return self._tm2_lookup(concept)


def main():
    import random
    from .corpus import norm_term
    nodes = [n for n in C.read_jsonl(C.ROOT / "research" / "kg" / "nodes.jsonl") if n["type"] == "Indication"]
    ic = IndCanon()
    res, by, mass = {}, Counter(), Counter()
    for n in nodes:
        m = ic.map(n["norm"])
        res[n["norm"]] = m
        by[m["method"]] += 1
        mass[m["method"]] += n["n_formulas"]
    tot = sum(mass.values())
    concepts_used = {c for m in res.values() for c in m["concepts"]}
    icd = {c: ic.icd_for(c) for c in concepts_used}
    rep = {"indication_nodes": len(nodes), "edges": tot,
           "by_method": {k: {"nodes": by[k], "edges": mass[k], "edge_share": round(mass[k] / tot, 3)} for k in sorted(by)},
           "canonical_concepts_used": len(concepts_used),
           "concepts_with_icd11": sum(1 for v in icd.values() if v),
           "edges_reaching_icd11": sum(n["n_formulas"] for n in nodes
                                       if any(icd.get(c) for c in res[n["norm"]]["concepts"])),
           "icd_blocklist": ICD_BLOCK}
    C.dump({"map": res, "icd": icd}, C.ROOT / "research" / "kg" / "indication_map.json")
    C.dump(rep, C.ROOT / "research" / "kg" / "indication_map_report.json")
    print(json.dumps({k: v for k, v in rep.items() if k != "icd_blocklist"}, ensure_ascii=False, indent=1))
    random.seed(5)
    for tier in ("N1", "N1+N2", "N2", "N3", "N4"):
        xs = [k for k, m in res.items() if m["method"] == tier]
        print(f"== {tier} ({len(xs)})")
        for k in random.sample(xs, min(15, len(xs))):
            m = res[k]
            print(f"   {k} -> {m['concepts']} q={m['qualifiers']} d={m['doshas']}")
    print("== unmatched top:", [(n["norm"], n["n_formulas"]) for n in sorted(nodes, key=lambda n: -n["n_formulas"])
                                if res[n["norm"]]["method"] == "unmatched"][:40])


if __name__ == "__main__":
    main()
