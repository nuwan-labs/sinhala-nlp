"""Bridge step 1: botanical / substance identity for the most used ingredients.

    python -m research.identity fetch      # Wikidata + si.wikipedia lookups (cached)
    python -m research.identity resolve    # combine sources -> research/kg/identity_map.json

Sources, each recorded per candidate:
  W  Wikidata label/alias search in Sinhala (wbsearchentities, language=si)
  P  si.wikipedia page with that title -> its Wikidata item (redirects followed)
  F  floraofsrilanka.com 'Common sinhala name' (romanised) matched on folded IAST
  M  Monier-Williams gloss Latin name, resolved by the earlier POWO enricher
Wikidata items give the taxon name (P225), rank, POWO (P5037), IPNI (P961), WFO (P7715)
and, for non-plants, the item itself (minerals, animal products).
"""
from __future__ import annotations

import json
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict

import requests

from . import common as C
from .translit import to_iast

KG = C.ROOT / "research" / "kg"
CACHE = C.DATA / "external" / "identity_cache.json"
H = {"User-Agent": "AcademicKGBuilder/0.1 (low-volume academic research; python-requests)"}
TOP = int(__import__("os").environ.get("ID_TOP", "100000"))   # all ingredients by default


def top_ingredients(n=TOP):
    N = {x["id"]: x for x in C.read_jsonl(KG / "nodes.jsonl") if x["type"] == "Ingredient"}
    c = Counter(e["dst"] for e in C.read_jsonl(KG / "edges.jsonl") if e["type"] != "TREATS")
    tot = sum(c.values())
    return [dict(N[k], n_edges=v) for k, v in c.most_common(n)], tot


def _get(url, params):
    for k in range(5):
        try:
            r = requests.get(url, params=params, headers=H, timeout=40)
            if r.status_code == 200:
                return r.json()
            time.sleep(3 * (k + 1))
        except Exception:
            time.sleep(3 * (k + 1))
    return None


SPARQL = """SELECT ?s ?item ?taxon ?rank ?powo ?ipni ?wfo ?en ?p31 WHERE {
  VALUES ?s { %s }
  ?item rdfs:label|skos:altLabel ?s .
  OPTIONAL { ?item wdt:P225 ?taxon } OPTIONAL { ?item wdt:P105 ?rank } OPTIONAL { ?item wdt:P5037 ?powo }
  OPTIONAL { ?item wdt:P961 ?ipni } OPTIONAL { ?item wdt:P7715 ?wfo } OPTIONAL { ?item wdt:P31 ?p31 }
  OPTIONAL { ?item rdfs:label ?en FILTER(LANG(?en) = "en") } }"""


def fetch_sparql():
    """Bulk alternative to per-name search (the search API rate-limits anonymous clients)."""
    cache = json.load(open(CACHE)) if CACHE.exists() else {}
    cache.setdefault("sparql", {})
    ings, _ = top_ingredients()
    names = sorted({C.nfc(v) for x in ings for v in [x["surface"]] + x.get("variants", [])} - set(cache["sparql"]))
    for i in range(0, len(names), 150):
        b = names[i:i + 150]
        vals = " ".join('"%s"@si' % n.replace('"', '') for n in b)
        for k in range(4):
            r = requests.post("https://query.wikidata.org/sparql", data={"query": SPARQL % vals, "format": "json"},
                              headers=H, timeout=120)
            if r.status_code == 200:
                break
            time.sleep(10 * (k + 1))
        rows = r.json()["results"]["bindings"] if r.status_code == 200 else []
        for n in b:
            cache["sparql"][n] = []
        for x in rows:
            g = lambda k: x[k]["value"].rsplit("/", 1)[-1] if k in x else None
            rec = {"qid": g("item"), "taxon": x.get("taxon", {}).get("value"), "rank": g("rank"), "powo": g("powo"),
                   "ipni": g("ipni"), "wfo": g("wfo"), "en": x.get("en", {}).get("value"), "p31": g("p31")}
            n = C.nfc(x["s"]["value"])
            if rec not in cache["sparql"].setdefault(n, []):
                cache["sparql"][n].append(rec)
        print("sparql", i + len(b), len(names), r.status_code, flush=True)
        json.dump(cache, open(CACHE, "w"), ensure_ascii=False)
        time.sleep(3)
    hit = sum(1 for v in cache["sparql"].values() if v)
    print("names with a Wikidata item:", hit, "/", len(cache["sparql"]))


