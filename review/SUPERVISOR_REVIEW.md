# Independent supervisor / examiner review: RQ1–RQ4

*Project:* Sublanguage Structure, Segmentation, and Extraction in Low-Resource Sinhala Ayurvedic Formula Text (MCS 3306, index 24440612)
*Reviewed:* proposal (July 2026), `research/FINDINGS.md`, `report/Interim_Report_24440612.pdf` / `report/build_report.js`, the `research/*.py` code and the committed outputs, as of commit `007133e` (30 Nov 2026)
*Reviewer's own checks:* the scripts in `review/` (CPU only, read-only with respect to `research/`). Their outputs are in `review/out/`.

---

## 1. Executive verdict

This is an unusually well-engineered MSc project. It has a real corpus, four questions that share one harness, decision rules written down in advance, a held-out test set that was annotated after the dev set had been used up, paired bootstraps over formulas rather than tokens, seed replication, and honest negative results. RQ1 and RQ4 in particular are carefully designed. The architecture-matched control in RQ4 is the best single design decision in the project. The engineering, in particular the reproducible modules and the runs committed to git, would pass at a much higher level.

My stress tests nevertheless show that **two of the four headline conclusions are stated more strongly than the evidence supports**, and that one of them rests on a cell definition that does not do what the text says it does. The most serious problems, in order:

1. **RQ3 (critical). The "tie in the extraction cell" comes from mixing field positions.** `rq3.py:11-13` claims that every out-of-list gold entity sits in its home field, so the contrast is "already position-matched". On the test gold this is false. 103 of 586 out-of-list ING (18%) lie outside the constituents field, against 8 of 152 IND. In the extraction cell, 59 of 209 unseen ING are "away", and there the model's ING F is 0.32. If the comparison is restricted to home-field entities, as the RQ text requires ("once … field position [is] controlled"), the contrast is **ΔF = −0.139 [−0.254, −0.026]**. The CI excludes zero and indications are harder (`review/st3c_home_field.py`). The hypothesis that the open class is harder is still rejected, more firmly than before. But "the classes are tied once retention is separated from extraction" (abstract, §5.3) is not a finding. It is an artefact of where entities sit.
2. **RQ2 (critical for the interpretation, not for the decision). The pre-registered primary test is mathematically degenerate.** In the primary subset (BPE + wiki, 6 sizes), the ranks of Rényi efficiency, units per word and log vocabulary are perfectly collinear. Rank residuals are about 1e-15, so the reported partial ρ = 0.57 [−0.75, 1.00] is floating-point noise. A trivial reordering gives −0.007 (`review/st2_rq2_robustness.py`). In the pooled 22-configuration analysis, the covariates explain **99.4%** of Rényi's rank variance, and the smallest partial correlation detectable at 80% power is |r| ≈ 0.59. Rejecting the measure (and so defaulting to akshara) is still the right decision under the rule. But "Rényi efficiency carries no information beyond length and vocabulary" overclaims. The correct statement is that in a vocabulary-size sweep Rényi has almost no variation independent of granularity, so the design cannot test the question. The all-27 analysis shows the opposite tendency (partial ρ = 0.55, permutation p = 0.005), driven entirely by the byte configuration. This is the point an examiner is most likely to find.
3. **Annotation validity (critical, already acknowledged).** The training labels and the gold come from the same conception. The distant-label span rules (`ner_data.py` `IND_LEAD_DROP`/`IND_TRAIL_DROP`, `FORM_NOUNS`) encode the same guideline conventions that the single-pass LLM annotator applied. "Blind" means blind to the specific labels, not independent of the labelling theory. The IND numbers depend most on boundaries. Under overlap matching the extraction-cell Δ becomes +0.042, and IND unseen F rises from 0.649 to 0.830. If a human revised 10–20% of IND boundaries, the simulated shift in the RQ3 Δ is −0.04 to −0.15, which is the same order as the CI (`review/st5_annotation_audit.py`). Distant-label F against gold is also lower on test than on dev for IND (0.841 vs 0.896). The dev-informed repairs fit the dev set by about 5 points, which justifies the test split but should be reported.
4. **RQ4 (major, about claims). The design is excellent, but two claims overreach.**
   - (a) "rules out any Sanskrit-specific benefit larger than about 1.5 F points" holds only for the pooled estimate, which seen entities dominate. On **unseen** entities, where transfer would matter, I = +0.014 [−0.022, +0.046]. Within **IND**, I = +0.030 [−0.006, +0.067] (`review/st4_rq4_etymology.py`).
   - (b) "the design as originally proposed would have reported a false positive" is false under the proposal's own rule. That rule requires the gain to be *confined* to Sanskrit-derived terms. Against SinBERT@Sinhala the non-Sanskrit gain is +0.063 [+0.042, +0.083], so `transfer_present = False` (`out/proto_rq4.json`). The literal proposed design (SinBERT@IAST) gives an interval including zero.
5. **Reporting overclaims and small errors (major in aggregate).**
   - "Equally hard to extract": an interval of ±0.11 cannot establish equality. The minimum detectable difference is about 0.16.
   - The order-paper control is 55% duplicate lines (85% of 8-grams repeat), so "the register sits between general Sinhala and boilerplate" rests on a degenerate corpus.
   - The dictionary baseline's IND path has a punctuation bug: in-list IND dictionary F is 0.141, and 0.878 once fixed. The headline gain on out-of-list entities is unaffected (+0.32 → +0.315).
   - `FINDINGS.md:313-314` contains an unrendered f-string.

**Is each conclusion defensible as stated?**

