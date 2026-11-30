# Traditional claims vs modern pharmacology

`python -m research.pharmacology` (method in the module docstring). Outputs: `research/out/pharmacology_summary.json`
(aggregates), `pharmacology_claims.json` (per TREATS edge, per disease, per ingredient–indication pair; genes only),
`pharmacology_claims_private.json` (adds IMPPAT compound ids per path; git-ignored, IMPPAT 3 is CC BY-NC-ND).
Open Targets responses are cached under `data/external/opentargets/`.

## Method (short)

Path: formula F → identified ingredient (identity tier confirmed/curated) → IMPPAT 3 phytochemicals (matched to the
plant part on the formula→ingredient edge when IMPPAT has that part, otherwise all parts, flagged) → human gene targets
(IMPPAT target table: ChEMBL / BindingDB / NPASS; 1,940 Ensembl genes) → Open Targets (OT) indirect association score
with the disease D that the indication maps to (ICD-11 TM2 → MONDO/HPO → OT id). Score variants: `overall` (OT score),
`nolit` (best non-literature datatype, so Europe PMC text-mining alone cannot make a path), `clinical` (the gene is the
target of a drug in clinical use or trial for D). Thresholds 0.1 / 0.3 / 0.5, plus two threshold-free statistics: the
mean best-path score, and a gene-set specificity score (−log10 hypergeometric p that F's targets are enriched for D's
genes with score ≥ 0.3, against the 1,940-gene universe).

Null: the in-scope (formula, disease) claim pairs are a bipartite graph; disease labels are permuted across pairs
(both degrees kept), 10,000 times. Per disease: observed vs null rate, empirical one-sided p, Benjamini–Hochberg q.
A disease "beats the null" if any of path@0.3, mean best score or gene-set specificity has q < 0.05.

Ingredient–indication pairs: co-occurrence over the 458 formulas with ≥ 1 in-scope claim (hypergeometric, BH);
mechanism specificity = gene-set test of that ingredient's targets for D (hypergeometric, BH). Supported pair:
co-occurrence q < 0.1 and gene-set q < 0.05. Untested hypothesis: co-occurrence q < 0.1, k ≥ 3 formulas, and no target
gene with score ≥ 0.3 (`no_path`) or a non-specific one (gene-set q ≥ 0.1, `path_not_specific`).

## Coverage funnel (TREATS edges, main run)

| step | edges | share of all |
|---|---|---|
| TREATS edges | 3,629 | 100% |
| indication has an OT disease | 1,188 | 32.7% |
| … formula has ≥ 1 identified ingredient (confirmed/curated) | 1,088 | 30.0% |
| … that ingredient has IMPPAT compounds with targets | 1,088 | 30.0% |
| distinct (formula, disease) pairs tested | 1,065 | |

Out of scope: 2,148 edges (59.2%) have no ICD-11 TM2 code; 293 (8.1%) have a TM2 code with no MONDO/HPO counterpart
or no OT disease. 71 MONDO/HPO targets → 66 OT diseases (8 via a hand-chosen stand-in, listed in `MANUAL_OT`; 5
unresolved: recurrent singultus, generalized edema, abdominal mass, vaginismus, leukorrhea); 100 indication nodes and
64 diseases enter the test. Best paths at 0.3: 942, of which 318 (34%) go through part-matched compounds.

## Result 1: a path almost always exists, and no more often for the claimed disease than for a random one

Overall (1,065 pairs; "observed" is the share of pairs with a path, or the mean statistic):

