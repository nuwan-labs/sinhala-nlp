"""Deliverable 6: knowledge graph built from this study's extractions.

    python -m research.kg_build      # needs research/out/extractions.jsonl

Entity source per formula:
  gold  -- the 140 hand-annotated formulas (dev + test)
  model -- cross-fitted akshara BiLSTM extractions (research.extract_all) for the rest
Every edge carries provenance (formula, page, field, method) and the method's
expected precision measured on the held-out test set (RQ3), so consumers can
filter by confidence.

Graph:
  (:Formula {name, page, number, prep_type, dose_text, dose_min, dose_max, dose_unit})
  (:Ingredient {surface (canonical), variants, listed, inventory, category, sanskrit,
                latin, powo_accepted, powo_lsid})   -- canonicalised by research.ingredient_norm
  ingredient edges also carry {part, processing, match}
  (:Indication {norm, variants, closed_core, sanskrit, icd11_tm2})
  Formula -CONTAINS->            Ingredient   (constituent list)
  Formula -USES_IN_PREPARATION-> Ingredient   (preparation text)
  Formula -TAKEN_WITH->          Ingredient   (vehicle / anupāna)
  Formula -TREATS->              Indication

Outputs (research/kg/): nodes.jsonl, edges.jsonl, kg.ttl, kg_stats.json
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from . import common as C
from .annotation import ADIR, read_tsv
from .corpus import norm_term
from .etymology import label as ety_label
from .tagger import spans

KG = Path(__file__).resolve().parent / "kg"
KG.mkdir(exist_ok=True)
NS = "https://github.com/nuwan-labs/sinhala-nlp/kg#"

EDGE_FOR_FIELD = {"constituents": "CONTAINS", "preparation": "USES_IN_PREPARATION",
                  "vehicle": "TAKEN_WITH", "dosage": "TAKEN_WITH"}

# case endings on the last token of an ingredient mention -> base form
SUFFIX_RULES = [("ස්වරසයෙන්", "ස්වරස"), ("ස්වරසින්", "ස්වරස"), ("ස්වරසය", "ස්වරස"), ("යුෂයෙන්", "යුෂ"),
                ("යුෂින්", "යුෂ"), ("පැණියෙන්", "පැණි"), ("ඇඹුලෙන්", "ඇඹුල්"), ("කිරෙන්ද", "කිරි"),
                ("කිරෙන්", "කිරි"), ("කිරට", "කිරි"), ("වතුරෙන්", "වතුර"), ("ක්වාථයෙන්", "ක්වාථය"),
                ("කෂායෙන්", "කෂාය"), ("දියෙන්", "දිය"), ("දියෙහි", "දිය"), ("තෙලින්", "තෙල්"),
                ("තෙලෙන්", "තෙල්"), ("ජලයට", "ජලය"), ("ලින්", "ල්")]

PREP_TYPES = [("ක්වාථ", "kvātha"), ("කෂාය", "kaṣāya"), ("චූර්ණ", "cūrṇa"), ("ගුලි", "guṭikā"),
              ("වටී", "vaṭī"), ("වටිය", "vaṭī"), ("ගුටිකා", "guṭikā"), ("තෛල", "taila"), ("තෙල", "taila"),
              ("ඝෘත", "ghṛta"), ("ලේහ", "avaleha"), ("අරිෂ්ට", "ariṣṭa"), ("ආසව", "āsava"),
              ("රසය", "rasa-auṣadha"), ("භස්ම", "bhasma"), ("ලේප", "lepa"), ("කල්ක", "kalka"),
              ("අනුපාන", "anupāna"), ("මෝදක", "modaka"), ("ගුග්ගුලු", "guggulu"), ("පර්පටී", "parpaṭī"),
              ("ලෞහ", "lauha"), ("රසායන", "rasāyana")]


def norm_ingredient(surface: str) -> str:
    toks = C.nfc(surface).split()
    for a, b in SUFFIX_RULES:
        if toks and toks[-1].endswith(a) and len(toks[-1]) > len(a):
            toks[-1] = toks[-1][: -len(a)] + b
            break
        if toks and toks[-1] == a:
            toks[-1] = b
            break
    return " ".join(toks)


_NUM = r"(\d+(?:\s*\.\s*\d+)?)"
DOSE_PATTERNS = [  # (regex, unit, multiplier to g or ml)
    (r"මි\s*[:.]?\s*ග්‍රෑ(?:ම්)?\s*:?\s*" + _NUM + r"(?:\s*-\s*" + _NUM + ")?", "g", 0.001),
    (r"මි\s*[:.]?\s*ලි[ී]?\s*:?\s*" + _NUM + r"(?:\s*-\s*" + _NUM + ")?", "ml", 1.0),
    (r"ග්‍රෑම්(?:ස්)?\s*:?\s*" + _NUM + r"(?:\s*-\s*(?:ග්‍රෑම්\s*)?" + _NUM + ")?", "g", 1.0),
    (r"ග්‍රෑ\s*:\s*" + _NUM + r"(?:\s*-\s*" + _NUM + ")?", "g", 1.0),
]


def metric_dose(text: str):
    """The Pharmacopoeia prints a metric equivalent beside most traditional
    doses, e.g. '( මි : ග්‍රෑ : 125 - 250 )', '( ග්‍රෑම් 5 - 10 )', '( මි : ලී : 15 - 30 )'.
    Returns {min, max, unit} in g or ml from the first such annotation."""
    t = C.nfc(text or "")
    for rx, unit, mult in DOSE_PATTERNS:
        m = re.search(rx, t)
        if m:
            a = float(m.group(1).replace(" ", ""))
            b = float(m.group(2).replace(" ", "")) if m.group(2) else a
            lo, hi = sorted((a * mult, b * mult))
            return {"min": round(lo, 4), "max": round(hi, 4), "unit": unit}
    return None


def prep_type(name: str):
    for k, v in PREP_TYPES:
        if k in name:
            return v
    return None


def method_precision():
    """Expected edge precision by method and entity type, from RQ3 (test)."""
    r = json.load(open(C.OUT / "proto_rq3.json"))["model"]["all"]
    return {"model": {"ING": r["ING"]["P"], "IND": r["IND"]["P"]}, "gold": {"ING": 1.0, "IND": 1.0}}


def main():
    rows = {r["fid"]: r for r in C.read_jsonl(C.RDATA / "formulas.jsonl")}
    ner = {d["fid"]: d for d in C.read_jsonl(C.RDATA / "ner.jsonl")}
    ext = {r["fid"]: r for r in C.read_jsonl(C.OUT / "extractions.jsonl")}
    gold = {}
    for g in ("gold_claude_A.tsv", "gold_claude_TEST.tsv"):
        gold.update(read_tsv(ADIR / g))
    prec = method_precision()
    ing_list = json.load(open(C.RDATA / "ingredient_list.json"))["surfaces"]
    inv = json.load(open(C.RDATA / "indication_terms.json"))
    closed = set(inv["closed"])
    mm = json.load(open(C.DATA / "lexicons" / "materia_medica.json"))["by_sinhala"]
    bot = json.load(open(C.DATA / "lexicons" / "botanical_candidates.json"))
    powo = json.load(open(C.DATA / "lexicons" / "botanical_powo.json"))
    icd = {C.nfc(v["sinhala_surface"]): (k, v.get("tm2_code"), v.get("tm2_title_en"))
           for k, v in json.load(open(C.DATA / "lexicons" / "indication_icd11_tm2.json")).items()
           if v.get("sinhala_surface")}
    nodes, edges = {}, []
    variants = defaultdict(Counter)

    def ingredient_node(key, surface, cm):
        nid = "ing:" + key
        variants[nid][surface] += 1
        if nid not in nodes:
            head = key.split()[0] if key.split() else key
            sec = (mm.get(key) or {}).get("section") if isinstance(mm.get(key), dict) else None
            cat = sec or ing_list.get(key) or (mm.get(head) or {}).get("section") or ing_list.get(head)
            latin = (bot.get(key) or bot.get(head) or {}).get("latin") or []
            p = next((powo[l] for l in latin if l in powo), None)
            nodes[nid] = {"id": nid, "type": "Ingredient", "surface": key, "category": cat,
                          "listed": cm["listed"], "inventory": cm.get("inventory"),
                          "in_reference_list": key in ing_list, "sanskrit": ety_label(key)["sanskrit"],
                          "latin": latin or None,
                          "powo_accepted": p and p.get("modern_accepted_name"),
                          "powo_lsid": p and (p.get("modern_accepted_lsid") or p.get("powo_lsid"))}
        return nid

    from .indication_norm import IndCanon
    from .ingredient_norm import okey as _okey
    icanon = IndCanon()

    def indication_nodes(surface):
        """-> (list of node ids, mapping record).  Canonical concepts for N0-N4;
        unmatched terms cluster by orthographic key; junk -> []."""
        key = norm_term(surface)
        m = icanon.map(key)
        if m["method"] == "junk":
            return [], m
        targets = m["concepts"] or [None]
        ids = []
        for c in targets:
            nid = "ind:" + (c if c else "~" + _okey(key))
            variants[nid][surface] += 1
            if nid not in nodes:
                name = c or key
                nodes[nid] = {"id": nid, "type": "Indication", "norm": name, "canonical": bool(c),
                              "closed_core": name in closed, "sanskrit": ety_label(name)["sanskrit"],
                              "icd11_tm2": icanon.icd_for(c) if c else None}
            ids.append(nid)
        return ids, m

    # production extractor: byt5-base cross-fit with calibrated confidences when
    # available AND selected on dev gold (research/calibrate.py writes the decision)
    import pickle
    from .calibrate import load_crossfit, span_conf
    use_byt5, xf, calib = False, {}, None
    cal_json = C.OUT / "calibration.json"
    if cal_json.exists() and (C.OUT / "calibrators.pkl").exists():
        cmp_ = json.load(open(cal_json))["comparison_dev_gold"]
        # byt5 unless it is clearly worse: on dev the two tie (paired bootstrap over
        # formulas, delta micro F -0.002 [-0.018, +0.014]), and only byt5 gives
        # calibrated per-span confidence.  Tolerance = 0.02 micro F.
        if cmp_["byt5-base"]["micro"]["F"] > cmp_["akshara-BiLSTM"]["micro"]["F"] - 0.02:
            xf = load_crossfit()
            calib = pickle.load(open(C.OUT / "calibrators.pkl", "rb"))
            use_byt5 = len(xf) == len(rows)
    extractor = "byt5-base cross-fit (calibrated)" if use_byt5 else "akshara-BiLSTM cross-fit"
    # pass 1: entities per formula (gold where annotated, cross-fitted model elsewhere)
    per_formula, method_count = {}, Counter()
    for fid, r in rows.items():
        d = ner[fid]
        if fid in gold:
            labs = [gold[fid][i] for i in range(len(d["tokens"]))]
            ents = [{"type": t, "start": s_, "end": e, "surface": " ".join(d["tokens"][s_:e]),
                     "field": d["fields"][s_]} for t, s_, e in spans(labs)]
            method = "gold"
        elif use_byt5:
            lab, pr = xf[fid]["labels"], xf[fid]["probs"]
            ents = []
            for t, s_, e in spans(lab):
                conf = span_conf(lab, pr, s_, e)
                ents.append({"type": t, "start": s_, "end": e, "surface": " ".join(d["tokens"][s_:e]),
                             "field": d["fields"][s_], "raw_conf": conf,
                             "confidence": float(calib[t].predict([conf])[0])})
            method = "model"
        else:
            ents, method = ext[fid]["entities"], "model"
        per_formula[fid] = (ents, method)
        method_count[method] += 1
    # canonical ingredient map (research.ingredient_norm): materia medica + reference list
    from .ingredient_norm import build_map
    ing_counts = Counter(C.nfc(e["surface"]) for ents, _ in per_formula.values()
                         for e in ents if e["type"] == "ING" and e["field"] != "name")
    canon = build_map(ing_counts)
    C.dump(canon, KG / "ingredient_map.json")

    from .quantity import attach as attach_qty
    for fid, r in rows.items():
        ents, method = per_formula[fid]
        d = ner[fid]
        qty = attach_qty(d["tokens"], d["fields"],
                         [(e["start"], e["end"]) for e in ents if e["type"] == "ING" and "start" in e],
                         r["preparation"])
        dose = metric_dose(r["dosage"])
        nodes["form:" + fid] = {"id": "form:" + fid, "type": "Formula", "name": r["name"], "page": r["page"],
                                "number": r["number"], "prep_type": prep_type(r["name"]),
                                "dose_text": r["dosage"] or None,
                                "dose_min": dose and dose["min"], "dose_max": dose and dose["max"],
                                "dose_unit": dose and dose["unit"], "entity_source": method}
        seen = set()
        for e in ents:
            if e["field"] == "name":
                continue
            extra = {}
            if e["type"] == "ING":
                cm = canon[C.nfc(e["surface"])]
                if cm["method"] == "generic":
                    continue                     # bare part word ("leaf", "bark"): no substance
                tgt = ingredient_node(cm["canonical"], e["surface"], cm)
                etype = EDGE_FOR_FIELD.get(e["field"], "MENTIONS")
                extra = {"part": cm["part"] or None, "processing": cm["processing"] or None,
                         "match": cm["method"], "confidence": e.get("confidence", 1.0 if method == "gold" else None)}
                q = qty.get((e.get("start"), e.get("end")))
                if q and etype == "CONTAINS":
                    extra["quantity"] = q
            else:
                tgts, im = indication_nodes(e["surface"])
                for tgt in tgts:
                    k = ("TREATS", tgt)
                    if k in seen:
                        continue
                    seen.add(k)
                    edges.append({"type": "TREATS", "src": "form:" + fid, "dst": tgt, "page": r["page"],
                                  "field": e["field"], "surface": e["surface"], "method": method,
                                  "expected_precision": round(prec[method]["IND"], 3),
                                  "qualifiers": im["qualifiers"] or None, "doshas": im["doshas"] or None,
                                  "match": im["method"], "compound": len(tgts) > 1 or None,
                                  "confidence": e.get("confidence", 1.0 if method == "gold" else None)})
                continue
            k = (etype, tgt, str(extra.get("part")))
            if k in seen:
                continue
            seen.add(k)
            edges.append({"type": etype, "src": "form:" + fid, "dst": tgt, "page": r["page"], "field": e["field"],
                          "surface": e["surface"], "method": method,
                          "expected_precision": round(prec[method][e["type"]], 3), **extra})
    from .ingredient_norm import decompose, okey
    bot_by_key = {okey(k): v for k, v in bot.items()}
    for nid, c in variants.items():
        nodes[nid]["variants"] = [s for s, _ in c.most_common()]
        n = nodes[nid]
        if n["type"] == "Ingredient" and not n["latin"]:
            # external IDs may be keyed by any merged spelling, not only the canonical one
            for v in [n["surface"]] + n["variants"]:
                b = decompose(v)[0]
                hit = bot.get(v) or bot.get(b) or bot_by_key.get(okey(v)) or bot_by_key.get(okey(b))
                if hit and hit.get("latin"):
                    n["latin"] = hit["latin"]
                    pw = next((powo[l] for l in hit["latin"] if l in powo), None)
                    n["powo_accepted"] = pw and pw.get("modern_accepted_name")
                    n["powo_lsid"] = pw and (pw.get("modern_accepted_lsid") or pw.get("powo_lsid"))
                    break
        nodes[nid]["n_formulas"] = sum(1 for ed in edges if ed["dst"] == nid)

    C.write_jsonl(KG / "nodes.jsonl", nodes.values())
    C.write_jsonl(KG / "edges.jsonl", edges)
    # Turtle
    from urllib.parse import quote
    def iri(x):   # percent-encoded: unique and valid for any Sinhala string
        return "<" + NS + quote(x, safe="") + ">"
    def lit(v):
        return json.dumps(v, ensure_ascii=False) if isinstance(v, str) else str(v).lower() if isinstance(v, bool) else str(v)
    with open(KG / "kg.ttl", "w", encoding="utf-8") as f:
        f.write(f"@prefix kg: <{NS}> .\n\n")
        for n in nodes.values():
            props = [f"a kg:{n['type']}"] + [f"kg:{k} {lit(v)}" for k, v in n.items()
                                               if k not in ("id", "type") and v is not None
                                               and not isinstance(v, (list, dict))]
            f.write(f"{iri(n['id'])} " + " ;\n    ".join(props) + " .\n")
        for i, e in enumerate(edges):
            f.write(f"{iri(e['src'])} kg:{e['type']} {iri(e['dst'])} .\n")
    types = Counter(n["type"] for n in nodes.values())
    ings = [n for n in nodes.values() if n["type"] == "Ingredient"]
    inds = [n for n in nodes.values() if n["type"] == "Indication"]
    stats = {
        "formulas_by_entity_source": dict(method_count),
        "model_extractor": extractor,
        "edges_by_confidence": {b: sum(1 for e in edges if e.get("confidence") is not None and lo <= e["confidence"] < hi)
                                for b, lo, hi in (("<0.5", 0, .5), ("0.5-0.8", .5, .8), ("0.8-0.95", .8, .95), (">=0.95", .95, 1.01))},
        "nodes": dict(types), "edges": dict(Counter(e["type"] for e in edges)),
        "edges_by_method": dict(Counter(e["method"] for e in edges)),
        "ingredients": {"listed_canonical": sum(1 for n in ings if n["listed"]),
                        "unlisted_clusters": sum(1 for n in ings if not n["listed"]),
                        "edges_to_listed": sum(1 for e in edges if e["dst"].startswith("ing:") and nodes[e["dst"]]["listed"]),
                        "edges_to_ingredients": sum(1 for e in edges if e["dst"].startswith("ing:")),
                        "by_match": dict(Counter(e.get("match") for e in edges if e["dst"].startswith("ing:"))),
                        "in_reference_list": sum(n["in_reference_list"] for n in ings),
                        "with_category": sum(1 for n in ings if n["category"]),
                        "with_latin": sum(1 for n in ings if n["latin"]),
                        "with_powo": sum(1 for n in ings if n["powo_lsid"]),
                        "sanskrit_derived": sum(n["sanskrit"] for n in ings)},
        "indications": {"canonical_concepts": sum(1 for n in inds if n["canonical"]),
                        "unlisted_clusters": sum(1 for n in inds if not n["canonical"]),
                        "closed_core": sum(n["closed_core"] for n in inds),
                        "with_icd11_tm2": sum(1 for n in inds if n["icd11_tm2"]),
                        "treats_edges": sum(1 for e in edges if e["type"] == "TREATS"),
                        "treats_to_canonical": sum(1 for e in edges if e["type"] == "TREATS" and nodes[e["dst"]]["canonical"]),
                        "treats_reaching_icd11": sum(1 for e in edges if e["type"] == "TREATS" and nodes[e["dst"]]["icd11_tm2"]),
                        "by_match": dict(Counter(e.get("match") for e in edges if e["type"] == "TREATS"))},
        "contains_with_quantity": dict(Counter((e.get("quantity") or {}).get("basis") for e in edges
                                               if e["type"] == "CONTAINS")),
        "contains_with_metric_amount": sum(1 for e in edges if e["type"] == "CONTAINS"
                                           and (e.get("quantity") or {}).get("metric") is not None),
        "formulas_with_dosage_text": sum(1 for n in nodes.values() if n["type"] == "Formula" and n.get("dose_text")),
        "formulas_with_metric_dose": dict(Counter(n["dose_unit"] for n in nodes.values()
                                                  if n["type"] == "Formula" and n.get("dose_unit"))),
        "top_ingredients": [(n["surface"], n["n_formulas"]) for n in sorted(ings, key=lambda n: -n["n_formulas"])[:15]],
        "top_indications": [(n["norm"], n["n_formulas"]) for n in sorted(inds, key=lambda n: -n["n_formulas"])[:15]],
        "expected_precision": prec,
    }
    C.dump(stats, KG / "kg_stats.json")
    print(json.dumps(stats, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