| RQ | as stated | verdict |
|---|---|---|
| RQ1 | restricted lexically (word, stem), constructionally and semantically; not in akshara-level P | **Defensible and robust.** It survives every normalisation, OCR, field-composition and near-topic baseline test I ran (§2). The administrative-control sentence needs removing or caveating. The conceptual framing needs one more paragraph (§2.2). |
| RQ2 | measure rejected; "carries no information beyond granularity" | **The decision is defensible; the interpretation is not.** Reframe it as non-identifiability or low power (§3). |
| RQ3 | hypothesis not supported; classes tied in the extraction cell; gap from retention | **"Not supported" is defensible and strengthened. "Tied" and "the gap comes from retention" are not.** With position controlled, IND is harder. The out-of-list "retention gap" is a frequency-composition effect (§4). |
| RQ4 | no Sanskrit-specific transfer vs matched control | **Defensible for the pooled effect at about ±1.5 F; too strong for unseen/IND (about ±5–7 F).** The "false positive" sentence must go (§5). |

---

## 2. RQ1: is the register a sublanguage?

### 2.1 Strengths
- Interpolating down rather than extrapolating up, two interval families (parametric LNRE and document subsampling), and the strictest-baseline-governs rule. This follows Baayen (2001) and Evert & Baroni (2007) properly.
- Reporting by measure and by unit, and the honest akshara-P exception, are exactly what the proposal promised.
- The constructional and semantic measures use matched counts and a layout-preserving null. Those are good controls.
- The near-topic Health baseline (`rq1_commons.py`) was a good addition.

### 2.2 Problems

**Major**
- **The order-paper control is degenerate.** `data/baselines/gov_sinhala.txt` has 1,133 lines but only 512 unique ones, and 85.2% of its 8-grams are repeated (register: 2.7%). Its P = 0.005 at N = 17k reflects duplication, not register restriction. Either deduplicate it and re-run, or drop the claim that "the formula register sits between general Sinhala and boilerplate text" (`FINDINGS.md`, report §5.1). (`review/out/st1_rq1.json → order_paper_duplication`)
- **The comparison is not functionally matched, and this conceptual weakness should be addressed in prose.** Any catalogue of templated entries, such as recipes, product sheets or legal schedules, will show lower V and P than encyclopaedia or news text, so restriction against general Sinhala is close to guaranteed. The interesting claim is *restriction beyond what a structured, single-topic, procedural catalogue implies*. My near-topic remedy baseline (below) goes a long way towards this, and the student should adopt something like it. Also admit that a sublanguage in Grishman & Kittredge's sense is about *selectional / co-occurrence* restrictions (sublanguage grammar), not only vocabulary closure. The JSD test touches this; the vocabulary tests do not.
- **Verdict measures are not independent.** V, P and β are all functions of the same frequency spectrum, and β is fitted to the interpolated V(n) curve. "Restricted on V, P and β" is one result reported three times, not three results. Say so.

**Minor**
- Constructional bootstraps resample clauses and sentences, not formulas. Clauses within a formula are dependent (for consistency with §3.6, resample formulas). The effect sizes (39% vs 6–10%) are far beyond any change this would make.
- The `is_nonfinite` heuristic (`rq1.py:228`) was curated on register, Wikipedia and news `-ā` tokens. Its precision probably differs between sources. Hand-check about 50 baseline "non-finite verbs" and report precision.
- The JSD "topic-split" null mixes random Wikipedia articles, which is closer to sampling noise than to "ordinary topical variation". A stronger null would be two fields of the same template in another domain. This is not critical, because the layout null already carries the argument.
- ZM α is compared by point estimate only. The report table marks it "restricted"; mark it "point estimate only".
- The OCR-clean subset (151 formulas, N = 6,101) is selected on rarity and is not evidence, as the student says. Prefer the symmetric filter below.

### 2.3 Stress tests run (`review/st1_rq1_sensitivity.py`, `review/st1b_rq1_constructions_neartopic.py`)

Word-level P = V1/N at N/2, document-subsampling 95% interval, every variant applied identically to register and baselines:

| variant | register P | most similar baseline (P) | restricted vs all 5 baselines? |
|---|---|---|---|
| as in rq1.py | 0.106–0.114 | Ayurveda-web 0.176–0.184 | yes |
| ZWJ/ZWNJ removed | 0.107–0.114 | Ayurveda-web 0.174–0.183 | yes |
| ZWJ removed + ණ→න, ළ→ල folded | 0.105–0.111 | Ayurveda-web 0.172–0.180 | yes |
| malformed (OCR-signature) tokens dropped everywhere | 0.108–0.114 | Ayurveda-web 0.173–0.184 | yes |
| register prose fields only (no constituent lists) | 0.135–0.145 | Ayurveda-web 0.205–0.223 | yes |
| register with quantity/unit words removed | 0.121–0.130 | Ayurveda-web 0.184–0.195 | yes |

