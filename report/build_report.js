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
const P = (text, o = {}) => new Paragraph({ children: runs(text), alignment: AlignmentType.JUSTIFIED, spacing: { after: 120 }, ...o });
const H1 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(text)], pageBreakBefore: true });
const H2 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(text)] });
const H3 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(text)] });
const B = (text, lvl = 0) => new Paragraph({ children: runs(text), numbering: { reference: "bullets", level: lvl }, alignment: AlignmentType.JUSTIFIED, spacing: { after: 60 } });
const N = (text, ref = "nums") => new Paragraph({ children: runs(text), numbering: { reference: ref, level: 0 }, alignment: AlignmentType.JUSTIFIED, spacing: { after: 60 } });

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
    style: "Caption", alignment: AlignmentType.CENTER, keepLines: true, keepNext: label === "Table",
    spacing: { before: 80, after: label === "Figure" ? 40 : 60 },
    children: [new TextRun({ text: `${label} ` }), new SequentialIdentifier(label), new TextRun({ text: ". " }), ...runs(short)],
  });
  const norm = (x) => x.replace(/[.\s]+$/, "").toLowerCase();
  if (norm(text) === norm(short)) return [cap];
  const note = new Paragraph({ alignment: AlignmentType.CENTER, keepNext: label === "Table", keepLines: true,
    spacing: { after: label === "Figure" ? 200 : 80, line: 276 }, children: runs(text) });
  return [cap, note];
}
function figure(key, file, widthIn, text) {
  const buf = fs.readFileSync(file);
  const png = buf; const w = png.readUInt32BE(16), h = png.readUInt32BE(20);
  const wpx = widthIn * 96, hpx = Math.round(wpx * h / w);
  if (FIG.indexOf(key) < 0) throw new Error("unknown figure " + key);
  return [new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, line: 240, lineRule: D.LineRuleType ? D.LineRuleType.AUTO : "auto" }, children: [new ImageRun({ type: "png", data: buf, transformation: { width: wpx, height: hpx } })] }),
          ...caption("Figure", text, key)];
}
const border = { style: BorderStyle.SINGLE, size: 4, color: "808080" };
const borders = { top: border, bottom: border, left: border, right: border };
function table(key, text, header, rows, widths, opt = {}) {
  if (TAB.indexOf(key) < 0) throw new Error("unknown table " + key);
  const total = widths.reduce((a, b) => a + b, 0);
  const sz = 24; // 12 pt throughout, per the dissertation structure
  const cell = (txt, i, head) => new TableCell({
    borders, width: { size: widths[i], type: WidthType.DXA },
    shading: head ? { fill: "DCE6F0", type: ShadingType.CLEAR, color: "auto" } : undefined,
    margins: { top: 60, bottom: 60, left: 90, right: 90 },
    children: String(txt).split("\n").map((line) => new Paragraph({ spacing: { after: 0, line: 240 }, children: runs(line, { size: sz, bold: head || undefined }) })),
  });
  return [...caption("Table", text, key),
    new Table({
      width: { size: total, type: WidthType.DXA }, columnWidths: widths,
      rows: [new TableRow({ tableHeader: true, children: header.map((h, i) => cell(h, i, true)) }),
             ...rows.map((r) => new TableRow({ cantSplit: true, children: r.map((c, i) => cell(c, i, false)) }))],
    }),
    new Paragraph({ spacing: { after: 120 }, children: [] })];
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
  new Paragraph({ pageBreakBefore: true, spacing: { after: 240 }, children: [new TextRun({ text: "List of Tables", bold: true, size: 24 })] }),
  new TableOfContents("List of Tables", { hyperlink: true, captionLabelIncludingNumbers: "Table" }),
  new Paragraph({ pageBreakBefore: true, spacing: { after: 240 }, children: [new TextRun({ text: "List of Abbreviations", bold: true, size: 24 })] }),
];
const abbrev = [["AC1", "Gwet's first-order agreement coefficient"], ["BiLSTM", "bidirectional long short-term memory network"], ["BPE", "byte-pair encoding"], ["CI", "confidence interval (95% throughout)"], ["F", "F-measure (harmonic mean of precision and recall)"], ["IAST", "International Alphabet of Sanskrit Transliteration"], ["ICD-11 TM2", "International Classification of Diseases, 11th revision, Traditional Medicine Module 2"], ["IND / ING", "indication / ingredient entity types"], ["JSD", "Jensen–Shannon divergence"], ["LNRE", "large number of rare events (word-frequency models)"], ["MW", "Monier-Williams Sanskrit–English Dictionary"], ["NER", "named entity recognition"], ["OCR", "optical character recognition"], ["PU", "positive–unlabelled (learning)"], ["RQ", "research question"]];
const abbrevParas = abbrev.map(([a, b]) => new Paragraph({ tabStops: [{ type: TabStopType.LEFT, position: 2200 }], indent: { left: 2200, hanging: 2200 }, spacing: { after: 40 }, children: [new TextRun({ text: a, bold: true }), new TextRun({ text: `\t${b}` })] }));

