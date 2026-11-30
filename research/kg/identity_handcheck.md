# Hand-check: ingredient → taxon identity (bridge step 1)

Scope: the 400 most used ingredient nodes (78.6% of all ingredient edges).
Sources per candidate: instituteofayurveda.org (Sinhala script, romanised Sinhala, Sanskrit),
floraofsrilanka.com (romanised Sinhala; crawl partial at the time of the check), Wikidata
(Sinhala labels/aliases; Sanskrit labels via IAST→Devanagari), Monier-Williams Latin glosses
resolved with POWO. Candidates are merged across synonyms with the IMPPAT 3 plant list.

Sample: 50 resolved mappings drawn at random (seed 11), judged by annotator A (Claude);
pending human verification.

| | n | correct | precision |
|---|---|---|---|
| all | 50 | 43 (+1 unsure) | 0.86 |
| ≥ 2 independent sources | 28 | 27 | 0.96 |
| 1 source | 22 | 17 | 0.77 |

Errors and their causes:
* තල → *Corypha umbraculifera* (3 sources agree on the talipot palm); in formulas තල is sesame. Homonym.
* භල්ලාතක → *Anacardium occidentale* (Wikidata-sa only); bhallātaka is *Semecarpus anacardium*.
* ත්‍රායමාණා → *Ficus heterophylla* (Monier-Williams); the Ayurvedic drug is *Gentiana kurroo*.
* අවරිය → *Indigofera hirsuta*, ඉකිරි → *Acanthus ilicifolius*, බැබිල → *Hibiscus micranthus* (IoA only):
  a vernacular name shared by several species, resolved to the wrong one.
* unsure: දැත්ත → *Boehmeria nivea*.

Decision: tier `confirmed` (≥ 2 sources) enters the KG as `skos:closeMatch` to the taxon;
tier `candidate` (1 source) is stored but flagged and excluded from compound/target paths;
the errors above are fixed or rejected in `identity.OVERRIDE` (tier `curated`).

## Correction and second check (all 2,212 ingredients)

A bug in the tier rule counted a single non-IoA source as two (Wikidata-only, Flora-only and
Monier-Williams-only mappings were marked `confirmed`). Fixed; the earlier counts (94, then 117
confirmed in the top 400) were inflated. The precision figures above were computed from the
listed sources, not the tier, and are unaffected.

Extension: identity resolution now covers every ingredient node, plus curated tables
(`research/curated_identity.py`): 57 curated plants (imported drugs and spices, all found in
IMPPAT), 42 substances (honey, ghee, waters, milks, salts, metals, minerals; Wikidata/ChEBI
looked up live) and 5 named mixtures (triphala, trikaṭu, daśamūla) expanded to constituents.

Second sample: 30 random `confirmed` (≥ 2 sources) mappings outside the top 400 (seed 29):
27 correct (0.90), 2 wrong, 1 unsure. Both errors are homonyms, now corrected in `OVERRIDE`:
බාලා → *Sida cordifolia* (not *Nothopegia beddomei*); කාශ → *Saccharum spontaneum*
(not *Casuarina equisetifolia*). Unsure: සාමදාන → *Blepharis integrifolia*.
Curated tables themselves are annotator A's curation and need a specialist's check.
