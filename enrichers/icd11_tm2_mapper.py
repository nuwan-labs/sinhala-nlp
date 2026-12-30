"""
icd11_tm2_mapper.py
───────────────────
External-ID enrichment: bind every Sanskrit-resolved indication term in
our lexicons to a WHO ICD-11 Traditional Medicine Module 2 (TM2) code.

TM2 (Chapter 26 → Module II of the ICD-11 MMS linearisation) is the
international standard for Ayurveda/Siddha/Unani disease classification
(released February 2025, 529 codes across 18 chapters).

This script:
  1. Walks the TM2 hierarchy once and caches every entity to disk
     (data/lexicons/icd11_tm2_cache.json). Later runs are offline unless
     --refresh is passed. The crawl needs ICD_CLIENT_ID and
     ICD_CLIENT_SECRET (environment, or a .env file).
  2. Indexes the entities by the Sanskrit names the WHO lists for them.
  3. Reads every indication text (`ප්‍රයෝග`), transliterates its words and
     word pairs, and keeps those whose Sanskrit form is in the index
     ("sanskrit_exact").
  4. Applies data/lexicons/indication_overrides.json: Sinhala words, OCR
     spellings and synonyms ("reviewed"), and look-alikes to skip.

There is no fuzzy or gloss-keyword matching: it linked prabala "strong" to
neck pain and kaphaja "phlegm-born" to a urinary disorder.

WRITES
  data/lexicons/icd11_tm2_cache.json         crawl cache (re-usable)
  data/lexicons/indication_icd11_tm2.json    the actual mapping output

USAGE
  python enrichers/icd11_tm2_mapper.py [--refresh]
"""
import argparse
import json
import os
import re
import sys
import time
import unicodedata
from collections import Counter, deque
from pathlib import Path

try:
    import requests
except ImportError:
    sys.exit("requests is required:  pip install requests")

from aksharamukha import transliterate

from indication_terms import find_terms, nfc, stems


# ── config ───────────────────────────────────────────────────────────────────
TOKEN_URL = "https://icdaccessmanagement.who.int/connect/token"
ROOT_URI  = "https://id.who.int/icd/release/11/2025-01/mms"
USER_AGENT = "sinhala-medicine-nlp/1.0"

RATE_LIMIT_S = 0.10
TIMEOUT_S    = 20

# Anchor list — well-known Sanskrit indication terms; the 10 of these
# should all map to specific TM2 codes (smoke-test).
ANCHORS = ["jvara", "kāsa", "śvāsa", "kuṣṭha", "gulma",
           "arśas", "meha", "aśmarī", "udāvarta", "ānāha"]


