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