// ------------------------------------------------------------------ Chapter 1
const ch1 = [
  H1("1 Introduction"),
  H2("1.1 Problem Background"),
  P("Sri Lankan traditional medicine has been written in Sinhala for centuries. Its texts record herbal formulas in a regular form: the ingredients of a remedy, how it is prepared, what it treats, the dose, and the substance it is taken with. The Ayurvedic Pharmacopoeia of Sri Lanka, published by the Department of Ayurveda, is one such source. Its formula section (pages 172–443 of Volume I) is laid out as structured entries with six fields, and the volume also carries reference lists of plant names, disease terms, minerals and units, the classical ingredient groups (*mahākaṣāya*) and a table of permitted substitutes (*pratinidhi*). This makes it a good starting point for studying the language in which the formulas are written."),
  P("Sinhala is one of the lowest-resource languages in natural language processing (Joshi et al., 2020). It falls outside the main body of Indic work, since the AI4Bharat models cover the scheduled languages of India and leave Sinhala out (Gala et al., 2023). Its dependency treebank has one hundred sentences (Liyanage et al., 2023), and the pre-trained models that exist were trained on news and web text rather than on any specialised domain (Dhananjaya et al., 2022). No published work describes or processes medical or Ayurvedic Sinhala."),
  H2("1.2 Problem Statement"),
  P("The formula texts are difficult in four specific ways, each of which corresponds to one research question."),
  B("**The register is mixed.** Formula names and disease terms are largely Sanskrit-derived, ingredient names are largely vernacular, and all of it is written in Sinhala script and inflected as ordinary Sinhala, with thinner Tamil and Arabic strata. A typical indication is a run of Sanskrit disease terms closed by a plain Sinhala verb; a preparation is a chain of non-finite Sinhala step verbs closed by a verb of obligation (" + f("formula") + "). Whether this amounts to a *sublanguage* in the sense of Grishman and Kittredge (1986), with a closed vocabulary and a small set of constructions, has never been measured for any Sinhala register."),
  B("**The script is hard to segment.** Sinhala is an abugida whose conjunct consonants are formed with a zero-width joiner. A word costs about fifteen bytes in UTF-8 (15.3 in this corpus), and byte and code-point units fragment it badly (Petrov et al., 2023; Velayuthan and Sarveswaran, 2025). Intrinsic measures of segmentation quality have been proposed to choose a tokenizer without training a model (Zouhar et al., 2023), but whether they predict downstream quality is contested (Cognetta et al., 2024) and untested for a low-resource abugida."),
  B("**There is no labelled data.** The content of the formulas, which ingredient goes into a remedy and what it treats, is an entity-extraction problem with no training data. The layout of the Pharmacopoeia and its reference lists can supply noisy labels by distant supervision (Mintz et al., 2009; Shang et al., 2018), but the lists cover only part of the vocabulary. The register shows a sharp asymmetry: several hundred ingredient concepts against a few dozen recurring indications. Whether that structural asymmetry predicts extraction difficulty is an open question."),
  B("**A Sanskrit layer invites transfer.** Strong byte-level models now exist for Sanskrit (Nehrdich et al., 2024). Whether they help with the Sanskrit-derived part of a Sinhala register, once the script is bridged by transliteration, is untested."),
  P("Recognition errors from optical character recognition (OCR) affect every one of these problems, because the printed pages reach the computer through an error-prone OCR pipeline. The problem matters beyond this one book: the formulas are the working knowledge of a living medical tradition, and a measured account of how such a register behaves, and of what can be extracted from it without labelled data, is a prerequisite for any language technology for Sinhala medicine."),
  H2("1.3 Research Objectives"),
  P("The aim is to give the first measured account of a Sinhala specialised register, and to determine how its structure bears on the segmentation and extraction of its content. The objectives follow the research questions."),
  N("To establish whether the register is a sublanguage, by comparing its vocabulary growth, construction concentration and semantic-class separation against size-matched general-domain Sinhala under an LNRE model (RQ1).", "obj"),
  N("To determine the segmentation the pipeline should adopt, by testing whether an intrinsic measure of segmentation quality predicts extraction performance across vocabulary sizes (RQ2).", "obj"),
  N("To establish whether class openness predicts extraction difficulty, by training distantly supervised extraction and comparing the open ingredient class with the closed indication class once list coverage and field position are controlled (RQ3).", "obj"),
  N("To establish whether the Sanskrit-derived layer carries any cross-lingual advantage, by testing for an interaction between encoder pretraining and a term's etymology (RQ4).", "obj"),
  N("To assemble the extracted formulas into a knowledge graph and release it with the cleaned corpus, reference lists, annotation guidelines and evaluation set, within the rights of the source.", "obj"),
  H2("1.4 Research Questions"),
  N("**RQ1.** Does the Sinhala Ayurvedic formula register show the lexical and constructional restriction characteristic of a sublanguage when its vocabulary growth, construction concentration, and semantic-class separation are measured against size-matched general-domain Sinhala using abugida-appropriate units?", "rq"),
  N("**RQ2.** Across a range of vocabulary sizes at a fixed configuration, does an intrinsic measure of segmentation quality predict the register's extraction performance once sequence length is held constant?", "rq"),
  N("**RQ3.** Using the chosen representation and distant supervision, is the open ingredient class harder to extract than the corpus-defined closed indication class once reference-list coverage and field position are controlled?", "rq"),
  N("**RQ4.** On the same extraction task with script-bridged input, does a Sanskrit-pretrained encoder improve recovery of Sanskrit-derived terms specifically, rather than non-Sanskrit terms, relative to a Sinhala-pretrained baseline?", "rq"),
  H2("1.5 Scope and Limitations"),
  P("The study covers the formula section of the Ayurvedic Pharmacopoeia of Sri Lanka, Volume I, in its structured form, together with its reference lists. It extracts the entities of a formula (ingredients and indications), not the step sequence of its preparation, which the register's verb chains put beyond the present scope. The knowledge graph is produced in support of the research questions rather than as a finding. All results are reported as properties of this register in this pharmacopoeia."),
  P("**Limitations.** The study rests on a single source, so its findings describe this register rather than Sinhala medical text in general. The text reaches the study through OCR, whose errors affect every measure. The gold sets are small (80 development and 60 test formulas), which widens intervals for the indication class. The source's rights restrict what can be released."),
  P("The scope is sized for a 15-credit project (about 1,500 notional hours). The four questions share one corpus, one annotation effort and one extraction harness, so each builds on the previous one rather than adding an independent study. The workload consists of corpus construction and baselines; the register analysis; a segmentation sweep of 27 configurations with three seeds each; annotation guidelines and two gold sets; distantly supervised extraction; a four-encoder cross-lingual comparison; and the dissertation. " + t("progress") + " in Chapter 7 shows that Phases 1 and 2 are complete and Phase 3 has begun, which leaves the extraction and cross-lingual studies, validation and writing for the remaining months."),
  H2("1.6 Research Contribution and Novelty"),
  B("The first description of a Sinhala specialised register in sublanguage terms, with evidence on how standard lexical measures behave on a Sinhala abugida at word, stem and syllable (*akṣara*) level."),
  B("The first test in Sinhala of whether an intrinsic segmentation measure predicts an extraction outcome once granularity is controlled, including a demonstration that a natural vocabulary-size sweep cannot identify the effect (Zouhar et al., 2023; Cognetta et al., 2024; Goldman et al., 2024)."),
  B("The first extraction of structured content from Sinhala medical text, and the first evidence on whether a register's measurable structure predicts how hard its content is to extract once coverage and field position are controlled."),
  B("A controlled test of Sanskrit-to-Sinhala transfer that separates pretraining language from architecture by using the parent checkpoint of the Sanskrit model as the control."),
  B("Open resources: the cleaned corpus, reference lists, annotation guidelines, gold evaluation sets and a provenance-carrying knowledge graph."),
  H2("1.7 Report Structure"),
  P("Chapter 2 reviews the literature and identifies the gaps. Chapter 3 sets out the methodology for each question, and Chapter 4 the research design. Chapter 5 reports preliminary results, and Chapter 6 the evaluation plan. Chapter 7 reports progress against the proposal and gives the refined timeline."),
];

