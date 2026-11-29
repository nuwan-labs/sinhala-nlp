# Annotation guidelines: ingredients and indications in Sinhala Ayurvedic formulas

Version 0.1. Draft for the preliminary annotation exercise in Phase 1. Revise after the first agreement round.

## Task

Each line of `sample_A.tsv` / `sample_B.tsv` is one token of one formula:

```
fid  token_index  field  token  label
```

Edit only the **label** column. Use BIO tags over two entity types:

| Tag | Meaning |
|---|---|
| `B-ING` / `I-ING` | first / continuing token of an **ingredient** mention |
| `B-IND` / `I-IND` | first / continuing token of an **indication** (disease, symptom or condition treated) |
| `O` | anything else |

The pre-filled label comes from distant supervision. `?` means the automatic
labeller had no opinion, and **every `?` must be replaced** with a tag. Correct
pre-filled tags whenever they are wrong.

The `field` column tells you where the token came from in the printed layout.
Use it to understand the text, but **label by meaning, not by field**: an
ingredient named in the preparation or vehicle field is still `ING`.

## ING: ingredient

A substance that goes into the remedy or is used with it: plants and plant
parts, minerals, animal products, prepared substances (ghee, oils,
decoctions used as media), and vehicles (water, honey, milk).

* **Include the plant-part word** when it is part of the name: `කොහොඹ පොතු`
  (neem bark) is one `ING` span, `කලාඳුරු අල` is one span.
* **Include processing adjectives that form the substance's name**: `ශෝධිත ගන්ධක`
  (purified sulphur) is one span.
* **Exclude quantities and units**: in `කර්ෂ 2 බැගින්`, `ශෝධිත ගන්ධක ග්‍රෑම් 10`,
  the quantity tokens are `O`.
* **Coordinated ingredients are separate spans**: `උක්හකුරු සහ බුළු සුණු` gives
  `උක්හකුරු`=ING, `සහ`=O, `බුළු සුණු`=ING.
* **Parenthetical synonyms**: label the synonym as its own `ING` span
  (`පරූෂක ( උගුරැස්ස ගෙඩි )`: both names are ING; the brackets are O).
* Generic words (`ද්‍රව්‍ය` "substances", `මේ සියල්ල` "all these") are `O`.
* Formula names (`භූනිම්බාදි චූර්ණය`) are `O`, even when they contain a
  plant name, unless the formula is itself used as an ingredient of
  another formula, in which case it is `ING`.

## IND: indication

A disease, disorder, symptom or bodily condition that the remedy treats or
is used for.

* `කාස`, `ශ්වාස`, `ජ්වර`, `අතීසාර`, `සන්නිපාත ජ්වර` (a multi-word disorder is
  one span), `හිසේ රෝග` ("diseases of the head": one span).
* **Include case endings** on the term: `ජ්වරයට`, `කාසයෙහි` are one-token IND.
* **Exclude the closing predicate**: `නස යි`, `නාශක යි`, `හිත යි`, `යෙදේ` are O.
* **Exclude connectives and quantifiers**: `හා`, `සහ`, `ද`, `සියලු`, `විවිධ` are O.
* **Modifiers that change the disorder are included**: `දරුණු උණ` (severe
  fever) is one span. `සහිත` ("accompanied by") is O and splits two spans.
* Pharmacological properties and actions (`දීපන`, `පාචන`, `බල වඩ යි`) are **O**:
  they describe what the remedy does, not a condition treated.
* Body parts on their own (`පිට`, `හිස`) are O; as part of a disorder name
  (`පිටේ රෝග`) they are inside the IND span.

## Rules added during the first annotation pass (annotator A)

These decisions came up while annotating `gold_claude_A.tsv` and are applied there consistently.

