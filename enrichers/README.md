# Enrichers — external-ID binding

The resolver in `resolvers/` does the linguistic work — surface form →
canonical Sinhala → IAST → Sanskrit lemma → Monier-Williams gloss.
The **enrichers** in this directory do the next step: bind each
resolved entity to an authoritative external identifier so the KG
interoperates with the international standards.

This is the layer the [schema document](../docs/kg_schema.md)
identifies as the *external-ID-binding stage* (§7).

## Scripts

| File | Purpose | External authority |
|---|---|---|
| `botanical_powo.py` | Plant binomial → POWO IPNI LSID + modern accepted name + family | Royal Botanic Gardens, Kew — Plants of the World Online |
| `icd11_tm2_mapper.py` | Sanskrit indication term → ICD-11 TM2 code + URI | WHO ICD-11 — Traditional Medicine Module 2 |

## Setup

```bash
# extra deps beyond the resolver venv
.venv/bin/pip install requests aksharamukha
```

For ICD-11, register at `https://icd.who.int/icdapi` and put your
OAuth credentials in a `.env` file (this file is gitignored — it must
never be committed):

```
ICD_CLIENT_ID=…
ICD_CLIENT_SECRET=…
```

## Run

```bash
# Botanical lookup (no auth needed)
.venv/bin/python enrichers/botanical_powo.py

# ICD-11 TM2 mapping (needs the credentials above)
.venv/bin/python enrichers/icd11_tm2_mapper.py
.venv/bin/python enrichers/icd11_tm2_mapper.py --refresh         # force re-crawl
.venv/bin/python enrichers/icd11_tm2_mapper.py --anchors-only    # 10-term smoke test
```

## Outputs

| Path | What |
|---|---|
| `data/lexicons/botanical_powo.json` | One record per Latin binomial: POWO LSID, modern accepted name (resolves 19th-century Monier-Williams names), family, kingdom, accepted-vs-synonym flag |
| `data/lexicons/icd11_tm2_cache.json` | Local cache of every TM2 entity (~700 entities). Subsequent runs are offline unless `--refresh` is passed. |
| `data/lexicons/indication_icd11_tm2.json` | One record per resolved Sanskrit indication term: TM2 code, TM2 entity URI, English rubric, the traditional-system label that matched, match method, confidence |

## Latest measured results

| Enricher | Coverage | Notes |
|---|---|---|
| POWO botanical | **69 / 85 (81 %)** — 36 already-modern names + 33 19th-century synonyms resolved to modern accepted names. 14 no-match (mostly false-positive gloss fragments like "Magadha country", "Vedic inf"). 2 zoological (Columba, Coluber) correctly rejected. | First run end-to-end took ~25 s. |
| ICD-11 TM2 mapper | **182 disease terms** (130 WHO ICD-11 Traditional Medicine Module 2 codes) found in the indication texts; 158 by exact match with the Sanskrit names the WHO lists, 24 through a reviewed list. All 10 anchor terms have the expected code. In a blind check of 45 random indication texts, 133 of the 134 terms it linked were confirmed, and it linked 134 of the 251 conditions the annotator listed (the earlier mapper: 46). | First crawl ~30 s; subsequent runs offline. |

## How matching works (ICD-11 TM2)

The mapper takes advantage of how WHO encodes traditional-medicine
names. Each TM2 entity carries an `indexTerm` array; the rows that
contain Sanskrit/Tamil/Arabic equivalents use the convention:

```
(a) <Ayurveda/Sanskrit>   (b) <Siddha/Tamil>   (c) <Unani/Arabic>
```

For example, `SL41` (Cough disorder) has the indexTerm

```
(a) kāsaḥ  (b) Irumal nōy  (c) Su‘āl-o-Surfa
```

The mapper reads every indication text (`ප්‍රයෝග`), transliterates each word
and word pair, and compares it with the Ayurveda column:

1. **`sanskrit_exact`** (confidence 1.00) — the term is in the WHO list.
   Sinhala case endings and vowel length are ignored; consonants are not.
   Pairs are tried first, so `විෂම ජ්වර` is intermittent fever, not fever.
2. **`reviewed`** (confidence 0.80) — Sinhala words (`උණ`), synonyms and OCR
   spellings listed in `data/lexicons/indication_overrides.json`, each with a
   note and a source. They were checked against WHO, NAMASTE and dictionary
   sources ([`docs/DISEASE_TERM_REVIEW.md`](../docs/DISEASE_TERM_REVIEW.md)),
   not yet by an Ayurvedic physician.

The same file lists look-alikes to skip (`වර්ධනය` "increase"). Sentences that
say "not suitable for" (`අහිත`, `නොයෙදේ`) are left out. When the WHO lists a
term under several codes, the others are in `tm2_alternatives`.

`indication_terms.py` holds the text search; the KG builder and the gazetteer
use it too, so all three agree.

## Known limits

- Many plain Sinhala phrases for symptoms ("redness of the eyes",
  fractures, poisons) are not linked yet, nor are conditions without a
  TM2 entry.
- A TREATS edge means that the text names the condition as an indication.
  It says nothing about whether the formula works.
- POWO no-matches include false positives from the upstream resolver's
  botanical-Latin extractor — gloss fragments like `Magadha country`
  that *look* like Latin binomials. Real plant binomials nearly all
  resolve.

## Where this fits

These outputs feed directly into the planned KG builder
(`knowledge_graph/build.py`, not yet implemented). When that lands, a
`Plant` node will carry the POWO LSID from `botanical_powo.json` as
its `external.powo_lsid` property; a `Disease` node will carry the
TM2 code from `indication_icd11_tm2.json` as `external.icd11_tm2`.
Both are required external IDs in the schema — see
[`docs/kg_schema.md`](../docs/kg_schema.md) §7.