// ------------------------------------------------------------------ Chapter 2
const ch2 = [
  H1("2 Literature Review"),
  P("Section 2.1 introduces the theories the study rests on. Section 2.2 reviews existing work in four strands: Sinhala language processing, segmentation of abugida scripts, distantly supervised extraction, and cross-lingual transfer. Section 2.3 compares the main prior work (" + t("litcompare") + "), Section 2.4 states the gaps, and Section 2.5 sets out the theoretical framework and the variables of each question."),
  H2("2.1 Overview of Relevant Theories and Concepts"),
  P("Three bodies of theory frame the study. **Sublanguage theory** holds that language used within a narrow domain behaves as a restricted system, with a closed vocabulary, a small set of constructions and semantic classes that do not mix (Grishman and Kittredge, 1986). **Lexical statistics** supplies the means to measure such restriction when vocabulary depends on sample size, through LNRE models of the frequency distribution (Baayen, 2001). **Information-theoretic views of tokenization** treat a segmentation as a channel whose efficiency, measured by the Rényi entropy of its unit distribution, may predict how well a model learns from it (Zouhar et al., 2023). The extraction questions draw on **distant supervision**, which derives noisy labels from existing structure (Mintz et al., 2009), and on **cross-lingual transfer**, in which a model's pretraining language aids a related target (Pires et al., 2019)."),
  H2("2.2 Existing Research and Related Work"),
  H3("2.2.1 Sinhala Language Processing"),
  P("Sinhala belongs to the Indo-Aryan branch and is the language of the largest community in Sri Lanka (Gair, 1998; Chandralal, 2010). Joshi et al. (2020) place it in their lowest resource categories. The most widely used Indic resources, IndicTrans2 and the surrounding AI4Bharat work, do not cover it (Gala et al., 2023). Its dependency treebank has one hundred sentences (Liyanage et al., 2023). The first careful study of pre-trained models for Sinhala found XLM-R the strongest and released two monolingual models (SinBERT) trained on news and web text (Dhananjaya et al., 2022). A continually updated survey describes the field as small and scattered (de Silva, 2019). Named entity recognition for Sinhala exists, from the Ananya system built on conditional random fields and maximum entropy (Manamini et al., 2016), through finer-grained tag sets (Azeez and Ranathunga, 2020), to a recent multi-way parallel benchmark (Ranathunga et al., 2025). All of it is general in domain; none of it addresses medical text. The closest Ayurvedic work structures a semi-structured *Sanskrit* text (the Bhāvaprakāśa) into a manually annotated knowledge graph (Terdalkar et al., 2023), but no work processes Ayurvedic text written in Sinhala."),
  H3("2.2.2 Sublanguages and Lexical Statistics"),
  P("Grishman and Kittredge (1986) describe a sublanguage as a part of a language that behaves, inside its domain, almost as a self-contained system, with a restricted vocabulary, a small set of recurring constructions and semantic classes that do not mix. Temnikova et al. (2014) turned this into measurable criteria (lexical and morphological closure, vocabulary growth) and showed that the account transfers to a non-Latin clinical register. A methodological difficulty is that most lexical-richness measures depend on sample size. Baayen (2001) shows that comparisons are valid only at equal size or under a Large-Number-of-Rare-Events (LNRE) model of the frequency distribution, and Baayen (1996) uses the productivity index P = V₁/N, the share of hapax legomena, to show the effect of lexical specialisation on vocabulary growth. Evert and Baroni (2007) recommend interpolating larger baselines down to the smaller sample instead of extrapolating upwards. These measures have been applied across many languages, but never at sub-word units of an abugida, where the unit of counting is itself a modelling choice."),
  H3("2.2.3 Segmentation of Abugida Scripts"),
  P("The same content costs very different token counts across languages, which charges some users more and serves them worse even under multilingual tokenizers (Petrov et al., 2023; Ahia et al., 2023). Sinhala is among the worst affected. Grapheme Pair Encoding builds a subword vocabulary from grapheme clusters instead of bytes and improves the representation of Sinhala and Tamil (Velayuthan and Sarveswaran, 2025), but it was evaluated on general text. Zouhar et al. (2023) proposed Rényi efficiency of the unit distribution as an intrinsic predictor of downstream quality, tested on machine translation. Cognetta et al. (2024) constructed counterexamples showing that the measure can be gamed, and Wegmann et al. (2025) found that intrinsic measures predict only within a bounded range of vocabulary sizes. Schmidt et al. (2024) showed that compression is not what makes a tokenizer good, and Goldman et al. (2024) separated compression from model capacity by varying the tokenizer's training data, a design this project adopts for its follow-up (Chapter 6). A separate line avoids tokenization altogether and works from characters or bytes, which is more robust to noise but produces longer sequences (Clark et al., 2022; Xue et al., 2022). For Sanskrit, a byte-level model trained on a large corpus outperformed tokenizer-based models on segmentation, parsing and error correction (Nehrdich et al., 2024)."),
  H3("2.2.4 Distantly Supervised Entity Extraction"),
  P("Distant supervision treats existing structure, such as a knowledge base or dictionary, as a noisy source of labels (Mintz et al., 2009; Ratner et al., 2017). For named entity recognition, dictionary matches leave many true entities unlabelled. Peng et al. (2019) therefore treat unmatched spans as unlabelled rather than negative (positive–unlabelled learning), Shang et al. (2018) learn taggers from domain dictionaries with tie-or-break schemes, and Meng et al. (2021) add noise-robust self-training. Jia et al. (2021) applied span-level distant supervision to traditional Chinese medicine prescriptions, the closest existing application. Evaluation is a recurring weakness. Augenstein et al. (2017) showed that much of NER performance reflects memorisation of entities seen in training, and Taillé et al. (2021) proposed separating *retention* (seen entities) from *extraction* (unseen ones) when comparing systems; Fu et al. (2020) show that this split explains much of the variation between NER models."),
  H3("2.2.5 Cross-Lingual Transfer from Related Languages"),
  P("Multilingual encoders transfer across scripts and languages even without shared vocabulary (Pires et al., 2019). This makes an overall score gap weak evidence of transfer from a specific related language. Micallef et al. (2024) treat Maltese as code-switching between its Semitic and Romance strata and test transfer on the related portion alone. That logic fits a register with a Sanskrit stratum, if a term's etymology can be labelled. ByT5-Sanskrit (Nehrdich et al., 2024) supplies a strong Sanskrit-pretrained byte-level model, and ISO 15919 transliteration bridges Sinhala script into a common Latin representation (International Organization for Standardization, 2001). Transliteration into a shared script aids transfer when the model was pretrained on that form (Moosa et al., 2023; Xhelili et al., 2024)."),
  H2("2.3 Comparative Analysis"),
  P(t("litcompare") + " compares the main prior work by strand: its approach, its language and data, and the limitation this project addresses."),
];
const litRows = [
  ["Terdalkar et al. (2023)", "Knowledge graph from a semi-structured Ayurvedic text", "Sanskrit (Bhāvaprakāśa)", "Sanskrit, manual; no Sinhala, no extraction model", "KG / RQ3"],
  ["Grishman and Kittredge (1986); Temnikova et al. (2014)", "Sublanguage criteria; closure and growth measures", "English/Bulgarian clinical text", "Word level only; no abugida; no size-controlled LNRE comparison", "RQ1"],
  ["Baayen (1996, 2001); Evert and Baroni (2007)", "LNRE models; productivity P; interpolation", "General corpora", "Not applied to sub-word units of an abugida", "RQ1"],
  ["Zouhar et al. (2023)", "Rényi efficiency predicts downstream quality", "Machine translation, high-resource", "Extrinsic task is MT; granularity not partialled out", "RQ2"],
  ["Cognetta et al. (2024); Wegmann et al. (2025)", "Counterexamples; bounded predictive range", "Synthetic and English tasks", "No low-resource abugida; no extraction outcome", "RQ2"],
  ["Goldman et al. (2024); Schmidt et al. (2024)", "Compression vs downstream quality; vary tokenizer training data", "English and multilingual LMs", "No abugida; no extraction outcome", "RQ2"],
  ["Velayuthan and Sarveswaran (2025)", "Grapheme Pair Encoding for Sinhala/Tamil", "General-domain text", "No specialised register; no intrinsic–extrinsic test", "RQ2"],
  ["Peng et al. (2019); Shang et al. (2018); Meng et al. (2021)", "Distant/PU-learning NER", "English biomedical and news", "No class-openness analysis; retention not separated", "RQ3"],
  ["Jia et al. (2021)", "Distantly supervised TCM entity extraction", "Chinese prescriptions", "Chinese only; no structural explanation of difficulty", "RQ3"],
  ["Augenstein et al. (2017); Taillé et al. (2021)", "Retention vs extraction in evaluation", "English NER/RE", "Not used to test a structural hypothesis", "RQ3"],
  ["Manamini et al. (2016); Azeez and Ranathunga (2020); Ranathunga et al. (2025)", "Sinhala NER systems and benchmark", "News/general Sinhala", "No medical register; no distant supervision", "RQ3"],
  ["Nehrdich et al. (2024)", "ByT5-Sanskrit, unified Sanskrit model", "Sanskrit", "Transfer to related languages untested", "RQ4"],
  ["Pires et al. (2019); Micallef et al. (2024)", "Cross-script transfer; code-switching view of a mixed language", "mBERT; Maltese", "No Sanskrit–Sinhala case; architecture not controlled", "RQ4"],
  ["Dhananjaya et al. (2022)", "SinBERT; Sinhala PLM comparison", "News/web classification", "General domain only", "RQ4 baseline"],
];
ch2.push(...table("litcompare", "Comparison of the main prior work by research strand: approach, data, and the limitation this project addresses.", ["Work", "Approach / claim", "Language / data", "Limitation addressed here", "RQ"], litRows, [2100, 1900, 1500, 2526, 1000], { size: 18 }));
ch2.push(
  P("The strands also form a taxonomy of approaches along two axes. On the representation side, approaches range from words, through linguistically motivated sub-word units (graphemes and *akṣara* syllables) and learned subwords (BPE and Unigram), to tokenizer-free bytes. On the supervision side, approaches range from dictionary lookup, through distant supervision with full negatives or positive–unlabelled masking, to supervised learning on gold labels. This project places itself at the low-resource end of both axes. It measures where along the representation axis the register is best served (RQ2), and how far distant supervision carries without gold training labels (RQ3)."),
  H2("2.4 Identification of Research Gaps"),
  P("The review identifies four gaps, one per research question."),
  N("**No Sinhala register has been described in sublanguage terms.** The measures exist (Temnikova et al., 2014; Baayen, 2001) but have not been tested on an abugida, where the counting unit changes the answer (RQ1).", "gap"),
  N("**The intrinsic–extrinsic link for segmentation is untested on an extraction outcome in Sinhala.** Existing tests use translation or language modelling and mostly do not control granularity (Zouhar et al., 2023; Cognetta et al., 2024; Goldman et al., 2024) (RQ2).", "gap"),
  N("**No structured extraction exists for Sinhala medical text**, and no study tests whether a register's measurable structure (class openness) predicts extraction difficulty once retention is separated from extraction (RQ3).", "gap"),
  N("**Transfer from a related classical language to a mixed register has not been tested at the level of the related stratum.** Doing so also requires controlling architecture, which overall-score comparisons do not (Pires et al., 2019; Micallef et al., 2024) (RQ4).", "gap"),
  H2("2.5 Theoretical Framework"),
  P("The study treats the register's measurable structure as the explanatory variable and the behaviour of segmentation and extraction as the outcome. The variables of each question are:"),
  B("**RQ1.** Independent: the text source (register or a size-matched baseline) and the counting unit (word, stem, *akṣara*). Dependent: V, P, Heaps β, Zipf–Mandelbrot α, construction coverage and the Jensen–Shannon divergence. Controlled: sample size, by interpolation."),
  B("**RQ2.** Independent: the segmentation's Rényi efficiency. Dependent: development micro-F. Controlled: units per word and vocabulary size (partialled out), tagger, epochs and seeds."),
  B("**RQ3.** Independent: entity class (open ingredient or closed indication). Dependent: entity-level F. Controlled: reference-list membership, seen or unseen in training, field position and training frequency."),
  B("**RQ4.** Independent: encoder pretraining (Sanskrit or not) and term etymology (Sanskrit-derived or other). Dependent: F. Controlled: architecture (byt5-base as the parent of ByT5-Sanskrit), input script and seeds; the evidence is the interaction."),
);

