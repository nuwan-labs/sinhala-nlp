"""Science layer for the KG browser (private research use): research/kg/web/science.json.

Per ingredient node (by index in kg.json "I"): identity (taxon, family, tier, sources,
conservation/origin), IMPPAT phytochemicals with plant parts, target genes, and traditional
uses (IMPPAT therapeutic uses, instituteofayurveda.org 'treatment for').
Per indication node: ICD-11 TM2 -> MONDO/HPO link with SKOS relation.
Tables: compounds (name, InChIKey, PubChem, ChEMBL, ChEBI, target genes), genes.
"""
from __future__ import annotations

import csv
import json
import re
from collections import defaultdict

from . import common as C
from .identity import binomial

KG = C.ROOT / "research" / "kg"
IMP = C.DATA / "external" / "imppat"


def tsv(name):
    with open(IMP / name, encoding="utf-8") as fh:
        yield from csv.DictReader(fh, delimiter="\t")


def main():
    web = json.load(open(KG / "web" / "kg.json"))
    nodes = [n for n in C.read_jsonl(KG / "nodes.jsonl")]
    ing_ids = [n["id"] for n in nodes if n["type"] == "Ingredient"]
    ind_ids = [n["id"] for n in nodes if n["type"] == "Indication"]
    assert len(ing_ids) == len(web["I"]) and len(ind_ids) == len(web["D"])
    ii = {k: i for i, k in enumerate(ing_ids)}
    idm = {r["id"]: r for r in json.load(open(KG / "identity_map.json"))["map"]}
    # side sources by binomial
    ioa = {}
    for r in C.read_jsonl(C.DATA / "external" / "ioa" / "plants.jsonl"):
        b = binomial(r.get("scientific_name"))
        if b and b not in ioa:
            ioa[b] = r
    flora = {}
    for r in C.read_jsonl(C.DATA / "external" / "flora_lk" / "species.jsonl"):
        b = binomial(r.get("botanical_name"))
        if b and b not in flora:
            flora[b] = r
    by_surface = {r["surface"]: r for r in idm.values() if r.get("tier") in ("confirmed", "curated")}
    for r in idm.values():
        if r.get("tier") == "mixture":
            cs = [by_surface[c] for c in r.get("constituents", []) if c in by_surface and by_surface[c].get("imppat")]
            r["imppat"] = "+".join(c["imppat"] for c in cs) or None
    plant_ids = {p for r in idm.values() if r.get("imppat") and r.get("tier") for p in r["imppat"].split("+")}
    plants = {r["Plant_identifier"]: r for r in tsv("Plant_Information_IMPPAT.tsv") if r["Plant_identifier"] in plant_ids}
    assoc = defaultdict(lambda: defaultdict(set))
    for r in tsv("IMPPAT_Phytochemical_Plant_Association.tsv"):
        if r["Plant_identifier"] in plant_ids:
            assoc[r["Plant_identifier"]][r["IMPPAT_Phytochemical_identifier"]].add(r["Plant_part"] or "unspecified")
    uses = defaultdict(list)
    for r in tsv("IMPPAT_TherapeuticUse_Plant_Association.tsv"):
        if r["IMPPAT_Plant_identifier"] in plant_ids and r["Therapeutic_use"] not in uses[r["IMPPAT_Plant_identifier"]]:
            uses[r["IMPPAT_Plant_identifier"]].append(r["Therapeutic_use"])
    used = sorted({p for d in assoc.values() for p in d})
    cidx = {p: i for i, p in enumerate(used)}
    chem = {r["IMPPAT_Phytochemical_identifier"]: r for r in tsv("Chemical_Information_IMPPAT_Phytochemicals.tsv")
            if r["IMPPAT_Phytochemical_identifier"] in cidx}
    tg = defaultdict(set)
    for r in tsv("Target_IMPPAT_Phytochemicals.tsv"):
        if r["IMPPAT_Phytochemical_identifier"] in cidx and r["HGNC_Symbol"]:
            tg[r["IMPPAT_Phytochemical_identifier"]].add(r["HGNC_Symbol"])
    genes = sorted({g for s in tg.values() for g in s})
    gidx = {g: i for i, g in enumerate(genes)}
    parts = sorted({p for d in assoc.values() for s in d.values() for p in s})
    pidx = {p: i for i, p in enumerate(parts)}
    clean = lambda v: (v or "").replace("CID_", "") or None
    comp = [[chem[p]["Phytochemical name_standardised"] if p in chem else p, chem.get(p, {}).get("InChIKey") or None,
             clean(chem.get(p, {}).get("Pubchem_CID")), chem.get(p, {}).get("ChEMBL") or None,
             chem.get(p, {}).get("ChEBI") or None, sorted(gidx[g] for g in tg.get(p, ())), p] for p in used]
    ing = {}
    for nid, r in idm.items():
        if not r.get("tier") or nid not in ii:
            continue
        b = r["taxon"]; pl = plants.get(r.get("imppat") or "", {})
        io, fl = ioa.get(b, {}), flora.get(b, {})
        d = defaultdict(set)
        for pid in (r.get("imppat") or "").split("+"):
            for ph, xs in assoc.get(pid, {}).items():
                d[ph] |= xs
        cl = sorted(([cidx[p], sum(1 << pidx[x] for x in xs)] for p, xs in d.items()),
                    key=lambda x: (-len(comp[x[0]][5]), comp[x[0]][0]))
        srcs = r["candidates"][0]["sources"] if r["candidates"] else []
        ing[ii[nid]] = {
            "taxon": b, "tier": r["tier"], "sources": srcs, "override": r.get("override"),
            "family": pl.get("Family") or (io.get("family_name") or [None])[0],
            "imppat": r.get("imppat"), "common_en": pl.get("Common_name"), "systems": pl.get("System_of_Medicine"),
            "iucn": pl.get("IUCN_Red_List_Category") or None,
            "lk_conservation": fl.get("conservation_status") or (io.get("conservation_status") or [None])[0],
            "lk_origin": fl.get("origin") or (io.get("native_distribution_status") or [None])[0],
            "ioa_url": io.get("url"), "flora_url": fl.get("url"),
            "ioa_treats": io.get("treatment_for") or [], "ioa_parts": io.get("parts_used_in_treatment") or [],
            "imppat_uses": [] if "+" in (r.get("imppat") or "") else uses.get(r.get("imppat") or "", [])[:40],
            "compounds": cl,
            "alts": [c["taxon"] for c in r["candidates"][1:4]],
            "substance": r.get("substance"),
            "constituents": [[c, ii.get(by_surface[c]["id"]) if c in by_surface else None] for c in r.get("constituents", [])],
        }
    bio = json.load(open(KG / "tm2_bio_map.json"))["map"]
    ind = {}
    for k, row in enumerate(web["D"]):
        code = row[3]
        if code and bio.get(code, {}).get("target"):
            b = bio[code]
            ind[k] = [b["target"], b["label"], b["relation"].replace("skos:", "")]
    out = {"parts": parts, "genes": genes, "C": comp, "ing": ing, "ind": ind,
           "notes": {"licence": "IMPPAT 3 CC BY-NC-ND 4.0; instituteofayurveda.org and floraofsrilanka.com all rights reserved: private research use only",
                     "identity_precision": "confirmed tier (>= 2 sources) 27/28 correct in a 50-mapping hand-check; candidate tier 17/22"}}
    p = KG / "web" / "science.json"
    p.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(p.stat().st_size // 1024, "KB", {"ingredients": len(ing), "compounds": len(comp), "genes": len(genes),
                                          "indications_bio": len(ind), "parts": len(parts)})


if __name__ == "__main__":
    main()