* **Size measures are O.** `ඔළිඳ ඇට 1 ප්‍රමාණ` ("the size of one olinda
  seed"), `මදටිය ඇට`, `වී ඇට`, `කඩල ඇට පමණ`, and units such as `රක්තිකා`,
  `මංචාඩි`, `ගුංජා`, `මාෂක` are dosage measures, not ingredients.
* **Vehicles and co-administered remedies are ING**, including named formulas
  given alongside (`බුද්ධරාජ කල්කය සමග`, `බිල්වාදි චූර්ණය සමග`), waters
  (`උණු වතුරෙන්`, `තැඹිලි වතුර`) and oils. Case endings stay inside the span
  (`මී පැණියෙන්`, `ගිතෙලින්`).
* **Generic product words are O**: `ක්වාථය`, `කල්කය`, `කෂාය`, `චූර්ණය` on their own.
  They are ING only as part of a named substance (`රසකිඳ කෂාය`, `ලෞහ චූර්ණය`).
* **Diet (පථ්‍ය) is O.** Rice, buttermilk or salt prescribed as diet, not as part of the remedy, is O.
* **Fuels, vessels and utensils are O** (`ගොම වැරටි`, firewood names, `තඹ බඳුනක`).
  The exception is a material that becomes part of the drug, such as copper sheets (`තඹපත්වල`) in a calcination.
* **Plant-part continuations stay in the span**: `ඇට මද` (seed kernel), `ගැට මද`,
  `සහමුලින්` (whole plant), `පංචාංගය` (five parts).
* **Ellipsis**: in `වං ඇපල , කොළ , පොතු` each listed part is its own ING.
* **Indications: `X රෝග` is one span** (`කාස රෝග`, `පාණ්ඩු රෝග`, `සූතිකා රෝගයන්ට`).
  After `යන` ("namely"), a following `රෝග` is O.
* **Quantifiers and degree words are outside the span**: `සියලු`, `සියළු`,
  `විශේෂයෙන්`, `විවිධ`, `ආදියට`, `වැනි`. **Severity and chronicity modifiers are
  inside it**: `දරුණු`, `උග්‍ර`, `පුරාතණ`, `අසාධ්‍ය`, `ප්‍රබල`, `ඌර්ධවගත`.
* **The patient group is outside the span**: in `ළදරුවන්ගේ ජ්වර`, only `ජ්වර` is IND.
* **Therapeutic actions and properties are O**: `විරේචනය`, `වාජීකරණ`, `බලකාරක`,
  `රසායන`, `මල වාත අනුලෝමනය`, `දීපන`. **Routes of use are O** too: `පාන`, `නස්‍ය`, `අභ්‍යග`, `වස්ති`.
* **Poisoning, wounds and injuries are IND** (`විෂට`, `කෑ තැන`, `කැඩුම් - බිඳුම්`, `ඔඩු තුවාල`).
  Obstetric goals (`ප්‍රසූත වීමට`, `වැදෑමහ වැටෙන්නට`) are O.
* **OCR-garbled text** in a field that does not belong there (for example prose
  inside a constituent list) is labelled by meaning, like any other text.

## Tie-breaks

1. If unsure whether a word is an ingredient or a formula name, check whether it
   appears in a constituent list elsewhere. If it does, label it `ING`.
2. If an OCR error makes a token unreadable but its role is clear from
   context, label the role. If the role is unclear too, label `O` and add the
   fid to `notes.txt`.
3. Never split a single printed word across two spans.

## Procedure

1. Two annotators label `sample_A.tsv` and `sample_B.tsv` independently.
2. `python -m research.annotation agreement sample_A.tsv sample_B.tsv` reports
   raw agreement and Gwet's AC1. AC1 is used because the labels are heavily
   skewed towards `O` (Gwet 2008; Wongpakaran et al. 2013).
3. `python -m research.annotation adjudicate sample_A.tsv sample_B.tsv > gold.tsv`.
   Resolve every `??` and add rules here for any recurring disagreement.
4. `python -m research.annotation score gold.tsv` rescores every saved run
   against gold.