# ── helpers ──────────────────────────────────────────────────────────────────
def deburr(s: str) -> str:
    """Lowercase, strip diacritics, collapse whitespace."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[\(\)\[\],\.\;:]", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def sandhi_strip(s: str) -> str:
    """Strip common Sanskrit nominal/sandhi tail markers from the
    deburred form, so 'kāsaḥ' and 'kāsa' compare equal:
      - trailing h    (visarga / aspiration)
      - trailing m / n (final anusvāra / mukta)
      - trailing colon
    """
    s = s.rstrip(": ")
    while s and s[-1] in "hmn":
        s = s[:-1]
    return s.rstrip()


# Parses traditional-system names out of an indexTerm string.
# Pattern: "(a) <ayur> (b) <siddha> (c) <unani>" — any subset, with
# multiple per system possible (e.g. "(a) X, (a) Y").
# Returns dict { "a": [str, …], "b": [str, …], "c": [str, …] }.
_SYS_RE = re.compile(r"\(([abc])\)\s*([^()]+?)(?=\s*\([abc]\)|$)")
def parse_traditional(indexterm: str) -> dict:
    out = {"a": [], "b": [], "c": []}
    for m in _SYS_RE.finditer(indexterm or ""):
        val = m.group(2).strip().rstrip(",").strip()
        if val:
            out[m.group(1)].append(val)
    return out


def load_dotenv():
    """Tiny dotenv loader — looks for .env in cwd or repo root."""
    for path in (Path(".env"),
                 Path(__file__).resolve().parent.parent.parent / ".env",
                 Path(__file__).resolve().parent.parent / ".env"):
        if path.exists():
            for line in path.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())
            return


# ── OAuth ────────────────────────────────────────────────────────────────────
_TOKEN = {"value": None, "expires_at": 0.0}

def get_token():
    if _TOKEN["value"] and time.time() < _TOKEN["expires_at"] - 60:
        return _TOKEN["value"]
    cid  = os.environ.get("ICD_CLIENT_ID")
    csec = os.environ.get("ICD_CLIENT_SECRET")
    if not (cid and csec):
        sys.exit("ICD_CLIENT_ID and ICD_CLIENT_SECRET must be set "
                 "(env vars or .env file). Register at https://icd.who.int/icdapi")
    r = requests.post(TOKEN_URL,
        data={"client_id": cid, "client_secret": csec,
              "scope": "icdapi_access", "grant_type": "client_credentials"},
        timeout=TIMEOUT_S)
    r.raise_for_status()
    j = r.json()
    _TOKEN["value"] = j["access_token"]
    _TOKEN["expires_at"] = time.time() + int(j.get("expires_in", 3600))
    return _TOKEN["value"]


def api_get(uri):
    """GET with token refresh on 401. Forces https scheme."""
    if uri.startswith("http://"):
        uri = "https://" + uri[len("http://"):]
    for attempt in range(2):
        hdr = {"Authorization": f"Bearer {get_token()}",
               "Accept": "application/json",
               "Accept-Language": "en",
               "API-Version": "v2",
               "User-Agent": USER_AGENT}
        r = requests.get(uri, headers=hdr, timeout=TIMEOUT_S)
        if r.status_code == 401 and attempt == 0:
            _TOKEN["expires_at"] = 0
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"unrecoverable 401 on {uri}")


# ── TM2 crawl ────────────────────────────────────────────────────────────────
def crawl_tm2(cache_path: Path) -> dict:
    """Walk Module II and capture every entity. Returns dict keyed by URI."""
    root = api_get(ROOT_URI)
    tm_chapter_uri = root["child"][25]   # chapter 26
    tm_chapter = api_get(tm_chapter_uri)
    mod2_uri = next(
        c for c in tm_chapter["child"]
        if "Module II" in api_get(c)["title"]["@value"]
    )

    entities = {}
    q = deque([mod2_uri])
    seen = set()
    n = 0
    while q:
        uri = q.popleft()
        if uri in seen:
            continue
        seen.add(uri)
        try:
            e = api_get(uri)
        except Exception as ex:
            print(f"  fetch failed {uri}: {ex}", file=sys.stderr)
            continue
        ent = {
            "uri":    uri,
            "code":   e.get("code", ""),
            "title":  e.get("title", {}).get("@value", "") if isinstance(e.get("title"), dict) else str(e.get("title", "")),
            "definition": (
                e.get("definition", {}).get("@value", "")
                if isinstance(e.get("definition"), dict) else
                (e.get("definition", "") or "")
            ),
            "synonyms": [
                s.get("label", {}).get("@value", "") if isinstance(s.get("label"), dict)
                else str(s.get("label", ""))
                for s in (e.get("synonym", []) or [])
            ],
            # indexTerm carries the traditional-system names ("(a) kāsaḥ
            # (b) Irumal nōy (c) Su'āl-o-Surfa") — the Sanskrit equivalents we need.
            "indexTerms": [
                (s.get("label", {}).get("@value", "")
                 if isinstance(s.get("label"), dict)
                 else str(s.get("label", "")))
                for s in (e.get("indexTerm", []) or [])
            ],
            "indexTermFoundationRefs": [
                s.get("foundationReference", "")
                for s in (e.get("indexTerm", []) or [])
            ],
            "children": e.get("child", []),
        }
        entities[uri] = ent
        n += 1
        if n % 20 == 0:
            print(f"  crawled {n} entities…")
        for c in e.get("child", []) or []:
            if c not in seen:
                q.append(c)
        time.sleep(RATE_LIMIT_S)

    cache_path.write_text(json.dumps(entities, ensure_ascii=False, indent=2),
                          encoding="utf-8")
    print(f"  done. {n} entities. cached to {cache_path}")
    return entities


# ── Sanskrit keys ────────────────────────────────────────────────────────────
def iast_key(s: str) -> str:
    """Comparison key for an IAST term: no hyphens, spaces or case ending, and
    no vowel length, which Sinhala spelling often gets wrong. The consonants
    stay distinct, so sandhi ('joint') does not match ṣaṇḍhī."""
    s = unicodedata.normalize("NFC", (s or "").lower())
    s = re.sub(r"[\s\-]", "", s)
    s = re.sub(r"[ḥṁṃm]+$", "", s)
    return s.translate(str.maketrans("āīūṝōŏēĕṃṁ", "aiuṛooeeṅṅ"))


def lemma_of(label: str) -> str:
    """'kāsaḥ' → 'kāsa', 'dhātugata-jvaraḥ' → 'dhātugatajvara'."""
    s = unicodedata.normalize("NFC", label.lower())
    s = re.sub(r"[\s\-]", "", s).replace("ō", "o").replace("ē", "e")
    return re.sub(r"[ḥṁṃm]+$", "", s)


# ── match a Sanskrit lemma to a TM2 entity ──────────────────────────────────
def build_match_index(entities):
    """Build two indexes:
      sanskrit_idx[sandhi_stripped_deburred]   -> [(uri, original_label)]
      english_idx [deburred]                   -> [(uri, original_label)]
    The 'foundationReference' on an indexTerm row points at a child
    foundation entity; we associate the Sanskrit synonym with both the
    parent TM2 entity AND any referenced child.
    """
    sa_idx, en_idx = {}, {}
    for uri, e in entities.items():
        # Title and English-named synonyms → en_idx
        for h in [e["title"], *e.get("synonyms", [])]:
            k = deburr(h)
            if k:
                en_idx.setdefault(k, []).append((uri, h))

        # indexTerm strings: each may contain (a)/(b)/(c) traditional names
        for it_idx, it in enumerate(e.get("indexTerms", [])):
            parts = parse_traditional(it)
            fref = (e.get("indexTermFoundationRefs", [None] * len(e["indexTerms"]))
                    [it_idx] if it_idx < len(e.get("indexTermFoundationRefs", []))
                    else None)
            # Ayurveda / Sanskrit — may have multiple variants per line
            for val in parts["a"]:
                key = sandhi_strip(deburr(val))
                if key:
                    sa_idx.setdefault(key, []).append((uri, val, fref))
            # Siddha + Unani also indexed (in case a Sinhala term maps via Tamil/Arabic)
            for code in ("b", "c"):
                for val in parts[code]:
                    k = deburr(val)
                    if k:
                        en_idx.setdefault(k, []).append((uri, val))
            # Lines that have no (a)/(b)/(c) tagging are English-titled
            # sub-entries — index as English
            if not any(parts[code] for code in ("a", "b", "c")):
                k = deburr(it)
                if k:
                    en_idx.setdefault(k, []).append((uri, it))
    return sa_idx, en_idx


def build_term_index(entities, sa_idx):
    """{iast_key: record}. If several entities list a term, one that names a
    disorder wins over a pattern or an "Other specified …" one; the rest are kept in
    tm2_alternatives."""
    by_key = {}
    for hits in sa_idx.values():
        for uri, label, fref in hits:
            by_key.setdefault(iast_key(label), []).append((uri, label, fref))
    index = {}
    for key, hits in by_key.items():
        hits.sort(key=lambda h: (
            entities[h[0]]["title"].startswith("Other specified"),
            "disorder" not in entities[h[0]]["title"]))
        uri, label, fref = hits[0]
        e = entities[uri]
        index[key] = {
            "lemma":        lemma_of(label),
            "tm2_code":     e["code"] or None,
            "tm2_uri":      e["uri"],
            "tm2_title_en": e["title"],
            "tm2_traditional_label": label,
            "tm2_foundation_ref": fref,
            "matched_via":  "sanskrit_exact",
            "confidence":   1.00,
        }
        others = sorted({entities[u]["code"] for u, _, _ in hits} - {e["code"], ""})
        if others:
            index[key]["tm2_alternatives"] = others
    return index


def load_reviewed(overrides, entities, index):
    """{Sinhala form: record} for the reviewed terms."""
    by_code = {e["code"]: e for e in entities.values() if e["code"]}
    out = {}
    for lemma, rule in overrides["terms"].items():
        if "code" in rule:
            e = by_code[rule["code"]]
            rec = {"lemma": lemma, "tm2_code": e["code"], "tm2_uri": e["uri"],
                   "tm2_title_en": e["title"]}
        else:
            rec = dict(index[iast_key(lemma)])     # KeyError = typo in the file
        rec.update(matched_via="reviewed", confidence=0.80, note=rule["note"],
                   evidence=rule["evidence"])
        for form in rule["forms"]:
            out[nfc(form)] = rec
    return out


def collect_terms(formulas, index, reviewed, ignored):
    """Find every disease term in the indication texts.
    Returns {lemma: record with the surface forms seen and their counts}."""
    cache = {}

    def lookup(surface):
        if surface not in cache:
            cache[surface] = None
            for stem in stems(surface):
                if stem in ignored:
                    break
                hit = reviewed.get(stem) or index.get(
                    iast_key(transliterate.process("Sinhala", "IAST",
                                                   stem.replace(" ", ""))))
                if hit:
                    cache[surface] = hit
                    break
        return cache[surface]

    mapping = {}
    for entry in formulas:
        for surface, hit in find_terms(entry.get("ප්‍රයෝග"), lookup, ignored):
            rec = mapping.setdefault(hit["lemma"], {
                **{k: v for k, v in hit.items() if k != "lemma"},
                "surfaces": Counter()})
            # The lemma as a whole is as certain as its best form.
            if hit["confidence"] > rec["confidence"]:
                rec.pop("note", None)
                rec.pop("evidence", None)
                rec.update((k, v) for k, v in hit.items() if k != "lemma")
            rec["surfaces"][surface] += 1
    for rec in mapping.values():
        rec["freq"] = sum(rec["surfaces"].values())
        rec["sinhala_surface"] = rec["surfaces"].most_common(1)[0][0]
        rec["surfaces"] = dict(rec["surfaces"].most_common())
    return dict(sorted(mapping.items(), key=lambda kv: -kv[1]["freq"]))


# ── main ─────────────────────────────────────────────────────────────────────
def main():
    load_dotenv()
    here = Path(__file__).resolve().parent.parent
    cache_path = here / "data/lexicons/icd11_tm2_cache.json"
    out_path   = here / "data/lexicons/indication_icd11_tm2.json"

    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true",
                    help="force re-crawl of TM2 hierarchy")
    args = ap.parse_args()

    # 1. crawl or load cache
    if args.refresh or not cache_path.exists():
        print(f"crawling TM2 from {ROOT_URI} …")
        entities = crawl_tm2(cache_path)
    else:
        print(f"using cached {cache_path}")
        entities = json.load(open(cache_path, encoding="utf-8"))
    print(f"entities: {len(entities)}")

    # 2. build index
    sa_idx, en_idx = build_match_index(entities)
    print(f"index: {len(sa_idx)} Sanskrit keys, {len(en_idx)} English/other keys")

    # 3. read the reviewed exceptions and the corpus
    overrides = json.load(open(here / "data/lexicons/indication_overrides.json",
                               encoding="utf-8"))
    index = build_term_index(entities, sa_idx)
    reviewed = load_reviewed(overrides, entities, index)
    ignored = {nfc(s) for s in overrides["ignore"]}
    formulas = []
    for path in [*sorted((here / "data/structured").glob("*_structured.json")),
                 here / "data/structured/yogamalawa/yogamalawa_structured_v2.json"]:
        formulas += json.load(open(path, encoding="utf-8"))["entries"]

    # 4. match
    mapping = collect_terms(formulas, index, reviewed, ignored)

    # 5. write
    out_path.write_text(json.dumps(mapping, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    print(f"\n{len(mapping)} disease terms, "
          f"{sum(r['freq'] for r in mapping.values())} mentions "
          f"in {len(formulas)} formulas")
    for k, v in Counter(r["matched_via"] for r in mapping.values()).most_common():
        print(f"  {k:25s}: {v}")
    print(f"wrote {out_path}")

    # 6. anchor smoke-test report
    print("\n=== anchor results ===")
    for a in ANCHORS:
        v = mapping.get(a, {})
        if v.get("matched_via"):
            print(f"  {a:12s} → [{v['tm2_code'] or '—':6s}] {v['tm2_title_en']}  "
                  f"(via {v['matched_via']}, conf {v['confidence']})")
        else:
            print(f"  {a:12s} → ⚠ not mapped")


if __name__ == "__main__":
    main()
