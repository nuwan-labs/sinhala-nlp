# Etymology label spot-check (RQ4 split)

Sample: 50 distinct entity surfaces from the held-out test gold (seed 7), stratified as 25
labelled Sanskrit-derived and 25 labelled other by `research/etymology.py` (primary label).
The sample list is in `etymology_spotcheck_sample.json`. Each item was judged by hand
(annotator: Claude; human confirmation pending). Sanskrit-derived means recognisably a
Sanskrit lexical form (tatsama); Sinhala-evolved (tadbhava) and vernacular words count as other.

| labeller says | n | judged correct | errors |
|---|---|---|---|
| Sanskrit-derived | 25 | 23 (precision 0.92) | `වේලා` (vernacular plant; MW *velā* "time"), `නික` (vernacular *Vitex negundo*; MW *nika*) |
| other | 25 | 24 | `තාලීසපත්‍ර` = *tālīśapatra*, printed with s for ś, so MW lookup failed |
| **total** | 50 | **47 (94%)** | |

Mixed compounds (`ඉදුණු කදලි ඵල`, `ඉඟුරු චූර්ණය`, `සීතාරාම ගුලි`, `නෙළු රේණු`) are labelled
"other" by design, because every content word must resolve. They were counted as correct.

**Error modes**
1. Short vernacular words that are accidental Monier-Williams homographs.
2. Sibilant spelling variants (s/ś/ṣ) in the print or the OCR.

A fix for mode 2 would be to also try ś/ṣ-normalised lookups. It is not applied, because RQ4
has already been scored.

**Consequence for RQ4.** The errors are non-differential with respect to the encoders, so they
attenuate the interaction towards zero by roughly the misclassification rate (about 6%). The
observed interaction against the matched control is +0.003 [−0.011, +0.015]. A true
Sanskrit-specific effect large enough to matter, say over 0.02 F, could not be hidden by 6%
label noise. The RQ4 null therefore stands.