// ------------------------------------------------------------------ Chapter 3
const ch3 = [
  H1("3 Research Methodology"),
  H2("3.1 Research Methodology and Design"),
  P("The research is experimental, and the methodology is quantitative and comparative. Each question is answered by a measurement against a baseline or a control, with a decision rule and a negative outcome fixed before the analysis (Dror et al., 2018). " + t("rqmap") + " summarises the design for each question."),
];
ch3.push(...table("rqmap", "Methodological design per research question: measurement, comparison, and pre-registered decision rule.", ["RQ", "Measurement", "Comparison / control", "Decision rule"], [
  ["RQ1", "V, P, Heaps β, ZM α, forms per stem; closing-predicate and process-verb concentration; JSD between field vocabularies", "Size-matched Wikipedia and news (primary); order papers (control); sinhala-commons web and Health (robustness)", "Restricted on a measure only if the register's interval lies below every primary baseline, under both interval kinds, at every unit"],
  ["RQ2", "Rényi efficiency (α = 2.5) of each segmentation; dev micro-F of a fixed BiLSTM", "27 segmentations × 3 seeds; partial correlation given sequence length and vocabulary size", "Accept the measure only if the partial-ρ CI excludes zero and a length-only proxy does not correlate"],
  ["RQ3", "Entity-level P/R/F by class, split by reference-list membership and seen/unseen in training", "Ingredient vs indication; dictionary-lookup baseline", "Openness effect only if ΔF among out-of-list unseen entities has a CI excluding zero"],
  ["RQ4", "F by etymology (Sanskrit-derived vs other)", "ByT5-Sanskrit vs byt5-base (architecture-matched) and SinBERT", "Transfer only if the model × etymology interaction CI excludes zero against the matched control"],
], [700, 2800, 2700, 2826], { size: 18 }));
ch3.push(
  H2("3.2 Data Collection and Generation"),
  P("The data is the formula section of the Pharmacopoeia, pages 172–443, digitised with an existing OCR and layout-parsing pipeline into six fields: name, constituents, indication, preparation, vehicle (*anupāna*) and dosage. Page-continuation fragments and duplicates were removed, leaving 701 named formulas (" + t("corpus") + "). Reference lists for ingredients (the materia-medica list and a curated gazetteer) and for indications were built from the corpus and the volume's own lists. The closed indication set is defined from the corpus as terms occurring in at least five formulas (84 terms). ICD-11 Traditional Medicine Module 2 serves only as an external coverage anchor (World Health Organization, 2025)."),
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
  P("**Baselines.** Sinhala Wikipedia (2,868 articles, 1.5 million tokens) and NLPC-UOM news (254,000 tokens) are the primary general-domain baselines. Parliamentary order papers serve as a restricted administrative control; they are deduplicated (11,432 tokens), because more than half of their lines repeat verbatim. As a robustness check added after the proposal, two 1.5-million-token samples from the *sinhala-commons* corpus were used: general web text and its *Health* register. The Health register is a near-topic control that separates restriction due to the register from restriction due to medical subject matter."),
  P("**Annotation provenance.** The development set was pre-annotated by a large language model following the written guidelines, checked by a guideline-consistency script, and then verified and corrected by the author against the guidelines. Annotation guidelines define ingredient (ING) and indication (IND) spans in BIO format, with rules added during annotation, for example that size measures are not ingredients and that the patient group lies outside an indication span. The 80 formulas annotated first informed the label repairs, so they became the development set. A fresh test set of 60 formulas, stratified by page and disjoint from development, has been drawn for RQ3 and RQ4. It is excluded from all training and decisions, its annotation is verified by a human before use, and it will be scored once. Inter-annotator agreement will be reported as raw agreement and Gwet's AC1, which suits the skewed label distribution (Gwet, 2008; Wongpakaran et al., 2013)."),
  H2("3.3 Experimental Setup"),
  P("Models are trained on Google Colab GPUs (NVIDIA T4, L4 and A100) through a command-line runner; the analyses run on a CPU workstation. The software stack is Python 3 with PyTorch for the BiLSTM taggers, Hugging Face Transformers for the pretrained encoders, SentencePiece for the BPE and Unigram tokenizers, and NumPy and SciPy for the statistics. All random seeds are fixed. The tagger configuration, epoch budget (30, fixed from the pilot plateau) and seeds are the same for every segmentation, so only the segmentation varies in RQ2 and only the encoder in RQ4."),
  H2("3.4 Algorithm and System Design"),
  P("The design of each analysis is described below; the overall system appears in Chapter 4 (" + f("design") + ")."),
  H3("3.4.1 RQ1: Register Characterisation"),
  P("**Lexical restriction.** Vocabulary size V, Baayen's productivity P = V₁/N, the Heaps exponent β, the Zipf–Mandelbrot α of an LNRE fit, and word forms per stem are computed at word, stem and *akṣara* level. Baselines are reduced to the register's size by binomial interpolation, never extrapolated (Baayen, 2001; Evert and Baroni, 2007). Each estimate carries two 95% intervals: a parametric bootstrap from the fitted LNRE model at full size, and document subsampling at half size. The second respects the dependence of words within a formula."),
  P("**Constructional restriction.** Two constructions are measured: the clause-final predicates that close indication clauses (the share covered by the top-ten two-word closers), and the chains of non-finite process verbs that build preparations (the share of sentences with three or more). Baseline sentences are sampled to the register's clause count, so generic high-frequency endings cannot stand in for restriction."),
  P("**Semantic-class separation.** The Jensen–Shannon divergence between ingredient-field and indication-field vocabularies is compared with a layout-preserving null, which reassigns whole spans between fields, and with random size-matched slices of Wikipedia."),
  P("**OCR sensitivity.** Register hapaxes found in no baseline and no reference list are treated as OCR suspects. The lexical measures are recomputed on the formulas with no suspect token."),
  H3("3.4.2 RQ2: Segmentation and the Intrinsic Measure"),
  P("Twenty-seven segmentations were compared: five fixed units (byte, code point, grapheme, *akṣara* and word), plus BPE and Unigram tokenizers (SentencePiece) at vocabulary sizes from 500 to 16,000, trained either on the register alone or on the register plus Wikipedia. For each segmentation the Rényi efficiency (α = 2.5) of its unit distribution is computed (Zouhar et al., 2023). A fixed character-level BiLSTM tagger is then trained with three seeds on the 561 training formulas and scored on the development gold at a pre-registered epoch. The test is the partial rank correlation between Rényi efficiency and F, controlling for units per word and vocabulary size, with a bootstrap interval. If no partial interval excludes zero, the measure is rejected and the pipeline defaults to a grapheme-aware unit, as the proposal specifies."),
  H3("3.4.3 RQ3: Distantly Supervised Extraction"),
  P("**Labels.** Training labels come from field position and the reference lists. A mention matched in its home field (an ingredient in the constituents, an indication in the indication field) is a positive. Unmatched tokens are left unlabelled rather than negative, following positive–unlabelled learning (Peng et al., 2019). A pilot revealed a failure of this scheme. Outside the home fields every unmatched token was masked, so prose carried no negatives and ingredient precision in preparation text fell to 0.16. The repair adds corpus-wide negatives (word types that never occur inside any distant entity and in no list), guideline span rules, and data-driven removal of function-word homographs from the lists. None of the repairs was tuned against a model score. The repairs raised distant-label F against gold from 0.874 to 0.907 for ingredients and from 0.803 to 0.896 for indications."),
  P("**Model and input.** The tagger is a BiLSTM over the representation adopted in RQ2. Field markers are removed and the field order is shuffled, so the entity type cannot be read off the layout."),
  H3("3.4.4 RQ4: Cross-Lingual Transfer"),
  P("Input is transliterated into IAST, the Latin scheme that covers Sinhala within ISO 15919 (International Organization for Standardization, 2001). Four encoders are fine-tuned on the same task with three seeds each:"),
  B("ByT5-Sanskrit (Nehrdich et al., 2024)"),
  B("generic byt5-base (Xue et al., 2022), the same architecture, size and input as ByT5-Sanskrit but without Sanskrit pretraining"),
  B("SinBERT on Sinhala script (Dhananjaya et al., 2022), the proposal's baseline"),
  B("SinBERT on IAST input"),
  P("Etymology labels come from resolving each entity against Monier-Williams headwords through SLP1 transliteration. A strict variant also requires a phonological tatsama signal. The evidence is the interaction I = (F_Sanskrit − F_other) for ByT5-Sanskrit minus the same difference for the control, with a paired bootstrap over formulas, not an overall score gap (Pires et al., 2019; Micallef et al., 2024)."),

  H2("3.5 Implementation Details"),
  P("The system is implemented in Python as a set of reproducible modules, each regenerating its outputs from the corpus with one command (python -m research.<module>):"),
  B("**corpus**: corpus building and reference lists"),
  B("**rq1, lnre**: the register analysis"),
  B("**experiments, tagger**: segmenters and the BiLSTM"),
  B("**ner_data**: distant labelling"),
  B("**annotation, evalkit**: gold handling, agreement and paired bootstrap"),
  B("**rq4_models**: the encoder comparison"),
  B("**kg_build**: the knowledge graph"),
  P("Runs are collected to version control as they finish, so that a reclaimed virtual machine loses at most one run. Akṣara segmentation follows the Unicode grapheme rules with the zero-width joiner kept inside conjuncts; IAST transliteration for RQ4 is rule-based. The knowledge graph is serialised as JSON Lines and as RDF (Turtle), with provenance and expected precision on every edge."),
  H2("3.6 Evaluation Metrics"),
  B("**RQ1:** vocabulary size V, productivity P = V₁/N, Heaps β and Zipf–Mandelbrot α, which are standard measures of vocabulary closure and growth (Baayen, 2001); construction coverage; and Jensen–Shannon divergence, a bounded and symmetric measure of the separation of two vocabularies."),
  B("**RQ2:** Rényi efficiency (α = 2.5), the intrinsic measure under test (Zouhar et al., 2023), and development micro-F."),
  B("**RQ3 and RQ4:** entity-level precision, recall and F under exact span match, the standard for NER, with overlap match as a boundary-insensitive check; reported separately for seen and unseen entities, because pooled scores mostly reflect memorisation (Augenstein et al., 2017)."),
  B("**Annotation:** raw agreement and Gwet's AC1, which, unlike kappa, is stable under the skewed label distribution of BIO tagging (Gwet, 2008)."),
  H2("3.7 Evaluation Procedure"),
  P("**RQ1.** Each measure is computed for the register and each baseline at equal size with both interval kinds; a measure counts as restricted only under the decision rule of " + t("rqmap") + ". **RQ2.** Each segmentation is scored at the pre-registered epoch over three seeds, and the partial rank correlation is bootstrapped over segmentations."),
  P("**RQ3.** Entity-level precision, recall and F are reported by class and by two splits: reference-list membership, and whether an out-of-list entity was seen in training (retention) or not (extraction) (Augenstein et al., 2017; Taillé et al., 2021). The open-versus-closed comparison is made in the out-of-list, unseen cell restricted to entities in their home field (ingredients in the constituents, indications in the indication field), which controls field position as the question requires, by paired bootstrap over formulas (Berg-Kirkpatrick et al., 2012). Training-frequency strata and boundary-insensitive (overlap) matching are reported alongside. A dictionary-lookup baseline over the reference lists and training surfaces shows what the model adds."),
  P("**RQ4.** The model × etymology interaction is computed per seed and bootstrapped over formulas, pooled, within each entity type and on unseen terms, with an etymology-label sensitivity check."),
  P("Throughout, 95% intervals are obtained by resampling, because the measures' distributions are unknown and observations are dependent (Efron and Tibshirani, 1993; Berg-Kirkpatrick et al., 2012). Significance is reported by interval rather than by thresholded p-value (Dror et al., 2018). Where several baselines enter one decision, the strictest governs."),
);

