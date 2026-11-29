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
TOP = 400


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


if __name__ == "__main__":
    {"fetch": fetch}[sys.argv[1]]()