| statistic | observed | null mean | null 95% | enrichment | p |
|---|---|---|---|---|---|
| overall@0.1 | 0.9089 | 0.906 | 0.9023–0.9099 | 1.0032 | 0.116 |
| overall@0.3 | 0.8629 | 0.8575 | 0.8526–0.862 | 1.0063 | 0.0098 |
| overall@0.5 | 0.6432 | 0.6378 | 0.6329–0.6432 | 1.0084 | 0.0337 |
| overall@score | 0.5133 | 0.5108 | 0.5086–0.513 | 1.0048 | 0.0148 |
| nolit@0.1 | 0.9568 | 0.9521 | 0.9465–0.9568 | 1.0049 | 0.0533 |
| nolit@0.3 | 0.9174 | 0.9147 | 0.9108–0.9183 | 1.0029 | 0.1379 |
| nolit@0.5 | 0.8723 | 0.8728 | 0.8667–0.8789 | 0.9994 | 0.6282 |
| nolit@score | 0.7874 | 0.7843 | 0.7811–0.7873 | 1.004 | 0.0222 |
| clinical@0.1 | 0.9174 | 0.9156 | 0.9117–0.9192 | 1.0019 | 0.2563 |
| clinical@0.3 | 0.8789 | 0.8806 | 0.877–0.8845 | 0.998 | 0.8776 |
| clinical@0.5 | 0.8085 | 0.8095 | 0.8056–0.8131 | 0.9987 | 0.7874 |
| clinical@score | 0.7382 | 0.7389 | 0.7363–0.7414 | 0.9992 | 0.6891 |
| geneset@0.3 | 2.1788 | 2.166 | 2.0823–2.2544 | 1.0059 | 0.3831 |
| geneset_p05@0.3 | 0.4638 | 0.4677 | 0.4507–0.4845 | 0.9917 | 0.6937 |

At 0.3, 86% of claims have a path, but 85.8% of randomly relabelled claims do too (all in-scope formulas against all
claimed diseases: 85.4%). The pooled excess is real but tiny (enrichment 1.006, p = 0.01; 1.008 at 0.5, p = 0.03;
mean best score p = 0.015). It disappears without literature (`nolit@0.3` p = 0.14), with drug-target evidence only
(`clinical`, all p > 0.25) and with the gene-set specificity statistic (p = 0.38).

Per disease: **0 of 64 diseases beat the null after BH correction** on any statistic, in the main run, with the
`candidate` tier added (1,090 pairs; pooled path@0.3 p = 0.008, still 0 diseases) and on gold TREATS edges only
(234 pairs; pooled p = 0.30). The closest are hemiplegia (පක්ෂාඝාත pakṣāghāta; gene-set p = 0.0017, q = 0.11;
mean best score 0.55 vs 0.43) and testicular hydrocele (q = 0.36). Edge status: 0 supported, 942 path but not above the
null, 146 no path at 0.3, 100 untestable, 2,441 out of scope.

Why: a testable formula reaches a median of 713 of the 1,940 IMPPAT genes (IQR 564–820; ginger alone 349), many of them promiscuous assay
targets (PTGS2, DRD2, CHRM3, ADRA1A, NR3C1), so every formula reaches every broad disease or symptom. Conversely, for
helminthiasis (කෘමි kṛmi), anal fistula (භගන්දර bhagandara), polydipsia (තෘෂ්ණා tṛṣṇā) and recurrent fever
(විෂමජ්වර viṣamajvara) no formula reaches any gene at 0.3: OT has few human genes for them, and anti-infective action
(on worms, microbes, plasmodia) is not a human-gene mechanism at all.

## Indication level: the 20 most-claimed indications (none beats the null)