// ------------------------------------------------------------------ Chapter 4
const ch4 = [
  H1("4 Research Design"),
  P(f("design") + " shows the high-level design. A single structured corpus feeds four analyses that run in sequence: the register analysis (RQ1) describes the material, the segmentation study (RQ2) fixes the representation, the extraction study (RQ3) uses that representation, and the cross-lingual study (RQ4) reuses the extraction harness with different encoders. The knowledge graph will be assembled from the RQ3 extractions."),
  ...figure("design", "report/fig/fig_design.png", 6.3, "High-level research design: one structured corpus feeds the four research questions in sequence, with external baselines for RQ1 and gold evaluation sets for RQ2–RQ4."),
  H2("4.1 Data Splits and Evaluation Protocol"),
  P(f("protocol") + " shows how the 701 formulas are split. The protocol was fixed after a pilot and before any reported run."),
  B("**RQ2** trains on 561 formulas and selects on the development gold."),
  B("**RQ3 and RQ4 (planned)** train on 641 formulas (development formulas included, with their distant labels only) and are scored once on the blind test gold."),
  B("**Epoch budget.** 30 epochs, pre-registered from the pilot plateau. Epochs 20 and 40 are recorded only as a sensitivity check."),
  ...figure("protocol", "report/fig/fig_protocol.png", 6.3, "Data splits and evaluation protocol. RQ2 decisions use the development gold; the RQ3 and RQ4 answers (planned) use the blind test gold, scored once."),
  H2("4.2 Knowledge Graph Schema"),
  P("Formulas are linked to ingredients by CONTAINS, TAKEN_WITH and USES_IN_PREPARATION edges, and to indications by TREATS edges. Ingredient mentions are canonicalised onto the materia-medica list in four tiers: exact match; part and processing decomposition; orthographic folding; and substitution-only fuzzy matching. The fuzzy tier is about 98% precise on a manual check of 85 merges. Indications are normalised to the closed core and linked to ICD-11 TM2 where an Ayurvedic index term matches. Plant ingredients are linked to POWO/IPNI where resolvable."),
];

