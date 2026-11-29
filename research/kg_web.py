"""Export the KG to one compact JSON for the browser artifact (research/kg/web/kg.json)."""
from __future__ import annotations

import json

from . import common as C
from .translit import to_iast

KG = C.ROOT / "research" / "kg"
KIND = {"CONTAINS": 0, "TAKEN_WITH": 1, "USES_IN_PREPARATION": 2, "MENTIONS": 3, "TREATS": 4}


def qty(q):
    if not q:
        return ""
    if q.get("basis", "").startswith("equal"):
        return "equal parts"
    parts = [q.get("traditional") or ""]
    if q.get("metric") is not None:
        parts.append(f"{q['metric']:g} {q.get('metric_unit') or ''}".strip())
    s = " · ".join(p for p in parts if p)
    return (s + (" each" if q.get("basis") == "each" else "")).strip()


def main():
    nodes = C.read_jsonl(KG / "nodes.jsonl")
    F = [n for n in nodes if n["type"] == "Formula"]
    I = [n for n in nodes if n["type"] == "Ingredient"]
    D = [n for n in nodes if n["type"] == "Indication"]
    fi = {n["id"]: k for k, n in enumerate(F)}
    ii = {n["id"]: k for k, n in enumerate(I)}
    di = {n["id"]: k for k, n in enumerate(D)}
    out = {
        "F": [[n["id"].split(":")[1], n["name"], to_iast(n["name"] or ""), n["page"], n.get("prep_type"),
               n.get("dose_text"), "g" if n.get("entity_source") == "gold" else "m"] for n in F],
        "I": [[n["surface"], to_iast(n["surface"]), n.get("category"), int(bool(n.get("listed"))),
               "; ".join(n["latin"]) if n.get("latin") else None, n.get("powo_accepted"), n.get("powo_lsid"),
               n["n_formulas"], [v for v in n.get("variants", []) if v != n["surface"]][:8]] for n in I],
        "D": [[n["norm"], to_iast(n["norm"]), int(bool(n.get("canonical"))),
               (n.get("icd11_tm2") or {}).get("code"), (n.get("icd11_tm2") or {}).get("title"),
               (n.get("icd11_tm2") or {}).get("uri"), n["n_formulas"],
               [v for v in n.get("variants", []) if v != n["norm"]][:8]] for n in D],
        "E": [],
    }
    for e in C.read_jsonl(KG / "edges.jsonl"):
        k = KIND[e["type"]]
        tgt = (di if k == 4 else ii).get(e["dst"])
        if tgt is None or e["src"] not in fi:
            continue
        extra = qty(e.get("quantity")) if k == 0 else \
            " ".join((e.get("qualifiers") or []) + (e.get("doshas") or [])) if k == 4 else ""
        out["E"].append([fi[e["src"]], k, tgt, round(float(e.get("confidence") or 1.0), 2),
                         "g" if e["method"] == "gold" else "m", e["surface"], extra])
    out["meta"] = json.load(open(KG / "kg_stats.json"))
    p = KG / "web" / "kg.json"
    p.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(p, p.stat().st_size // 1024, "KB", {k: len(v) for k, v in out.items() if isinstance(v, list)})


if __name__ == "__main__":
    main()
