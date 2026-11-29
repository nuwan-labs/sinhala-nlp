# Hand-check: indication concepts linked to ICD-11 TM2 through the TM2 Ayurveda index

Method (indication_norm.tm2_index): every cached ICD-11 TM2 leaf (648, excluding
"other specified"/"unspecified") lists its Ayurvedic Sanskrit name as an `(a)` index
term (e.g. SK52 Tremor disorder: `(a) kampaḥ`). A canonical indication concept is
linked when its IAST transliteration equals such a term (case ending -ḥ/-m and
hyphens removed). The leaf's own label is preferred over inclusion terms.

All 88 new concept→code links were checked by annotator A (Claude), with the same
caveat as the gold sets: pending human verification.

* correct: 85 / 88 (96.6%)
* rejected and blocked (`TM2_BLOCK`):
  * කපාල `kapāla` → SN49 Integumentary disorder (inclusion): bare 'skull/scalp'.
  * ස්රාව `srāva` → SK6D Lacrimation: 'discharge' in general.
  * වාත වෘද්ධි `vāta vṛddhi` → SR12 Aggravation of vata pattern: in Sinhala usage a
    vāta-type scrotal swelling (cf. වෘද්ධි → SN01 Hydrocele), not the TM2 pattern.
* accepted but worth a specialist's look (TM2's own grouping, not ours):
  උපදංශ `upadaṃśa` → SN30 Gonorrhoea (classically closer to syphilis / chancre);
  වාතරක්ත `vātarakta` → SP10 Polyarthritis (classically gout);
  ශූල `śūla` → SM33 Abdominal pain (śūla is colic/pain in general);
  පිඩකා `piḍakā` → SN92 Carbuncle.

The full list with codes is printed by `python -m research.indication_norm` and
stored in `indication_map.json` (`icd`, `via` = "TM2 index term").