// ------------------------------------------------------------------ Chapter 5
const ch5 = [
  H1("5 Preliminary Results and Discussion"),
  P("This chapter reports the results of Phases 1 and 2: the register analysis (RQ1), the segmentation study (RQ2), and the pilot of distantly supervised extraction that RQ2's extraction harness depends on. RQ3 and RQ4 are planned (Chapter 6). The RQ2 outcome is scored on the development gold, which was model pre-annotated and verified by the author; a second-annotator agreement study is pending (Section 5.4)."),
  H2("5.1 RQ1: The Register Is a Sublanguage, by Measure"),
  P(t("rq1lex") + " and " + f("rq1") + " give the word-level lexical results. At half the register's size the register has 4,351–4,563 word types, against 7,143–9,217 in Wikipedia and 7,362–7,895 in news. Its productivity P is about half that of either baseline, and its Heaps exponent is lower. The near-topic Health register of sinhala-commons (7,325–7,623 types; P 0.205–0.217) is far less restricted than the formula register. **The restriction therefore belongs to the formula register, not to medical subject matter.**"),
];
ch5.push(...table("rq1lex", "RQ1 lexical measures at word level (95% document-subsampling intervals at N/2 = 23,328 tokens).", ["Measure", "Register", "Wikipedia", "News", "Commons Health", "Verdict"], [
  ["Types V(N/2)", "4,351–4,563", "7,143–9,217", "7,362–7,895", "7,325–7,623", "restricted"],
  ["Productivity P", "0.106–0.114", "0.189–0.265", "0.193–0.214", "0.205–0.217", "restricted"],
  ["Heaps β", "0.659–0.669", "0.750–0.801", "0.750–0.765", "0.754–0.762", "restricted"],
  ["Forms per stem", "1.116–1.129", "1.186–1.236", "1.219–1.245", "—", "restricted"],
], [1700, 1450, 1450, 1450, 1500, 1476]));
ch5.push(
  ...figure("rq1", "report/fig/fig_rq1.png", 6.3, "RQ1 lexical intervals at word level: the formula register against four general-domain Sinhala baselines, including the near-topic Health register (document subsampling at N/2)."),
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
  P("Segmentation matters, but only slightly. Across the 27 segmentations, a one-way analysis of variance gives F = 3.72 (p = 2.3 × 10⁻⁵), yet the between-segmentation standard deviation (0.0074) is about the size of the seed standard deviation (0.0066). F peaks at medium granularity (about 1.5–3 units per word) and falls at both extremes, words and bytes (" + f("rq2") + ")."),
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
  P("The repair adds corpus-wide negatives (word types that never occur inside any distant entity and in no reference list), span rules taken from the guidelines, and data-driven removal of function-word homographs from the reference lists. None of the repairs was tuned against a model score. " + t("distant") + " shows the effect on label quality, and " + f("pilot") + " the pilot curves that exposed the problem. After the repair, development F rises and plateaus around epochs 20–30 with no late collapse; the 30-epoch budget of the protocol was fixed from this plateau. Because the development set informed these repairs, a fresh test set was drawn for RQ3 and RQ4."),
  ...table("distant", "Quality of the distant labels against the development gold before and after the repair (labelled regions).", ["Measure", "Before repair", "After repair"], [
    ["Ingredient F (all / home field / away)", "0.874 / 0.903 / 0.691", "0.907 / 0.927 / 0.791"],
    ["Indication F (home field)", "0.803", "0.896"],
    ["Share of tokens labelled", "69%", "85%"],
    ["Token accuracy in labelled regions", "0.923", "0.955"],
  ], [4200, 2400, 2426]),
  ...figure("pilot", "report/fig/fig_pilot.png", 5.8, "Pilot before the repair: micro-F against the distant labels (dashed) keeps rising while micro-F against the development gold (solid) stays near 0.65 and, for three of the four segmentations, falls after the first few epochs."),
  H2("5.4 Threats to Validity"),
  B("**Single verified annotator.** The development gold was pre-annotated by a large language model and verified by the author alone, so it shares its span conventions with the distant-label rules and has no agreement estimate yet. Model pre-annotation can rival crowd workers on some tasks but must be validated against human judgement (Gilardi et al., 2023; Tan et al., 2024; Bavaresco et al., 2025). A second-annotator agreement study (Gwet's AC1) is the first item of remaining work, and the test set for RQ3 and RQ4 will be verified in the same way before it is used."),
  B("**Development fitting.** The distant-label repairs were informed by the development set, so their measured quality there is optimistic; the fresh test set guards RQ3 and RQ4 against this."),
  B("**Small evaluation sets.** The development set has 80 formulas and the test set 60, so intervals will be wide for the indication class; RQ3 will report its minimum detectable difference."),
  B("**OCR noise.** OCR errors affect all measures. RQ1 is conservative under them; the extraction studies treat them as part of the input."),
  B("**RQ2 design.** In a natural vocabulary-size sweep the intrinsic measure and granularity move together, so the sweep cannot separate them; the redesign in Chapter 6 addresses this."),
  B("**Single source.** The findings are properties of this register in this pharmacopoeia, not of Sinhala medical text in general."),
);