def fetch():
    cache = json.load(open(CACHE)) if CACHE.exists() else {"search": {}, "wiki": {}, "ent": {}}
    ings, _ = top_ingredients()
    names = sorted({C.nfc(v) for x in ings for v in [x["surface"]] + x.get("variants", [])})
    for i, nm in enumerate(names):
        if nm in cache["search"]:
            continue
        j = _get("https://www.wikidata.org/w/api.php", {"action": "wbsearchentities", "search": nm, "language": "si",
                                                         "uselang": "en", "type": "item", "limit": 7, "format": "json"})
        cache["search"][nm] = [(h["id"], (h.get("match") or {}).get("text"), (h.get("match") or {}).get("type"))
                               for h in (j or {}).get("search", [])]
        time.sleep(0.4)
        if i % 100 == 0:
            print("search", i, len(names), flush=True); json.dump(cache, open(CACHE, "w"), ensure_ascii=False)
    todo = [n for n in names if n not in cache["wiki"]]
    for i in range(0, len(todo), 40):
        b = todo[i:i + 40]
        j = _get("https://si.wikipedia.org/w/api.php", {"action": "query", "titles": "|".join(b), "prop": "pageprops",
                                                         "redirects": 1, "format": "json"}) or {}
        q = j.get("query", {})
        back = {x["to"]: x["from"] for x in q.get("normalized", []) + q.get("redirects", [])}
        for n in b:
            cache["wiki"][n] = None
        for p in q.get("pages", {}).values():
            qid = (p.get("pageprops") or {}).get("wikibase_item")
            t = p.get("title"); src = t
            while src in back:
                src = back[src]
            if qid and src in cache["wiki"]:
                cache["wiki"][src] = [qid, t]
        time.sleep(0.5)
    qids = sorted({h[0] for v in cache["search"].values() for h in v} | {v[0] for v in cache["wiki"].values() if v})
    qids = [q for q in qids if q not in cache["ent"]]
    for i in range(0, len(qids), 50):
        j = _get("https://www.wikidata.org/w/api.php", {"action": "wbgetentities", "ids": "|".join(qids[i:i + 50]),
                                                         "props": "labels|claims|descriptions", "languages": "en|si|sa",
                                                         "format": "json"}) or {}
        for q, e in j.get("entities", {}).items():
            cl = e.get("claims", {})
            val = lambda p: [c["mainsnak"].get("datavalue", {}).get("value") for c in cl.get(p, [])]
            ids = lambda p: [v.get("id") if isinstance(v, dict) else v for v in val(p)]
            cache["ent"][q] = {"en": e.get("labels", {}).get("en", {}).get("value"),
                               "si": e.get("labels", {}).get("si", {}).get("value"),
                               "desc": e.get("descriptions", {}).get("en", {}).get("value"),
                               "taxon": (val("P225") or [None])[0], "rank": (ids("P105") or [None])[0],
                               "p31": ids("P31"), "powo": (val("P5037") or [None])[0], "ipni": (val("P961") or [None])[0],
                               "wfo": (val("P7715") or [None])[0], "parent": (ids("P171") or [None])[0]}
        time.sleep(0.5)
        print("entities", i, len(qids), flush=True)
    json.dump(cache, open(CACHE, "w"), ensure_ascii=False)
    print("cached", len(cache["search"]), "searches,", len(cache["ent"]), "entities")


