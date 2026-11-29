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

## Ingredient canonicalisation (`research/ingredient_norm.py`)

Ingredient mentions are mapped onto two inventories: the Pharmacopoeia's materia medica (771 entries, pp. 444–453) and the project's ingredient reference list (vehicles, minerals and staples that the materia medica omits). The tiers are tried in order, and the tier used is stored on every edge (`match`):

| tier | rule | ingredient edges |
|---|---|---|
| T0 exact | the mention is an inventory entry | {I['by_match'].get('T0',0)} |
| T1 decompose | strip processing prefixes (ශෝධිත, වියලි, අමු …) and part or preparation words (මුල්, පොතු, යුෂ, භස්මය …), stored as edge `processing` / `part` | {I['by_match'].get('T1',0)} |
| T2 orthographic | the same after folding spaces, ZWJ, ළ/ල, ණ/න, ෂ/ශ and vowel length | {I['by_match'].get('T2',0)} + {I['by_match'].get('T1+T2',0)} |
| T3 fuzzy | a single akshara **substitution** between compatible syllables (same consonant, or an aspirated or OCR-confusable pair); unique match only; no insertions or deletions | {I['by_match'].get('T3',0)} + {I['by_match'].get('T1+T3',0)} |
| unmatched | no inventory entry; spelling variants clustered by orthographic key | {I['by_match'].get('unmatched',0)} |

Variety prefixes (හීන්, මහ, සුදු, කළු, රත් …) are never stripped, because they name different substances. Bare part words with no substance ("leaf", "bark") get no node.

**Result:** {s['nodes']['Ingredient']} ingredient nodes, down from 3,267: {I['listed_canonical']} canonical listed substances and {I['unlisted_clusters']} unlisted clusters. **{I['edges_to_listed']/I['edges_to_ingredients']:.0%} of ingredient edges** ({I['edges_to_listed']} / {I['edges_to_ingredients']}) point to a listed substance.

**Validation (manual):**
- T0, T1 and T2: 32 sampled merges, all correct.
- First fuzzy rule (edit distance 1, any edit): **6 of 28 wrong**, e.g. දේවදාලී (*Luffa echinata*) → දේවදාර (cedar), එරඬුමුල් (castor root) → එරඬුතෙල් (castor oil), and dropped variety prefixes (හිංඉරමුසු → ඉරමුසු). It was therefore replaced by the substitution-only rule.
- Substitution-only rule: 85 merges checked (45 of 67 T3, all 40 T1+T3), **83 correct and 2 uncertain** (කරල් සැබෝ → කරල්රුබෝ, කරතම්පලා → කූර තම්පලා); about 98% precision.

## Limitations

- About a third of ingredient mentions remain unlisted. They are real substances missing from both inventories, OCR damage beyond one akshara, or extraction errors; they are clustered but not linked.
- External identifiers are sparse, because they come from the repo's existing lexicons (85 POWO binomials, 56 ICD-11 TM2 concepts).
- Model edges inherit the extraction error rates above. Filter on `method == "gold"` or on `expected_precision` for high-confidence subsets.
- Doses without a printed metric equivalent stay as text. Converting traditional units needs the expert-audited unit tables (see `../../docs/unit_audit_pp471-475.md`).