| indication (Sinhala / IAST) | OT disease | formulas | path@0.3 obs / null | mean best score obs / null | gene-set obs / null | min q |
|---|---|---|---|---|---|---|
| ජ්වර (jvara), කඵජ්වර (kaphajvara) | Fever | 116 | 1.0 / 0.9945 | 0.6092 / 0.6065 | 5.2183 / 5.1355 | 1.0 |
| කාස (kāsa) | Cough | 109 | 1.0 / 0.9945 | 0.6048 / 0.6014 | 5.0105 / 4.7079 | 0.6421 |
| ශ්වාස (śvāsa) | Dyspnea | 88 | 1.0 / 0.9888 | 0.3692 / 0.3658 | 0.844 / 0.771 | 1.0 |
| අර්ශස් (arśas) | hemorrhoid | 57 | 1.0 / 1.0 | 0.5913 / 0.5903 | 1.5096 / 1.5924 | 1.0 |
| ප්‍රමේහ (prameha), ශුක්ලමේහ (śuklameha), සිකතාමේහ (sikatāmeha) | Polyuria | 49 | 0.9796 / 0.9889 | 0.5531 / 0.5582 | 0.0751 / 0.0956 | 1.0 |
| කුෂ්ඨ (kuṣṭha), මණ්ඩලකුෂ්ඨ (maṇḍalakuṣṭha), උදුම්බරකුෂ්ඨ (udumbarakuṣṭha) | integumentary system disorder | 47 | 1.0 / 1.0 | 0.92 / 0.9207 | 4.8461 / 5.1885 | 1.0 |
| උදර (udara) | Ascites | 43 | 1.0 / 0.9885 | 0.3618 / 0.3598 | 0.5989 / 0.6584 | 1.0 |
| ශූල (śūla) | Abdominal pain | 38 | 0.9737 / 0.9944 | 0.3617 / 0.3676 | 2.1862 / 2.1593 | 1.0 |
| කාමලා (kāmalā), හලීමක (halīmaka), කුම්භ කාමලා (kumbha kāmalā) | Jaundice | 35 | 1.0 / 0.9887 | 0.5032 / 0.5006 | 0.4693 / 0.4298 | 0.6735 |
| වාතරක්ත (vātarakta), ක්‍රොෂ්ටුක ශීර්ෂ (kroṣṭuka śīrṣa) | rheumatoid arthritis | 33 | 1.0 / 1.0 | 0.697 / 0.703 | 1.8973 / 1.9194 | 1.0 |
| අජීර්ණ (ajīrṇa), අම්ලපිත්ත (amlapitta) | dyspepsia | 32 | 1.0 / 1.0 | 0.5584 / 0.5599 | 1.1041 / 1.4853 | 1.0 |
| ආමවාත (āmavāta) | rheumatic disorder | 30 | 1.0 / 1.0 | 0.8757 / 0.8722 | 1.6756 / 1.5361 | 1.0 |
| ප්‍රතිශ්‍යාය (pratiśyāya), පීනස (pīnasa), පීනස් (pīnas) | rhinitis | 26 | 1.0 / 1.0 | 0.6486 / 0.6496 | 4.2028 / 4.2475 | 1.0 |
| උන්මාද (unmāda) | psychotic disorder | 26 | 1.0 / 1.0 | 0.749 / 0.7477 | 5.537 / 5.0972 | 1.0 |
| කෘමි (kṛmi) | helminthiasis | 25 | 0.0 / 0.0 | 0.256 / 0.263 | 0.0 / 0.0 | 1.0 |
| භගන්දර (bhagandara) | Anal fistula | 23 | 0.0 / 0.0 | 0.0327 / 0.0327 | 0.0 / 0.0 | 1.0 |
| තෘෂ්ණා (tṛṣṇā) | Polydipsia | 21 | 0.0 / 0.0 | 0.0759 / 0.0741 | 0.0 / 0.0 | 1.0 |
| විෂමජ්වර (viṣamajvara), චාතුර්ථක (cāturthaka) | Recurrent fever | 19 | 0.0 / 0.0 | 0.001 / 0.0012 | 0.0 / 0.0 | 1.0 |
| ජ්වරාතීසාර (jvarātīsāra), විසූචිකා (visūcikā) | vibrio infectious disease | 19 | 1.0 / 0.9766 | 0.3696 / 0.3618 | 1.0564 / 1.2026 | 1.0 |
| භ්‍රම (bhrama) | Vertigo | 18 | 1.0 / 0.999 | 0.5676 / 0.5631 | 0.7633 / 0.8623 | 1.0 |

## Result 2: ingredient–indication pairs

Of 3,678 pairs with k ≥ 2 formulas: 29 supported, 73 untested hypotheses (25 no path, 48 path not specific), 300
corpus-enriched but untestable (220 no identity, 38 candidate tier only, 10 no IMPPAT targets, 32 non-botanical),
374 with a specific mechanism but no corpus enrichment. Since the co-occurrence threshold is lenient (q < 0.1), treat
these as a ranked list for follow-up, not as findings.

