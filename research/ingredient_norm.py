"""Canonicalise ingredient mentions onto the Pharmacopoeia's materia medica.

    python -m research.ingredient_norm        # writes research/kg/ingredient_map.json + report

Tiers (the first that succeeds wins; the method is recorded on every mapping):
  T0 exact      the mention is a materia-medica (MM) entry
  T1 decompose  strip processing prefixes (ශෝධිත purified, වියලි dried, අමු raw ...) and
                trailing part / preparation words (මුල් root, පොතු bark, යුෂ juice,
                භස්මය calx ...), recorded as `processing` / `part`; the base is an MM entry
  T2 orthographic  same as T0/T1 after an orthographic key: spaces and ZWJ removed,
                OCR-confusable letters folded (ළ->ල, ණ->න, ෂ->ශ) and vowel length folded
  T3 fuzzy      key within one akshara edit of exactly one MM entry (bases of >= 4
                aksharas; ties are never merged)
  unmatched     mentions that reach no MM entry are clustered with each other by
                orthographic key (variants of the same unlisted substance merge)
Variety prefixes (හීන් small, මහ great, සුදු white, කළු black, රත් red ...) are NOT
stripped: they distinguish different substances (සුදුදුරු vs කළුදුරු).
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict

from . import common as C

PROCESSING = ["ශෝධිත", "ශුද්ධ", "ශූද්ධ", "වියලි", "අමු", "පැසුණු", "ඉදුණු", "බැඳි", "තැම්බූ", "පිරිසිදු"]
PARTS = ["සහමුලින්", "සහමුල්", "පංචාංගය", "පංචාංග", "ඇටමද", "ස්වරසය", "ස්වරස", "යුෂ", "චූර්ණය", "චූර්ණ",
         "කෂාය", "ක්වාථය", "ක්වාථ", "කල්කය", "භස්මය", "භස්ම", "මුලේ", "මුල්", "පොතු", "ඇට", "මද", "අල",
         "කොළ", "දළු", "මල්", "ගෙඩි", "ගෙඩියේ", "ලෙලි", "පත්‍ර", "කැකුළු", "අරටු", "මැලියම්", "සුණු", "ගැට",
         "බීජ", "මූල", "ඊණු", "රේණු", "කිරි", "තෙල්"]
# bound part-suffixes inside a single word, e.g. නිකමුල්, කුඩුමිරිසමුල්, කලාඳුරුඅල
BOUND = ["මුල්", "මුලේ", "පොතු", "අල", "ඇට", "මද", "කොළ", "දළු", "ගෙඩි", "යුෂ"]
FOLD = {"ළ": "ල", "ණ": "න", "ෂ": "ශ", "ී": "ි", "ූ": "ු", "ේ": "ෙ", "ෝ": "ො", "ෑ": "ැ", "ඊ": "ඉ", "ඌ": "උ",
        "ඒ": "එ", "ඕ": "ඔ", C.ZWJ: "", " ": ""}


def okey(s: str) -> str:
    s = C.nfc(s)
    return "".join(FOLD.get(ch, ch) for ch in s)


def decompose(surface: str):
    """-> (base, processing list, part list)"""
    toks = C.nfc(surface).split()
    proc, part = [], []
    while len(toks) > 1 and toks[0] in PROCESSING:
        proc.append(toks.pop(0))
    while len(toks) > 1 and toks[-1] in PARTS:
        part.insert(0, toks.pop())
    base = " ".join(toks)
    if not part and len(toks) == 1:
        for b in BOUND:
            w = toks[0]
            if w.endswith(b) and len(C.aksharas(w[: -len(b)])) >= 2:
                return w[: -len(b)], proc, [b]
    return base, proc, part


def akshara_dist(a, b, cap=2):
    A, B = C.aksharas(a), C.aksharas(b)
    if abs(len(A) - len(B)) > cap:
        return cap + 1
    prev = list(range(len(B) + 1))
    for i, x in enumerate(A, 1):
        cur = [i] + [0] * len(B)
        for j, y in enumerate(B, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y))
        prev = cur
    return prev[-1]


# aspirated/unaspirated and OCR-confusable consonants (after the FOLD above)
CONFUSABLE = [set(x) for x in ("කඛ", "ගඝ", "චඡ", "ජඣ", "ටඨ", "ඩඪ", "තථ", "දධ", "පඵ", "බභ", "ශස", "නං")]


def _consonants(ak):
    return [ch for ch in ak if "\u0d85" <= ch <= "\u0dc6"]


def _compatible(a, b):
    """Two aksharas may be orthographic/OCR variants only if their WHOLE consonant
    skeletons match position by position (equal or confusable pair); vowel signs,
    virama, ZWJ and anusvara may differ.  Comparing only the first consonant let
    conjuncts like න්ත්‍ර ~ ණ්ඩ pass (antra-vṛddhi != aṇḍa-vṛddhi)."""
    ca, cb = _consonants(okey(a)), _consonants(okey(b))
    if len(ca) != len(cb):
        return False
    return all(x == y or any(x in g and y in g for g in CONFUSABLE) for x, y in zip(ca, cb))


class Canon:
    def __init__(self):
        self.mm = json.load(open(C.DATA / "lexicons" / "materia_medica.json"))["by_sinhala"]
        self.entries = {C.nfc(k): v for k, v in self.mm.items()}
        # secondary inventory: the project's ingredient reference list (gazetteer:
        # pratinidhi, mahakashaya, vehicles, minerals) -- the MM pages omit staples
        # such as ගන්ධක, ධාතකී, සවිඳලුණු, තිපල්
        ref = json.load(open(C.RDATA / "ingredient_list.json"))["surfaces"]
        self.source = {k: "materia_medica" for k in self.entries}
        for k in ref:
            k = C.nfc(k)
            if k not in self.entries:
                self.entries.setdefault(k, {"section": ref[k]})
                self.source.setdefault(k, "reference_list")
        self.by_key = defaultdict(list)
        for k in self.entries:
            self.by_key[okey(k)].append(k)
        self.keys = list(self.by_key)

    def _lookup(self, s):
        if s in self.entries:
            return s, "T0"
        ks = self.by_key.get(okey(s))
        if ks and len(ks) == 1:
            return ks[0], "T2"
        return None, None

    def _fuzzy(self, s):
        """Substitution-only: same number of aksharas, exactly one differs, and the
        differing pair is orthographically compatible.  Deletions/insertions (which
        silently drop variety prefixes such as හිං) are never merged; ties never merge."""
        A = C.aksharas(okey(s))
        if len(A) < 4:
            return None
        hits = []
        for kk in self.keys:
            B = C.aksharas(kk)
            if len(B) != len(A):
                continue
            diff = [(a, b) for a, b in zip(A, B) if a != b]
            if len(diff) == 1 and _compatible(*diff[0]):
                hits.append(kk)
        if len(hits) == 1 and len(self.by_key[hits[0]]) == 1:
            return self.by_key[hits[0]][0]
        return None

    def map(self, surface):
        s = C.nfc(surface)
        hit, how = self._lookup(s)
        if hit:
            return {"canonical": hit, "method": how, "processing": [], "part": [], "listed": True,
                    "inventory": self.source[hit]}
        base, proc, part = decompose(s)
        if base != s:
            hit, how = self._lookup(base)
            if hit:
                return {"canonical": hit, "method": "T1" if how == "T0" else "T1+T2",
                        "processing": proc, "part": part, "listed": True, "inventory": self.source[hit]}
        for cand, tier in ((s, "T3"), (base, "T1+T3")):
            hit = self._fuzzy(cand)
            if hit:
                return {"canonical": hit, "method": tier, "processing": proc if cand == base else [],
                        "part": part if cand == base else [], "listed": True, "inventory": self.source[hit]}
        generic = base in PARTS or base in PROCESSING or not C.SIN_LETTER.search(base)
        return {"canonical": None, "method": "generic" if generic else "unmatched", "processing": proc,
                "part": part, "listed": False, "inventory": None, "cluster_key": okey(base)}


def build_map(surfaces_with_counts):
    cz = Canon()
    out = {}
    for s in surfaces_with_counts:
        out[s] = cz.map(s)
    # unmatched: cluster by orthographic key of the base; representative = most frequent surface
    clusters = defaultdict(list)
    for s, m in out.items():
        if not m["listed"]:
            clusters[m["cluster_key"]].append(s)
    for key, members in clusters.items():
        rep = max(members, key=lambda x: (surfaces_with_counts[x], -len(x)))
        rep_base = decompose(rep)[0]
        for s in members:
            out[s]["canonical"] = rep_base
    return out


def main():
    edges = C.read_jsonl(C.ROOT / "research" / "kg" / "edges.jsonl")
    nodes = {n["id"]: n for n in C.read_jsonl(C.ROOT / "research" / "kg" / "nodes.jsonl")}
    counts = Counter()
    for e in edges:
        if e["dst"].startswith("ing:"):
            for v in [e["surface"]]:
                counts[C.nfc(v)] += 1
    m = build_map(counts)
    C.dump(m, C.ROOT / "research" / "kg" / "ingredient_map.json")
    by = Counter(); mass = Counter()
    for s, r in m.items():
        by[r["method"]] += 1; mass[r["method"]] += counts[s]
    canon_mm = {r["canonical"] for r in m.values() if r["listed"]}
    by_inv = Counter(r["inventory"] for r in m.values() if r["listed"])
    canon_un = {r["canonical"] for r in m.values() if r["method"] == "unmatched"}
    tot = sum(counts.values())
    rep = {"surfaces": len(m), "edge_mentions": tot,
           "by_method": {k: {"surfaces": by[k], "mentions": mass[k], "mention_share": round(mass[k] / tot, 3)}
                         for k in sorted(by)},
           "canonical_listed_substances": len(canon_mm),
           "listed_by_inventory_surfaces": dict(by_inv),
           "canonical_unlisted": len(canon_un),
           "mm_entries_total": len(Canon().entries)}
    C.dump(rep, C.ROOT / "research" / "kg" / "ingredient_map_report.json")
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