def rfold(s):
    """romanised / IAST Sinhala -> loose ASCII key ('Aralu' == araḷu, 'Kohomba' == kohoṃba)."""
    s = unicodedata.normalize("NFD", (s or "").lower().replace("æ", "e").replace("ǣ", "e"))
    s = re.sub(r"[\u0300-\u036f]", "", s)
    s = s.replace("sh", "s").replace("th", "t").replace("dh", "d").replace("bh", "b").replace("ph", "p") \
         .replace("kh", "k").replace("gh", "g").replace("ch", "c").replace("w", "v")
    s = re.sub(r"[^a-z]", "", s)
    return re.sub(r"(.)\1+", r"\1", s)


def binomial(name):
    m = re.match(r"\s*([A-Z][a-z-]+)\s+(x\s+)?([a-z-]+)", name or "")
    return f"{m.group(1)} {m.group(3)}" if m else None


def load_ioa():
    """Sinhala-script names (exact) and romanised Sinhala + Sanskrit names (folded key 'r:')."""
    idx = defaultdict(list)
    for r in C.read_jsonl(C.DATA / "external" / "ioa" / "plants.jsonl"):
        b = binomial(r.get("scientific_name")); v = (b, r["url"], (r.get("family_name") or [None])[0])
        for nm in r.get("sinhala_name") or []:
            for si in re.findall(r"\(([^)]*)\)", nm):
                if si.strip():
                    idx[C.nfc(si.strip())].append(v)
            rom = re.sub(r"\(.*?\)", "", nm).strip()
            if rom:
                idx["r:" + rfold(rom)].append(v)
        for nm in r.get("sanskrit_name") or []:
            for part in re.split(r"[,/;]", nm):
                if part.strip():
                    idx["s:" + rfold(part)].append(v)
    return idx


def strip_part(nm):
    from .ingredient_norm import PARTS
    toks = nm.split()
    while len(toks) > 1 and toks[-1] in PARTS:
        toks.pop()
    return " ".join(toks)


SA_SPARQL = """SELECT ?s ?item ?taxon WHERE { VALUES ?s { %s } ?item rdfs:label|skos:altLabel ?s . ?item wdt:P225 ?taxon }"""


def fetch_sanskrit():
    from indic_transliteration import sanscript as T
    cache = json.load(open(CACHE)); cache.setdefault("sa", {})
    ings, _ = top_ingredients()
    forms = {}
    for x in ings:
        i = to_iast(strip_part(x["surface"])).replace(" ", "")
        for v in {i, i + "ḥ", i[:-1] + "ā" if i.endswith("a") else i, i + "a"}:
            forms[T.transliterate(v, T.IAST, T.DEVANAGARI)] = x["id"]
    todo = [f for f in forms if f not in cache["sa"]]
    for k in range(0, len(todo), 150):
        b = todo[k:k + 150]
        r = requests.post("https://query.wikidata.org/sparql", headers=H, timeout=120,
                          data={"query": SA_SPARQL % " ".join('"%s"@sa' % f for f in b), "format": "json"})
        for f in b:
            cache["sa"][f] = []
        if r.status_code == 200:
            for row in r.json()["results"]["bindings"]:
                cache["sa"].setdefault(row["s"]["value"], []).append(row["taxon"]["value"])
        print("sa", k + len(b), len(todo), r.status_code, flush=True); time.sleep(3)
    json.dump(cache, open(CACHE, "w"), ensure_ascii=False)
    print("Sanskrit forms with a taxon:", sum(1 for v in cache["sa"].values() if v))


def load_flora():
    from .fetch_flora_lk import parse
    idx = defaultdict(list)
    for f in (C.DATA / "external" / "flora_lk" / "html").glob("sp_*.html"):
        r = parse(f.stem[3:], f.read_text(encoding="utf-8", errors="ignore"))
        for nm in re.split(r"[,/;|]", r.get("common_sinhala_name") or ""):
            if nm.strip():
                idx[rfold(nm)].append((binomial(r.get("botanical_name")), r["url"], (r.get("family") or "").split("|")[0].strip()))
    return idx