### Strongest supported pairs (corpus-enriched and gene-set specific)

| ingredient (Sinhala / IAST) | taxon | indication (OT) | k formulas | expected | q co-occ | best gene (score) | hits / targets | q gene |
|---|---|---|---|---|---|---|---|---|
| වැල්මදට (vælmadaṭa) | *Rubia cordifolia* | psychotic disorder | 7 | 2.2402 | 0.0591 | DRD2 (0.749) | 51 / 288 | 1.35e-12 |
| ඉඟුරු (in̆guru) | *Zingiber officinale* | rhinitis | 18 | 11.0044 | 0.0671 | CHRM3 (0.651) | 25 / 349 | 7.06e-08 |
| මානෙල් අල (mānel ala) | *Nymphaea nouchali* | psychotic disorder | 6 | 0.8253 | 0.0114 | DRD2 (0.749) | 38 / 244 | 8.28e-08 |
| පද්මකාෂ්ඨ (padmakāṣṭha) | *Prunus cerasoides* | Fever | 11 | 5.7314 | 0.0975 | PTGS2 (0.6093) | 25 / 607 | 9.96e-08 |
| තිප්පිලි (tippili) | *Piper longum* | Cough | 53 | 39.5109 | 0.0426 | TRPV1 (0.6048) | 18 / 244 | 1.33e-07 |
| සුදුහඳුන් (suduhan̆dun) | *Santalum album* | psychotic disorder | 14 | 3.4192 | 0.000701 | DRD2 (0.749) | 35 / 238 | 1.41e-06 |
| කපුකිනිස්ස (kapukinissa) | *Abelmoschus moschatus* | Cough | 7 | 2.786 | 0.0792 | PTGS2 (0.6012) | 16 / 243 | 4.91e-06 |
| සිවිය (siviya) | *Piper wallichii* | hemorrhoid | 13 | 6.5677 | 0.0782 | ADRA1A (0.5913) | 10 / 177 | 1.56e-05 |
| කහ (kaha) | *Curcuma longa* | hemorrhoid | 9 | 3.9127 | 0.0867 | ADRA1A (0.5913) | 13 / 370 | 3.41e-05 |
| දැත්ත (dætta) | *Boehmeria nivea* | integumentary system disorder | 9 | 2.7249 | 0.0264 | TYR (0.9075) | 137 / 347 | 0.000144 |
| ඉරමුසු (iramusu) | *Hemidesmus indicus* | psychotic disorder | 6 | 1.5917 | 0.0523 | DRD2 (0.749) | 54 / 557 | 0.00016 |
| තිප්පිලි මුල් (tippili mul) | *Piper longum* | Abdominal pain | 10 | 4.6943 | 0.0979 | PPARA (0.3696) | 5 / 244 | 0.000225 |
| වැල්මදට (vælmadaṭa) | *Rubia cordifolia* | frozen shoulder | 3 | 0.4148 | 0.0654 | NR3C1 (0.6257) | 8 / 288 | 0.000862 |
| පද්මකාෂ්ඨ (padmakāṣṭha) | *Prunus cerasoides* | psychotic disorder | 5 | 1.238 | 0.0671 | DRD2 (0.749) | 54 / 607 | 0.00157 |
| නෙළුම් (neḷum) | *Nelumbo nucifera* | psychotic disorder | 4 | 0.5306 | 0.0329 | DRD2 (0.749) | 57 / 654 | 0.00163 |

Many "supported" pairs share a few heavily assayed targets: six of the top fifteen reach psychotic disorder (උන්මාද
unmāda) through DRD2, because CNS receptors dominate ChEMBL screening panels. Read these as "compounds reported to bind a
drug target for the disease", not as evidence of efficacy.

### Top untested hypotheses (corpus-enriched, no specific mechanism), by number of formulas

