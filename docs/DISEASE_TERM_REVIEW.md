# Review of the disease terms against published sources

Checked on 2026-12-30. The list reviewed is
[`data/lexicons/indication_overrides.json`](../data/lexicons/indication_overrides.json):
the Sinhala words, synonyms and spellings that link an indication text to a
WHO ICD-11 Traditional Medicine (TM2) code when the WHO list does not have
that exact spelling. This is a check against sources, not a review by an
Ayurvedic physician.

## Sources

| Short name | Source |
|---|---|
| WHO ICD-11 | WHO ICD-11, Traditional Medicine Module 2, release 2025-01 (cached in `data/lexicons/icd11_tm2_cache.json`) |
| WHO-ITA | [WHO international standard terminologies on Ayurveda](https://www.who.int/publications/i/item/9789240064935), 2022; the numbers are its term IDs |
| NAMASTE | [National Ayurveda Morbidity Codes](https://namaste.ayush.gov.in/Double_Coding_Ayurveda), Ministry of Ayush, Government of India; the table gives its own code and the TM2 code |
| Charaka Samhita Online | [Rajayakshma Chikitsa](https://www.carakasamhitaonline.com/index.php/Rajayakshma_Chikitsa), [Shosha Nidana](https://www.carakasamhitaonline.com/index.php/Shosha_Nidana); read as search extracts, the site could not be opened directly |
| Monier-Williams | [meha](https://wisdomlib.org/definition/meha) on Wisdom Library; pratiśyā from the project's dictionary cache |
| IJAPR | [Ayurvedic Management of Hanustambha](https://ijapr.in/index.php/ijapr/article/view/1236), case study |
| Pradara reviews | [Concept of asrigdara](https://www.wisdomlib.org/science/journal/world-journal-of-pharmaceutical-research/d/doc1377213.html), review article, and similar; secondary sources |
| Madura | [Madura English–Sinhala Dictionary](https://www.maduraonline.com/), a general dictionary |

## Result

| Evidence | Terms | Meaning |
|---|---:|---|
| official | 31 | WHO or NAMASTE lists the term, or the type of disease it belongs to |
| dictionary | 8 | a Sinhala dictionary confirms the word |
| reference | 6 | a classical text, Monier-Williams or a review article supports it |
| open | 3 | not settled; ask a physician |

**Changed:** galavidradhi (throat abscess) from SP90 to SL0Y, and ඇදුම
(asthma) from śvāsa SL42 to tamakaśvāsa SL40.

All 188 disease terms in the KG were also compared with NAMASTE: 159 have the
same TM2 code there, 11 are listed without a TM2 code, 16 are not listed under
that spelling, and 2 differ (below).

## Questions for a physician

1. **රත්පිත් / රත්පිත** (29 mentions) is read as raktapitta, SL81. No
   published source was found for the Sinhala word. The book does use it that
   way ("ඌර්ධවගත රත්පිත", upward raktapitta).
2. **කුෂ්ඨ** (68) has SN49. NAMASTE gives kuṣṭha as a whole no TM2 code; SN49
   covers several of its subtypes only.
3. **ප්ලීහ** alone (21) is read as spleen disease, SM44, because it stands in
   lists of diseases. The word itself means the spleen.
4. **vātarakta** (48): the WHO lists it under SP10 and SP11. The KG has SP10;
   NAMASTE uses SP11.
5. **dhātugatajvara** (3): SP5Y in the WHO list, SP57 in NAMASTE.
6. **plīhodara** (1): SM32 following WHO-ITA; NAMASTE has it under SM44.

## All reviewed terms

| Term | Sinhala forms | TM2 | Evidence | Source |
|---|---|---|---|---|
| jvara | උණ | SP51 Fever disorder | dictionary | Madura: උණ = fever |
| sannipātajajvara | සන්නිපාත ජ්වර, සන්නිපාත උණ, සන්නිපාතජ්වර | SP5Y Other specified febricity disorders | official | NAMASTE EC-3.8 (SP5Y) |
| dhātugatajvara | ධාතුගත උණ | SP5Y Other specified febricity disorders | official | WHO ICD-11 SP5Y; NAMASTE EC-3.11 gives SP57 instead |
| jvarātīsāra | ජ්වරාතීසාර | SM37 Diarrhoea disorder | official | NAMASTE EB-2.9, a type of atisāra (SM37) |
| kaphajajvara | කඵජ්වර | SP52 Fever disorder with excessive salivation | official | NAMASTE lists it under SP52 |
| cāturthaka | චාතුර්ථක | SP57 Intermittent fever disorder | official | NAMASTE EC-3.10.5 (SP57) |
| abhinyāsa | අභින්‍යාස | SP5Y Other specified febricity disorders | official | NAMASTE EC-3.8.29, a type of sannipātajvara (SP5Y) |
| kāsa | කැස්ස | SL41 Cough disorder | dictionary | Madura: කැස්ස = cough |
| śvāsa | හතිය | SL42 Dyspnoea disorder | dictionary | Madura: හතිය = panting |
| tamakaśvāsa | ඇදුම | SL40 Bronchial asthma disorder | dictionary | Madura: ඇදුම = asthma; NAMASTE EA-4.5 (SL40), bronchial asthma |
| pīnasa | පීනස් | SK95 Rhinitis disorder | dictionary | Madura: පීනස = catarrh, පීනස් රෝගය |
| raktapitta | රත්පිත්, රත්පිත | SL81 Bleeding disorder disorder | open | no published source found for රත්පිත්; the book uses it like raktapitta, e.g. ඌර්ධවගත රත්පිත |
| kṣaya | ක්ෂය | SP5B Consumptive disorder | reference | Charaka Samhita Online, Rajayakshma and Shosha chapters; Madura: ක්ෂය = tuberculosis. Charaka also uses kṣaya for wasting in general |
| yakṣma | යක්ෂ්ම | SP5B Consumptive disorder | reference | Charaka Samhita Online, Rajayakshma chapter |
| kuṣṭha | කුෂ්ඨ | SN49 Integumentary disorder | open | NAMASTE ED-4 gives kuṣṭha as a whole no TM2 code; SN49 covers several subtypes, others have their own codes |
| arśas | අර්ශස්, අර්ශ | SM53 Haemorrhoids disorder | official | NAMASTE EE-3 (SM53) |
| śotha | ශෝථ, ශොථ | SP92 Oedema disorder | official | NAMASTE EK-3 (SP92) |
| meha | මේහ | SM8D Polyuria disorder | reference | Monier-Williams: meha = urinary disease, diabetes; NAMASTE lists the mehas under prameha (SM8D) |
| mūtrakṛcchra | මූත්‍රකෘ, මූත්‍ර කෘ, මුත්‍රකෘ, මුත්‍ර කෘ | SM87 Dysuria disorder | official | NAMASTE EJ-4 (SM87); spelling checked on p. 219 |
| pradara | ප්‍රදර | SM98 Dysfunctional uterine bleeding disorder | reference | review articles give pradara (Charaka) and asṛgdara (Sushruta) as synonyms; the book also has śveta pradara, which is matched first |
| raktapradara | රක්ත ප්‍රදර | SM98 Dysfunctional uterine bleeding disorder | official | NAMASTE EL-4 (SM98) |
| asṛgdara | අසෘග්දර, අසෘද්දර | SM98 Dysfunctional uterine bleeding disorder | official | NAMASTE EL-4 (SM98); spelling checked on p. 353 |
| arocaka | අරුචි | SM71 Anorexia disorder | official | NAMASTE EB-5 (SM71); EC-7 aruci has the same ICD-11 code, anorexia |
| agnimāndya | අග්නිමාද්‍ය, අග්නිමාන්ඩ්‍ය, අග්නිමාන්ද්‍ය | SM3B Indigestion disorder | official | WHO ICD-11 SM3B; spelling checked on pp. 202, 208 |
| ānāha | ආනාහ | SM31 Abdominal distension disorder | official | WHO-ITA 5.36.1 and 5.2.1.53: ānāha / ādhmāna, one term; ādhmāna is SM31 |
| plīharoga | ප්ලීහ | SM44 Splenomegaly disorder | open | NAMASTE ED-12 (SM44) for plīharoga; that ප්ලීහ alone means the disease is read from the lists it stands in |
| plīhodara | ප්ලීහෝදර | SM32 Ascites disorder | official | WHO-ITA 5.43.6, a type of udara (SM32); NAMASTE ED-12 puts it under SM44 instead |
| pāṇḍuroga | පාණ්ඩු | SL80 Anaemia disorder | official | NAMASTE EC-5 (SL80) |
| kṛmi | ක්‍රිමි, උදර ක්‍රිමි, කෘමිරෝග, ක්‍රිමිරෝග | SQ50 Worm infestation disorder | official | WHO-ITA 5.13 and WHO ICD-11 SQ50 |
| tṛṣṇā | පිපාස, පිපාසා | SP63 Polydipsia disorder | official | WHO-ITA 2.1.2.13: tṛṣṇā, pipāsā, one term |
| mūrcchā | මූච්ඡා, මුච්ඡා, මූර්ච්ඡා, මුර්ච්ඡා | SP98 Syncope disorder | official | WHO ICD-11 SP98; spelling checked on p. 195 |
| ākṣepaka | වලිප්පු | SK30 Seizure disorder | dictionary | Madura: වලිප්පුව = convulsion; WHO ICD-11 SK30 lists Tamil Vaḷippu |
| gṛdhrasī | ගෘඩ්රසි | SP41 Sciatica disorder | official | WHO ICD-11 SP41; spelling checked on p. 197 |
| hanugraha | හනුස්තම්භ | SK5Y Other specified head, brain, nerve and movement disorders | reference | WHO-ITA 5.2.1.34 lockjaw, trismus; IJAPR case study: hanustambha = lockjaw |
| śiroroga | ශිරෝරෝග, ගිරෝරෝග | SK00 Cephalalgia disorder | official | NAMASTE F (SK00): śiroroga / śiraḥśūla; spelling checked on p. 401 |
| śiraḥśūla | ශීර්ෂ ශූල, හිසරුජා | SK00 Cephalalgia disorder | official | NAMASTE F (SK00) |
| śūla | උදර ශූල, උදර රුජා, කුක්ෂිශූල, කුක්ෂි ශූල, ආමශූල, ආම ශූල, ආමජ ශූල | SM33 Abdominal pain disorder | official | NAMASTE EB-10.5 āmaśūla, EB-10.6 kukṣiśūla, types of śūla (SM33) |
| galavidradhi | ගලවිද්‍රධි | SL0Y Other specified neck and throat disorders | official | NAMASTE GF-9 (SL0Y) |
| pratiśyāya | ප්‍රතිශ්‍යා | SK95 Rhinitis disorder | reference | Monier-Williams: pratiśyā = pratiśyāya |
| plīhavruddhi | ප්ලීහ වෘද්ධි, ප්ලීහවෘද්ධි | SM44 Splenomegaly disorder | official | WHO ICD-11 SM44 |
| paittikajvara | පිත්තජ්වර, පිත්ත ජ්වර | SP53 High fever disorder with yellow discouloration | official | NAMASTE EC-3.3 (SP53) |
| vātikajvara | වාතජ්වර, වාත ජ්වර | SP54 Fever with body pain disorder | official | WHO ICD-11 SP54 |
| raktātisāra | රක්තාතීසාර, රක්තාතිසාර | SM37 Diarrhoea disorder | official | NAMASTE EB-2.10, a type of atisāra (SM37) |
| raktārśas | රක්තාර්ශස් | SM53 Haemorrhoids disorder | official | NAMASTE EE-3.7 (SM53) |
| hikkā | හික්කාව | SM74 Hiccough disorder | official | WHO ICD-11 SM74; ව is a Sinhala ending |
| vraṇa | වණ | SN4W Ulcer disorder | dictionary | Madura: වණය = ulcer, wound |
| bādhirya | බිහිරි | SK81 Deafness disorder | dictionary | Madura: බිහිරි = deaf |
| vicarcikā | විචර්විකා | SN43 Eczema disorder | official | WHO ICD-11 SN43; spelling checked on p. 441 |