def load_imppat():
    import csv
    idx = {}
    with open(C.DATA / "external" / "imppat" / "Plant_Information_IMPPAT.tsv", encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            for nm in [row["Indian_Medicinal_plant"]] + (row.get("Synonymous names") or "").split("|"):
                b = binomial(nm)
                if b:
                    idx.setdefault(b, (row["Plant_identifier"], row["Indian_Medicinal_plant"], row["Family"]))
    return idx


# Curated corrections from the hand-check (research/kg/identity_handcheck.md)
OVERRIDE = {"තල": ("Sesamum indicum", "in formulas තල is sesame, not the talipot palm"),
            "භල්ලාතක": ("Semecarpus anacardium", "bhallātaka is the marking nut, not cashew"),
            "ත්‍රායමාණා": (None, "Monier-Williams 'Ficus heterophylla' is not the Ayurvedic trāyamāṇā (Gentiana kurroo)"),
            "අවරිය": (None, "single IoA species (I. hirsuta); Ayurvedic avariya is usually Indigofera tinctoria"),
            "ඉකිරි": (None, "single IoA species (Acanthus); Ayurvedic ikiri is usually Hygrophila"),
            "බැබිල": (None, "single IoA species; usage points to Sida"),
            "බාලා": ("Sida cordifolia", "Ayurvedic bālā is Sida cordifolia, not Nothopegia (homonym)"),
            "කාශ": ("Saccharum spontaneum", "kāśa is the grass Saccharum spontaneum, not Casuarina (homonym)")}


def resolve():
    global SUBWD
    SUBWD = json.load(open(C.DATA / "lexicons" / "curated_substances_wikidata.json"))
    ings, tot = top_ingredients()
    cache = json.load(open(CACHE))
    ioa, flora, imp = load_ioa(), load_flora(), load_imppat()
    powo = json.load(open(C.DATA / "lexicons" / "botanical_powo.json"))
    out, cov = [], Counter()
    for x in ings:
        names = list(dict.fromkeys([C.nfc(x["surface"])] + [C.nfc(v) for v in x.get("variants", [])]))
        cands = defaultdict(set)
        from indic_transliteration import sanscript as T
        names = list(dict.fromkeys(names + [strip_part(n) for n in names]))
        for nm in names:
            for b, url, fam in ioa.get(nm, []) + ioa.get("r:" + rfold(to_iast(nm)), []):
                if b: cands[b].add("IoA")
            for b, url, fam in ioa.get("s:" + rfold(to_iast(nm)), []):
                if b: cands[b].add("IoA-Sanskrit")
            i = to_iast(nm).replace(" ", "")
            for v in {i, i + "ḥ", i[:-1] + "ā" if i.endswith("a") else i, i + "a"}:
                for t in cache.get("sa", {}).get(T.transliterate(v, T.IAST, T.DEVANAGARI), []):
                    if binomial(t): cands[binomial(t)].add("Wikidata-sa")
            for b, url, fam in flora.get(rfold(to_iast(nm)), []):
                if b: cands[b].add("FloraLK")
            for rec in cache.get("sparql", {}).get(nm, []):
                b = binomial(rec.get("taxon"))
                if b: cands[b].add("Wikidata")
        for lat in x.get("latin") or []:
            pw = powo.get(lat) or {}
            b = binomial(pw.get("modern_accepted_name") or lat)
            if b: cands[b].add("MW+POWO")
        # accepted-name merge: IMPPAT synonyms map to the same IMPPAT plant
        groups = defaultdict(lambda: {"names": set(), "sources": set()})
        for b, srcs in cands.items():
            key = imp[b][1] if b in imp else b
            groups[key]["names"].add(b); groups[key]["sources"] |= srcs
        ranked = sorted(groups.items(), key=lambda kv: (-len(kv[1]["sources"]), kv[0]))
        status = "unresolved" if not ranked else "unique" if len(ranked) == 1 else \
            "majority" if len(ranked[0][1]["sources"]) > len(ranked[1][1]["sources"]) else "ambiguous"
        prim = ranked[0][0] if ranked and status != "ambiguous" else None
        srcs = set(ranked[0][1]["sources"]) if ranked else set()
        if "IoA" in srcs:
            srcs.discard("IoA-Sanskrit")        # same website: Sinhala and Sanskrit names count once
        nsrc = len(srcs)
        tier = None if not prim else "confirmed" if nsrc >= 2 else "candidate"
        from . import curated_identity as K
        if x["surface"] in K.PLANTS and not (prim and tier == "confirmed"):
            prim, tier, status = K.PLANTS[x["surface"]], "curated", "curated"
        if x["surface"] in OVERRIDE:
            prim, why = OVERRIDE[x["surface"]]
            tier, status = ("curated", "curated") if prim else (None, "rejected")
            imp_hit = imp.get(prim)
        rec = {"id": x["id"], "surface": x["surface"], "iast": to_iast(x["surface"]), "category": x.get("category"),
               "n_edges": x["n_edges"], "status": status, "tier": tier, "taxon": prim,
               "override": OVERRIDE.get(x["surface"], (None, None))[1],
               "imppat": imp.get(prim, [None])[0] if prim else None, "curated_imppat_found": (prim in imp) if tier == "curated" else None,
               "family": imp[prim][2] if prim in imp else None,
               "candidates": [{"taxon": k, "names": sorted(v["names"]), "sources": sorted(v["sources"]),
                               "imppat": imp.get(k, [None])[0]} for k, v in ranked]}
        if rec["tier"] is None:
            rec["taxon"] = rec["imppat"] = rec["family"] = None
        sub = K.SUBSTANCES.get(x["surface"])
        if sub and rec["tier"] is None:
            w = SUBWD.get(sub[0], {})
            rec.update(tier="substance", status="substance", substance={"label": sub[0], "kind": sub[1], "wikidata": w.get("qid"), "chebi": w.get("chebi")})
        if x["surface"] in K.SAME_AS:
            rec.update(tier="substance", status="substance", substance={"label": "kajjalī (mercury + sulphur)", "kind": "mineral", "parts_of": K.SAME_AS[x["surface"]]})
        if x["surface"] in K.MIXTURES:
            rec.update(tier="mixture", status="mixture", constituents=K.MIXTURES[x["surface"]])
        out.append(rec); cov[status] += x["n_edges"]
    res = {"n_ingredients": len(out), "edge_share_of_all_ingredient_edges": round(sum(r["n_edges"] for r in out) / tot, 3),
           "by_status_nodes": Counter(r["status"] for r in out),
           "by_status_edge_share": {k: round(v / tot, 3) for k, v in cov.items()},
           "with_imppat": sum(1 for r in out if r["imppat"]),
           "by_tier_nodes": Counter(r["tier"] for r in out),
           "by_tier_edge_share": {k: round(sum(r["n_edges"] for r in out if r["tier"] == k) / tot, 3)
                                  for k in ("confirmed", "candidate", "curated", "substance", "mixture")},
           "curated_plants_not_in_imppat": sorted({r["taxon"] for r in out if r["tier"] == "curated" and not r["imppat"]}),
           "sources_used": Counter(s for r in out for c in r["candidates"][:1] for s in c["sources"])}
    C.dump({"summary": res, "map": out}, KG / "identity_map.json")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    {"fetch": fetch, "sparql": fetch_sparql, "resolve": resolve, "sanskrit": fetch_sanskrit}[sys.argv[1]]()