| ingredient (Sinhala / IAST) | taxon | indication (OT) | k formulas | expected | q co-occ | best gene (score) | hits / targets | q gene | status |
|---|---|---|---|---|---|---|---|---|---|
| කොත්තමල්ලි (kottamalli) | *Coriandrum sativum* | Fever | 32 | 22.107 | 0.0725 | PTGS2 (0.6093) | 13 / 640 | 0.301 | path_not_specific |
| අරළු (araḷu) | *Terminalia chebula* | hemorrhoid | 27 | 15.6507 | 0.0269 | ADRA1A (0.5913) | 8 / 466 | 0.149 | path_not_specific |
| කොත්තමල්ලි (kottamalli) | *Coriandrum sativum* | Dyspnea | 25 | 16.6245 | 0.0929 | CHRM3 (0.3696) | 6 / 640 | 0.402 | path_not_specific |
| ගම්මිරිස් (gammiris) | *Piper nigrum* | Ascites | 20 | 11.1026 | 0.0426 | AVPR2 (0.3627) | 3 / 410 | 0.158 | path_not_specific |
| නෙල්ලි (nelli) | *Phyllanthus emblica* | Polyuria | 20 | 11.0786 | 0.0442 | CHRM3 (0.5645) | 10 / 666 | 1.0 | path_not_specific |
| වළඟසාල් (vaḷan̆gasāl) | *Embelia ribes* | hemorrhoid | 19 | 10.3406 | 0.0468 | SMAD3 (0.4366) | 2 / 72 | 0.302 | path_not_specific |
| කලාඳුරු අල (kalān̆duru ala) | *Cyperus rotundus* | Jaundice | 18 | 9.2904 | 0.0335 | UGT1A1 (0.5032) | 1 / 556 | 0.475 | path_not_specific |
| බුළු (buḷu) | *Terminalia bellirica* | Polyuria | 17 | 7.9869 | 0.0298 | CHRM3 (0.5645) | 8 / 390 | 0.859 | path_not_specific |
| රත්නිටුල් (ratniṭul) | *Plumbago indica* | hemorrhoid | 16 | 5.869 | 0.00849 | NR3C1 (0.5668) | 5 / 212 | 0.122 | path_not_specific |
| වළඟසාල් (vaḷan̆gasāl) | *Embelia ribes* | integumentary system disorder | 16 | 8.4017 | 0.0584 | BLM (0.8671) | 20 / 72 | 0.977 | path_not_specific |
| රසකිඳ (rasakin̆da) | *Tinospora sinensis* | rheumatoid arthritis | 15 | 6.059 | 0.0211 | NR3C1 (0.6393) | 13 / 226 | 0.107 | path_not_specific |
| වළඟසාල් (vaḷan̆gasāl) | *Embelia ribes* | Ascites | 15 | 7.2707 | 0.0442 | CXCL8 (0.0244) | 0 / 72 | 1.0 | no_path |
| ඉඟුරු (in̆guru) | *Zingiber officinale* | vibrio infectious disease | 14 | 8.2533 | 0.0863 | MMP1 (0.3696) | 1 / 349 | 0.792 | path_not_specific |
| හාතාවාරිය (hātāvāriya) | *Asparagus racemosus* | rheumatoid arthritis | 12 | 3.4738 | 0.00849 | JAK1 (0.7187) | 19 / 405 | 0.196 | path_not_specific |
| රත්නිටුල් (ratniṭul) | *Plumbago indica* | Ascites | 12 | 4.1266 | 0.022 | NR3C1 (0.2587) | 0 / 212 | 1.0 | no_path |
| ධාතකී (dhātakī) | *Woodfordia fruticosa* | hemorrhoid | 12 | 4.4716 | 0.0258 | ADRA1A (0.5913) | 8 / 612 | 0.391 | path_not_specific |
| කලාඳුරු අල (kalān̆duru ala) | *Cyperus rotundus* | Vertigo | 12 | 5.0218 | 0.0305 | HRH1 (0.5676) | 4 / 556 | 0.506 | path_not_specific |
| සිවිය (siviya) | *Piper wallichii* | Ascites | 12 | 4.6179 | 0.0309 | ADRA1A (0.3261) | 1 / 177 | 0.585 | path_not_specific |
| වැල්මදට (vælmadaṭa) | *Rubia cordifolia* | Polyuria | 12 | 4.8952 | 0.0392 | CHRM3 (0.5645) | 7 / 288 | 0.622 | path_not_specific |
| කලාඳුරු අල (kalān̆duru ala) | *Cyperus rotundus* | vibrio infectious disease | 12 | 5.2729 | 0.0392 | MMP1 (0.3696) | 3 / 556 | 0.17 | path_not_specific |

