"""Bridge step 2: ingredient (confirmed taxon) -> IMPPAT phytochemicals (plant-part aware)
-> human gene targets; LOTUS (Wikidata P703) counts as an independent check.

    python -m research.bridge_compounds      # -> research/kg/bridge_compounds.json (private: IMPPAT is CC BY-NC-ND)

Part matching: the Sinhala part on the CONTAINS edge (මුල් root, පොතු bark, අල tuber ...)
selects IMPPAT associations for that part; with no part, or no IMPPAT data for that part,
all parts are used and the edge is flagged part_matched = False.
"""
from __future__ import annotations

import csv
import json
import time
from collections import Counter, defaultdict

import requests

from . import common as C

KG = C.ROOT / "research" / "kg"
IMP = C.DATA / "external" / "imppat"
PART = {"මුල්": {"root"}, "මුලේ": {"root"}, "පොතු": {"bark"}, "අල": {"tuber", "rhizome", "bulb", "underground part"},
        "ඇට": {"seed"}, "ඇටමද": {"seed"}, "බීජ": {"seed"}, "මද": {"seed"}, "දළු": {"shoot", "leaf"},
        "කොළ": {"leaf"}, "පත්‍ර": {"leaf"}, "මල්": {"flower"}, "රේණු": {"flower"}, "ගෙඩි": {"fruit"}, "ඵල": {"fruit"}}
H = {"User-Agent": "AcademicKGBuilder/0.1 (low-volume academic research; python-requests)"}


def tsv(name):
    with open(IMP / name, encoding="utf-8") as fh:
        yield from csv.DictReader(fh, delimiter="\t")


def lotus_counts(taxa):
    q = """SELECT ?name (COUNT(DISTINCT ?c) AS ?n) WHERE { VALUES ?name { %s } ?t wdt:P225 ?name . ?c wdt:P703 ?t . } GROUP BY ?name"""
    out = {}
    taxa = sorted(taxa)
    for i in range(0, len(taxa), 80):
        r = requests.post("https://query.wikidata.org/sparql", headers=H, timeout=180,
                          data={"query": q % " ".join('"%s"' % t for t in taxa[i:i + 80]), "format": "json"})
        if r.status_code == 200:
            for b in r.json()["results"]["bindings"]:
                out[b["name"]["value"]] = int(b["n"]["value"])
        time.sleep(3)
    return out


def main():
    full = json.load(open(KG / "identity_map.json"))["map"]
    idm = {r["id"]: r for r in full if r["tier"] in ("confirmed", "curated")}
    by_surface = {r["surface"]: r for r in full if r["tier"] in ("confirmed", "curated")}
    for r in full:                      # named mixtures inherit their constituents' plants
        if r["tier"] == "mixture":
            parts = [by_surface[c] for c in r.get("constituents", []) if c in by_surface and by_surface[c].get("imppat")]
            if parts:
                idm[r["id"]] = dict(r, imppat="+".join(p["imppat"] for p in parts), taxon=" + ".join(p["taxon"] for p in parts))
    plant_ids = {p for r in idm.values() if r["imppat"] for p in r["imppat"].split("+")}
    assoc = defaultdict(lambda: defaultdict(set))           # plant -> part -> {phyid}
    for r in tsv("IMPPAT_Phytochemical_Plant_Association.tsv"):
        if r["Plant_identifier"] in plant_ids:
            assoc[r["Plant_identifier"]][r["Plant_part"] or "unspecified"].add(r["IMPPAT_Phytochemical_identifier"])
    used = {p for d in assoc.values() for s in d.values() for p in s}

    def merged(pid):
        out = defaultdict(set)
        for p in (pid or "").split("+"):
            for part, s in assoc.get(p, {}).items():
                out[part] |= s
        return out
    chem = {r["IMPPAT_Phytochemical_identifier"]: {"name": r["Phytochemical name_standardised"], "inchikey": r["InChIKey"],
                                                    "pubchem": r["Pubchem_CID"], "chembl": r["ChEMBL"], "chebi": r["ChEBI"]}
            for r in tsv("Chemical_Information_IMPPAT_Phytochemicals.tsv") if r["IMPPAT_Phytochemical_identifier"] in used}
    targets = defaultdict(set)
    for r in tsv("Target_IMPPAT_Phytochemicals.tsv"):
        if r["IMPPAT_Phytochemical_identifier"] in used:
            targets[r["IMPPAT_Phytochemical_identifier"]].add(r["HGNC_Symbol"])
    lotus = lotus_counts({r["taxon"] for r in idm.values() if r["taxon"]})
    edges = [e for e in C.read_jsonl(KG / "edges.jsonl") if e["type"] in ("CONTAINS", "TAKEN_WITH", "USES_IN_PREPARATION")]
    per_ing, stats = {}, Counter()
    for e in edges:
        stats["ingredient_edges"] += 1
        r = idm.get(e["dst"])
        if not r:
            continue
        stats["edges_with_taxon"] += 1
        d = merged(r["imppat"])
        if not d:
            continue
        want = set().union(*[PART.get(p, set()) for p in (e.get("part") or [])]) if e.get("part") else set()
        hit = set().union(*[d[p] for p in want if p in d]) if want else set()
        matched = bool(hit)
        phy = hit or set().union(*d.values())
        stats["edges_with_compounds"] += 1; stats["edges_part_matched"] += matched
        key = (e["dst"], tuple(sorted(want)) if matched else ("all parts",))
        if key not in per_ing:
            tg = Counter(g for p in phy for g in targets.get(p, ()))
            per_ing[key] = {"ingredient": e["dst"], "surface": r["surface"], "taxon": r["taxon"], "imppat": r["imppat"],
                            "parts": list(key[1]), "part_matched": matched, "n_compounds": len(phy),
                            "n_compounds_with_targets": sum(1 for p in phy if targets.get(p)),
                            "n_target_genes": len(tg), "top_targets": tg.most_common(15),
                            "compounds": sorted(phy), "lotus_compounds_wikidata": lotus.get(r["taxon"])}
    fids_any = {e["src"] for e in edges if e["dst"] in idm and merged(idm[e["dst"]]["imppat"])}
    res = {"n_taxa_confirmed": len(idm), "n_taxa_with_imppat_compounds": sum(1 for r in idm.values() if merged(r["imppat"])),
           "edge_coverage": {k: stats[k] for k in stats} | {
               "share_with_taxon": round(stats["edges_with_taxon"] / stats["ingredient_edges"], 3),
               "share_with_compounds": round(stats["edges_with_compounds"] / stats["ingredient_edges"], 3),
               "part_matched_share_of_compound_edges": round(stats["edges_part_matched"] / max(1, stats["edges_with_compounds"]), 3)},
           "formulas_with_any_compound_linked": len(fids_any),
           "distinct_compounds": len(used), "distinct_target_genes": len({g for s in targets.values() for g in s}),
           "lotus_taxa_found": len(lotus), "licence": "IMPPAT 3: CC BY-NC-ND 4.0 (keep private; publish IDs/counts only)"}
    C.dump({"summary": res, "by_ingredient_part": list(per_ing.values()),
            "compounds": {k: v for k, v in chem.items()}}, KG / "bridge_compounds.json")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
