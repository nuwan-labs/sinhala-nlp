# Knowledge Graph

The KG that the pipeline + resolvers + enrichers feed into.

**Status: v1 BUILT** (`build.py`, run on 2026-05-24).

For the formal schema contract (10 node types, 13 edges, provenance,
serialisation views, schema-constrained-extraction principle), see
[`../docs/kg_schema.md`](../docs/kg_schema.md).

---

## Outputs

| File | What |
|---|---|
| `kg.jsonld` | JSON-LD `@graph` of all nodes + edges. [`../docs/context.jsonld`](../docs/context.jsonld) is copied into the file, so it reads offline. |
| `kg.cypher` | Neo4j Cypher script. Import with `cypher-shell -f kg.cypher`; safe to run twice. Nested values are flattened: `provenance_source_doc`, `external_icd11_tm2`. |
| `kg.ttl` | RDF Turtle — the same graph as the JSON-LD, plus one direct triple per edge (`formula nl:CONTAINS plant`). |
| `build_report.json` | Per-type node and edge counts; external-ID coverage. |
| `build.py` | The builder — see below. |

In both RDF files an edge is a resource of its own with `nl:from`, `nl:to`,
its quantities and its provenance. `validate/validate_kg.py` parses both and
checks that no node or edge is missing. The Cypher script was imported into
Neo4j 5.26 and every node, edge and property matched the JSON-LD.

## How an ingredient gets its node

`substance.py` reads the printed line: "ශෝධිත ටංකණ" is borax, "ලෞහ භස්මය" is
iron ash, "සමභාගව ගත යුතු ය" ("take in equal parts") is nothing. Preparation
words go to the edge as `form` (purified, powder, juice, decoction, paste). A
Sanskrit name is used only if it covers the whole name. The earlier rule took one
word of the line, so iron, copper and silver ash met in one node "bhasma".

In a blind check of 100 random lines of two or more words, 84 were read as the
annotator read them; no difference joined two substances under a general word.
Spelling variants (ශඨි / ශඨී / ශටී) and some synonyms (සිරිතේක්කු, භාර්ගී)
still have separate nodes. A line that lists
several names gives each a link but no amount.

---

## How to build (or rebuild)

```bash
python knowledge_graph/build.py
# optional flags:
python knowledge_graph/build.py --max-cooccurrence 500
python knowledge_graph/build.py --no-yogamalawa
```

No extra dependencies beyond the standard library. The build is a
single ~25-second pass that reads all the corpus + resolver +
enrichment artefacts, emits all three serialisations, and writes the
report.

---

## Current v1 build

```
Nodes  3 697 total
  ── Plant            2 492
        175 resolved to Sanskrit (with the resolver's lemma + gloss)
      2 317 unresolved (Sinhala surface forms only — awaiting R3/R4
            lexicons for tadbhava + vernacular normalisation)
  ── Formulation        846   (Vol I structured + Yogamālāva)
  ── Disease            188   (all with ICD-11 TM2 codes from the enricher)
  ── Mineral             89   (e.g. saindhava-lavaṇa, gandhaka, bhasma family)
  ── PharmacologicalProperty  50   (mahā-kaṣāya groups)
  ── AnimalOrigin        17
  ── PreparationType     10   (kaṣāya, kvātha, taila, ghṛta, cūrṇa, kalka,
                                gulika, ariṣṭa, avaleha, bhasma)
  ── Route                5   (oral, anuvāsana, nasya, basti, abhyaṅga)

Edges 13 564 total
  ── CONTAINS         10 044   one per substance named on an ingredient line (Vol I)
  ── TREATS            2 327   formula → disease, terms found in the indication text
                                resolution + ICD-11 TM2 lookup
  ── HAS_PROPERTY        436   substance → mahā-kaṣāya group
  ── DOSED_WITH          219   formula → vehicle (madhu, ghṛta, sesame oil,
                                castor oil, milk, warm water, …)
  ── CO_OCCURS           200   plant-pair co-occurrence within formulas
                                (capped at top 200 by count, min count 3)
  ── IS_TYPE             182   formula → preparation type by name suffix
  ── SUBSTITUTES_FOR     155   from the pratinidhi glossary
```

