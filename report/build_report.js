// Interim report generator (docx-js). Run: node report/build_report.js
const fs = require("fs");
const D = require("docx");
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow, TableCell,
  WidthType, BorderStyle, ShadingType, ImageRun, PageBreak, TableOfContents, Footer, PageNumber,
  NumberFormat, SequentialIdentifier, LevelFormat, TabStopType,
} = D;
const FONT = "Arial", SI = "Iskoola Pota";
const W = 9026; // A4 text width at 1-inch margins (DXA)
// ---------- numbering registries (figures/tables are referred to before they appear)
const FIG = ["formula", "design", "protocol", "rq1", "rq2", "pilot", "timeline"];
const TAB = ["litcompare", "rqmap", "corpus", "rq1lex", "rq1cons", "rq2", "distant", "evalplan", "progress", "risks"];
const f = (k) => `Figure ${FIG.indexOf(k) + 1}`;
const t = (k) => `Table ${TAB.indexOf(k) + 1}`;
// ---------- text helpers: **bold**, *italic*, {si:...} Sinhala runs
function runs(text, base = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*|\{si:[^}]+\})/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), ...base }));
    const s = m[0];
    if (s.startsWith("**")) out.push(new TextRun({ text: s.slice(2, -2), bold: true, ...base }));
    else if (s.startsWith("{si:")) out.push(new TextRun({ text: s.slice(4, -1), font: { ascii: SI, hAnsi: SI, cs: SI, eastAsia: SI }, ...base }));
    else out.push(new TextRun({ text: s.slice(1, -1), italics: true, ...base }));
    last = m.index + s.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), ...base }));
  return out;
}
const P = (text, o = {}) => new Paragraph({ children: runs(text), alignment: AlignmentType.JUSTIFIED, spacing: { after: 160 }, ...o });
const H1 = (text, brk = true) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(text)], pageBreakBefore: brk, spacing: brk ? undefined : { before: 360, after: 240 } });
const H2 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(text)] });
const H3 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(text)] });
const B = (text, lvl = 0) => new Paragraph({ children: runs(text), numbering: { reference: "bullets", level: lvl }, alignment: AlignmentType.JUSTIFIED, spacing: { after: 120 } });
const N = (text, ref = "nums") => new Paragraph({ children: runs(text), numbering: { reference: ref, level: 0 }, alignment: AlignmentType.JUSTIFIED, spacing: { after: 120 } });
// Short caption titles: these alone appear in the List of Figures / List of Tables.
// The longer descriptive text is set as a separate note paragraph under the caption.
const SHORT = {
  formula: "A sample formula entry and its structured fields",
  design: "High-level research design",
  protocol: "Data splits and evaluation protocol",
  rq1: "RQ1 lexical intervals at word level",
  rq2: "RQ2 development F against granularity and Rényi efficiency",
  pilot: "Pilot learning curves before the distant-label repair",
  timeline: "Project timeline",
  litcompare: "Comparison of the main prior work by research strand",
  rqmap: "Methodological design per research question",
  corpus: "Corpus statistics of the cleaned formula section",
  rq1lex: "RQ1 lexical measures at word level (95% intervals at N/2)",
  rq1cons: "RQ1 constructional and semantic restriction (95% intervals)",
  rq2tab: "RQ2 Spearman correlation of Rényi efficiency with development F",
  distant: "Distant-label quality against the development gold",
  evalplan: "Evaluation plan",
  progress: "Progress against the proposal's phases and deliverables",
  risks: "Principal risks and mitigations",
};
function caption(label, text, key) {
  const k = label === "Table" && key === "rq2" ? "rq2tab" : key;
  const short = SHORT[k];
  if (!short) throw new Error("no short caption for " + k);
  const cap = new Paragraph({
    style: "Caption", alignment: AlignmentType.CENTER, keepLines: true, keepNext: true,
    spacing: { before: label === "Table" ? 240 : 120, after: 60 },
    children: [new TextRun({ text: `${label} ` }), new SequentialIdentifier(label), new TextRun({ text: ". " }), ...runs(short)],
  });
  const norm = (x) => x.replace(/[.\s]+$/, "").toLowerCase();
  return [cap]; // captions are one line; descriptions belong in the text
  // drop a leading repeat of the short title from the note
  if (text.toLowerCase().startsWith(short.toLowerCase())) {
    text = text.slice(short.length).replace(/^[\s:.,;]+/, "").replace(/^\((.*)\)\.?$/, "$1");
    if (!text) return [cap];
    text = text[0].toUpperCase() + text.slice(1);
    if (!/[.!?]$/.test(text)) text += ".";
  }
  const note = new Paragraph({ alignment: AlignmentType.CENTER, keepNext: label === "Table", keepLines: true,
    spacing: { after: label === "Figure" ? 280 : 120, line: 240 }, children: runs(text) });
  return [cap, note];
}
function figure(key, file, widthIn, text) {
  const buf = fs.readFileSync(file);
  const png = buf; const w = png.readUInt32BE(16), h = png.readUInt32BE(20);
  const wpx = widthIn * 96, hpx = Math.round(wpx * h / w);
  if (FIG.indexOf(key) < 0) throw new Error("unknown figure " + key);
  return [new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 240, line: 240, lineRule: D.LineRuleType ? D.LineRuleType.AUTO : "auto" }, children: [new ImageRun({ type: "png", data: buf, transformation: { width: wpx, height: hpx } })] }),
          ...caption("Figure", text, key)];
}
const border = { style: BorderStyle.SINGLE, size: 4, color: "000000" };
const borders = { top: border, bottom: border, left: border, right: border };
function table(key, text, header, rows, widths, opt = {}) {
  if (TAB.indexOf(key) < 0) throw new Error("unknown table " + key);
  const total = widths.reduce((a, b) => a + b, 0);
  const sz = 24; // 12 pt throughout, per the dissertation structure
  const together = rows.length <= 10; // keep short tables on one page
  const cell = (txt, i, head, keep) => new TableCell({
    borders, width: { size: widths[i], type: WidthType.DXA },
    margins: { top: 60, bottom: 60, left: 90, right: 90 },
    children: String(txt).split("\n").map((line) => new Paragraph({ keepNext: keep || undefined, spacing: { after: 0, line: 240 }, children: runs(line, { size: sz, bold: head || undefined }) })),
  });
  return [...caption("Table", text, key),
    new Table({
      width: { size: total, type: WidthType.DXA }, columnWidths: widths,
      rows: [new TableRow({ tableHeader: true, children: header.map((h, i) => cell(h, i, true, together)) }),
             ...rows.map((r, j) => new TableRow({ cantSplit: true, children: r.map((c, i) => cell(c, i, false, together && j < rows.length - 1)) }))],
    }),
    new Paragraph({ spacing: { after: 160 }, children: [] })];
}
// a "figure" built from a bordered table (for Sinhala text that the plotting library cannot render)
function textFigure(key, rows, text) {
  if (FIG.indexOf(key) < 0) throw new Error("unknown figure " + key);
  const wl = 2000, wr = W - 2000;
  const c = (txt, w, si, bold) => new TableCell({ borders, width: { size: w, type: WidthType.DXA }, margins: { top: 50, bottom: 50, left: 90, right: 90 },
    children: [new Paragraph({ spacing: { after: 0, line: 260 }, children: si ? runs("{si:" + txt + "}", { size: 24 }) : runs(txt, { size: 24, bold }) })] });
  return [new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [wl, wr],
    rows: rows.map(([a, b]) => new TableRow({ cantSplit: true, children: [c(a, wl, false, true), c(b, wr, true)] })) }),
    ...caption("Figure", text, key)];
}
const footer = new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT], size: 24 })] })] });
// ====================================================================== content
const TITLE = "Sublanguage Structure, Segmentation, and Extraction in Low-Resource Sinhala Ayurvedic Formula Text";
const cover = [
  new Paragraph({ spacing: { before: 1200, after: 200 }, alignment: AlignmentType.CENTER, children: [new TextRun({ text: "UNIVERSITY OF COLOMBO SCHOOL OF COMPUTING", bold: true, size: 36 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 1000 }, children: [new TextRun({ text: "MCS 3306 – Individual Project in MSc in CS Degree Program (15 Credits)", bold: true, size: 24 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 600 }, children: [new TextRun({ text: TITLE, bold: true, size: 36 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 1400 }, children: [new TextRun({ text: "Interim Report", bold: true, size: 36 })] }),
  ...[["Name", "M.B.N.S. Medawaththa"], ["Registration No.", "2024/MCS/061"], ["Index No.", "24440612"], ["Supervisor", "Dr. B H R Pushpananda"], ["Submitted", "30 November 2026"]].map(([k, v]) =>
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 80 }, children: [new TextRun({ text: `${k}: `, bold: true, size: 24 }), new TextRun({ text: v, size: 24 })] })),
  new Paragraph({ children: [new PageBreak()] }),
];
const titlePage = [
  new Paragraph({ spacing: { before: 1400, after: 600 }, alignment: AlignmentType.CENTER, children: [new TextRun({ text: TITLE, bold: true, size: 36 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 800 }, children: [new TextRun({ text: "An interim report submitted in partial fulfilment of the requirements for the degree of Master of Science in Computer Science", italics: true, size: 24 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 120 }, children: [new TextRun({ text: "M.B.N.S. Medawaththa", bold: true, size: 24 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 800 }, children: [new TextRun({ text: "Index No. 24440612", size: 24 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 120 }, children: [new TextRun({ text: "Supervisor: Dr. B H R Pushpananda", size: 24 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 120 }, children: [new TextRun({ text: "University of Colombo School of Computing", size: 24 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: "November 2026", size: 24 })] }),
];
const abstract = [
  new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun("Abstract")], pageBreakBefore: true }),
  P("The Ayurvedic Pharmacopoeia of Sri Lanka records about seven hundred herbal formulas in Sinhala. Their language draws its concepts from Sanskrit but its grammar from Sinhala, and no previous study has described or processed it. This project examines how the structure of this register affects the segmentation and extraction of its content. The first research question (RQ1) asks whether the register is restricted in the manner of a sublanguage, and the second (RQ2) whether an intrinsic measure of segmentation quality predicts extraction performance. The third (RQ3) asks whether ingredients, an open class, are harder to extract than indications, a closed class, under distant supervision. The fourth (RQ4) asks whether a Sanskrit-pretrained encoder recovers Sanskrit-derived terms better than other terms."),
  P("The study is quantitative, and each decision rule is fixed before the final run it governs. The formula section was digitised into a corpus of 701 structured formulas. For RQ1, vocabulary growth, construction concentration and the separation of semantic classes are compared with size-matched general Sinhala at the word, stem and syllable level. For RQ2, a fixed tagger is trained on 27 segmentations with three seeds, and the intrinsic measure is correlated with performance while granularity is held constant. For RQ3, taggers are trained on labels derived from the page layout and reference lists, and for RQ4, the interaction between pretraining language and term etymology is tested against an architecture-matched control. Results are scored against gold sets verified by the author, with bootstrap confidence intervals."),
  new Paragraph({ children: runs("**Keywords:** Sinhala, sublanguage, tokenization, distant supervision, named entity recognition, cross-lingual transfer, Ayurveda") }),
];
const toc = [
  new Paragraph({ pageBreakBefore: true, spacing: { after: 240 }, children: [new TextRun({ text: "Table of Contents", bold: true, size: 24 })] }),
  new TableOfContents("Table of Contents", { hyperlink: true, headingStyleRange: "1-3" }),
  new Paragraph({ pageBreakBefore: true, spacing: { after: 240 }, children: [new TextRun({ text: "List of Figures", bold: true, size: 24 })] }),
  new TableOfContents("List of Figures", { hyperlink: true, captionLabelIncludingNumbers: "Figure" }),
  new Paragraph({ spacing: { before: 360, after: 240 }, children: [new TextRun({ text: "List of Tables", bold: true, size: 24 })] }),
  new TableOfContents("List of Tables", { hyperlink: true, captionLabelIncludingNumbers: "Table" }),
  new Paragraph({ spacing: { before: 360, after: 240 }, children: [new TextRun({ text: "List of Abbreviations", bold: true, size: 24 })] }),
];
const abbrev = [["AC1", "Gwet's first-order agreement coefficient"], ["BiLSTM", "bidirectional long short-term memory network"], ["BPE", "byte-pair encoding"], ["CI", "confidence interval (95% throughout)"], ["F", "F-measure (harmonic mean of precision and recall)"], ["IAST", "International Alphabet of Sanskrit Transliteration"], ["ICD-11 TM2", "International Classification of Diseases, 11th revision, Traditional Medicine Module 2"], ["IND / ING", "indication / ingredient entity types"], ["JSD", "Jensen–Shannon divergence"], ["LNRE", "large number of rare events (word-frequency models)"], ["MW", "Monier-Williams Sanskrit–English Dictionary"], ["NER", "named entity recognition"], ["OCR", "optical character recognition"], ["PU", "positive–unlabelled (learning)"], ["RQ", "research question"]];
const abbrevParas = abbrev.map(([a, b]) => new Paragraph({ tabStops: [{ type: TabStopType.LEFT, position: 2200 }], indent: { left: 2200, hanging: 2200 }, spacing: { after: 60, line: 240 }, children: [new TextRun({ text: a, bold: true }), new TextRun({ text: `\t${b}` })] }));
// ------------------------------------------------------------------ Chapter 1
const ch1 = [
  H1("1 Introduction"),
  H2("1.1 Problem Background"),
  P("Sri Lankan traditional medicine has been written in Sinhala for centuries, and its texts record each remedy's ingredients, preparation, indications, dose and vehicle in a regular form. The Ayurvedic Pharmacopoeia of Sri Lanka sets out its formula section (Volume I, pages 172–443) as structured entries. The same volume lists plants, diseases, minerals and units, the classical ingredient groups (*mahākaṣāya*) and permitted substitutes (*pratinidhi*)."),
  P("Sinhala is one of the lowest-resource languages in NLP (Joshi et al., 2020). It has a treebank of one hundred sentences (Liyanage et al., 2023) and pre-trained models built on news and web text (Dhananjaya et al., 2022), and no published work processes Ayurvedic Sinhala."),
  H2("1.2 Problem Statement"),
  P("The formula texts present four difficulties, each tied to one of the four research questions (RQ1–RQ4, Section 1.4), and errors from optical character recognition (OCR) affect all of them."),
  B("Sanskrit-derived disease terms and vernacular ingredient names are written and inflected as Sinhala (" + f("formula") + "), and whether this makes a sublanguage (Grishman and Kittredge, 1986) has not been measured."),
  B("Sinhala script is hard to segment: a word takes 15.3 UTF-8 bytes on average in this corpus (cf. Petrov et al., 2023). Whether intrinsic segmentation measures predict performance is disputed (Zouhar et al., 2023; Cognetta et al., 2024)."),
  B("No labelled data exists, and distant labels from layout and reference lists are incomplete (Mintz et al., 2009; Shang et al., 2018)."),
  B("Transfer from Sanskrit models to the Sanskrit stratum (Nehrdich et al., 2024) has not been tested for Sinhala."),
  H2("1.3 Research Objectives"),
  P("The aim is to describe a specialised Sinhala register quantitatively and to examine how its structure affects segmentation and extraction. The objectives are:"),
  N("To test whether the register is a sublanguage by comparing it with size-matched general Sinhala under an LNRE model (RQ1).", "obj"),
  N("To select a segmentation by testing whether an intrinsic measure predicts extraction performance (RQ2).", "obj"),
  N("To test whether class openness predicts extraction difficulty when list coverage and field position are controlled (RQ3).", "obj"),
  N("To test for an interaction between encoder pretraining and term etymology (RQ4).", "obj"),
  N("To build a knowledge graph from the extractions and release it with the other resources, as far as the rights of the source and linked databases allow.", "obj"),
  H2("1.4 Research Questions"),
  N("**RQ1.** Does the Sinhala Ayurvedic formula register show the lexical and constructional restriction characteristic of a sublanguage when its vocabulary growth, construction concentration, and semantic-class separation are measured against size-matched general-domain Sinhala using abugida-appropriate units?", "rq"),
  N("**RQ2.** Across a range of vocabulary sizes at a fixed configuration, does an intrinsic measure of segmentation quality predict the register's extraction performance once sequence length is held constant?", "rq"),
  N("**RQ3.** Using the chosen representation and distant supervision, is the open ingredient class harder to extract than the corpus-defined closed indication class once reference-list coverage and field position are controlled?", "rq"),
  N("**RQ4.** On the same extraction task with script-bridged input, does a Sanskrit-pretrained encoder improve recovery of Sanskrit-derived terms specifically, rather than non-Sanskrit terms, relative to a Sinhala-pretrained baseline?", "rq"),
  H2("1.5 Scope and Limitations"),
  P("The study covers the formula section of Volume I and its reference lists, and extracts ingredients and indications but not preparation steps."),
  P("The study rests on a single OCR-processed source, its gold sets are small (80 development and 60 test formulas), and the source's rights restrict release."),
  P("The scope suits a 15-credit project of about 1,500 notional hours, because the four questions share one corpus, annotation effort and extraction system (" + t("progress") + ")."),
  H2("1.6 Research Contribution and Novelty"),
  B("A measured description of the formula register, which is restricted against four general-domain baselines at the word and stem level but not in syllable-level productivity."),
  B("Evidence that a vocabulary-size sweep cannot test Rényi efficiency, because granularity explains 99.4% of its rank variance, together with a fixed-vocabulary design that separates the two."),
  B("A repaired distant-labelling scheme for Sinhala formulas (label F 0.907 for ingredients and 0.896 for indications), on which the RQ3 and RQ4 tests are built."),
  B("Guidelines, code and statistics for release, with the corpus and knowledge graph where rights allow."),
  H2("1.7 Report Structure"),
  P("Chapters 2 to 4 cover the literature, methodology and design, and Chapters 5 to 7 the results, evaluation and progress."),
];
// ------------------------------------------------------------------ Chapter 2
const ch2 = [
  H1("2 Literature Review"),
  H2("2.1 Overview of Relevant Theories and Concepts"),
  P("Sublanguage theory holds that the language of a narrow domain forms a restricted system with a closed vocabulary, few constructions and separate semantic classes (Grishman and Kittredge, 1986). LNRE models allow such restriction to be measured despite sample-size effects (Baayen, 2001). The other questions draw on information-theoretic accounts of tokenization (Zouhar et al., 2023), distant supervision (Mintz et al., 2009) and cross-lingual transfer (Pires et al., 2019)."),
  H2("2.2 Existing Research and Related Work"),
  H3("2.2.1 Sinhala Language Processing"),
  P("Sinhala is the Indo-Aryan language of Sri Lanka's largest community (Gair, 1998; Chandralal, 2010) and among the least-resourced languages in NLP (Joshi et al., 2020). A survey describes its research community as small and fragmented (de Silva, 2019). Sinhala NER has moved from the Ananya system (Manamini et al., 2016) and finer tag sets (Azeez and Ranathunga, 2020) to a parallel benchmark (Ranathunga et al., 2025), all on general text. The closest Ayurvedic study builds a manual knowledge graph from a Sanskrit text (Terdalkar et al., 2023)."),
  H3("2.2.2 Sublanguages and Lexical Statistics"),
  P("Temnikova et al. (2014) measured sublanguage closure in English and Bulgarian corpora, including clinical records. Such comparisons are valid only at equal size or under an LNRE model (Baayen, 2001). Baayen (1996) used the productivity index P = V₁/N to show the effect of specialisation, and Evert and Baroni (2007) interpolate baselines down to the smaller sample. These measures have not been applied to the sub-word units of an abugida."),
  H3("2.2.3 Segmentation of Abugida Scripts"),
  P("Tokenizers need far more tokens for many non-Latin scripts than for English (Petrov et al., 2023; Ahia et al., 2023), and grapheme-aware pre-tokenization represents Sinhala better than byte-level BPE (Velayuthan and Sarveswaran, 2025). Zouhar et al. (2023) proposed Rényi efficiency as an intrinsic predictor of quality. The measure can be gamed (Cognetta et al., 2024), fewer tokens do not by themselves give better models (Schmidt et al., 2024), and a task-aware estimate predicts downstream performance substantially better (Wegmann et al., 2025). Goldman et al. (2024) varied the amount of tokenizer training data to control compression, the design used here for the follow-up. Byte-level models avoid tokenization (Clark et al., 2022; Xue et al., 2022), and ByT5-Sanskrit improves on earlier Sanskrit segmenters and parsers (Nehrdich et al., 2024)."),
  H3("2.2.4 Distantly Supervised Entity Extraction"),
  P("Distant supervision derives labels from dictionaries or knowledge bases (Mintz et al., 2009; Ratner et al., 2017). Because dictionaries are incomplete, Peng et al. (2019) treat unmatched spans as unlabelled rather than negative, Shang et al. (2018) and Meng et al. (2021) add self-training, and Jia et al. (2021) applied the method to Chinese medicine prescriptions. Since NER scores largely reflect memorised entities (Augenstein et al., 2017; Fu et al., 2020), Taillé et al. (2021) report seen and unseen entities separately."),
  H3("2.2.5 Cross-Lingual Transfer from Related Languages"),
  P("Multilingual encoders transfer across scripts without shared vocabulary (Pires et al., 2019), so an overall score gain says little about transfer from a related language. Micallef et al. (2024) therefore labelled Maltese words by etymology and transliterated only the Arabic-derived stratum, and this project tests the Sanskrit stratum in the same way. It uses ByT5-Sanskrit (Nehrdich et al., 2024) with ISO 15919 transliteration (International Organization for Standardization, 2001), since a shared script helps transfer (Moosa et al., 2023; Xhelili et al., 2024)."),
  H2("2.3 Comparative Analysis"),
  P(t("litcompare") + " summarises the main prior work and the limitation this project addresses."),
];
const litRows = [
  ["Terdalkar et al. (2023)", "Manual Ayurvedic knowledge graph", "Sanskrit (Bhāvaprakāśa)", "No Sinhala; no extraction model", "KG / RQ3"],
  ["Grishman and Kittredge (1986); Temnikova et al. (2014)", "Sublanguage criteria; closure and growth measures", "English/Bulgarian clinical text", "Word level; no abugida", "RQ1"],
  ["Baayen (1996, 2001); Evert and Baroni (2007)", "LNRE models; productivity P; interpolation", "General corpora", "No abugida sub-word units", "RQ1"],
  ["Zouhar et al. (2023)", "Rényi efficiency predicts downstream quality", "Machine translation, high-resource", "MT only; granularity not controlled", "RQ2"],
  ["Cognetta et al. (2024); Wegmann et al. (2025); Goldman et al. (2024); Schmidt et al. (2024)", "Limits of intrinsic measures", "Synthetic, English and multilingual", "No abugida; no extraction", "RQ2"],
  ["Peng et al. (2019); Shang et al. (2018); Meng et al. (2021); Jia et al. (2021)", "Distant / PU-learning NER", "English biomedical; Chinese", "No class-openness test", "RQ3"],
  ["Manamini et al. (2016); Azeez and Ranathunga (2020); Ranathunga et al. (2025)", "Sinhala NER systems and benchmark", "News/general Sinhala", "General domain only", "RQ3"],
  ["Nehrdich et al. (2024)", "ByT5-Sanskrit, unified Sanskrit model", "Sanskrit", "Transfer to related languages untested", "RQ4"],
  ["Pires et al. (2019); Micallef et al. (2024)", "Cross-script transfer; stratum-level test", "mBERT; Maltese", "No Sanskrit–Sinhala; architecture uncontrolled", "RQ4"],
];
ch2.push(...table("litcompare", "Comparison of the main prior work by research strand: approach, data, and the limitation this project addresses.", ["Work", "Approach / claim", "Limitation addressed here", "RQ"], litRows.map((r) => [r[0], r[1], r[3], r[4]]), [2600, 2600, 2826, 1000], { size: 18 }));
ch2.push(
  P("This project uses linguistically motivated sub-word units and distant labels without gold training data."),
  H2("2.4 Identification of Research Gaps"),
  N("No Sinhala register has been described in sublanguage terms, and the standard measures have not been tested on an abugida (RQ1).", "gap"),
  N("The relationship between intrinsic and extrinsic segmentation quality has not been tested on an extraction task, and earlier tests rarely controlled granularity (Zouhar et al., 2023; Goldman et al., 2024) (RQ2).", "gap"),
  N("No extraction system exists for Sinhala medical text, and no study has tested class openness with seen and unseen entities separated (RQ3).", "gap"),
  N("Transfer to a mixed register has not been tested on the related stratum alone with model architecture controlled (Micallef et al., 2024) (RQ4).", "gap"),
  H2("2.5 Theoretical Framework"),
  P("The independent variables are the text source and counting unit (RQ1), Rényi efficiency (RQ2), entity class (RQ3), and pretraining language with term etymology (RQ4). The dependent variables are the lexical measures in RQ1 and F elsewhere."),
);
// ------------------------------------------------------------------ Chapter 3
const ch3 = [
  H1("3 Research Methodology"),
  H2("3.1 Research Methodology and Design"),
  P("The research is experimental and quantitative: each question is answered against a baseline or control under a decision rule fixed before the final run (Dror et al., 2018; " + t("rqmap") + ")."),
];
ch3.push(...table("rqmap", "Methodological design per research question: measurement, comparison, and decision rule.", ["RQ", "Measurement", "Comparison / control", "Decision rule"], [
  ["RQ1", "V, P, β, α; construction concentration; JSD", "Wikipedia, news; order papers; commons", "Interval below every primary baseline, at every unit"],
  ["RQ2", "Rényi efficiency; dev micro-F", "27 segmentations × 3 seeds; partial ρ", "Partial-ρ CI excludes zero"],
  ["RQ3", "Entity-level P/R/F by class, split by reference-list membership and seen/unseen in training", "Ingredient vs indication; dictionary-lookup baseline", "Openness effect only if ΔF among out-of-list unseen entities has a CI excluding zero"],
  ["RQ4", "F by etymology (Sanskrit-derived vs other)", "ByT5-Sanskrit vs byt5-base (architecture-matched) and SinBERT", "Transfer only if the model × etymology interaction CI excludes zero against the matched control"],
], [700, 2800, 2700, 2826], { size: 18 }));
ch3.push(
  H2("3.2 Data Collection and Generation"),
  P("The formula section was digitised with Google Cloud Vision OCR and the project's own layout-parsing pipeline into six fields, and deduplication left 701 formulas (" + t("corpus") + "). In formula 37 (" + f("formula") + "), eight Sanskrit-derived disease terms are closed by a single Sinhala verb, and the five ingredient names are mostly vernacular. The closed indication set consists of the 84 terms found in at least five formulas, with ICD-11 TM2 as an external reference (World Health Organization, 2025)."),
);
ch3.push(...table("corpus", "Corpus statistics of the formula section after cleaning.", ["Property", "Value"], [
  ["Formulas (named, deduplicated)", "701 (pp. 172–443)"],
  ["Tokens (all / lexical)", "61,707 / 46,656"],
  ["Lexical word types; hapax share", "6,692; 56.4% of types occur once"],
  ["Bytes per lexical word (UTF-8)", "15.3"],
  ["Field presence", "name 100%, constituents 99.3%, indication 96.9%, preparation 63.3%, vehicle 50.5%, dosage 48.4%"],
  ["Ingredient mentions", "10,466 (14.9 per formula); 2,959 distinct surfaces; 44.5% of mentions in the reference list"],
  ["Closed indication set", "84 terms (≥ 5 formulas) against a tail of 1,301 rarer types"],
  ["Preparations with ≥ 3 non-finite process verbs", "56%"],
  ["Sanskrit-derived share (MW-resolved)", "ingredients 18.6%; indications 62.8%"],
], [3600, 5426]));
ch3.push(
  ...textFigure("formula", [
    ["Name (yōga nāma)", "37. භූනිම්බාදි චූර්ණය"],
    ["Constituents (ING)", "බිං කොහොඹ , කුළුරෑණ , කලාඳුරුඅල , තිකුළු , කෙළිඳඇට — කර්ෂ 2 බැගින් ( ග්‍රෑම් 30 )"],
    ["Preparation", "කෙළිඳ පොතු කලං 16 යි . ( ග්‍රෑම් 80 )"],
    ["Indication (IND)", "ග්‍රහණි , ගුල්ම , කාමලා , ජ්වර , පාණ්ඩු , ප්‍රමේහ , අරුචි , අතීසාර නස යි ."],
    ["Vehicle (anupāna)", "උණු දිය වේ ."],
    ["Dosage", "කලං 2 -1 දක්වා වේ . ( ග්‍රෑම් 2.5 - ග්‍රෑම් 5 )"],
  ], "Formula 37, {si:භූනිම්බාදි චූර්ණ} (bhūnimbādi cūrṇa, p. 236): eight Sanskrit-derived disease terms closed by one Sinhala verb, and five vernacular plant names."),
  P("Sinhala Wikipedia and NLPC-UOM news are the primary baselines and parliamentary order papers a restricted control. Web and Health samples from *sinhala-commons* test robustness; the Health sample shares the subject but not the register."),
  P("The development set of 80 formulas was pre-annotated by a large language model following the guidelines and then verified and corrected by the author. A page-stratified test set of 60 formulas was annotated in the same way. It has been used in exploratory RQ3 and RQ4 runs, which also shaped the RQ3 comparison, so it is no longer blind. A fresh test set of 60 formulas will be drawn, verified and scored once for the final answers. Agreement will be reported as Gwet's AC1 (Gwet, 2008; Wongpakaran et al., 2013)."),
  H2("3.3 Experimental Setup"),
  P("Models are trained on Colab GPUs with PyTorch, Hugging Face Transformers and SentencePiece. Seeds, tagger and the 30-epoch budget are fixed, so only the segmentation varies in RQ2 and only the encoder in RQ4."),
  H2("3.4 Algorithm and System Design"),
  H3("3.4.1 Research Question 1: Register Characterisation"),
  P("Vocabulary size V, productivity P = V₁/N, the Heaps exponent β, the Zipf–Mandelbrot exponent α and forms per stem are computed at the word, stem and *akṣara* level. Baselines are interpolated to the register's size (Baayen, 2001; Evert and Baroni, 2007), and each estimate has a parametric bootstrap interval and a document-subsampling interval."),
  P("Constructional restriction is measured by the coverage of the commonest clause-final predicates and the share of long non-finite verb chains. Semantic separation is the Jensen–Shannon divergence between field vocabularies, compared with a layout-preserving null."),
  H3("3.4.2 Research Question 2: Segmentation and the Intrinsic Measure"),
  P("Twenty-seven segmentations were compared: five fixed units from byte to word, and BPE and Unigram tokenizers with target vocabularies of 500 to 16,000 (205 to 6,419 realised). For each, the Rényi efficiency (α = 2.5) is computed (Zouhar et al., 2023) and a fixed BiLSTM is trained with three seeds and scored on the development gold. The test is the partial rank correlation between efficiency and F given units per word and vocabulary size."),
  H3("3.4.3 Research Question 3: Distantly Supervised Extraction"),
  P("A reference-list match in its home field is labelled positive, and unmatched tokens are left unlabelled rather than negative (Peng et al., 2019). After the pilot (Section 5.3), the labels were repaired with corpus-wide negatives, span rules from the guidelines and the removal of function-word homographs, none of which was tuned on model performance."),
  P("The tagger is a BiLSTM over the RQ2 representation, with field markers removed and fields shuffled so that entity type cannot be read from the layout."),
  H3("3.4.4 Research Question 4: Cross-Lingual Transfer"),
  P("The input is transliterated into IAST (International Organization for Standardization, 2001). ByT5-Sanskrit (Nehrdich et al., 2024) is compared with byt5-base (Xue et al., 2022), the checkpoint from which it was trained, and with SinBERT (Dhananjaya et al., 2022), each with three seeds."),
  P("Term etymology comes from Monier-Williams headwords, and transfer is shown by a model × etymology interaction rather than an overall score difference (Pires et al., 2019; Micallef et al., 2024)."),
  H2("3.5 Implementation Details"),
  P("The system is a set of Python modules, each of which regenerates its outputs with one command. *Akṣara* segmentation follows the Unicode grapheme rules and keeps the zero-width joiner inside conjuncts."),
  H2("3.6 Evaluation Metrics"),
  P("Metrics for RQ1 follow Section 3.4.1; those for RQ2 are Rényi efficiency and development micro-F. For RQ3 and RQ4, entity-level F is reported for seen and unseen entities (Augenstein et al., 2017), and agreement is measured with Gwet's AC1, which is stable under skewed labels (Gwet, 2008)."),
  H2("3.7 Evaluation Procedure"),
  P("For RQ1, the decision rule in " + t("rqmap") + " is applied at equal size. For RQ2, the partial correlation is bootstrapped and checked with a permutation test. For RQ3, the classes are compared on out-of-list, unseen entities in their home field by paired bootstrap over formulas (Berg-Kirkpatrick et al., 2012; Taillé et al., 2021), and for RQ4 the interaction is computed for each seed. Intervals come from resampling (Efron and Tibshirani, 1993) and replace p-values."),
);
// ------------------------------------------------------------------ Chapter 4
const ch4 = [
  H1("4 Research Design"),
  P(f("design") + " shows the research design. A single corpus feeds the four questions in sequence, and the knowledge graph is built from the output of RQ3."),
  ...figure("design", "report/fig/fig_design.png", 6.3, "High-level research design"),
  H2("4.1 Data Splits and Evaluation Protocol"),
  P(f("protocol") + " shows how the formulas are divided. The protocol was fixed after the pilot and before any reported run."),
  B("For RQ2, models are trained on 561 formulas and evaluated on the development gold."),
  B("For RQ3 and RQ4, models will be trained on 641 formulas, with distant labels only, and scored once on the fresh test set."),
  B("Training runs for 30 epochs, the pilot plateau, with epochs 20 and 40 as a sensitivity check."),
  ...figure("protocol", "report/fig/fig_protocol.png", 6.3, "Data splits and evaluation protocol"),
];
// ------------------------------------------------------------------ Chapter 5
const ch5 = [
  H1("5 Preliminary Results and Discussion"),
  P("Phases 1 and 2 cover RQ1, RQ2 and the extraction pilot; RQ3 and RQ4 are planned (Chapter 6)."),
  H2("5.1 Research Question 1: The Register Is a Sublanguage, by Measure"),
  P(t("rq1lex") + " and " + f("rq1") + " give the word-level results. At half size the register has about 4,450 word types, against 7,143–9,217 in Wikipedia and 7,362–7,895 in news, and half their productivity. The Health register is far less restricted, so medical subject matter alone does not explain the restriction."),
];
ch5.push(...table("rq1lex", "RQ1 lexical measures at word level (95% document-subsampling intervals at N/2 = 23,328 tokens).", ["Measure", "Register", "Wikipedia", "News", "Commons Health", "Verdict"], [
  ["Types V(N/2)", "4,351–4,563", "7,143–9,217", "7,362–7,895", "7,325–7,623", "restricted"],
  ["Productivity P", "0.106–0.114", "0.189–0.265", "0.193–0.214", "0.204–0.217", "restricted"],
  ["Heaps β", "0.659–0.669", "0.750–0.801", "0.750–0.765", "0.754–0.762", "restricted"],
  ["Forms per stem", "1.116–1.129", "1.186–1.236", "1.219–1.245", "1.214–1.234", "restricted"],
], [1700, 1450, 1450, 1450, 1500, 1476]));
ch5.push(
  ...figure("rq1", "report/fig/fig_rq1.png", 6.3, "RQ1 lexical intervals at word level"),
  P("At the *akṣara* level productivity is not restricted, since the register's interval [0.0030, 0.0037] overlaps that of news [0.0034, 0.0042]. Words form a closed set while new syllable types keep appearing, so for an abugida the result depends on the counting unit. The parliamentary order papers are more restricted still (V = 2,288 against 2,944)."),
);
ch5.push(...table("rq1cons", "RQ1 constructional and semantic restriction (95% intervals for the register).", ["Measure", "Register", "Wikipedia", "News"], [
  ["Top-10 two-word closers cover … of indication clauses", "38.6% [36.2, 41.0]", "5.9–8.3%", "7.2–10.0%"],
  ["Sentences with ≥ 3 non-finite verbs", "37.6% [34.5, 41.9]", "2.5–5.4%", "6.8–10.6%"],
  ["Top-20 process verbs cover … of non-finite tokens", "91.9% [90.6, 93.1]", "42–52%", "55–63%"],
  ["JSD between ingredient and indication vocabularies", "0.804 [0.795, 0.862]", "random slices 0.449–0.613", "layout null 0.295–0.324"],
], [3800, 1800, 1700, 1726]));
ch5.push(
  P("Both constructions are restricted (" + t("rq1cons") + "). The predicate {si:නස යි} (“destroys”) alone closes 259 of 1,366 indication clauses, and the results hold on the 151 formulas without suspected OCR errors. In answer to RQ1, the register is restricted lexically, constructionally and semantically, but not in syllable-level productivity."),
  H2("5.2 Research Question 2: The Intrinsic Measure Cannot Be Separated from Granularity"),
  P("Segmentation has a small effect: the standard deviation between segmentations (0.0074) is close to that between seeds (0.0066), and F peaks at 1.5–3 units per word (" + f("rq2") + ")."),
  ...figure("rq2", "report/fig/fig_rq2.png", 6.3, "RQ2 development F against granularity and Rényi efficiency"),
);
ch5.push(...table("rq2", "RQ2 correlation between Rényi efficiency and development F (Spearman ρ, 95% bootstrap intervals).", ["Subset", "Raw ρ", "Partial ρ | length, vocabulary", "Length-only proxy"], [
  ["Primary: BPE + Wikipedia, 6 sizes", "0.83 [0.00, 1.00]", "not computable (ranks identical to units per word)", "−0.28 [−0.38, 1.00]"],
  ["Pooled: 22 subword configurations", "0.51 [0.08, 0.85]", "−0.03 [−0.54, 0.38]", "0.12 [−0.28, 0.58]"],
  ["All 27 segmentations", "0.56 [0.20, 0.82]", "0.55 [−0.40, 0.84]; permutation p = 0.005; 0.04 without byte", "0.25 [−0.14, 0.58]"],
], [3000, 1800, 2400, 1826]));
ch5.push(
  P("Rényi efficiency is nearly collinear with granularity (" + t("rq2") + "): in the primary sweep its ranks equal those of units per word, and the covariates explain 99.4% of its pooled rank variance. The all-segmentation partial correlation (0.55, permutation p = 0.005) falls to 0.04 without the byte configuration, so *akṣara* was adopted (F = 0.842 ± 0.009, against 0.851 for the best configuration)."),
  P("The answer to RQ2 is that this design cannot separate the measure from granularity, consistent with the weak predictive power of Rényi efficiency reported by Wegmann et al. (2025). The follow-up fixes vocabulary size and varies the training data instead (Goldman et al., 2024)."),
  H2("5.3 Pilot Extraction and the Distant-Label Repair"),
  P("In the pilot, F against the distant labels kept rising (0.91–0.93 at epoch 40). Gold F fell after epoch 5 for three of four segmentations (about 0.70 to 0.65), so the model was learning label noise. Outside their home fields the labels had no negatives, and ingredient precision in preparation text fell to 0.16 (Peng et al., 2019)."),
  P("The repair improved the labels (" + t("distant") + "; " + f("pilot") + " shows the pilot before it). Development F now levels off at epochs 20–30."),
  ...table("distant", "Quality of the distant labels against the development gold before and after the repair (labelled regions).", ["Measure", "Before repair", "After repair"], [
    ["Ingredient F (all / home field / away)", "0.874 / 0.903 / 0.691", "0.907 / 0.927 / 0.791"],
    ["Indication F (home field)", "0.805", "0.896"],
    ["Share of tokens labelled", "69%", "84%"],
    ["Token accuracy in labelled regions", "0.923", "0.955"],
  ], [4200, 2400, 2426]),
  ...figure("pilot", "report/fig/fig_pilot.png", 6.3, "Pilot learning curves before the distant-label repair"),
  H2("5.4 Threats to Validity"),
  B("The development gold was pre-annotated by a model and verified by the author alone. A second annotator is still needed (Gilardi et al., 2023; Tan et al., 2024; Bavaresco et al., 2025)."),
  B("The development set informed the label repairs and the first test set was used in exploratory runs, so only the fresh test set gives unbiased RQ3 and RQ4 answers."),
  B("The evaluation sets are small, so intervals will be wide for indications, and RQ3 will report its minimum detectable difference."),
  B("OCR errors bias the lexical measures against restriction, and the findings describe this pharmacopoeia only."),
);
// ------------------------------------------------------------------ Chapter 6
const ch6 = [
  H1("6 Evaluation Plan"),
  P("Each claim has a measurement, a comparison and a disconfirming outcome, fixed before the final run (" + t("evalplan") + ")."),
];
ch6.push(...table("evalplan", "Evaluation plan: what is evaluated, how, against what, and its status at the interim stage.", ["Item", "Metric", "Benchmark / data", "Status"], [
  ["RQ1 register restriction", "Intervals for V, P, β, α; constructions; JSD", "Wikipedia, news, order papers, commons", "Done"],
  ["RQ2 intrinsic measure", "Partial ρ; bootstrap and permutation", "Dev gold; 6–8 fixed-size tokenizers × 3 seeds", "Sweep done; redesign Dec"],
  ["RQ3 class openness", "Entity F by class, list, seen, field; paired bootstrap ΔF", "Fresh test gold (60)", "Planned (Jan–Mar)"],
  ["RQ4 transfer", "Model × etymology interaction", "Fresh test gold; MW etymology labels", "Planned (Feb–Mar)"],
  ["Gold reliability", "Raw agreement; Gwet's AC1", "Second annotator on 15–20 dev formulas", "Planned (Dec–Jan)"],
], [2100, 2700, 2300, 1926], { size: 18 }));
ch6.push(
  H2("6.1 Remaining Evaluation"),
  P("The RQ2 redesign will train fixed-size tokenizers on different data, from the register alone to Wikipedia alone, so that Rényi efficiency varies at constant granularity (Goldman et al., 2024)."),
);
// ------------------------------------------------------------------ Chapter 7
const ch7 = [
  H1("7 Current Progress and Project Timeline"),
  P("Phases 1 and 2 are complete apart from the second-annotator agreement study, and Phase 3 has begun (" + t("progress") + ", " + f("timeline") + "). An internal review of the analyses added the RQ2 collinearity analysis and deduplicated the order-paper baseline."),
];
ch7.push(...table("progress", "Progress against the proposal's phases and deliverables.", ["Phase / deliverable (proposal)", "Planned months", "Status at interim", "Evidence"], [
  ["Ph1: corpus, baselines, register analysis, pilot annotation", "1–3", "Complete; agreement study open", "Corpus; RQ1 results"],
  ["Ph2: segmentation levels and sweep (RQ2)", "3–6", "Sweep complete; redesign planned", "27 × 3 runs; akṣara adopted"],
  ["Ph3: guidelines, gold sets, extraction (RQ3)", "5–9", "Started", "Guidelines; dev set; pilot; exploratory test set"],
  ["Ph4: cross-lingual transfer (RQ4)", "8–10", "Planned", "Encoders and etymology labels prepared"],
  ["Ph5: consolidation, knowledge graph, dissertation", "9–12", "Planned", "Findings document maintained"],
  ["D3: evaluation set and guidelines", "—", "Built; agreement pending", "Review tool ready"],
], [2500, 1400, 2300, 2826], { size: 18 }));
ch7.push(
  ...figure("timeline", "report/fig/fig_timeline.png", 6.3, "Project timeline"),
  H2("7.1 Refined Plan for the Remaining Period"),
  B("December 2026 to January 2027: drawing and verifying the fresh test set, the second-annotator study and the RQ2 redesign."),
  B("January to March 2027: extraction and analysis for RQ3, and the encoder comparison for RQ4."),
  B("March to April 2027: error analysis, the knowledge graph and the release of resources."),
  B("April to July 2027: writing and submission of the dissertation."),
);
ch7.push(...table("risks", "Principal risks and mitigations.", ["Risk", "Likelihood / impact", "Mitigation"], [
  ["Gold verification changes labels materially", "Medium / high", "Verify before RQ3/RQ4; one-command reruns"],
  ["No second annotator available in time", "Medium / medium", "Recruit in December; smaller expert sample"],
  ["Rights of the source restrict release", "Medium / medium", "Release code and statistics; corpus on permission"],
], [3000, 1800, 4226], { size: 18 }));
// ------------------------------------------------------------------ References (Harvard)
const refs = [
  "Bavaresco, A. et al. (2025) 'LLMs instead of human judges? A large scale empirical study across 20 NLP evaluation tasks', in *Proceedings of the 63rd Annual Meeting of the Association for Computational Linguistics (Volume 2: Short Papers)*. Vienna: Association for Computational Linguistics, pp. 238–255.",
  "Fu, J., Liu, P., Zhang, Q. and Huang, X. (2020) 'Rethinking generalization of neural models: a named entity recognition case study', in *Proceedings of the AAAI Conference on Artificial Intelligence*, 34(05), pp. 7732–7739.",
  "Gilardi, F., Alizadeh, M. and Kubli, M. (2023) 'ChatGPT outperforms crowd workers for text-annotation tasks', *Proceedings of the National Academy of Sciences*, 120(30), e2305016120.",
  "Goldman, O., Caciularu, A., Eyal, M., Cao, K., Szpektor, I. and Tsarfaty, R. (2024) 'Unpacking tokenization: evaluating text compression and its correlation with model performance', in *Findings of the Association for Computational Linguistics: ACL 2024*. Bangkok: Association for Computational Linguistics, pp. 2274–2286.",
  "Moosa, I.M., Akhter, M.E. and Habib, A.B. (2023) 'Does transliteration help multilingual language modeling?', in *Findings of the Association for Computational Linguistics: EACL 2023*. Dubrovnik: Association for Computational Linguistics, pp. 670–685.",
  "Schmidt, C.W., Reddy, V., Zhang, H., Alameddine, A., Uzan, O., Pinter, Y. and Tanner, C. (2024) 'Tokenization is more than compression', in *Proceedings of the 2024 Conference on Empirical Methods in Natural Language Processing*. Miami: Association for Computational Linguistics, pp. 678–702.",
  "Tan, Z. et al. (2024) 'Large language models for data annotation and synthesis: a survey', in *Proceedings of the 2024 Conference on Empirical Methods in Natural Language Processing*. Miami: Association for Computational Linguistics, pp. 930–957.",
  "Terdalkar, H., Bhattacharya, A., Dubey, M., Ramamurthy, S. and Singh, B.N. (2023) 'Semantic annotation and querying framework based on semi-structured Ayurvedic text', in *Proceedings of the Computational Sanskrit & Digital Humanities track, 18th World Sanskrit Conference*. Canberra: Association for Computational Linguistics, pp. 155–173.",
  "Xhelili, O., Liu, Y. and Schütze, H. (2024) 'Breaking the script barrier in multilingual pre-trained language models with transliteration-based post-training alignment', in *Findings of the Association for Computational Linguistics: EMNLP 2024*. Miami: Association for Computational Linguistics, pp. 11283–11296.",
  "Ahia, O., Kumar, S., Gonen, H., Kasai, J., Mortensen, D., Smith, N. and Tsvetkov, Y. (2023) 'Do all languages cost the same? Tokenization in the era of commercial language models', in *Proceedings of the 2023 Conference on Empirical Methods in Natural Language Processing*. Singapore: Association for Computational Linguistics, pp. 9904–9923.",
  "Augenstein, I., Derczynski, L. and Bontcheva, K. (2017) 'Generalisation in named entity recognition: a quantitative analysis', *Computer Speech & Language*, 44, pp. 61–83.",
  "Azeez, R. and Ranathunga, S. (2020) 'Fine-grained named entity recognition for Sinhala', in *2020 Moratuwa Engineering Research Conference (MERCon)*. Moratuwa: IEEE, pp. 295–300.",
  "Baayen, R.H. (1996) 'The effects of lexical specialization on the growth curve of the vocabulary', *Computational Linguistics*, 22(4), pp. 455–480.",
  "Baayen, R.H. (2001) *Word frequency distributions*. Dordrecht: Kluwer Academic Publishers.",
  "Berg-Kirkpatrick, T., Burkett, D. and Klein, D. (2012) 'An empirical investigation of statistical significance in NLP', in *Proceedings of the 2012 Joint Conference on Empirical Methods in Natural Language Processing and Computational Natural Language Learning*. Jeju Island: Association for Computational Linguistics, pp. 995–1005.",
  "Chandralal, D. (2010) *Sinhala*. Amsterdam: John Benjamins.",
  "Clark, J.H., Garrette, D., Turc, I. and Wieting, J. (2022) 'Canine: pre-training an efficient tokenization-free encoder for language representation', *Transactions of the Association for Computational Linguistics*, 10, pp. 73–91.",
  "Cognetta, M., Zouhar, V., Moon, S. and Okazaki, N. (2024) 'Two counterexamples to tokenization and the noiseless channel', in *Proceedings of the 2024 Joint International Conference on Computational Linguistics, Language Resources and Evaluation (LREC-COLING 2024)*. Torino: ELRA and ICCL, pp. 16897–16906.",
  "de Silva, N. (2019) *Survey on publicly available Sinhala natural language processing tools and research*. arXiv:1906.02358.",
  "Dhananjaya, V., Demotte, P., Ranathunga, S. and Jayasena, S. (2022) 'BERTifying Sinhala: a comprehensive analysis of pre-trained language models for Sinhala text classification', in *Proceedings of the Thirteenth Language Resources and Evaluation Conference*. Marseille: European Language Resources Association, pp. 7377–7385.",
  "Dror, R., Baumer, G., Shlomov, S. and Reichart, R. (2018) 'The hitchhiker's guide to testing statistical significance in natural language processing', in *Proceedings of the 56th Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers)*. Melbourne: Association for Computational Linguistics, pp. 1383–1392.",
  "Efron, B. and Tibshirani, R.J. (1993) *An introduction to the bootstrap*. New York: Chapman & Hall.",
  "Evert, S. and Baroni, M. (2007) 'zipfR: word frequency modeling in R', in *Proceedings of the 45th Annual Meeting of the Association for Computational Linguistics, Companion Volume: Demo and Poster Sessions*. Prague: Association for Computational Linguistics, pp. 29–32.",
  "Gair, J.W. (1998) *Studies in South Asian linguistics: Sinhala and other South Asian languages*. New York: Oxford University Press.",
  "Gala, J., Chitale, P.A., Raghavan, A.K., Gumma, V., Doddapaneni, S., Kumar, A., Nawale, J., Sujatha, A., Puduppully, R., Raghavan, V., Kumar, P., Khapra, M.M., Dabre, R. and Kunchukuttan, A. (2023) 'IndicTrans2: towards high-quality and accessible machine translation models for all 22 scheduled Indian languages', *Transactions on Machine Learning Research*. arXiv:2305.16307.",
  "Grishman, R. and Kittredge, R. (eds.) (1986) *Analyzing language in restricted domains: sublanguage description and processing*. Hillsdale, NJ: Lawrence Erlbaum Associates.",
  "Gwet, K.L. (2008) 'Computing inter-rater reliability and its variance in the presence of high agreement', *British Journal of Mathematical and Statistical Psychology*, 61(1), pp. 29–48.",
  "International Organization for Standardization (2001) *ISO 15919:2001. Information and documentation — transliteration of Devanagari and related Indic scripts into Latin characters*. Geneva: ISO.",
  "Jia, Q., Zhang, D., Xu, H. and Xie, Y. (2021) 'Extraction of traditional Chinese medicine entity: design of a novel span-level named entity recognition method with distant supervision', *JMIR Medical Informatics*, 9(6), e28219.",
  "Joshi, P., Santy, S., Budhiraja, A., Bali, K. and Choudhury, M. (2020) 'The state and fate of linguistic diversity and inclusion in the NLP world', in *Proceedings of the 58th Annual Meeting of the Association for Computational Linguistics*. Association for Computational Linguistics, pp. 6282–6293.",
  "Liyanage, C., Sarveswaran, K., Nadungodage, T. and Pushpananda, R. (2023) 'Sinhala dependency treebank (STB)', in *Proceedings of the Sixth Workshop on Universal Dependencies (UDW, GURT/SyntaxFest 2023)*. Washington, D.C.: Association for Computational Linguistics, pp. 17–26.",
  "Manamini, S.A.P.M., Ahamed, A.F., Rajapakshe, R.A.E.C., Reemal, G.H.A., Jayasena, S., Dias, G.V. and Ranathunga, S. (2016) 'Ananya – a named-entity-recognition (NER) system for Sinhala language', in *2016 Moratuwa Engineering Research Conference (MERCon)*. Moratuwa: IEEE, pp. 30–35.",
  "Meng, Y., Zhang, Y., Huang, J., Wang, X., Zhang, Y., Ji, H. and Han, J. (2021) 'Distantly-supervised named entity recognition with noise-robust learning and language model augmented self-training', in *Proceedings of the 2021 Conference on Empirical Methods in Natural Language Processing*. Online and Punta Cana: Association for Computational Linguistics, pp. 10367–10378.",
  "Micallef, K., Habash, N., Borg, C., Eryani, F. and Bouamor, H. (2024) 'Cross-lingual transfer from related languages: treating low-resource Maltese as multilingual code-switching', in *Proceedings of the 18th Conference of the European Chapter of the Association for Computational Linguistics (Volume 1: Long Papers)*. St Julian's: Association for Computational Linguistics, pp. 1014–1025.",
  "Mintz, M., Bills, S., Snow, R. and Jurafsky, D. (2009) 'Distant supervision for relation extraction without labeled data', in *Proceedings of the Joint Conference of the 47th Annual Meeting of the ACL and the 4th International Joint Conference on Natural Language Processing of the AFNLP*. Suntec: Association for Computational Linguistics, pp. 1003–1011.",
  "Nehrdich, S., Hellwig, O. and Keutzer, K. (2024) 'One model is all you need: ByT5-Sanskrit, a unified model for Sanskrit NLP tasks', in *Findings of the Association for Computational Linguistics: EMNLP 2024*. Miami: Association for Computational Linguistics, pp. 13742–13751.",
  "Peng, M., Xing, X., Zhang, Q., Fu, J. and Huang, X. (2019) 'Distantly supervised named entity recognition using positive-unlabeled learning', in *Proceedings of the 57th Annual Meeting of the Association for Computational Linguistics*. Florence: Association for Computational Linguistics, pp. 2409–2419.",
  "Petrov, A., La Malfa, E., Torr, P.H.S. and Bibi, A. (2023) 'Language model tokenizers introduce unfairness between languages', in *Advances in Neural Information Processing Systems 36 (NeurIPS 2023)*, pp. 36963–36990.",
  "Pires, T., Schlinger, E. and Garrette, D. (2019) 'How multilingual is multilingual BERT?', in *Proceedings of the 57th Annual Meeting of the Association for Computational Linguistics*. Florence: Association for Computational Linguistics, pp. 4996–5001.",
  "Ranathunga, S., Ranasinghe, A., Shamal, J., Dandeniya, A., Galappaththi, R. and Samaraweera, M. (2025) 'A multi-way parallel named entity annotated corpus for English, Tamil and Sinhala', *Natural Language Processing Journal*, 11, 100160.",
  "Ratner, A., Bach, S.H., Ehrenberg, H., Fries, J., Wu, S. and Ré, C. (2017) 'Snorkel: rapid training data creation with weak supervision', *Proceedings of the VLDB Endowment*, 11(3), pp. 269–282.",
  "Shang, J., Liu, L., Gu, X., Ren, X., Ren, T. and Han, J. (2018) 'Learning named entity tagger using domain-specific dictionary', in *Proceedings of the 2018 Conference on Empirical Methods in Natural Language Processing*. Brussels: Association for Computational Linguistics, pp. 2054–2064.",
  "Taillé, B., Guigue, V., Scoutheeten, G. and Gallinari, P. (2021) 'Separating retention from extraction in the evaluation of end-to-end relation extraction', in *Proceedings of the 2021 Conference on Empirical Methods in Natural Language Processing*. Online and Punta Cana: Association for Computational Linguistics, pp. 10438–10449.",
  "Temnikova, I., Baumgartner Jr., W.A., Hailu, N.D., Nikolova, I., McEnery, T., Kilgarriff, A., Angelova, G. and Cohen, K.B. (2014) 'Sublanguage corpus analysis toolkit: a tool for assessing the representativeness and sublanguage characteristics of corpora', in *Proceedings of the Ninth International Conference on Language Resources and Evaluation (LREC'14)*. Reykjavik: European Language Resources Association, pp. 1714–1718.",
  "Velayuthan, M. and Sarveswaran, K. (2025) 'Egalitarian language representation in language models: it all begins with tokenizers', in *Proceedings of the 31st International Conference on Computational Linguistics (COLING 2025)*. Abu Dhabi: Association for Computational Linguistics, pp. 5987–5996.",
  "Wegmann, A., Nguyen, D. and Jurgens, D. (2025) 'Tokenization is sensitive to language variation', in *Findings of the Association for Computational Linguistics: ACL 2025*. Vienna: Association for Computational Linguistics, pp. 10958–10983.",
  "Wongpakaran, N., Wongpakaran, T., Wedding, D. and Gwet, K.L. (2013) 'A comparison of Cohen's kappa and Gwet's AC1 when calculating inter-rater reliability coefficients: a study conducted with personality disorder samples', *BMC Medical Research Methodology*, 13(61).",
  "World Health Organization (2025) *ICD-11 for mortality and morbidity statistics: traditional medicine chapter, module 2 (TM2)*. Geneva: World Health Organization. Available at: https://icd.who.int.",
  "Xue, L., Barua, A., Constant, N., Al-Rfou, R., Narang, S., Kale, M., Roberts, A. and Raffel, C. (2022) 'ByT5: towards a token-free future with pre-trained byte-to-byte models', *Transactions of the Association for Computational Linguistics*, 10, pp. 291–306.",
  "Zouhar, V., Meister, C., Gastaldi, J.L., Du, L., Sachan, M. and Cotterell, R. (2023) 'Tokenization and the noiseless channel', in *Proceedings of the 61st Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers)*. Toronto: Association for Computational Linguistics, pp. 5184–5207.",
];
refs.sort((a, b) => a.localeCompare(b, "en", { sensitivity: "base" }));
const refSection = [H1("References"), ...refs.map((r) => new Paragraph({ children: runs(r), alignment: AlignmentType.LEFT, indent: { left: 567, hanging: 567 }, spacing: { after: 160, line: 240 } }))];
// ====================================================================== document
const heading = (size) => ({ run: { font: FONT, size, bold: true, color: "000000" }, paragraph: { spacing: { before: 360, after: 160 }, keepNext: true, keepLines: true } });
const doc = new Document({
  creator: "M.B.N.S. Medawaththa", title: TITLE, features: { updateFields: true },
  styles: {
    default: {
      document: { run: { font: FONT, size: 24 }, paragraph: { spacing: { line: 360 } } },
      heading1: { run: { font: FONT, size: 24, bold: true, color: "000000" }, paragraph: { spacing: { before: 0, after: 240 }, keepNext: true, outlineLevel: 0 } },
      heading2: { ...heading(24), paragraph: { ...heading(24).paragraph, outlineLevel: 1 } },
      heading3: { ...heading(24), paragraph: { ...heading(24).paragraph, outlineLevel: 2 } },
    },
    paragraphStyles: [
      { id: "TableofFigures", name: "table of figures", basedOn: "Normal", next: "Normal", run: { font: FONT, size: 24 },
        paragraph: { spacing: { before: 0, after: 120, line: 276 }, indent: { left: 1134, hanging: 1134 } } },
      { id: "TOC1", name: "toc 1", basedOn: "Normal", next: "Normal", run: { font: FONT, size: 24, bold: true }, paragraph: { spacing: { before: 160, after: 60, line: 240 } } },
      { id: "TOC2", name: "toc 2", basedOn: "Normal", next: "Normal", run: { font: FONT, size: 24 }, paragraph: { spacing: { after: 60, line: 240 }, indent: { left: 400 } } },
      { id: "TOC3", name: "toc 3", basedOn: "Normal", next: "Normal", run: { font: FONT, size: 24 }, paragraph: { spacing: { after: 60, line: 240 }, indent: { left: 800 } } },
      { id: "Caption", name: "Caption", basedOn: "Normal", next: "Normal", quickFormat: true,
      run: { font: FONT, size: 24, italics: false, bold: false }, paragraph: { spacing: { before: 80, after: 200, line: 276 } } }],
  },
  numbering: { config: [
    { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 567, hanging: 283 } } } }] },
    ...["nums", "rq", "obj", "gap", "eval"].map((r) => ({ reference: r, levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 567, hanging: 360 } } } }] })),
  ] },
  sections: [
    { properties: { page: { margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } } }, children: [...cover, ...titlePage] },
    { properties: { page: { margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 }, pageNumbers: { start: 1, formatType: NumberFormat.LOWER_ROMAN } } },
      footers: { default: footer }, children: [...abstract, ...toc, ...abbrevParas] },
    { properties: { page: { margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 }, pageNumbers: { start: 1, formatType: NumberFormat.DECIMAL } } },
      footers: { default: footer }, children: [...ch1, ...ch2, ...ch3, ...ch4, ...ch5, ...ch6, ...ch7, ...refSection] },
  ],
});
Packer.toBuffer(doc).then((b) => { fs.writeFileSync("report/Interim_Report_24440612.docx", b); console.log("written", b.length); });