// ------------------------------------------------------------------ Chapter 6
const ch6 = [
  H1("6 Evaluation Plan"),
  P("The evaluation plan follows the proposal. Each claim has a measurement, a comparison, and a negative outcome fixed in advance. Resources are judged by coverage and agreement rather than by a decision rule (" + t("evalplan") + ")."),
];
ch6.push(...table("evalplan", "Evaluation plan: what is evaluated, how, against what, and its status at the interim stage.", ["Item", "Metric", "Benchmark / data", "Status"], [
  ["RQ1 register restriction", "Intervals for V, P, β, α, forms per stem; construction coverage; JSD", "Wikipedia, news, order papers, sinhala-commons web and Health", "Done; add tokenizer-based units"],
  ["RQ2 intrinsic measure", "Partial Spearman ρ with bootstrap and permutation tests; Shannon efficiency added", "Dev gold; redesign: 6–8 tokenizers at fixed vocabulary, varied training data × 3 seeds", "Sweep done (not identifiable); redesign planned (Dec)"],
  ["RQ3 class openness", "Entity P/R/F by class × list × seen × field position; frequency strata; overlap match; paired bootstrap ΔF; minimum detectable difference", "Blind test gold (60 formulas, human-verified)", "Planned (Jan–Mar)"],
  ["RQ4 transfer", "Model × etymology interaction with CI; within-type and unseen-only; label-flip sensitivity", "Blind test gold; MW etymology labels (spot-checked)", "Planned (Feb–Mar)"],
  ["Gold reliability", "Human verification; raw agreement and Gwet's AC1", "All test indication spans + 20% of ingredients; second annotator on 15–20 dev formulas from a blank export", "Planned (Dec–Jan)"],
  ["Distant labels", "F of distant labels against gold", "Dev gold", "Done (0.907 ING / 0.896 IND)"],
  ["Knowledge graph", "Coverage of canonical / externally linked nodes; precision of merges on manual checks", "All 701 formulas", "Planned after RQ3 (Mar–Apr)"],
], [2100, 2700, 2300, 1926], { size: 18 }));
ch6.push(
  H2("6.1 Remaining Evaluation"),
  N("**Gold verification and agreement.** Human verification of the test set, as already done for the development set, is followed by independent annotation of a development sample by a second annotator, reporting raw agreement and Gwet's AC1. If verification changes the gold labels, all gold-dependent numbers are recomputed. The test set is still scored once per system, because it is never used for decisions.", "eval"),
  N("**RQ2 redesign.** Six to eight tokenizers at fixed vocabulary sizes are trained on different data (register only; register plus 10% or 100% Wikipedia; Wikipedia only), so that Rényi efficiency varies while granularity is held constant (Goldman et al., 2024). Each is scored with three seeds; the test is a partial correlation with permutation inference, with Shannon efficiency as a second intrinsic measure. The analysis plan is fixed before the runs.", "eval"),
  N("**RQ3 analysis.** The contrast is taken among out-of-list, unseen entities in their home field, which controls coverage and field position; training-frequency strata and boundary-insensitive matching separate rarity and span boundaries from class openness; the minimum detectable difference is reported with the result.", "eval"),
  N("**RQ4 analysis.** The primary control is byt5-base, the parent checkpoint of ByT5-Sanskrit, so pretraining language is isolated from architecture; interactions are reported pooled, within each entity type and on unseen terms, with an etymology-label sensitivity check.", "eval"),
  N("**Resource evaluation.** The knowledge graph will be evaluated by coverage (canonical edges, ICD-11 TM2 and POWO links) and by sampled manual checks of its normalisation tiers. The corpus and guidelines are released within the rights of the source.", "eval"),
  P("Feasibility: all benchmark data is in hand. The general-domain baselines are public, and the gold sets and annotation tooling exist. Every reported number can be regenerated by one command, and GPU runs fit within the compute already allocated."),
);