### External-ID coverage

| | n |
|---|---:|
| `Plant` with POWO IPNI LSID | 35 (11.3 % of resolved Plants) |
| `Plant` with Latin binomial | 35 |
| `Disease` with ICD-11 TM2 code | 47 / 49 |

The 35 POWO-bound Plants are limited by how many Sanskrit lemmas have
an explicit Latin binomial in their Monier-Williams gloss. The full
botanical seed (`../data/lexicons/botanical_candidates.json`) contains
87 binomials but most aren't extracted via the gloss-regex path
exercised here — a v2 builder could lookup the *resolver* directly to
pull more. For now the resolved-Plant POWO coverage matches what the
upstream pipeline produces.

---

## Schema mapping

The build is a literal implementation of the design in
[`../docs/kg_schema.md`](../docs/kg_schema.md). Each emitted item is a
valid instance under [`../docs/context.jsonld`](../docs/context.jsonld):

| KG-schema concept | Where in build.py |
|---|---|
| Internal IDs `formula:<batch>/p<page>/<num>`, `plant:<lemma>`, etc. | id-construction in main loop |
| Provenance per node and edge | every `ensure_node` / `add_edge` carries `extractor_version`, `created_at`, `provenance` |
| External authority IDs (POWO, ICD-11 TM2) | `attach_powo_external`, Disease node `external{}` block |
| Schema-constrained edges | builder only emits the 6 edge types defined in §5 of `kg_schema.md` |

---

## Known limits (rolled into the build report)

- **Plant explosion** (2629 unresolved Plants): this faithfully reflects
  the corpus state. ~73 % of distinct ingredient Sinhala surface forms
  do not yet have a Sanskrit lemma — they're tadbhava or vernacular,
  awaiting R3/R4 lexicons (which need expert/lexicographer work and are
  explicitly post-MSc in the proposal scope).
- **Ingredient-cell bleed**: a few CONTAINS edges point at a Plant node
  whose `canonical_si` is an entire comma-separated phrase or a
  preparation-instruction fragment. This is the known upstream
  OCR/Stage-3 artefact catalogued in
  [`../docs/pipeline_notes.txt`](../docs/pipeline_notes.txt) (~10 % of
  ingredient tokens are structural OCR junk). The KG builder
  faithfully represents what's in the structured JSON; cleaning
  it requires fixing the extractor, not the builder.
- **POWO coverage of resolved Plants** is 11.1 %. Increasing this needs
  either (a) running the botanical enricher on **every** resolved
  Sanskrit lemma, not only those with a Latin binomial in the MW
  gloss, or (b) better Latin-binomial extraction from glosses. A v2
  enrichment pass is the right place for either.
- **CO_OCCURS edges capped at 200** to keep the graph compact; raise
  with `--max-cooccurrence`.
- **Yogamālāva entries contribute Formulation nodes but no CONTAINS
  edges**, because the verse-form Stage 3 doesn't yet emit a separate
  ingredient list. Mining the verse text for ingredient mentions is a
  natural Stage-3 v3 enhancement.

---

## Next steps

The big unlocks from here:

1. **Ingredient normalisation** (R3 / `VARIANT_OF` edges) — collapses
   the 2629 unresolved Plant nodes into the ~300 canonical the
   proposal targets. Needs the Āyurvēda Pharmacopoeia of Sri Lanka
   digitised plus a botanist's curation pass. Post-MSc.
2. **TREATS edges from Yogamālāva** — mine verse text for indication
   keywords against `prose_lexicon`. ~1 hour of work.
3. **REFERENCES edges from `සංස්කරණය`** — regex for "see formula N" /
   "අංක N". ~30 min of work; small data.
4. **Graph analysis** — degree distributions, ingredient-cluster
   modularity, formula-similarity, query-templates. Useful to publish
   alongside the KG release.
5. **Browsable KG** — load `kg.cypher` into a Neo4j AuraDB free tier
   instance and share a query URL for the defence presentation.
