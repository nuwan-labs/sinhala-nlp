"""Bridge step 3: ICD-11 TM2 codes used in the KG -> biomedical concepts (MONDO diseases,
HPO phenotypes for symptom-type entries), via EBI OLS4 search on the TM2 English title.

    python -m research.tm2_bio fetch     # candidates -> research/kg/tm2_bio_candidates.json
The candidates are then hand-assigned a SKOS relation (exact / close / broad / related /
none) in research/kg/tm2_bio_map.json; only assigned rows enter the KG.
"""
from __future__ import annotations

import json
import re
import sys
import time

import requests

from . import common as C

KG = C.ROOT / "research" / "kg"
H = {"User-Agent": "AcademicKGBuilder/0.1 (low-volume academic research; python-requests)"}


def tm2_codes():
    m = json.load(open(KG / "indication_map.json"))["icd"]
    out = {}
    for concept, v in m.items():
        if v and v.get("code"):
            out.setdefault(v["code"], {"title": v.get("title"), "concepts": []})["concepts"].append(concept)
    return out


def query_term(title):
    t = re.sub(r"\s*\(TM2\)", "", title or "")
    t = re.sub(r"\s+(disorder|pattern)$", "", t.strip(), flags=re.I)
    return t.replace(" disorder disorder", "").strip()


def fetch():
    codes = tm2_codes()
    out = {}
    for code, v in sorted(codes.items()):
        q = query_term(v["title"])
        hits = []
        for ont in ("mondo", "hp"):
            r = requests.get("https://www.ebi.ac.uk/ols4/api/search", headers=H, timeout=40,
                             params={"q": q, "ontology": ont, "rows": 5, "queryFields": "label,synonym",
                                     "fieldList": "obo_id,label,ontology_prefix,synonym", "exact": "false"})
            for d in r.json().get("response", {}).get("docs", []):
                if d.get("obo_id", "").split(":")[0] in ("MONDO", "HP"):
                    hits.append({"id": d["obo_id"], "label": d.get("label"), "ont": ont})
            time.sleep(0.3)
        seen, uniq = set(), []
        for h in hits:
            if h["id"] not in seen:
                seen.add(h["id"]); uniq.append(h)
        out[code] = {"tm2_title": v["title"], "query": q, "concepts": v["concepts"], "candidates": uniq[:6]}
        print(code, q, "->", [(h["id"], h["label"]) for h in uniq[:3]], flush=True)
    C.dump(out, KG / "tm2_bio_candidates.json")


if __name__ == "__main__":
    {"fetch": fetch}[sys.argv[1]]()