// ------------------------------------------------------------------ Chapter 7
const ch7 = [
  H1("7 Current Progress and Project Timeline"),
  P("Phases 1 and 2 are complete as planned, and Phase 3 has begun: the guidelines, the development set, the pilot and the repaired distant labels are in place, and the test set has been drawn (" + t("progress") + ", " + f("timeline") + "). An independent critical review with stress tests was carried out on the work so far; its corrections are reflected in Chapter 5. One Phase 1 item is still open: the annotation exercise has not yet been validated by a second human annotator, and this is the first task for December."),
];
ch7.push(...table("progress", "Progress against the proposal's phases and deliverables.", ["Phase / deliverable (proposal)", "Planned months", "Status at interim", "Evidence"], [
  ["Ph1: corpus, baselines, register analysis, pilot annotation", "1–3", "Complete; human agreement study open", "701-formula corpus; RQ1 results incl. robustness baselines"],
  ["Ph2: segmentation levels and sweep (RQ2)", "3–6", "Sweep complete; redesign planned", "27 segmentations × 3 seeds; measure not identifiable; akṣara adopted"],
  ["Ph3: guidelines, gold sets, extraction (RQ3)", "5–9", "Started", "Guidelines; dev set (80); pilot and label repair; test set drawn (60)"],
  ["Ph4: cross-lingual transfer (RQ4)", "8–10", "Planned", "Encoders and etymology labels prepared"],
  ["Independent critical review", "—", "Complete", "Stress tests on RQ1–RQ2; statements revised"],
  ["Ph5: consolidation, knowledge graph, dissertation", "9–12", "Planned", "Findings document maintained"],
  ["D3: evaluation set and guidelines", "—", "Guidelines and dev set built; agreement study pending", "Second annotator to be recruited; review tool ready"],
  ["D5: cleaned corpus and reference lists", "—", "Built; release pending rights", "Rights of the source to be confirmed"],
], [2800, 1100, 2300, 2826], { size: 18 }));
ch7.push(
  ...figure("timeline", "report/fig/fig_timeline.png", 6.3, "Project timeline: the proposal's planned phases (light bars) and work completed by the interim stage (dark bars), with the remaining work for December 2026 to July 2027."),
  H2("7.1 Refined Plan for the Remaining Period"),
  B("**December 2026 – January 2027:** human verification of the test gold (the development gold is verified); second-annotator agreement study (Gwet's AC1); the RQ2 redesign runs (about one GPU hour)."),
  B("**January – March 2027:** distantly supervised extraction and the RQ3 analysis on the verified test set; the RQ4 encoder comparison and interaction analysis."),
  B("**March – April 2027:** error analysis, assembly of the knowledge graph from the extractions, and preparation of the resource release, subject to the rights of the source."),
  B("**April – July 2027:** writing, supervisor review and submission of the dissertation."),
);
ch7.push(...table("risks", "Principal risks and mitigations.", ["Risk", "Likelihood / impact", "Mitigation"], [
  ["Gold verification changes labels materially", "Medium / high", "Verification precedes RQ3/RQ4; RQ2 regenerates with one command"],
  ["No second annotator available in time", "Medium / medium", "Recruit early (December); fall back to a smaller agreement sample with a domain expert"],
  ["Rights of the source restrict release", "Medium / medium", "Release guidelines, code and derived statistics; corpus on request or after permission"],
  ["Cloud GPU sessions reclaimed", "High / low", "Runs collected to version control every few minutes; remaining GPU work is small"],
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
const refSection = [H1("References"), ...refs.map((r) => new Paragraph({ children: runs(r), alignment: AlignmentType.LEFT, indent: { left: 567, hanging: 567 }, spacing: { after: 100, line: 276 } }))];

// ====================================================================== document
const heading = (size) => ({ run: { font: FONT, size, bold: true, color: "000000" }, paragraph: { spacing: { before: 280, after: 140 }, keepNext: true, keepLines: true } });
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
      { id: "TOC1", name: "toc 1", basedOn: "Normal", next: "Normal", run: { font: FONT, size: 24, bold: true }, paragraph: { spacing: { before: 120, after: 60, line: 276 } } },
      { id: "TOC2", name: "toc 2", basedOn: "Normal", next: "Normal", run: { font: FONT, size: 24 }, paragraph: { spacing: { after: 40, line: 276 }, indent: { left: 400 } } },
      { id: "TOC3", name: "toc 3", basedOn: "Normal", next: "Normal", run: { font: FONT, size: 24 }, paragraph: { spacing: { after: 40, line: 276 }, indent: { left: 800 } } },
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
