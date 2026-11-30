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
  corpus: "Corpus statistics of the formula section",
  rq1lex: "RQ1 lexical measures at word level",
  rq1cons: "RQ1 constructional and semantic restriction",
  rq2tab: "RQ2 correlation between Rényi efficiency and development F",
  distant: "Quality of the distant labels before and after the repair",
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
  if (norm(text) === norm(short)) return [cap];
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
const border = { style: BorderStyle.SINGLE, size: 4, color: "808080" };
const borders = { top: border, bottom: border, left: border, right: border };
function table(key, text, header, rows, widths, opt = {}) {
  if (TAB.indexOf(key) < 0) throw new Error("unknown table " + key);
  const total = widths.reduce((a, b) => a + b, 0);
  const sz = 24; // 12 pt throughout, per the dissertation structure
  const together = rows.length <= 10; // keep short tables on one page
  const cell = (txt, i, head, keep) => new TableCell({
    borders, width: { size: widths[i], type: WidthType.DXA },
    shading: head ? { fill: "DCE6F0", type: ShadingType.CLEAR, color: "auto" } : undefined,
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
  P("The Ayurvedic Pharmacopoeia of Sri Lanka records about seven hundred herbal formulas in Sinhala, in a register that is Sanskrit in its concepts but Sinhala in its words. Sinhala is among the lowest-resource languages in natural language processing, and no prior work has described or processed its medical register. The research problem is to establish how the structure of this register bears on the segmentation and extraction of its content. Four questions are asked: whether the register is restricted in the way a sublanguage is (RQ1); whether an intrinsic measure of segmentation quality predicts extraction performance for the Sinhala abugida (RQ2); whether the open class of ingredients is harder to extract than the closed class of indications under distant supervision (RQ3); and whether a Sanskrit-pretrained encoder helps recover Sanskrit-derived terms specifically (RQ4)."),
  P("The methodology is quantitative and comparative, with a decision rule fixed before each analysis. The formula section was digitised into a structured corpus of 701 formulas. RQ1 compares vocabulary growth, construction concentration and semantic-class separation with size-matched general-domain Sinhala under LNRE models, at word, stem and syllable level. RQ2 trains a fixed tagger over 27 segmentations with three seeds and tests a partial correlation that holds granularity constant. RQ3 trains distantly supervised taggers from the layout and reference lists and compares the two classes on unseen, out-of-list entities. RQ4 tests a model × etymology interaction against an architecture-matched control. Results are scored against human-verified gold sets with paired bootstrap intervals."),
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
const abbrevParas = abbrev.map(([a, b]) => new Paragraph({ tabStops: [{ type: TabStopType.LEFT, position: 2200 }], indent: { left: 2200, hanging: 2200 }, spacing: { after: 100 }, children: [new TextRun({ text: a, bold: true }), new TextRun({ text: `\t${b}` })] }));
// ------------------------------------------------------------------ Chapter 1
const ch1 = [
  H1("1 Introduction"),
  H2("1.1 Problem Background"),
  P("Sri Lankan traditional medicine has been written in Sinhala for centuries. Its texts record herbal formulas in a regular form: the ingredients of a remedy, how it is prepared, what it treats, the dose, and the substance it is taken with. The Ayurvedic Pharmacopoeia of Sri Lanka, published by the Department of Ayurveda, is one such source. Its formula section (pages 172–443 of Volume I) is laid out as structured entries with six fields, and the volume also carries reference lists of plant names, disease terms, minerals and units, the classical ingredient groups (*mahākaṣāya*) and a table of permitted substitutes (*pratinidhi*). This makes it a good starting point for studying the language in which the formulas are written."),
  P("Sinhala is one of the lowest-resource languages in NLP (Joshi et al., 2020) and falls outside the AI4Bharat models (Gala et al., 2023). Its treebank has one hundred sentences (Liyanage et al., 2023), its pre-trained models use news and web text (Dhananjaya et al., 2022), and no published work processes medical or Ayurvedic Sinhala."),
  H2("1.2 Problem Statement"),
  P("The formula texts are difficult in four ways, one per research question."),
  B("**The register is mixed.** Formula names and disease terms are largely Sanskrit-derived, ingredient names are largely vernacular, and all of it is written in Sinhala script and inflected as ordinary Sinhala, with thinner Tamil and Arabic strata. A typical indication is a run of Sanskrit disease terms closed by a plain Sinhala verb; a preparation is a chain of non-finite Sinhala step verbs closed by a verb of obligation (" + f("formula") + "). Whether this amounts to a *sublanguage* in the sense of Grishman and Kittredge (1986), with a closed vocabulary and a small set of constructions, has never been measured for any Sinhala register."),
  B("**The script is hard to segment.** Sinhala is an abugida whose conjunct consonants are formed with a zero-width joiner. A word costs about fifteen bytes in UTF-8 (15.3 in this corpus), and byte and code-point units fragment it badly (Petrov et al., 2023; Velayuthan and Sarveswaran, 2025). Intrinsic measures of segmentation quality have been proposed to choose a tokenizer without training a model (Zouhar et al., 2023), but whether they predict downstream quality is contested (Cognetta et al., 2024) and untested for a low-resource abugida."),
  B("**There is no labelled data.** The content of the formulas, which ingredient goes into a remedy and what it treats, is an entity-extraction problem with no training data. The layout of the Pharmacopoeia and its reference lists can supply noisy labels by distant supervision (Mintz et al., 2009; Shang et al., 2018), but the lists cover only part of the vocabulary. The register shows a sharp asymmetry: several hundred ingredient concepts against a few dozen recurring indications. Whether that structural asymmetry predicts extraction difficulty is an open question."),
  B("**A Sanskrit layer invites transfer.** Whether Sanskrit models (Nehrdich et al., 2024) help with the Sanskrit-derived part of a transliterated Sinhala register is untested."),
  P("OCR errors affect all four problems. A measured account of the register, and of what can be extracted from it without labels, is a prerequisite for any language technology for Sinhala medicine."),
  H2("1.3 Research Objectives"),
  P("The aim is to give the first measured account of a Sinhala specialised register and to determine how its structure bears on segmentation and extraction. The objectives are:"),
  N("To test whether the register is a sublanguage against size-matched general Sinhala under an LNRE model (RQ1).", "obj"),
  N("To choose the segmentation by testing whether an intrinsic measure predicts extraction performance (RQ2).", "obj"),
  N("To test whether class openness predicts distantly supervised extraction difficulty once list coverage and field position are controlled (RQ3).", "obj"),
  N("To test for an interaction between encoder pretraining and term etymology (RQ4).", "obj"),
  N("To release a knowledge graph with the corpus, reference lists, guidelines and evaluation set, within the rights of the source.", "obj"),
  H2("1.4 Research Questions"),
  N("**RQ1.** Does the Sinhala Ayurvedic formula register show the lexical and constructional restriction characteristic of a sublanguage when its vocabulary growth, construction concentration, and semantic-class separation are measured against size-matched general-domain Sinhala using abugida-appropriate units?", "rq"),
  N("**RQ2.** Across a range of vocabulary sizes at a fixed configuration, does an intrinsic measure of segmentation quality predict the register's extraction performance once sequence length is held constant?", "rq"),
  N("**RQ3.** Using the chosen representation and distant supervision, is the open ingredient class harder to extract than the corpus-defined closed indication class once reference-list coverage and field position are controlled?", "rq"),
  N("**RQ4.** On the same extraction task with script-bridged input, does a Sanskrit-pretrained encoder improve recovery of Sanskrit-derived terms specifically, rather than non-Sanskrit terms, relative to a Sinhala-pretrained baseline?", "rq"),
  H2("1.5 Scope and Limitations"),
  P("The study covers the formula section of Volume I and its reference lists. It extracts ingredients and indications, not preparation steps. The knowledge graph supports the research questions rather than being a finding."),
  P("**Limitations.** A single source; OCR errors in every measure; small gold sets (80 development and 60 test formulas); and release limited by the source's rights."),
  P("The scope fits a 15-credit project (about 1,500 notional hours): the four questions share one corpus, one annotation effort and one extraction harness (" + t("progress") + ")."),
  H2("1.6 Research Contribution and Novelty"),
  B("The first measured description of a Sinhala specialised register, at word, stem and *akṣara* level."),
  B("The first Sinhala test of an intrinsic segmentation measure against extraction with granularity controlled."),
  B("The first extraction from Sinhala medical text, a test of class openness, and a controlled test of Sanskrit transfer."),
  B("Open resources: corpus, lists, guidelines, gold sets and a knowledge graph."),
  H2("1.7 Report Structure"),
  P("Chapter 2 reviews the literature, Chapter 3 the methodology and Chapter 4 the design. Chapter 5 reports results, Chapter 6 the evaluation plan and Chapter 7 progress and timeline."),
];
// ------------------------------------------------------------------ Chapter 2
const ch2 = [
  H1("2 Literature Review"),
  P("Section 2.1 introduces the theory, Section 2.2 reviews four strands of work, Section 2.3 compares them (" + t("litcompare") + "), Section 2.4 states the gaps and Section 2.5 the variables of each question."),
  H2("2.1 Overview of Relevant Theories and Concepts"),
  P("Three bodies of theory frame the study. **Sublanguage theory** holds that language used within a narrow domain behaves as a restricted system, with a closed vocabulary, a small set of constructions and semantic classes that do not mix (Grishman and Kittredge, 1986). **Lexical statistics** supplies the means to measure such restriction when vocabulary depends on sample size, through LNRE models of the frequency distribution (Baayen, 2001). **Information-theoretic views of tokenization** treat a segmentation as a channel whose efficiency, measured by the Rényi entropy of its unit distribution, may predict how well a model learns from it (Zouhar et al., 2023). The extraction questions draw on **distant supervision**, which derives noisy labels from existing structure (Mintz et al., 2009), and on **cross-lingual transfer**, in which a model's pretraining language aids a related target (Pires et al., 2019)."),
  H2("2.2 Existing Research and Related Work"),
  H3("2.2.1 Sinhala Language Processing"),
  P("Sinhala belongs to the Indo-Aryan branch and is the language of the largest community in Sri Lanka (Gair, 1998; Chandralal, 2010). Joshi et al. (2020) place it in their lowest resource categories. The most widely used Indic resources, IndicTrans2 and the surrounding AI4Bharat work, do not cover it (Gala et al., 2023). Its dependency treebank has one hundred sentences (Liyanage et al., 2023). Its pre-trained models (SinBERT) were trained on news and web text (Dhananjaya et al., 2022), and a survey describes the field as small and scattered (de Silva, 2019). Named entity recognition for Sinhala exists, from the Ananya system built on conditional random fields and maximum entropy (Manamini et al., 2016), through finer-grained tag sets (Azeez and Ranathunga, 2020), to a recent multi-way parallel benchmark (Ranathunga et al., 2025). All of it is general in domain; none of it addresses medical text. The closest Ayurvedic work structures a semi-structured *Sanskrit* text (the Bhāvaprakāśa) into a manually annotated knowledge graph (Terdalkar et al., 2023), but no work processes Ayurvedic text written in Sinhala."),
  H3("2.2.2 Sublanguages and Lexical Statistics"),
  P("Temnikova et al. (2014) made sublanguage criteria measurable (closure, vocabulary growth) for a non-Latin clinical register. Comparisons are valid only at equal size or under an LNRE model (Baayen, 2001); Baayen (1996) uses P = V₁/N to show specialisation, and Evert and Baroni (2007) interpolate baselines down rather than extrapolate. None has been applied at sub-word units of an abugida."),
  H3("2.2.3 Segmentation of Abugida Scripts"),
  P("Token costs differ sharply across languages, to Sinhala's disadvantage (Petrov et al., 2023; Ahia et al., 2023). Grapheme Pair Encoding improves Sinhala and Tamil on general text (Velayuthan and Sarveswaran, 2025). Zouhar et al. (2023) proposed Rényi efficiency as an intrinsic predictor, tested on translation; Cognetta et al. (2024) showed it can be gamed, Wegmann et al. (2025) that it predicts only within a bounded range, and Schmidt et al. (2024) that compression is not what makes a tokenizer good. Goldman et al. (2024) separated compression from capacity by varying tokenizer training data, the design of this project's follow-up. Byte-level models avoid tokenization at the cost of length (Clark et al., 2022; Xue et al., 2022) and lead for Sanskrit (Nehrdich et al., 2024)."),
  H3("2.2.4 Distantly Supervised Entity Extraction"),
  P("Distant supervision labels data from existing structure (Mintz et al., 2009; Ratner et al., 2017). Because dictionaries miss entities, Peng et al. (2019) treat unmatched spans as unlabelled (positive–unlabelled learning); Shang et al. (2018) and Meng et al. (2021) add dictionary tagging and self-training, and Jia et al. (2021) apply the idea to Chinese medicine prescriptions. NER scores largely reflect memorisation (Augenstein et al., 2017; Fu et al., 2020), so Taillé et al. (2021) separate *retention* from *extraction*."),
  H3("2.2.5 Cross-Lingual Transfer from Related Languages"),
  P("Multilingual encoders transfer across scripts and languages even without shared vocabulary (Pires et al., 2019). This makes an overall score gap weak evidence of transfer from a specific related language. Micallef et al. (2024) treat Maltese as code-switching between its Semitic and Romance strata and test transfer on the related portion alone. That logic fits a register with a Sanskrit stratum, if a term's etymology can be labelled. ByT5-Sanskrit (Nehrdich et al., 2024) supplies a strong Sanskrit-pretrained byte-level model, and ISO 15919 transliteration bridges Sinhala script into a common Latin representation (International Organization for Standardization, 2001). Transliteration into a shared script aids transfer when the model was pretrained on that form (Moosa et al., 2023; Xhelili et al., 2024)."),
  H2("2.3 Comparative Analysis"),
  P(t("litcompare") + " compares the main prior work by strand and the limitation this project addresses."),
];
const litRows = [
  ["Terdalkar et al. (2023)", "Manual Ayurvedic knowledge graph", "Sanskrit (Bhāvaprakāśa)", "No Sinhala; no extraction model", "KG / RQ3"],
  ["Grishman and Kittredge (1986); Temnikova et al. (2014)", "Sublanguage criteria; closure and growth measures", "English/Bulgarian clinical text", "Word level; no abugida", "RQ1"],
  ["Baayen (1996, 2001); Evert and Baroni (2007)", "LNRE models; productivity P; interpolation", "General corpora", "No abugida sub-word units", "RQ1"],
  ["Zouhar et al. (2023)", "Rényi efficiency predicts downstream quality", "Machine translation, high-resource", "MT only; granularity not controlled", "RQ2"],
  ["Cognetta et al. (2024); Wegmann et al. (2025); Goldman et al. (2024); Schmidt et al. (2024)", "Limits of intrinsic measures", "Synthetic, English and multilingual", "No abugida; no extraction", "RQ2"],
  ["Velayuthan and Sarveswaran (2025)", "Grapheme Pair Encoding for Sinhala/Tamil", "General-domain text", "General text; no extrinsic test", "RQ2"],
  ["Peng et al. (2019); Shang et al. (2018); Meng et al. (2021); Jia et al. (2021)", "Distant / PU-learning NER", "English biomedical; Chinese", "No class-openness test", "RQ3"],
  ["Augenstein et al. (2017); Taillé et al. (2021)", "Retention vs extraction in evaluation", "English NER/RE", "Not applied to structure", "RQ3"],
  ["Manamini et al. (2016); Azeez and Ranathunga (2020); Ranathunga et al. (2025)", "Sinhala NER systems and benchmark", "News/general Sinhala", "General domain only", "RQ3"],
  ["Nehrdich et al. (2024)", "ByT5-Sanskrit, unified Sanskrit model", "Sanskrit", "Transfer to related languages untested", "RQ4"],
  ["Pires et al. (2019); Micallef et al. (2024)", "Cross-script transfer; stratum-level test", "mBERT; Maltese", "No Sanskrit–Sinhala; architecture uncontrolled", "RQ4"],
  ["Dhananjaya et al. (2022)", "SinBERT; Sinhala PLM comparison", "News/web classification", "General domain only", "RQ4 baseline"],
];
ch2.push(...table("litcompare", "Comparison of the main prior work by research strand: approach, data, and the limitation this project addresses.", ["Work", "Approach / claim", "Language / data", "Limitation addressed here", "RQ"], litRows, [2100, 1900, 1500, 2526, 1000], { size: 18 }));
ch2.push(
  P("The strands form a taxonomy on two axes: representation (words, linguistic sub-word units, learned subwords, bytes) and supervision (dictionary lookup, distant or positive–unlabelled labels, gold labels). This project sits at the low-resource end of both, asking where on the first the register is best served (RQ2) and how far the second carries without gold (RQ3)."),
  H2("2.4 Identification of Research Gaps"),
  P("The review identifies one gap per question."),
  N("**No Sinhala register has been described in sublanguage terms**, and the measures are untested on an abugida (RQ1).", "gap"),
  N("**The intrinsic–extrinsic link for segmentation is untested on extraction**, and prior tests rarely control granularity (Zouhar et al., 2023; Goldman et al., 2024) (RQ2).", "gap"),
  N("**No extraction exists for Sinhala medical text**, nor a test of class openness with retention separated (RQ3).", "gap"),
  N("**Transfer to a mixed register is untested at the related stratum** with architecture controlled (Micallef et al., 2024) (RQ4).", "gap"),
  H2("2.5 Theoretical Framework"),
  P("Register structure is the explanatory variable; segmentation and extraction behaviour the outcome."),
  B("**RQ1.** Independent: source and counting unit. Dependent: V, P, β, α, construction coverage, JSD. Controlled: sample size."),
  B("**RQ2.** Independent: Rényi efficiency. Dependent: micro-F. Controlled: units per word, vocabulary size, tagger, epochs, seeds."),
  B("**RQ3.** Independent: entity class. Dependent: F. Controlled: list membership, seen/unseen, field position, frequency."),
  B("**RQ4.** Independent: pretraining × etymology. Dependent: F. Controlled: architecture, script, seeds."),
);
// ------------------------------------------------------------------ Chapter 3
const ch3 = [
  H1("3 Research Methodology"),
  H2("3.1 Research Methodology and Design"),
  P("The research is experimental and quantitative. Each question has a baseline or control and a decision rule fixed in advance (Dror et al., 2018; " + t("rqmap") + ")."),
];
ch3.push(...table("rqmap", "Methodological design per research question: measurement, comparison, and pre-registered decision rule.", ["RQ", "Measurement", "Comparison / control", "Decision rule"], [
  ["RQ1", "V, P, Heaps β, ZM α, forms per stem; closing-predicate and process-verb concentration; JSD between field vocabularies", "Size-matched Wikipedia and news (primary); order papers (control); sinhala-commons web and Health (robustness)", "Restricted on a measure only if the register's interval lies below every primary baseline, under both interval kinds, at every unit"],
  ["RQ2", "Rényi efficiency (α = 2.5) of each segmentation; dev micro-F of a fixed BiLSTM", "27 segmentations × 3 seeds; partial correlation given sequence length and vocabulary size", "Accept the measure only if the partial-ρ CI excludes zero and a length-only proxy does not correlate"],
  ["RQ3", "Entity-level P/R/F by class, split by reference-list membership and seen/unseen in training", "Ingredient vs indication; dictionary-lookup baseline", "Openness effect only if ΔF among out-of-list unseen entities has a CI excluding zero"],
  ["RQ4", "F by etymology (Sanskrit-derived vs other)", "ByT5-Sanskrit vs byt5-base (architecture-matched) and SinBERT", "Transfer only if the model × etymology interaction CI excludes zero against the matched control"],
], [700, 2800, 2700, 2826], { size: 18 }));
ch3.push(
  H2("3.2 Data Collection and Generation"),
  P("The formula section was digitised with an existing OCR and layout pipeline into six fields (name, constituents, indication, preparation, vehicle, dosage); removing fragments and duplicates left 701 formulas (" + t("corpus") + "). Reference lists come from the corpus and the volume's own lists; the closed indication set is the 84 terms in at least five formulas, with ICD-11 TM2 as an external anchor (World Health Organization, 2025)."),
);
ch3.push(...table("corpus", "Corpus statistics of the formula section after cleaning.", ["Property", "Value"], [
  ["Formulas (named, deduplicated)", "701 (pp. 172–443)"],
  ["Tokens (all / lexical)", "61,707 / 46,656"],
  ["Lexical word types; hapax share", "6,692; 56.4% of types occur once"],
  ["Bytes per lexical word (UTF-8)", "15.3"],
  ["Field presence", "name 100%, constituents 99.3%, indication 96.9%, preparation 63.3%, vehicle 50.5%, dosage 48.4%"],
  ["Ingredient mentions", "10,466 (14.9 per formula); 2,959 distinct surfaces; 44.6% of mentions in the reference list"],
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
  ], "Formula 37, {si:භූනිම්බාදි චූර්ණ} (bhūnimbādi cūrṇa, p. 236): the source layout and the structured fields the extraction targets. The indication is a run of eight Sanskrit-derived disease terms closed by one Sinhala verb ({si:නස යි}, “destroys”); the five constituents are vernacular plant names; each quantity is recorded in a traditional unit and in grams."),
  P("**Baselines.** Sinhala Wikipedia (1.5 million tokens) and NLPC-UOM news (254,000 tokens) are primary; deduplicated parliamentary order papers (11,432 tokens) are a restricted control. Two *sinhala-commons* samples, web text and its *Health* register, were added as robustness checks; Health separates register from medical subject matter."),
  P("**Annotation.** The development set (80 formulas) was pre-annotated by a large language model following the written BIO guidelines and then verified and corrected by the author; it informed the label repairs. A disjoint, page-stratified test set of 60 formulas is held out from all decisions, will be verified before use and scored once. Agreement will be reported as raw agreement and Gwet's AC1 (Gwet, 2008; Wongpakaran et al., 2013)."),
  H2("3.3 Experimental Setup"),
  P("Training runs on Colab GPUs (T4, L4, A100); analyses on a CPU workstation. The stack is Python 3 with PyTorch, Hugging Face Transformers, SentencePiece, NumPy and SciPy. Seeds, tagger and the 30-epoch budget are fixed, so only the segmentation (RQ2) or encoder (RQ4) varies."),
  H2("3.4 Algorithm and System Design"),
  H3("3.4.1 RQ1: Register Characterisation"),
  P("**Lexical.** V, P = V₁/N, Heaps β, Zipf–Mandelbrot α and forms per stem at word, stem and *akṣara* level, with baselines interpolated to the register's size (Baayen, 2001; Evert and Baroni, 2007). Each carries a parametric LNRE bootstrap interval and a document-subsampling interval at half size."),
  P("**Constructional and semantic.** Closing-predicate coverage and long non-finite verb chains on clause-matched samples; Jensen–Shannon divergence between field vocabularies against a layout-preserving null and Wikipedia slices. **OCR sensitivity:** measures are recomputed without OCR-suspect formulas."),
  H3("3.4.2 RQ2: Segmentation and the Intrinsic Measure"),
  P("Twenty-seven segmentations were compared: five fixed units (byte, code point, grapheme, *akṣara* and word), plus BPE and Unigram tokenizers (SentencePiece) at vocabulary sizes from 500 to 16,000, trained either on the register alone or on the register plus Wikipedia. For each segmentation the Rényi efficiency (α = 2.5) of its unit distribution is computed (Zouhar et al., 2023). A fixed character-level BiLSTM tagger is then trained with three seeds on the 561 training formulas and scored on the development gold at a pre-registered epoch. The test is the partial rank correlation between Rényi efficiency and F, controlling for units per word and vocabulary size, with a bootstrap interval. If no partial interval excludes zero, the measure is rejected and the pipeline defaults to a grapheme-aware unit, as the proposal specifies."),
  H3("3.4.3 RQ3: Distantly Supervised Extraction"),
  P("**Labels.** A list match in its home field is positive; unmatched tokens are unlabelled, not negative (Peng et al., 2019). The repair after the pilot (Section 5.3) adds corpus-wide negatives, guideline span rules and removal of function-word homographs, none tuned on a model score."),
  P("**Model.** A BiLSTM over the RQ2 representation, with field markers removed and fields shuffled so type cannot be read from layout."),
  H3("3.4.4 RQ4: Cross-Lingual Transfer"),
  P("Input is transliterated into IAST (ISO 15919; International Organization for Standardization, 2001), and four encoders are fine-tuned with three seeds: ByT5-Sanskrit (Nehrdich et al., 2024); its parent byt5-base (Xue et al., 2022) as the architecture-matched control; and SinBERT (Dhananjaya et al., 2022) on Sinhala script and on IAST."),
  P("Etymology comes from Monier-Williams headwords via SLP1, with a strict tatsama variant. The evidence is the interaction (F_Sanskrit − F_other) for ByT5-Sanskrit minus that for the control (Pires et al., 2019; Micallef et al., 2024)."),
  H2("3.5 Implementation Details"),
  P("Python modules regenerate every output with one command: **corpus** (corpus and lists), **rq1/lnre** (register analysis), **experiments/tagger** (segmenters, BiLSTM), **ner_data** (distant labels), **annotation/evalkit** (gold, agreement, bootstrap), **rq4_models** (encoders) and **kg_build** (knowledge graph, as JSON Lines and RDF with provenance). Runs are committed as they finish; *akṣara* segmentation follows Unicode grapheme rules with the zero-width joiner kept in conjuncts."),
  H2("3.6 Evaluation Metrics"),
  B("**RQ1:** V, P, β, α (Baayen, 2001), construction coverage and Jensen–Shannon divergence."),
  B("**RQ2:** Rényi efficiency (Zouhar et al., 2023) and development micro-F."),
  B("**RQ3–RQ4:** entity-level P, R and F (exact and overlap match), split by seen and unseen (Augenstein et al., 2017)."),
  B("**Annotation:** raw agreement and Gwet's AC1, stable under skewed labels (Gwet, 2008)."),
  H2("3.7 Evaluation Procedure"),
  P("**RQ1:** equal-size intervals under the rule of " + t("rqmap") + ". **RQ2:** three seeds at the pre-registered epoch, with a bootstrapped partial correlation. **RQ3:** the out-of-list, unseen, home-field cell by paired bootstrap over formulas (Berg-Kirkpatrick et al., 2012; Taillé et al., 2021), with frequency strata and a dictionary baseline. **RQ4:** the interaction per seed, pooled, by type and on unseen terms. Intervals are resampled (Efron and Tibshirani, 1993) and reported instead of p-values."),
);
// ------------------------------------------------------------------ Chapter 4
const ch4 = [
  H1("4 Research Design"),
  P(f("design") + " shows the design: one corpus feeds four analyses in sequence. RQ1 describes the material, RQ2 fixes the representation, RQ3 extracts with it and RQ4 swaps encoders; the knowledge graph is built from RQ3's output."),
  ...figure("design", "report/fig/fig_design.png", 6.0, "High-level research design: one structured corpus feeds the four research questions in sequence, with external baselines for RQ1 and gold evaluation sets for RQ2–RQ4."),
  H2("4.1 Data Splits and Evaluation Protocol"),
  P(f("protocol") + " shows the splits, fixed after the pilot and before any reported run."),
  B("**RQ2** trains on 561 formulas and selects on the development gold."),
  B("**RQ3 and RQ4 (planned)** train on 641 formulas and are scored once on the blind test gold."),
  B("**Epoch budget:** 30, from the pilot plateau; epochs 20 and 40 are a sensitivity check."),
  ...figure("protocol", "report/fig/fig_protocol.png", 6.3, "Data splits and evaluation protocol. RQ2 decisions use the development gold; the RQ3 and RQ4 answers (planned) use the blind test gold, scored once."),
];
// ------------------------------------------------------------------ Chapter 5
const ch5 = [
  H1("5 Preliminary Results and Discussion"),
  P("This chapter reports Phases 1 and 2: RQ1, RQ2 and the extraction pilot. RQ3 and RQ4 are planned (Chapter 6). RQ2 is scored on the author-verified development gold."),
  H2("5.1 RQ1: The Register Is a Sublanguage, by Measure"),
  P(t("rq1lex") + " and " + f("rq1") + " give the word-level results. At half size the register has 4,351–4,563 types against 7,143–9,217 (Wikipedia) and 7,362–7,895 (news), about half their productivity and a lower Heaps exponent. The near-topic Health register is far less restricted, so **the restriction belongs to the register, not to medical subject matter.**"),
];
ch5.push(...table("rq1lex", "RQ1 lexical measures at word level (95% document-subsampling intervals at N/2 = 23,328 tokens).", ["Measure", "Register", "Wikipedia", "News", "Commons Health", "Verdict"], [
  ["Types V(N/2)", "4,351–4,563", "7,143–9,217", "7,362–7,895", "7,325–7,623", "restricted"],
  ["Productivity P", "0.106–0.114", "0.189–0.265", "0.193–0.214", "0.205–0.217", "restricted"],
  ["Heaps β", "0.659–0.669", "0.750–0.801", "0.750–0.765", "0.754–0.762", "restricted"],
  ["Forms per stem", "1.116–1.129", "1.186–1.236", "1.219–1.245", "—", "restricted"],
], [1700, 1450, 1450, 1450, 1500, 1476]));
ch5.push(
  ...figure("rq1", "report/fig/fig_rq1.png", 6.0, "RQ1 lexical intervals at word level: the formula register against four general-domain Sinhala baselines, including the near-topic Health register (document subsampling at N/2)."),
  P("The verdict depends on the unit. The register is restricted on every measure at word and stem level. At *akṣara* level it is restricted on V, β and α but not on productivity: its interval for P [0.0030, 0.0037] overlaps that of news [0.0034, 0.0042]. Under the strict all-units rule, the verdict on P is therefore *not restricted*. The vocabulary is closed in words, while new syllable types keep appearing about as often as in news. This fits a Sanskrit-heavy register that coins long compounds from an ordinary syllable inventory. It also shows that the counting unit matters for abugidas, which no previous sublanguage study has had to address. The administrative control (parliamentary order papers, deduplicated to 11,432 tokens because 55% of its lines were verbatim repeats) is more restricted than the register at matched size (V = 2,288 against 2,944; P = 0.063 against 0.156), so the formula register sits between general Sinhala and boilerplate administrative text."),
);
ch5.push(...table("rq1cons", "RQ1 constructional and semantic restriction (95% intervals for the register).", ["Measure", "Register", "Wikipedia", "News"], [
  ["Top-10 two-word closers cover … of indication clauses", "38.6% [36.2, 41.0]", "5.9–8.3%", "7.2–10.0%"],
  ["Sentences with ≥ 3 non-finite verbs", "37.2% [34.1, 40.9]", "2.8–5.4%", "6.8–10.7%"],
  ["Top-20 process verbs cover … of non-finite tokens", "92.2% [91.0, 93.5]", "43–52%", "56–63%"],
  ["JSD between ingredient and indication vocabularies", "0.804 [0.794, 0.856]", "random slices 0.446–0.615", "layout null 0.292–0.325"],
], [3800, 1800, 1700, 1726]));
ch5.push(
  P("Both constructions are restricted against both baselines (" + t("rq1cons") + "), and against the commons baselines (Health: 6–9% closer coverage, 5–8% of sentences with long verb chains). The closing predicate {si:නස යි} (“destroys”) alone closes 259 of 1,366 indication clauses. The semantic classes are separated beyond what both the layout and ordinary topical variation produce: only 16% of indication word types ever occur in the ingredient field. OCR errors inflate the register's vocabulary, so they work against the restriction verdict. On the 151 formulas with no OCR-suspect token, V, P and β remain restricted. **RQ1 answer:** restricted lexically at word and stem level, constructionally and semantically, but not in syllable-level productivity; reported by measure as the proposal specifies."),
  H2("5.2 RQ2: The Intrinsic Measure Cannot Be Separated from Granularity"),
  P("Segmentation matters only slightly: across 27 segmentations ANOVA gives F = 3.72 (p = 2.3 × 10⁻⁵), but the between-segmentation SD (0.0074) matches the seed SD (0.0066). F peaks at 1.5–3 units per word (" + f("rq2") + ")."),
  ...figure("rq2", "report/fig/fig_rq2.png", 6.3, "RQ2: development F of the 27 segmentations (3 seeds) against granularity (left) and Rényi efficiency (right). F peaks at medium granularity; in this sweep Rényi efficiency moves almost in lockstep with granularity, so the two cannot be separated."),
);
ch5.push(...table("rq2", "RQ2 correlation between Rényi efficiency and development F (Spearman ρ, 95% bootstrap intervals).", ["Subset", "Raw ρ", "Partial ρ | length, vocabulary", "Length-only proxy"], [
  ["Primary: BPE + Wikipedia, 6 sizes", "0.83 [0.00, 1.00]", "not computable (ranks identical to units per word)", "−0.28 [−0.38, 1.00]"],
  ["Pooled: 22 subword configurations", "0.51 [0.08, 0.85]", "−0.03 [−0.54, 0.38]", "0.12 [−0.28, 0.58]"],
  ["All 27 segmentations", "0.56 [0.20, 0.82]", "0.55 [−0.40, 0.84]; 0.04 without byte", "0.25 [−0.14, 0.58]"],
], [3000, 1800, 2400, 1826]));
ch5.push(
  P("Rényi efficiency correlates with F in the raw data, but in this sweep it is almost a function of granularity (" + t("rq2") + "). In the primary six-point sweep its ranks are identical to those of units per word, so the partial correlation is not computable. In the pooled 22 configurations the covariates explain 99.4% of its rank variance, and the smallest partial correlation detectable at 80% power is about 0.59. The all-segmentation value (0.55) is driven by the byte configuration and falls to 0.04 without it. No partial interval excludes zero, so the pre-registered rule does not accept the measure, and the pipeline adopts the grapheme-aware default, *akṣara* (F = 0.842 ± 0.009). The measure's own choice would have scored 0.837. The best configuration (Unigram-500 with Wikipedia, 0.851) is 0.009 above *akṣara*, about 1.4 seed standard deviations, and the top configurations reorder at epochs 20 and 40."),
  P("**RQ2 answer (preliminary): not identifiable in this design.** A natural vocabulary-size sweep moves Rényi efficiency and granularity together, so it cannot show whether the measure predicts extraction beyond granularity. This is consistent with Wegmann et al. (2025) and Schmidt et al. (2024), but it is not yet a negative result. The follow-up varies the tokenizer's training data at fixed vocabulary sizes, so that Rényi efficiency changes while granularity is held constant (Goldman et al., 2024; Chapter 6)."),
  H2("5.3 Pilot Extraction and the Distant-Label Repair"),
  P("Before the RQ2 sweep, a pilot trained one BiLSTM per segmentation on the non-development formulas and scored it on the development gold at checkpoint epochs. The score against the distant labels kept rising (0.92 at epoch 40) while the score against the gold fell after epoch 5 (from about 0.70 to 0.63–0.65): the model was memorising label noise. A field-by-field breakdown located the cause. In their home fields the labels were sound, but outside them every unmatched token had been masked, so prose carried no negatives at all, and ingredient precision in preparation text fell to 0.16 (378 predicted spans against 139 gold). This is a positive–unlabelled failure of the label design (Peng et al., 2019)."),
  P("The repair (Section 3.4.3) improved the labels (" + t("distant") + "; " + f("pilot") + " shows the pilot). Development F now plateaus at epochs 20–30, which fixed the 30-epoch budget, and a fresh test set was drawn because the development set informed the repair."),
  ...table("distant", "Quality of the distant labels against the development gold before and after the repair (labelled regions).", ["Measure", "Before repair", "After repair"], [
    ["Ingredient F (all / home field / away)", "0.874 / 0.903 / 0.691", "0.907 / 0.927 / 0.791"],
    ["Indication F (home field)", "0.803", "0.896"],
    ["Share of tokens labelled", "69%", "85%"],
    ["Token accuracy in labelled regions", "0.923", "0.955"],
  ], [4200, 2400, 2426]),
  ...figure("pilot", "report/fig/fig_pilot.png", 5.8, "Pilot before the repair: micro-F against the distant labels (dashed) keeps rising while micro-F against the development gold (solid) stays near 0.65 and, for three of the four segmentations, falls after the first few epochs."),
  H2("5.4 Threats to Validity"),
  B("**Single verified annotator.** The development gold was model pre-annotated and verified by the author only, sharing conventions with the label rules; such annotation needs human validation (Gilardi et al., 2023; Tan et al., 2024; Bavaresco et al., 2025). A second-annotator study is the first remaining task."),
  B("**Development fitting.** The label repairs saw the development set; the fresh test set guards RQ3 and RQ4."),
  B("**Small sets.** Intervals will be wide for indications; RQ3 reports its minimum detectable difference."),
  B("**RQ2 design** cannot separate the measure from granularity; Chapter 6 redesigns it."),
  B("**OCR and a single source.** OCR works against restriction, and findings describe this pharmacopoeia only."),
);
// ------------------------------------------------------------------ Chapter 6
const ch6 = [
  H1("6 Evaluation Plan"),
  P("Each claim has a measurement, a comparison and a negative outcome fixed in advance (" + t("evalplan") + ")."),
];
ch6.push(...table("evalplan", "Evaluation plan: what is evaluated, how, against what, and its status at the interim stage.", ["Item", "Metric", "Benchmark / data", "Status"], [
  ["RQ1 register restriction", "Intervals for V, P, β, α; constructions; JSD", "Wikipedia, news, order papers, commons", "Done"],
  ["RQ2 intrinsic measure", "Partial ρ; bootstrap and permutation", "Dev gold; 6–8 fixed-size tokenizers × 3 seeds", "Sweep done; redesign Dec"],
  ["RQ3 class openness", "Entity F by class, list, seen, field; paired bootstrap ΔF", "Test gold (60)", "Planned (Jan–Mar)"],
  ["RQ4 transfer", "Model × etymology interaction", "Test gold; MW etymology labels", "Planned (Feb–Mar)"],
  ["Gold reliability", "Raw agreement; Gwet's AC1", "Second annotator on 15–20 dev formulas", "Planned (Dec–Jan)"],
  ["Knowledge graph", "Coverage; merge precision", "All 701 formulas", "Planned after RQ3 (Mar–Apr)"],
], [2100, 2700, 2300, 1926], { size: 18 }));
ch6.push(
  H2("6.1 Remaining Evaluation"),
  P("RQ3, RQ4 and gold verification follow Section 3.7. The **RQ2 redesign** trains six to eight tokenizers at fixed sizes on different data (register only, plus 10% or 100% Wikipedia, Wikipedia only), so Rényi efficiency varies with granularity held (Goldman et al., 2024), scored with three seeds and permutation inference."),
);
// ------------------------------------------------------------------ Chapter 7
const ch7 = [
  H1("7 Current Progress and Project Timeline"),
  P("Phases 1 and 2 are complete and Phase 3 has begun: guidelines, development set, pilot, repaired labels and test set are in place (" + t("progress") + ", " + f("timeline") + "). An independent critical review led to the corrections in Chapter 5. The open Phase 1 item, second-annotator validation, is the first task for December."),
];
ch7.push(...table("progress", "Progress against the proposal's phases and deliverables.", ["Phase / deliverable (proposal)", "Planned months", "Status at interim", "Evidence"], [
  ["Ph1: corpus, baselines, register analysis, pilot annotation", "1–3", "Complete; agreement study open", "Corpus; RQ1 results"],
  ["Ph2: segmentation levels and sweep (RQ2)", "3–6", "Sweep complete; redesign planned", "27 × 3 runs; akṣara adopted"],
  ["Ph3: guidelines, gold sets, extraction (RQ3)", "5–9", "Started", "Guidelines; dev set; pilot; test set drawn"],
  ["Ph4: cross-lingual transfer (RQ4)", "8–10", "Planned", "Encoders and etymology labels prepared"],
  ["Ph5: consolidation, knowledge graph, dissertation", "9–12", "Planned", "Findings document maintained"],
  ["D3: evaluation set and guidelines", "—", "Built; agreement pending", "Review tool ready"],
  ["D5: cleaned corpus and reference lists", "—", "Built; release pending rights", "Rights of the source to be confirmed"],
], [2500, 1400, 2300, 2826], { size: 18 }));
ch7.push(
  ...figure("timeline", "report/fig/fig_timeline.png", 6.3, "Project timeline: the proposal's planned phases (light bars) and work completed by the interim stage (dark bars), with the remaining work for December 2026 to July 2027."),
  H2("7.1 Refined Plan for the Remaining Period"),
  B("**Dec 2026 – Jan 2027:** test-gold verification; second-annotator study (AC1); RQ2 redesign runs."),
  B("**Jan – Mar 2027:** RQ3 extraction and analysis; RQ4 encoder comparison."),
  B("**Mar – Apr 2027:** error analysis, knowledge graph and resource release."),
  B("**Apr – Jul 2027:** dissertation writing and submission."),
);
ch7.push(...table("risks", "Principal risks and mitigations.", ["Risk", "Likelihood / impact", "Mitigation"], [
  ["Gold verification changes labels materially", "Medium / high", "Verify before RQ3/RQ4; one-command reruns"],
  ["No second annotator available in time", "Medium / medium", "Recruit in December; smaller expert sample"],
  ["Rights of the source restrict release", "Medium / medium", "Release code and statistics; corpus on permission"],
], [3000, 1800, 4226], { size: 18 }));
// ------------------------------------------------------------------ References (Harvard)
const refs = [
  "Bavaresco, A. et al. (2025) 'LLMs instead of human judges? A large scale empirical study across 20 NLP evaluation tasks', in *Proceedings of the 63rd Annual Meeting of the Association for Computational Linguistics (Volume 2: Short Papers)*. Vienna: Association for Computational Linguistics, pp. 238–255.",
  "Fu, J., Liu, P., Zhang, Q. and Huang, X. (2020) 'Rethinking generalization of neural models: a named entity recognition case study', in *Proceedings of the AAAI Conference on Artificial Intelligence*, 34(05). New York: AAAI Press.",
  "Gilardi, F., Alizadeh, M. and Kubli, M. (2023) 'ChatGPT outperforms crowd workers for text-annotation tasks', *Proceedings of the National Academy of Sciences*, 120(30), e2305016120.",
  "Goldman, O., Caciularu, A., Eyal, M., Cao, K., Szpektor, I. and Tsarfaty, R. (2024) 'Unpacking tokenization: evaluating text compression and its correlation with model performance', in *Findings of the Association for Computational Linguistics: ACL 2024*. Bangkok: Association for Computational Linguistics, pp. 2274–2286.",
  "Moosa, I.M., Akhter, M.E. and Habib, A.B. (2023) 'Does transliteration help multilingual language modeling?', in *Findings of the Association for Computational Linguistics: EACL 2023*. Dubrovnik: Association for Computational Linguistics, pp. 670–685.",
  "Schmidt, C.W., Reddy, V., Zhang, H., Alameddine, A., Uzan, O., Pinter, Y. and Tanner, C. (2024) 'Tokenization is more than compression', in *Proceedings of the 2024 Conference on Empirical Methods in Natural Language Processing*. Miami: Association for Computational Linguistics, pp. 678–702.",
  "Tan, Z. et al. (2024) 'Large language models for data annotation and synthesis: a survey', in *Proceedings of the 2024 Conference on Empirical Methods in Natural Language Processing*. Miami: Association for Computational Linguistics, pp. 930–957.",
  "Terdalkar, H., Bhattacharya, A., Dubey, M., Ramamurthy, S. and Singh, B.N. (2023) 'Semantic annotation and querying framework based on semi-structured Ayurvedic text', in *Proceedings of the Computational Sanskrit & Digital Humanities track, 18th World Sanskrit Conference*. Canberra: Association for Computational Linguistics, pp. 155–173.",
  "Xhelili, O., Liu, Y. and Schütze, H. (2024) 'Breaking the script barrier in multilingual pre-trained language models with transliteration-based post-training alignment', in *Findings of the Association for Computational Linguistics: EMNLP 2024*. Miami: Association for Computational Linguistics, pp. 11283–11296.",
  "Ahia, O., Kumar, S., Gonen, H., Kasai, J., Mortensen, D., Smith, N. and Tsvetkov, Y. (2023) 'Do all languages cost the same? Tokenization in the era of commercial language models', in *Proceedings of the 2023 Conference on Empirical Methods in Natural Language Processing*. Singapore: Association for Computational Linguistics, pp. 9904–9923.",
  "Augenstein, I., Derczynski, L. and Bontcheva, K. (2017) 'Generalisation in named entity recognition: a quantitative analysis', *Computer Speech & Language*, 44, pp. 61–83.",
  "Azeez, R. and Ranathunga, S. (2020) 'Fine-grained named entity recognition for Sinhala', in *2020 Moratuwa Engineering Research Conference (MERCon)*. Moratuwa: IEEE.",
  "Baayen, R.H. (1996) 'The effect of lexical specialization on the growth curve of the vocabulary', *Computational Linguistics*, 22(4), pp. 455–480.",
  "Baayen, R.H. (2001) *Word frequency distributions*. Dordrecht: Kluwer Academic Publishers.",
  "Berg-Kirkpatrick, T., Burkett, D. and Klein, D. (2012) 'An empirical investigation of statistical significance in NLP', in *Proceedings of the 2012 Joint Conference on Empirical Methods in Natural Language Processing and Computational Natural Language Learning*. Jeju Island: Association for Computational Linguistics, pp. 995–1005.",
  "Chandralal, D. (2010) *Sinhala*. Amsterdam: John Benjamins.",
  "Clark, J.H., Garrette, D., Turc, I. and Wieting, J. (2022) 'Canine: pre-training an efficient tokenization-free encoder for language representation', *Transactions of the Association for Computational Linguistics*, 10, pp. 73–91.",
  "Cognetta, M., Zouhar, V., Moon, S. and Okazaki, N. (2024) 'Two counterexamples to tokenization and the noiseless channel', in *Proceedings of the 2024 Joint International Conference on Computational Linguistics, Language Resources and Evaluation (LREC-COLING 2024)*. Torino: ELRA and ICCL, pp. 16897–16906.",
  "de Silva, N. (2019) *Survey on publicly available Sinhala natural language processing tools and research*. arXiv:1906.02358.",
  "Dhananjaya, V., Demotte, P., Ranathunga, S. and Jayasena, S. (2022) 'BERTifying Sinhala: a comprehensive analysis of pre-trained language models for Sinhala text classification', in *Proceedings of the Thirteenth Language Resources and Evaluation Conference*. Marseille: European Language Resources Association, pp. 7377–7385.",
  "Dror, R., Baumer, G., Shlomov, S. and Reichart, R. (2018) 'The hitchhiker's guide to testing statistical significance in natural language processing', in *Proceedings of the 56th Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers)*. Melbourne: Association for Computational Linguistics, pp. 1383–1392.",
  "Efron, B. and Tibshirani, R.J. (1993) *An introduction to the bootstrap*. New York: Chapman & Hall.",
  "Evert, S. and Baroni, M. (2007) 'zipfR: word frequency distributions in R', in *Proceedings of the 45th Annual Meeting of the Association for Computational Linguistics, Companion Volume*. Prague: Association for Computational Linguistics, pp. 29–32.",
  "Gair, J.W. (1998) *Studies in South Asian linguistics: Sinhala and other South Asian languages*. New York: Oxford University Press.",
  "Gala, J., Chitale, P.A., Raghavan, A.K., Doddapaneni, S., Gumma, V., Kumar, A., Nawale, J., Sujatha, A., Puduppully, R., Raghavan, V., Kumar, P., Khapra, M.M., Dabre, R. and Kunchukuttan, A. (2023) 'IndicTrans2: towards high-quality and accessible machine translation models for all 22 scheduled Indian languages', *Transactions on Machine Learning Research*. arXiv:2305.16307.",
  "Grishman, R. and Kittredge, R. (eds.) (1986) *Analyzing language in restricted domains: sublanguage description and processing*. Hillsdale, NJ: Lawrence Erlbaum Associates.",
  "Gwet, K.L. (2008) 'Computing inter-rater reliability and its variance in the presence of high agreement', *British Journal of Mathematical and Statistical Psychology*, 61(1), pp. 29–48.",
  "International Organization for Standardization (2001) *ISO 15919:2001. Information and documentation — transliteration of Devanagari and related Indic scripts into Latin characters*. Geneva: ISO.",
  "Jia, Q., Zhang, D., Xu, H. and Xie, Y. (2021) 'Extraction of traditional Chinese medicine entity: design of a novel span-level named entity recognition method with distant supervision', *JMIR Medical Informatics*, 9(6), e28219.",
  "Joshi, P., Santy, S., Budhiraja, A., Bali, K. and Choudhury, M. (2020) 'The state and fate of linguistic diversity and inclusion in the NLP world', in *Proceedings of the 58th Annual Meeting of the Association for Computational Linguistics*. Association for Computational Linguistics, pp. 6282–6293.",
  "Liyanage, C., Sarveswaran, K., Nadungodage, T. and Pushpananda, R. (2023) 'Sinhala dependency treebank (STB)', in *Proceedings of the Sixth Workshop on Universal Dependencies (UDW, GURT/SyntaxFest 2023)*. Washington, D.C.: Association for Computational Linguistics, pp. 17–26.",
  "Manamini, S.A.P.M., Ahamed, A.F., Rajapakshe, R.A.E.C., Reemal, G.H.A., Jayasena, S., Dias, G.V. and Ranathunga, S. (2016) 'Ananya – a named-entity-recognition (NER) system for Sinhala language', in *2016 Moratuwa Engineering Research Conference (MERCon)*. Moratuwa: IEEE.",
  "Meng, Y., Zhang, Y., Huang, J., Wang, X., Zhang, Y., Ji, H. and Han, J. (2021) 'Distantly-supervised named entity recognition with noise-robust learning and language model augmented self-training', in *Proceedings of the 2021 Conference on Empirical Methods in Natural Language Processing*. Online and Punta Cana: Association for Computational Linguistics, pp. 10367–10378.",
  "Micallef, K., Habash, N., Borg, C., Eryani, F. and Bouamor, H. (2024) 'Cross-lingual transfer from related languages: treating low-resource Maltese as multilingual code-switching', in *Proceedings of the 18th Conference of the European Chapter of the Association for Computational Linguistics (Volume 1: Long Papers)*. St Julian's: Association for Computational Linguistics, pp. 1014–1025.",
  "Mintz, M., Bills, S., Snow, R. and Jurafsky, D. (2009) 'Distant supervision for relation extraction without labeled data', in *Proceedings of the Joint Conference of the 47th Annual Meeting of the ACL and the 4th International Joint Conference on Natural Language Processing of the AFNLP*. Suntec: Association for Computational Linguistics, pp. 1003–1011.",
  "Nehrdich, S., Hellwig, O. and Keutzer, K. (2024) 'One model is all you need: ByT5-Sanskrit, a unified model for Sanskrit NLP tasks', in *Findings of the Association for Computational Linguistics: EMNLP 2024*. Miami: Association for Computational Linguistics, pp. 13742–13751.",
  "Peng, M., Xing, X., Zhang, Q., Fu, J. and Huang, X. (2019) 'Distantly supervised named entity recognition using positive-unlabeled learning', in *Proceedings of the 57th Annual Meeting of the Association for Computational Linguistics*. Florence: Association for Computational Linguistics, pp. 2409–2419.",
  "Petrov, A., La Malfa, E., Torr, P.H.S. and Bibi, A. (2023) 'Language model tokenizers introduce unfairness between languages', in *Advances in Neural Information Processing Systems 36 (NeurIPS 2023)*. New Orleans.",
  "Pires, T., Schlinger, E. and Garrette, D. (2019) 'How multilingual is multilingual BERT?', in *Proceedings of the 57th Annual Meeting of the Association for Computational Linguistics*. Florence: Association for Computational Linguistics, pp. 4996–5001.",
  "Ranathunga, S., Dhananjaya, V., Jayasena, S. and Nadungodage, T. (2025) 'A multi-way parallel named entity annotated corpus for English, Tamil and Sinhala', *Natural Language Processing Journal*. arXiv:2412.02056.",
  "Ratner, A., Bach, S.H., Ehrenberg, H., Fries, J., Wu, S. and Ré, C. (2017) 'Snorkel: rapid training data creation with weak supervision', *Proceedings of the VLDB Endowment*, 11(3), pp. 269–282.",
  "Shang, J., Liu, L., Gu, X., Ren, X., Ren, T. and Han, J. (2018) 'Learning named entity tagger using domain-specific dictionary', in *Proceedings of the 2018 Conference on Empirical Methods in Natural Language Processing*. Brussels: Association for Computational Linguistics, pp. 2054–2064.",
  "Taillé, B., Guigue, V., Scoutheeten, G. and Gallinari, P. (2021) 'Separating retention from extraction in the evaluation of end-to-end relation extraction', in *Proceedings of the 2021 Conference on Empirical Methods in Natural Language Processing*. Online and Punta Cana: Association for Computational Linguistics, pp. 10438–10449.",
  "Temnikova, I., Baumgartner Jr., W.A., Hailu, N.D., Nikolova, I., McEnery, T., Kilgarriff, A., Angelova, G. and Cohen, K.B. (2014) 'Sublanguage corpus analysis toolkit: a tool for assessing the representativeness and sublanguage characteristics of corpora', in *Proceedings of the Ninth International Conference on Language Resources and Evaluation (LREC'14)*. Reykjavik: European Language Resources Association, pp. 1714–1718.",
  "Velayuthan, M. and Sarveswaran, K. (2025) 'Egalitarian language representation in language models: it all begins with tokenizers', in *Proceedings of the 31st International Conference on Computational Linguistics (COLING 2025)*. Abu Dhabi: Association for Computational Linguistics, pp. 5987–5996.",
  "Wegmann, A., Nguyen, D. and Jurgens, D. (2025) 'Tokenization is sensitive to language variation', in *Findings of the Association for Computational Linguistics: ACL 2025*. Vienna: Association for Computational Linguistics, pp. 10958–10983.",
  "Wongpakaran, N., Wongpakaran, T., Wedding, D. and Gwet, K.L. (2013) 'A comparison of Cohen's kappa and Gwet's AC1 when calculating inter-rater reliability coefficients: a study conducted with personality disorder samples', *BMC Medical Research Methodology*, 13(61).",
  "World Health Organization (2025) *ICD-11 for mortality and morbidity statistics: traditional medicine conditions — module 2*. Geneva: World Health Organization.",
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