### Corpus-enriched but untestable (plants only), by number of formulas

These have the corpus support but no usable identity or IMPPAT data; identifying them would test the claim (e.g.
වැල්මී vælmī is *Glycyrrhiza glabra* in the candidate tier; කටුකරෝසන kaṭukarosana is a candidate *Neopicrorhiza*).

| ingredient (Sinhala / IAST) | taxon | indication (OT) | k formulas | expected | why untestable |
|---|---|---|---|---|---|
| වැල්මී (vælmī) | *Glycyrrhiza glabra* | Fever | 37 | 27.0197 | candidate tier only |
| කටුකරෝසන (kaṭukarosana) | *Neopicrorhiza scrophulariiflora* | Fever | 28 | 18.286 | candidate tier only |
| තේජපත්‍ර (tejapatra) | – | Cough | 21 | 10.6376 | no identity |
| දේවදාර (devadāra) | – | Ascites | 15 | 7.9585 | no identity |
| සිරිතේක්කු (siritekku) | – | Cough | 14 | 5.8253 | no identity |
| වැල්මී (vælmī) | *Glycyrrhiza glabra* | psychotic disorder | 14 | 5.8362 | candidate tier only |
| කර්කටකශෘංගි (karkaṭakaśṛṃgi) | – | Cough | 14 | 6.0786 | no identity |
| කර්කටකශෘංගි (karkaṭakaśṛṃgi) | – | Dyspnea | 13 | 4.9258 | no identity |
| පත්පාඩගම් (patpāḍagam) | *Hypertelis cerviana* | Fever | 13 | 6.2773 | candidate tier only |
| තිපල් (tipal) | – | integumentary system disorder | 12 | 6.0175 | no identity |
| තිරැස්සවාලු (tiræssavālu) | – | integumentary system disorder | 11 | 3.4061 | no identity |
| හීන් එන්සාල් (hīn ensāl) | – | Polyuria | 11 | 3.8646 | no identity |

## Caveats

- **Coverage**: only 30% of TREATS edges can be tested; Ayurvedic disease concepts without a biomedical counterpart
  (doṣa conditions, sannipāta, most qualifiers) are out of scope, and HPO symptoms (fever, cough) stand in for many
  syndromes. 8 OT diseases are hand-chosen stand-ins (narrower or broader terms).
- **Database bias**: IMPPAT and ChEMBL favour well-studied plants and promiscuous, well-assayed genes; OT favours
  well-studied diseases. "No path" often means "no data", not "no mechanism".
- **Interaction ≠ efficacy**: a reported compound–gene interaction (any potency, often in vitro) is not a therapeutic
  effect at the dose, route and preparation of the formula; OT associations are not causal direction.
- **Part and processing**: only 34% of best paths are part-matched; decoction, fermentation, oil extraction, bhasma and
  ghṛta processing change the compound profile and are ignored.
- **Identity**: confirmed tier ≈ 0.96 precision in the hand-check; candidate tier ≈ 0.77 (sensitivity run only).
  Extraction errors: 80% of TREATS edges are model output (expected precision 0.78); the gold-only run agrees.
- **Null model scope**: the permutation tests whether claimed diseases are reached more than other claimed diseases
  by the same formulas. It cannot detect a mechanism shared by every formula (e.g. generic anti-inflammatory action),
  and formula-level power is limited for diseases with few formulas.
- **Anti-infective claims** (kṛmi, fevers of infectious origin, cholera-like visūcikā) act on pathogens, which a human
  gene–disease frame cannot test.
- The held-out test set was not used.