The baselines are Wikipedia, news, **Ayurveda-web** (1,882 Health-register web sentences naming at least 2 reference-list ingredients, 45.8k tokens; selecting by the register's own lexicon makes this baseline conservative), and commons Government & Legal and Agriculture. V gives the same verdicts in every row.

- **Symmetric OCR-style filter.** Each corpus is sampled to N, and types that are hapax in that sample and absent from the sinhala-commons web vocabulary are dropped. The register loses 41% of its types (Wikipedia 25%, news 17%). Even so, the register's P at n = 20k is 0.057–0.062, against 0.140–0.148 for Ayurveda-web and 0.151–0.171 for Wikipedia. The register's much larger rare-type share is itself evidence of OCR noise in the register, which supports the "conservative" argument.
- **Akshara P.** Against news it stays not restricted (register 0.0030–0.0036, news 0.0033–0.0041), and ZWJ removal does not change this. The register is barely below Ayurveda-web (0.0036–0.0043) and Gov-Legal. The akshara exception is real and robust.
- **Constructions against near-topic remedy text** (Ayurveda-web, matched count). Top-10 two-word closers cover 38.6% of register indication clauses, against 5.7–7.1% of Ayurveda-web sentences. Sentences with at least 3 non-finite verbs: 37.6% vs 10.9–15.0%. Top-20 process verbs cover 91.9% vs 56.5–62.6%. All remain restricted.

**Conclusion.** The RQ1 lexical and constructional verdicts are robust to everything I could throw at them on a CPU. This is the strongest RQ. The only change needed is to the order-paper sentence and to the framing.

### 2.4 Fixes
1. Replace or deduplicate the order-paper control. Add a near-topic remedy baseline, either mine or a curated one, to the main table.
2. Add one paragraph on why restriction is not trivially implied by templated structure. Cite the prose-only result: still restricted with constituent lists removed.
3. Mark α as "point comparison only". State that V, P and β share one spectrum.

---

## 3. RQ2: does an intrinsic measure predict extraction?

### 3.1 Strengths
- 27 segmentations × 3 seeds, seed variance reported (ANOVA, ICC 0.48), an honest regret analysis (oracle is +0.009 over akshara, about 1.4 seed SD), and a sensitivity check at epochs 20 and 40. This is more careful than most published tokenizer comparisons.
- The decision rule was applied as written, and the default (akshara) was adopted.

### 3.2 Problems

**Critical**
- **The primary analysis cannot be computed.** Within one family over a vocabulary sweep, vocabulary size determines both units per word and Rényi efficiency monotonically. For BPE + wiki the six configurations give rank vectors for Rényi, units/word and log V that are identical or exact reversals. The rank residual of Rényi on the covariates is about 1e-15 (`R²_ranks = 1.000`). `rq2.partial_spearman` checks `np.std(rx) == 0` (`rq2.py:52`) but not near-zero, so it returns a number from numerical noise: 0.57 in the report, −0.007 in my re-run. The 6-point bootstrap with 2 covariates has no degrees of freedom either way. The pre-registered rule therefore could only ever reject. The student should say this openly: the question as worded in the proposal ("at a fixed configuration, across vocabulary sizes, controlling sequence length") **is not identifiable**.
- **Pooled (n = 22): the covariates explain 99.4% of Rényi's rank variance.** The partial correlation (−0.03) is computed on 0.6% of the predictor's variation. The minimum detectable |partial r| at 80% power is about 0.59. The hierarchical bootstrap over configurations and seeds gives [−0.46, 0.35]. **Absence of evidence, not evidence of absence.**

**Major**
- **The all-27 analysis points the other way, and the report passes over it.** Partial ρ = 0.55, classical p = 0.004, Freedman–Lane permutation p = 0.005. The bootstrap interval is wide ([−0.40, 0.84]) only because resampling duplicates or drops the byte configuration. Leave-byte-out gives 0.04. The honest summary is: "the only partial association is driven by one extreme configuration (byte, 10.3 units per word)."
- **"Agrees with Cognetta et al. (2024)."** Cognetta et al. built adversarial counterexamples. The project shows something different: in a natural sweep, Rényi is redundant with granularity. These are compatible but not the same claim. Wegmann et al. (2025) and Goldman et al. (2024) are closer comparisons (§7).
- **Shannon efficiency** (`shannon_eff` is already computed) gives pooled partial ρ = 0.25 and all-27 ρ = 0.58. Report it, or explain why only α = 2.5 was tested. Zouhar et al. tuned α on MT.
- **Output granularity is fixed at word level.** The tagger predicts one label per word from the word's first unit, so segmentation changes only the input encoding. That explains why effects are small (between-config SD ≈ seed SD). Say so; it limits how far the result generalises to subword-level prediction.

**Minor**
- The outcome reliability (mean of 3 seeds, ICC 0.48) is 0.73, so correlations are attenuated by about 0.86. That is small next to the identifiability problem.
- `out/runs/proto_rq2/` (per-run predictions) is **not committed**, unlike RQ3 and RQ4. RQ2 cannot be re-scored from git (for example after gold revision). Commit it, or state that it is on Drive.
- The SentencePiece tokenizers are trained on all 701 formulas, including dev and test text. That is transductive and unsupervised: harmless, but disclose it.

### 3.3 Stress tests (`review/st2_rq2_robustness.py`)

| subset | n | partial ρ (Rényi given u/w, log V) | R² of Rényi ranks on covariates | classical / permutation p | LOO range | min detectable \|r\| (80%) |
|---|---|---|---|---|---|---|
| primary BPE+wiki | 6 | undefined (noise: −0.007 here, 0.57 reported) | **1.000** | — | — | 0.99 |
| pooled subword | 22 | −0.03 | 0.994 | 0.90 / 0.89 | [−0.24, 0.15] | 0.59 |
| all 27 | 27 | **0.55** | 0.81 | **0.004 / 0.005** | [0.04, 0.60]: byte-driven | 0.54 |
| all minus byte | 26 | 0.04 | 0.991 | 0.84 / 0.84 | [−0.16, 0.15] | 0.55 |

The epoch sensitivity of the pooled partial is 0.04 / −0.03 / −0.12 at epochs 20/30/40. A quadratic in log(units/word) explains 36% (pooled) to 68% (all 27) of the variance in F, and Rényi has ρ ≈ 0 with its residuals. **The inverted U in granularity is the substantive RQ2 finding; Rényi adds nothing measurable beyond it.**

### 3.4 Fixes
1. **Before the interim defence:** rewrite the RQ2 answer as: "In a vocabulary-size sweep, Rényi efficiency is almost a deterministic function of granularity (R² = 0.99), so its independent predictive value cannot be estimated; the pre-registered primary test is degenerate (perfect collinearity). The decision rule therefore defaults to akshara. Extraction quality follows an inverted U in granularity." Remove "carries no information".
2. **Before the final dissertation (cheap, CPU or one T4 hour):** add a design that varies Rényi *independently* of vocabulary size. Following Goldman et al. (2024), vary tokenizer training data at fixed vocabulary (register only, register + 10% / 100% Wikipedia, Wikipedia only). Alternatively, use Cognetta-style BPE variants at a fixed size. Even 6–8 configurations at fixed V would make the partial test meaningful.
3. Guard `partial_spearman` against near-singular residuals (for example, return NaN if `R² > 0.999`).

---

## 4. RQ3: is the open class harder to extract?

### 4.1 Strengths
- The retention/extraction partition (Augenstein et al., 2017; Taillé et al., 2020) is the right idea, and the dev/test protocol is clean: the test was sampled after dev was used up, and the runs are committed.
- The paired bootstrap over formulas with seeds pooled is correct for the estimand (the 5-seed average model).
- The diagnosis of the distant-label failure (positive–unlabelled collapse in prose) and its repair are a genuine contribution, well documented.

### 4.2 Problems

**Critical**
- **Field position is not controlled in the extraction cell** (see Executive verdict, item 1). `rq3.py:11-13` asserts position matching "by construction". That holds for *distant* entities (away entities are only list matches) but not for *gold* entities. The gold annotator labels unlisted ingredients in preparation and vehicle prose. Test gold has 103 out-of-list ING and 8 out-of-list IND away from home.

  | cell | ING F | IND F | Δ [95% CI] |
  |---|---|---|---|
  | out-of-list, unseen (as reported) | 0.673 | 0.649 | −0.025 [−0.129, +0.084] |
  | **out-of-list, unseen, home field only** | **0.805** | **0.666** | **−0.139 [−0.254, −0.026]** |
  | out-of-list, unseen, away (59 ING / 5 IND) | 0.323 | 0.449 | — |
  | out-of-list, home field only | 0.899 | 0.700 | −0.199 [−0.282, −0.127] |

  Recall alone, which is exact and does not depend on how I assign positions to false positives, tells the same story: home unseen ING R = 0.823 vs IND R = 0.735 (`review/st3c_home_field.py`).

**Major**
- **"Out-of-list" means different things for the two classes.** IND in-list means the normalised form is in the corpus-defined closed set (df ≥ 5 formulas). IND out-of-list is therefore *rare by construction*. ING in-list means an exact surface in an external list, so ING out-of-list includes many frequent ingredients. Among out-of-list test entities, 48% of ING but only 12% of IND occur in 3 or more training formulas (median 7 vs 2). The reported "reversal among out-of-list entities, from retention (0.902 vs 0.742)" is mainly this composition effect. Within the 1–2 training-occurrence stratum, Δ = −0.06 [−0.17, +0.04] (`review/out/st3_rq3.json → out_by_train_freq`). There is also a normalisation asymmetry: IND membership uses `norm_term`, ING uses the exact surface (`evalkit.py:50`). In practice it barely matters (Δ out|unseen −0.023 with symmetric membership).
- **Most of the IND deficit is a span-boundary problem.** With overlap matching: all-cell Δ = −0.022 [−0.056, +0.007] (exact match: −0.094), and extraction cell Δ = +0.042 [−0.044, +0.120]. IND unseen F goes from 0.649 to 0.830. This supports the student's error-analysis plan, but the stated mechanism ("compounds and multi-word descriptions") is not supported by span length. Unseen IND and ING spans have the same mean length (1.74 vs 1.74 tokens; 60% vs 56% multi-word), and the single-token stratum gives Δ ≈ 0 [−0.20, +0.18]. The difficulty lies in *where an indication starts and stops* (modifiers, patient group, case-marked heads, trailing particles). Those are exactly the conventions set by the guidelines and mirrored in the distant span rules (§6).
- **Power.** SE(Δ) in the extraction cell is 0.056. The minimum detectable difference at 80% power is about 0.16. A tie therefore means "no difference larger than about 0.13 can be excluded either way", not "equally hard". Reaching an MDD of 0.05 would need roughly 600 test formulas. Report the MDD.
- **The pre-registered reading "CI includes 0 → attributed to coverage and layout" is not an inference.** A null result cannot be attributed to anything. Also, the proposal's rule is stated on "out-of-list entities". On that cell the CI excludes zero (reversed). Choosing out|unseen as decisive is a defensible reading of "separating retention from extraction", but call it an interpretation and report both.

**Minor**
- **Dictionary baseline bug** (`rq3.py:53-56`). For L = 2 windows such as `", ශ්වාස"`, `norm_term` strips the punctuation and the longest match wins, so the IND span swallows the comma. Dictionary F on in-list IND is 0.141 (fixed: 0.878), and IND all is 0.240 (fixed: 0.638). The headline gain on out-of-list entities hardly changes (IND +0.322 → +0.315). Fix it, and never show the buggy all/in-list numbers (`review/st3b_dictionary_fix.py`).
- "Seen" is exact-surface and type-agnostic (`evalkit.train_surfaces_by_fold`). 12% of exact-unseen out-of-list IND (4% of ING) match a training surface after stem normalisation. The effect on Δ is small (−0.036), but define the cell explicitly in the dissertation.
- Transductive use of test *text*: the closed set (df ≥ 5), the list-exclusion rule and the corpus-negative rule (`ner_data.add_corpus_negatives`) all count over all 701 formulas, test included. No gold labels are involved, but disclose it.
- "Field markers are removed … so type cannot be read off the layout" overstates the control. Quantity words and closing predicates reveal the field locally. Rephrase to "no explicit markers or absolute position".
- The CPU smoke test printed test scores. This is disclosed, and acceptable since nothing was chosen from it. Keep the disclosure.

### 4.3 Fixes
1. **Before the defence:** report the home-field-only extraction cell as the primary RQ3 cell (that is what "field position controlled" means), with Δ = −0.14 [−0.25, −0.03]. Conclusion: "Not supported; if anything the corpus-defined closed class is harder at its open tail, and the difficulty is span delimitation, not class membership." Report the overlap-matched result and the MDD.
2. Define out-of-list symmetrically. For example, use a frequency-based definition for both classes (df ≥ 5 → "core"), or report frequency-stratified Δ.
3. Fix the dictionary baseline. Commit `review/st3c_home_field.py` logic into `rq3.py` as an extra cell.
4. **Before the final dissertation:** the planned error analysis, with boundary errors split by guideline rule.

---

## 5. RQ4: Sanskrit-specific transfer?

### 5.1 Strengths
- **The byt5-base control is ideal.** I verified that ByT5-Sanskrit is ByT5-base (582M) further pretrained for 100k steps on about 6.5B tokens of Sanskrit **in IAST** (Nehrdich et al., 2024, §3). The control is literally the parent checkpoint, given the same IAST input. This isolates Sanskrit pretraining as cleanly as one could. It should be stated in exactly these terms, because it is the strongest answer to "is the control fair?".
- The evidence is an interaction, not a score gap. Both etymology labels are used. Paired seeds and a bootstrap over formulas are used.

### 5.2 Problems

**Major**
- **"Rules out more than about 1.5 F points" applies only to the pooled, seen-dominated estimate.**

  | I (ByT5-Sanskrit − byt5-base), primary label | estimate [95% CI] |
  |---|---|
  | pooled (reported) | +0.003 [−0.011, +0.015] |
  | ING only | +0.001 [−0.012, +0.015] |
  | IND only | **+0.030 [−0.006, +0.067]** |
  | unseen only | +0.014 [−0.022, +0.046] |
  | unseen IND / unseen ING | +0.021 [−0.039, +0.065] / +0.018 [−0.040, +0.077] |

  Transfer, if any, should show on *unseen* Sanskrit-derived terms. There the bound is about ±4–6 F points, not ±1.5. The IND-only point estimate (+3 points) is suggestive and worth one sentence (`review/st4_rq4_etymology.py`).
- **Etymology is confounded with entity type.** 63% of IND but 19% of ING mentions are labelled Sanskrit-derived. A pooled interaction partly measures model × type. Against byt5-base this cancels (both are byte models). But the SinBERT "confound" interaction (+0.10) comes entirely from ING (ING-only +0.11 [+0.06, +0.16]; IND-only +0.02 [−0.09, +0.13]). Report within-type interactions as the primary statistic.
- **"Would have reported a false positive" is wrong** under the project's own complete rule (`rq4.py:18-20`; proposal §8: "with the gain confined to the Sanskrit-derived subset"). The non-Sanskrit gain against SinBERT@Sinhala is +0.063 [+0.042, +0.083], which excludes zero, so `transfer_present = False`. The literal proposed design (SinBERT@IAST) gives I = +0.053 [−0.038, +0.139]. Rephrase as: "an interaction-only reading would have suggested transfer; the full rule, and the matched control, both reject it."
- **The primary control changed after the proposal.** It was SinBERT; it is now byt5-base. This is a well-motivated deviation, but it is a deviation. Label it so in the methods ("added after proposal review, before any run").

**Minor**
- **Label noise cannot manufacture or hide the effect, as claimed.** Random flips of 6/15/30% of surface labels keep pooled I within [−0.010, +0.012]. But the 50-item spot-check gives a 95% CI for accuracy of about [0.84, 0.98] (Wilson). Report it; "94%" alone implies false precision.
- **Check which checkpoint `buddhist-nlp/byt5-sanskrit` is**: the pretrained LM, or the multitask-fine-tuned analyser? If the latter, it has been tuned on Sanskrit segmentation, lemmatisation and so on, which changes what "Sanskrit pretraining" means.
- **ISO 15919 Sinhala characters** (æ, ǣ, prenasalised stops) and Sinhala-specific spellings of Sanskrit loans (for example ජ්වර vs jvara, and the epenthetic or final vowels) are out of distribution for an IAST-Sanskrit model. One paragraph on the "bridge quality" is needed, ideally with the share of Sanskrit-derived test terms whose IAST form exactly matches an MW headword.
- RQ4 encoders are trained for 10 epochs, the BiLSTM for 30. That is fine, but say the budgets were not tuned per model.

### 5.3 Fixes
1. **Before the defence:** replace the "±1.5 F" sentence with the pooled / unseen / within-type table above. Delete the "false positive" sentence.
2. **Before the final dissertation:** within-type interactions as primary; Wilson interval on the spot-check; a human check of 100 etymology labels stratified by type; verify the checkpoint identity.

---

## 6. Cross-cutting issues

### 6.1 Annotation validity (the main threat)

Both gold sets were produced in a single pass by an LLM (Claude), the same system that wrote the guidelines and the distant-label rules. The report's wording, "an LLM-assisted workflow … checked by a guideline-consistency script" (`build_report.js:354`), understates this. Say plainly: "annotated by an LLM (Claude) in one pass; not yet verified by a human". Examiners will react far worse to discovering this than to being told.

My audit (`review/st5_annotation_audit.py`):
- **Guideline-compliance QA** (`annotation_qa.py`): dev has 2 IND spans keeping a degree word (`තද හිසරදයට`); test has none. Dev has 11 and test 29 entities inside the *name* field (for example F0317), which probably reflects parse errors placing constituents in the name field. Look at those.
- **Self-consistency:** 17 (dev) and 11 (test) frequent surfaces are sometimes entity and sometimes O. These are mostly part and form nouns (`චූර්ණය`, `පොතු`, `යුෂ`, `මුල්`) and the head `රෝග`, which is the boundary convention again. 11 of 283 shared entity surfaces get a different majority decision across dev and test (`ව්‍රණ`, `ලෞහ`, `වෘද්ධි` IND in dev vs ING in test).
- **Gold–distant coupling:** distant-label F against gold, home field: ING 0.927 (dev) / 0.935 (test); IND 0.896 (dev) / **0.841** (test). The higher agreement on dev is the expected fingerprint of dev-informed repairs.
- **Sensitivity to human revision** (random one-token boundary moves on a share of gold spans, 15 replicates each):

  | revision | Δ out\|unseen, range | IND F (all), mean |
  |---|---|---|
  | none | −0.025 | 0.792 |
  | 10% of all spans | −0.069 … +0.011 | 0.759 |
  | 10% of IND spans | −0.097 … −0.036 | 0.757 |
  | 20% of IND spans | −0.173 … −0.074 | 0.720 |

  Random moves can only hurt agreement with the model. A human who systematically disagrees with the guideline conventions would move numbers further, and in a correlated way, because the model learned those conventions from the distant rules. **A plausible human revision rate could move the RQ3 Δ by as much as its CI half-width.**
- **LLM extractor against LLM gold.** `out/llm_baseline.json` (dev, 76 formulas) has Qwen3.5-9B few-shot at micro-F 0.873, with IND F 0.901, above both trained models (0.831). This is not in FINDINGS or the interim report. It matters in two ways. It weakens the RQ3 story that indication tails are intrinsically hard. And because the gold is also LLM-made, the agreement may partly reflect shared LLM conventions. Human verification is the only way to separate the two.
- **Action:** a domain expert verifies the test gold (at least all IND spans and a 20% sample of ING) and, independently, annotates 15–20 dev formulas **from scratch, not pre-filled**. Report raw agreement, Gwet's AC1 and entity-level F. Re-score everything; the code already supports this. Note that `sample_A/B.tsv` are pre-filled with distant labels (`annotation.export`). A second annotator working from them would be anchored, so export a blank copy.

### 6.2 Statistics
- **Multiplicity.** RQ1 uses an intersection rule, which is conservative and good. RQ3 and RQ4 report several cells and labels. State which is primary in advance (see fixes) and treat the rest as descriptive.
- **Use equivalence language properly.** Where the claim is "no effect", give the bound (MDD or the CI extreme), not "equal" or "no information".
- **Bootstrap over designed configurations** (RQ2) is not sampling from a population. Permutation tests are the right tool, and my Freedman–Lane permutation p-values are in `review/out/st2_rq2.json`.
- **Seeds.** Pooling seeds in the bootstrap estimates the seed-averaged model; seed variance is not in the CI. Report per-seed spread, as RQ3 already does, for RQ4 too.

### 6.3 Reproducibility
- Very good overall: one command per module, committed runs for RQ3 and RQ4, and fixed seeds.
- Gaps:
  - `proto_rq2` runs are not committed.
  - The RQ1 commons baselines need a 1.7 GB download, not scripted in the README Run block.
  - `FINDINGS.md:313-314` has an unrendered template (`{s['nodes']['Ingredient']}…`).
  - The README status table still says the knowledge graph is "not yet rebuilt".
- The entire pipeline, from corpus to test-set runs, is dated 29 Nov 2026 in git. "Pre-registered" is true of the proposal's rules (July 2026). Cell definitions, epochs and the byt5-base control were fixed in the same working session as the runs. Use "specified before the reported runs" for those, and reserve "pre-registered" for what the proposal contains.

### 6.4 Writing and claims in the interim report

| location | current | suggested |
|---|---|---|
| Abstract | "Rényi efficiency carries no information … once sequence length and vocabulary size are held constant" | "In a vocabulary sweep Rényi efficiency is almost fully determined by granularity, so it offers no independent basis for selection; the pre-registered test defaults to akṣara." |
| Abstract, §5.3 | "Ingredients and indications are equally hard … the apparent class gap comes from retention" | "The open class is not harder; with field position controlled, indications are harder (Δ = −0.14 [−0.25, −0.03]), mostly at span boundaries." |
| §5.4 | "rules out … larger than about 1.5 F points" | Give pooled, unseen and within-type bounds. |
| §5.4 | "would have reported a false positive" | Delete, or "an interaction-only reading would have suggested transfer". |
| §5.1 | administrative control "more restricted" | Remove, or deduplicate the corpus first. |
| §5.5 | "LLM-assisted workflow" | "annotated in a single pass by an LLM (Claude); human verification pending". |
| §3.4 | "entity type cannot be read off the layout" | "no explicit field markers or absolute position". |
| Table 2, RQ3 rule | out-of-list unseen | Note that the proposal stated "out-of-list" and that you chose the unseen sub-cell. |

---

## 7. Literature gaps (all verified; full references below)

| work | bears on | effect on the project |
|---|---|---|
| **Goldman et al. (2024)**, Findings ACL | RQ2 | **Should be cited and used.** They vary tokenizer *training data* to vary compression independently of model; correlation found. Gives the design fix for RQ2's identifiability problem. |
| **Schmidt et al. (2024)**, EMNLP | RQ2 | Should be cited. Compression and fewer tokens do not reliably predict downstream quality; pre-tokenization matters more. Strengthens the framing that intrinsic measures are weak predictors. |
| **Lotz et al. (2025)**, ACL | RQ2 | Should be cited. Intrinsic-metric evaluation across model scales, beyond compression. |
| **Wegmann, Nguyen & Jurgens (2025)**, Findings ACL | RQ2 | Already cited as "Wegmann et al. (2025)". Their finding is that Rényi correlates only weakly with BERT downstream performance, which directly supports the RQ2 negative. Cite the exact claim. |
| **Velayuthan & Sarveswaran (2025)**, COLING | RQ2 | Already cited. Add the full reference. They also find pre-tokenization matters more than the algorithm, which supports the observation that segmentation effects are small when output is word-level. |
| **Fu et al. (2020)**, AAAI | RQ3 | Should be cited alongside Taillé et al. for seen/unseen NER generalisation. (Check the Taillé reference: Taillé, Guigue & Gallinari, ECIR 2020, *Contextualized embeddings in NER: an empirical study on generalization*; my search did not surface it, so verify the year and venue.) |
| **Ranathunga et al. (2025)**, *Natural Language Processing Journal* | RQ3 | Update the citation: the arXiv 2412.02056 corpus is now journal-published. General-domain Sinhala NER baselines. |
| **HansardNER** (NeurIPS 2026, Datasets & Benchmarks listing) | annotation | A Sinhala NER corpus with **LLM-generated silver labels**, whose authors explicitly caution that scores measure agreement with silver, not gold. A close precedent for the project's annotation risk. Cite it and frame the same caveat. (I could not verify the author list; obtain it before citing.) |
| **SinLlama** (arXiv:2508.09115, 2025) | RQ3/RQ4 | Llama-3-8B extended for Sinhala. Its existence means an examiner will ask "why not an LLM extractor?" Either add a few-shot LLM baseline (the repo has `llm_baseline.py`) or justify its absence. (Verify the author list.) |
| **Terdalkar et al. (2023)**, WSC | KG/RQ3 | Should be cited. A knowledge graph from a semi-structured *Ayurvedic Sanskrit* text (Bhāvaprakāśa), manually annotated. The closest prior Ayurvedic structuring work. It does not threaten the Sinhala novelty claims but qualifies "no prior work on Ayurvedic text". |
| **Moosa et al. (2023)**, Findings EACL; **Xhelili, Liu & Schütze (2024)**, Findings EMNLP | RQ4 | Should be cited. Transliteration to a common script aids transfer for Indic and other script-diverse languages. Supports the script-bridging premise, and its failure for SinBERT@IAST is consistent with transliteration helping only when the model was *pretrained* on the transliterated form. |
| **Nehrdich et al. (2024)** | RQ4 | Already cited. Add the verified details: continued pretraining of ByT5-base, IAST, about 6.5B tokens, 100k steps. These make the control argument. |
| **Gilardi et al. (2023)**, PNAS; **Tan et al. (2024)**, EMNLP; **Bavaresco et al. (2025)**, ACL | annotation | Must be cited in the threats-to-validity section. LLM annotation can rival crowd workers on classification (Gilardi), but reliability varies by task and expertise and must be validated against humans (Bavaresco; Tan's survey). This is the literature the examiner will have in mind. |

No paper I found threatens the core novelty, namely the first sublanguage characterisation of a Sinhala register and the first Sinhala medical extraction. The RQ2 novelty claim ("first test in a low-resource abugida") should be softened to "first test on an extraction outcome in Sinhala", because Velayuthan & Sarveswaran and Wegmann et al. already touch intrinsic and extrinsic questions near this space.

### References (verified)
- Bavaresco, A. et al. (2025) 'LLMs instead of human judges? A large scale empirical study across 20 NLP evaluation tasks', *Proc. 63rd ACL (Vol. 2: Short Papers)*, pp. 238–255.
- Fu, J., Liu, P., Zhang, Q. and Huang, X. (2020) 'Rethinking generalization of neural models: a named entity recognition case study', *Proc. AAAI-20*.
- Gilardi, F., Alizadeh, M. and Kubli, M. (2023) 'ChatGPT outperforms crowd workers for text-annotation tasks', *PNAS*, 120(30), e2305016120.
- Goldman, O., Caciularu, A., Eyal, M., Cao, K., Szpektor, I. and Tsarfaty, R. (2024) 'Unpacking tokenization: evaluating text compression and its correlation with model performance', *Findings of ACL 2024*, pp. 2274–2286.
- Lotz, J.F., Lopes, A.V., Peitz, S., Setiawan, H. and Emili, L. (2025) 'Beyond text compression: evaluating tokenizers across scales', *Proc. 63rd ACL (Vol. 1)*, pp. 32155–32173.
- Moosa, I.M., Akhter, M.E. and Habib, A.B. (2023) 'Does transliteration help multilingual language modeling?', *Findings of EACL 2023*, pp. 670–685.
- Nehrdich, S., Hellwig, O. and Keutzer, K. (2024) 'One model is all you need: ByT5-Sanskrit, a unified model for Sanskrit NLP tasks', *Findings of EMNLP 2024*.
- Ranathunga, S. et al. (2025) 'A multi-way parallel named entity annotated corpus for English, Tamil and Sinhala', *Natural Language Processing Journal* (arXiv:2412.02056).
- Schmidt, C.W. et al. (2024) 'Tokenization is more than compression', *Proc. EMNLP 2024*, pp. 678–702.
- Tan, Z. et al. (2024) 'Large language models for data annotation and synthesis: a survey', *Proc. EMNLP 2024*, pp. 930–957.
- Terdalkar, H., Bhattacharya, A., Dubey, M., Ramamurthy, S. and Singh, B.N. (2023) 'Semantic annotation and querying framework based on semi-structured Ayurvedic text', *Proc. 18th World Sanskrit Conference (CSDH)*, pp. 155–173.
- Velayuthan, M. and Sarveswaran, K. (2025) 'Egalitarian language representation in language models: it all begins with tokenizers', *Proc. COLING 2025*, pp. 5987–5996.
- Wegmann, A., Nguyen, D. and Jurgens, D. (2025) 'Tokenization is sensitive to language variation', *Findings of ACL 2025*, pp. 10958–10983.
- Xhelili, O., Liu, Y. and Schütze, H. (2024) 'Breaking the script barrier in multilingual pre-trained language models with transliteration-based post-training alignment', *Findings of EMNLP 2024*, pp. 11283–11296.

---

## 8. Likely examiner questions, with suggested answers

1. **"Your gold standard was produced by an LLM. Why should we believe any F score?"**
   Concede it directly. Show the guideline QA, the cross-set consistency figures and the perturbation table (§6.1). Present the human verification plan with dates, and say which conclusions are robust to it (RQ1 does not depend on gold; RQ4's matched-control null is a within-gold contrast) and which are not (RQ3 magnitudes).
2. **"Your RQ2 primary test has six points and two covariates. What could it ever have shown?"**
   Nothing. Admit the collinearity (R² = 1.00) and say the rule therefore defaulted to akshara. Present the fixed-vocabulary redesign as future work or a final-dissertation addition.
3. **"The all-27 partial correlation is 0.55 with p = 0.005. Why do you call it negative?"**
   It is driven by one configuration (byte). Leave-byte-out gives 0.04. Within subword families Rényi is 99% determined by granularity.
4. **"Is the tie in RQ3 just low power?"**
   Partly: the MDD is about 0.16. More importantly, once field position is controlled, IND is harder (−0.14 [−0.25, −0.03]). The hypothesis that the open class is harder is rejected either way.
5. **"Out-of-list means 'not in an external list' for ingredients but 'fewer than 5 formulas' for indications. Isn't the comparison rigged?"**
   Yes, asymmetric. Show the frequency-stratified Δ (1–2 occurrences: −0.06 [−0.17, +0.04]) and propose a symmetric definition.
6. **"Is the indication difficulty linguistic or just your boundary conventions?"**
   Overlap matching removes most of it (IND unseen F 0.65 → 0.83). It is a boundary problem, and the boundaries come from your guidelines. That is why human verification of IND spans is the priority.
7. **"Is byt5-base a fair control for ByT5-Sanskrit?"**
   Yes, it is the parent checkpoint: ByT5-Sanskrit is ByT5-base further pretrained on about 6.5B IAST Sanskrit tokens for 100k steps. Same architecture, size, tokenizer and input. Check that the HF checkpoint used is the pretrained LM, not the multitask analyser.
8. **"Your bound on transfer: is ±1.5 F the right number?"**
   Only for the pooled estimate. On unseen terms it is about ±4–5 F, and in IND the point estimate is +3 F. Say that a small transfer to indications cannot be excluded.
9. **"Wasn't the byt5-base control added after you saw the SinBERT result?"**
   Be precise about timing (git history) and call it a deviation from the proposal motivated before the runs.
10. **"Isn't any templated catalogue 'restricted' compared with Wikipedia?"**
    Show the prose-only and Ayurveda-web results. Restriction holds even against web remedy text and with the constituent lists removed. Also explain why the akshara-P exception is informative.
11. **"OCR noise: how do you know it doesn't drive RQ1?"**
    OCR inflates the register's V, so it works against restriction. The symmetric rare-type filter removes 41% of register types (vs 17–25% of baselines) and restriction remains.
12. **"Why not just use an LLM (GPT/Claude/SinLlama) to extract?"**
    The repo already has the number. `out/llm_baseline.json` shows Qwen3.5-9B few-shot (K = 4) on 76 dev formulas at strict micro-F **0.873** (IND **0.901**), against 0.831 for both trained models (cross-fit). An examiner will see two things here.
    - (a) The LLM beats the project's models. That undercuts the RQ3 reading that indication tails are intrinsically hard: an LLM finds IND *easier* than ING.
    - (b) An LLM extractor scoring highest against **LLM-made gold** is exactly the shared-bias pattern to worry about.

    Report it, put it on the test set, and make it a central motivation for the human gold check.
13. **"Your dev set was used to repair the labels. How much did that inflate dev scores?"**
    Distant-label IND F: 0.896 on dev vs 0.841 on test. That is the reason for the separate test set, and all RQ3/RQ4 answers use test.
14. **"What exactly is pre-registered?"**
    List the proposal's rules (July 2026) versus what was fixed later, before the runs (cells, epochs, control). Don't call the latter pre-registered.
15. **"What would change your RQ3 conclusion?"**
    A human gold revision of IND boundaries greater than about 10%, or a symmetric out-of-list definition. Say you will report both.

---

## 9. Prioritised action list

### Before the interim defence (about 1 week, no GPU)
1. **Rewrite the four answer paragraphs and the abstract** using §6.4: RQ2 as non-identifiability, RQ3 with the home-field cell and MDD, RQ4 with unseen/within-type bounds, and delete "false positive".
2. **Add the home-field extraction cell to `rq3.py`** (logic in `review/st3c_home_field.py`) and report it as primary. Add overlap-matched F and frequency strata as secondary.
3. **State the annotation provenance plainly** in the report and slides ("single-pass LLM annotation; human verification scheduled"). Have the §6.1 perturbation table on a backup slide.
4. **Fix the small errors**: the order-paper claim (or deduplicate), the dictionary punctuation bug, `FINDINGS.md:313` template, the README status, and the `partial_spearman` singularity guard.
5. Prepare backup slides with the robustness tables from §2.3, §3.3 and §5.2. They turn the hardest questions into strengths.

### Before the final dissertation
6. **Human verification** of all test IND spans plus 20% of ING, and an **independent from-scratch** second annotation of 15–20 dev formulas (blank export, not pre-filled). Report AC1 and entity F, re-score everything, and report the before/after delta.
7. **An RQ2 redesign that decouples Rényi from vocabulary size**: vary tokenizer training data, or use BPE variants at fixed V; 6–8 extra configurations × 3 seeds on a T4. Add Shannon efficiency and a permutation test.
8. **Symmetric out-of-list definition for RQ3**, plus the planned error analysis split by guideline rule (modifier, patient group, case-marked head, trailing particle).
9. **RQ4:** within-type interactions as primary, a Wilson interval on the etymology spot-check, a human check of 100 labels stratified by type, verification of the checkpoint identity, and a bridge-quality paragraph (IAST forms matching MW headwords).
10. **RQ1:** a function-matched remedy baseline in the main table, a precision check of `is_nonfinite` on baselines, formula-level resampling for constructions, and α marked as a point comparison.
11. **Literature:** add the §7 references. Soften the RQ2 novelty claim. Add the LLM-annotation literature to the threats section.
12. **Commit `out/runs/proto_rq2/`**, script the commons download, and separate "pre-registered (proposal)" from "fixed before runs" in the methods.

---

*Reproducing this review:* from the repository root, run `python review/st1_rq1_sensitivity.py` (about 6 min; needs the sinhala-commons parquet), then `st1b_…`, `st2_…`, `st3_…`, `st3b_…`, `st3c_…`, `st4_…` and `st5_…` (each under 5 min). None writes into `research/`.
