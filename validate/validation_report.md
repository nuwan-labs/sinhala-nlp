# KG Validation Report

Generated: 2026-12-31T03:28:39+00:00
Schema version: v1.1
Total nodes: 3697 · edges: 13564

## Summary

| Layer | Pass | Total | % |
|---|---:|---:|---:|
| 1 — anchor probe                          | 14 | 17 | 82.4 % |
| 1 — provenance present (nodes)            | 3697 | 3697 | 100.0 % |
| 1 — provenance present (edges)            | 13564 | 13564 | 100.0 % |
| 1 — ID format                             | 3697 | 3697 | 100.0 % |
| 1 — Turtle file readable and complete     | YES | — | — |
| 1 — JSON-LD file readable and complete    | YES | — | — |
| 1 — SHACL conformance                     | YES | — | violations: 0 |

## Layer 1 — Programmatic

### Anchor probe (82.4 %)

**Positive disease → TM2 assertions**:
- ✓ `jvara` → expected SP51, actual SP51
- ✓ `kāsa` → expected SL41, actual SL41
- ✓ `śvāsa` → expected SL42, actual SL42
- ✓ `kuṣṭha` → expected SN49, actual SN49
- ✓ `gulma` → expected SM3K, actual SM3K
- ✓ `arśas` → expected SM53, actual SM53
- ✓ `aśmarī` → expected SM8C, actual SM8C
- ✓ `meha` → expected SM8D, actual SM8D

**Positive plant → POWO assertions**:
- ✓ `viṣṇukrānti` (POWO: True, family: True, latin: True)
- ✗ `pippalī` (POWO: —, family: —, latin: —)
- ✗ `haritakī` (POWO: —, family: —, latin: —)
- ✗ `āmalakī` (POWO: —, family: —, latin: —)

**Negative vernacular → unresolved**:
- ✓ `තිප්පිලි` is_unresolved=True, canonical_iast=None
- ✓ `එන්සාල්` is_unresolved=True, canonical_iast=None

**Ingredient names**:
- ✓ කොත්තමල්ලි = dhānya, one node
- ✓ වැල්මී = madhuyaṣṭī, one node
- ✓ no general word is an ingredient


### Edge domain/range integrity
{
  "edge_counts": {
    "CONTAINS": 10044,
    "TREATS": 2327,
    "DOSED_WITH": 219,
    "IS_TYPE": 182,
    "HAS_PROPERTY": 437,
    "SUBSTITUTES_FOR": 155,
    "CO_OCCURS": 200
  },
  "failures_by_edge_type": {},
  "samples": {}
}

### Cardinality sanity
- Formulations with no CONTAINS edges: 149 / 846  (82.4 % do have ingredients)
- Note: Yogamālāva formulas have no separately-extracted ingredient list, so 'no CONTAINS' is expected for verse-form formulations.

### SHACL validation
- Conforms: True
- Violations: 0
- Detailed report: `validate/shacl_violations.ttl`

## Layer 2 — Cross-source agreement

### POWO re-verification (botanical taxonomy)
{
  "carried_over_from": "2026-05-24T11:21:29+00:00 (not re-run; external IDs unchanged since)",
  "sample_size": 30,
  "agree": 30,
  "disagree": 0,
  "errors": 0,
  "agreement_pct": 100.0,
  "samples_disagree": [],
  "samples_error": []
}

### ICD-11 TM2 re-verification (WHO authority)
{
  "carried_over_from": "2026-05-24T11:21:29+00:00 (not re-run)",
  "sample_size": 20,
  "agree": 20,
  "disagree": 0,
  "errors": 0,
  "agreement_pct": 100.0,
  "samples_disagree": [],
  "samples_error": [],
  "note": "Checked the earlier 49-term mapping; the new terms have not been re-checked against the live WHO API."
}

## Layer 3 — Expert spot-check (sample for human review)

Stratified random sample written to `validate/expert_sample.tsv`
(96 rows). Two annotators
score each row as correct / partial / wrong; compute Cohen's κ on
the 20-item double-coded subset. See
[`docs/validation_methodology.md`](../docs/validation_methodology.md).

## Layer 4 — LLM-judge

Not implemented in v1. See
[`docs/validation_methodology.md`](../docs/validation_methodology.md).
