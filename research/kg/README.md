# Knowledge graph v2 (deliverable 6)

This graph is built from this study's extractions by `python -m research.kg_build` (after `python -m research.extract_all`).
It replaces nothing in `../../knowledge_graph/` (v1, built from field structure): v2 is built from the
extraction model, carries per-edge provenance, and states its expected precision.

## Sources

| formulas | entity source | expected precision of an edge |
|---|---|---|
| 140 (dev + test gold) | hand annotation | 1.0 (single annotator; human check pending) |
| 561 | cross-fitted akshara BiLSTM: each formula predicted by a model that never saw it | ING 0.90, IND 0.78 (RQ3 held-out test) |

## Contents

| | count |
|---|---|
| Formula nodes | 701 |
| Ingredient nodes | 3267: 428 in the reference list, 1056 with a materia-medica category, 46 with a Latin binomial, 38 resolved to POWO/IPNI, 634 Sanskrit-derived |
| Indication nodes | 1608: 84 closed-core terms, 35 mapped to ICD-11 TM2 |
| CONTAINS (constituent list) | 10175 |
| USES_IN_PREPARATION | 850 |
| TAKEN_WITH (vehicle / anupāna) | 655 |
| TREATS | 3855 |
| MENTIONS (an ingredient named inside indication text) | 190 |
| metric dose ranges (printed metric equivalents) | 76 in g, 14 in ml, out of 339 formulas with dosage text |

Every edge records: `page`, `field`, the `surface` string, `method` (gold or model) and `expected_precision`.
Node `variants` lists every inflected surface merged into the node.

## Files

- `nodes.jsonl`, `edges.jsonl`: canonical form, one JSON object per line
- `kg.ttl`: RDF Turtle; IRIs are percent-encoded under `https://github.com/nuwan-labs/sinhala-nlp/kg#`
- `kg_stats.json`: the counts above, plus the 15 most frequent ingredients and indications

## Limitations

- Ingredient normalisation is shallow: it strips case endings on the last token. Spelling and OCR variants of one plant can therefore remain separate nodes (3,267 nodes against 771 materia-medica entries). Linking them to materia-medica entries is the obvious next step.
- External identifiers are sparse, because they come from the repo's existing lexicons (85 POWO binomials, 56 ICD-11 TM2 concepts).
- Model edges inherit the extraction error rates above. Filter on `method == "gold"` or on `expected_precision` for high-confidence subsets.
- Doses without a printed metric equivalent stay as text. Converting traditional units needs the expert-audited unit tables (see `../../docs/unit_audit_pp471-475.md`).
