"""
pdf_text.py
───────────
Read the exact Sinhala text of Pharmacopoeia Vol. I from its PDF.

The PDF is a Word export, not a scan: it stores the glyphs that were typed.
Copying text out of it fails only because many glyphs carry a wrong Unicode
label (the glyph for ග් is labelled ේ). This module ignores those labels and
uses its own table, GLYPHS, in which every Sinhala glyph the book uses was
identified by its shape. No recognition is involved, so there are no reading
errors; misprints of the book stay as printed.

OUTPUT  data/rows/{batch}_rows.json, the row format of shrink_ocr_v4.py.
        A block is a stretch of a line without a tab-sized gap.
        data/text/Pharmacopoeia_Vol_I.txt, the text of all 525 pages.

USAGE   python pipeline/pdf_text.py            write everything
        python pipeline/pdf_text.py --page 172  print one page

Requires pymupdf.
"""
from __future__ import annotations
import argparse
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PDF = REPO / "data/source/Pharmacopoeia_Vol_I.pdf"
BATCHES = [(172, 200), (201, 250), (251, 300), (301, 350), (351, 400), (401, 450)]

LINE_TOL = 3.0        # points between baselines of one printed line
WORD_GAP = 1.6        # points; Word prints most spaces as glyphs
BLOCK_GAP = 14.0      # points; a tab or column gap starts a new block

# ── glyph table ──────────────────────────────────────────────────────────────
# Consonant ligatures: consonant → {glyph id: ending}. "R" is rakaransaya
# (්‍ර), "r" is a repaya (ර්‍) above the letter.
_LIGATURES = {
    "ක": {250: "්", 251: "ි", 252: "ී", 253: "ු", 254: "ූ", 256: "R", 257: "Rි"},
    "ඛ": {272: "ි", 273: "ී"},
    "ග": {280: "්", 281: "ි", 282: "ී", 283: "ු", 284: "ූ", 286: "R", 289: "Rී"},
    "ඝ": {293: "ු", 294: "ූ", 296: "R"},
    "ඞ": {299: "්", 300: "ි", 302: "ු"},
    "ඟ": {308: "්", 309: "ි", 310: "ී", 311: "ු"},
    "ච": {316: "්", 317: "ි", 318: "ී", 319: "ු", 320: "ූ"},
    "ඡ": {326: "්", 327: "ි", 329: "ු"},
    "ජ": {334: "්", 335: "ි", 336: "ී", 337: "ු", 338: "ූ", 340: "R"},
    "ට": {376: "්", 377: "ි", 378: "ී", 379: "ු", 380: "ූ", 382: "R", 383: "R්", 385: "Rී"},
    "ඨ": {387: "ි", 388: "ී"},
    "ඩ": {394: "්", 395: "ි", 396: "ී", 397: "ු", 398: "ූ"},
    "ඪ": {405: "ි"},
    "ණ": {412: "්", 413: "ි", 414: "ී", 415: "ු", 416: "ූ", 417: "r"},
    "ඬ": {421: "්", 422: "ි", 424: "ු"},
    "ත": {430: "්", 431: "ි", 432: "ී", 433: "ු", 434: "ූ", 435: "r", 436: "R", 437: "Rි", 438: "Rී"},
    "ථ": {450: "ි", 451: "ී", 452: "ු"},
    "ද": {458: "්", 462: "ි", 463: "ී", 464: "ු", 465: "ූ", 470: "R", 472: "Rි"},
    "ධ": {476: "්", 477: "ි", 478: "ී", 479: "ු", 480: "ූ", 482: "R"},
    "න": {486: "්", 487: "ි", 488: "ී", 489: "ු", 490: "ූ"},
    "ඳ": {509: "ි", 510: "ී", 511: "ු", 512: "ූ"},
    "ප": {535: "්", 536: "ි", 537: "ී", 538: "ු", 539: "ූ", 540: "r", 541: "R", 542: "R්", 543: "Rි", 544: "Rී"},
    "ඵ": {547: "ී", 548: "ු", 549: "ූ"},
    "බ": {553: "්", 554: "ි", 555: "ී", 556: "ු", 557: "ූ", 559: "R", 561: "Rි"},
    "භ": {563: "්", 564: "ි", 565: "ී", 566: "ු", 567: "ූ", 568: "r", 569: "R"},
    "ම": {572: "්", 573: "ි", 574: "ී", 575: "ු", 576: "ූ", 578: "R"},
    "ඹ": {583: "ි", 585: "ු"},
    "ය": {591: "්", 592: "ි", 593: "ී", 594: "ු", 595: "ූ", 596: "r"},
    "ර": {601: "්", 602: "ැ", 603: "ෑ", 604: "ි", 605: "ී", 606: "ු", 607: "ූ"},
    "ල": {610: "්", 611: "ි", 612: "ී", 613: "ු", 614: "ූ"},
    "ව": {617: "්", 618: "ි", 619: "ී", 620: "ු", 621: "ූ", 623: "R"},
    "ශ": {628: "ි", 629: "ී", 630: "ු", 631: "ූ", 633: "R", 635: "Rි", 636: "Rී"},
    "ෂ": {639: "ි", 640: "ී", 641: "ු", 642: "ූ"},
    "ස": {646: "ි", 647: "ී", 648: "ු", 649: "ූ", 651: "R"},
    "හ": {655: "ි", 656: "ී", 657: "ු", 658: "ූ"},
    "ළ": {664: "ි", 666: "ු"},
    "ෆ": {670: "ී"},
}
# Signs drawn after (or on) a letter. "Y" is yansaya (්‍ය), "A" the ා with a
# hook that closes ෝ.
_SIGNS = {597: "Y", 598: "Yු", 600: "rY", 608: "r", 609: "R", 676: "A",
          685: "ං", 686: "ඃ", 746: "්", 747: "ා", 748: "ැ", 749: "ෑ",
          750: "ි", 751: "ී", 752: "ු", 753: "ූ", 754: "ෘ", 761: "ෟ"}
_PRE = {755: "ෙ", 757: "ෛ"}                 # drawn before their letter
# Glyphs 687–745 are the plain letters in Unicode order, with these gaps.
_PLAIN = dict(zip(
    [*range(687, 696), *range(699, 717), *range(718, 729), *range(729, 737), 737, 738,
     *range(739, 746)],
    "අ ආ ඇ ඈ ඉ ඊ උ ඌ ඍ එ ඒ ඓ ඔ ඕ ඖ ක ඛ ග ඝ ඞ ඟ ච ඡ ජ ඣ ඤ ඥ ට ඨ ඩ ඪ ණ ඬ ත ථ ද ධ න ඳ ප "
    "ඵ බ භ ම ඹ ය ර ල ව ශ ෂ ස හ ළ ෆ".split()))
_BASE = {g: (c, end) for c, forms in _LIGATURES.items() for g, end in forms.items()}
_BASE.update({g: (c, "") for g, c in _PLAIN.items()})
_BASE[265] = ("ක්‍ෂ", "")

VOWELS = "ාැෑිීුූෘෟ"


def _cluster(pre: str, letter: str, marks: str) -> str:
    """One written syllable in Unicode order."""
    out = ("ර්‍" if "r" in marks else "") + letter
    out += "්‍ර" * ("R" in marks) + "්‍ය" * ("Y" in marks)
    hal, vowel = "්" in marks, "".join(m for m in marks if m in VOWELS)
    if pre:
        if pre != "ෙ":
            sign = "ෛ"
        elif "A" in marks:
            sign = "ෝ"
        elif "ා" in vowel:
            sign, vowel = "ො", vowel.replace("ා", "", 1)
        elif "ෟ" in vowel:
            sign, vowel = "ෞ", vowel.replace("ෟ", "", 1)
        elif hal:
            sign, hal = "ේ", False
        else:
            sign = "ෙ"
        out += sign
    elif "A" in marks:
        out += "ා"
        hal = True
    out += vowel.replace("ෘෘ", "ෲ") + "්" * hal
    return out + "".join(m for m in marks if m in "ංඃ")


def decode(glyphs, problems: Counter | None = None) -> str:
    """Glyphs of one word, in drawing order: ints (Sinhala font) or strings."""
    out, pre, cur = [], "", None

    def close():
        nonlocal cur
        if cur:
            out.append(_cluster(*cur))
        cur = None

    for g in glyphs:
        if g in _PRE:
            close()
            pre = pre + _PRE[g]
        elif g in _BASE:
            close()
            letter, end = _BASE[g]
            cur, pre = [pre, letter, end], ""
        elif g in _SIGNS and cur:
            sign = _SIGNS[g]
            if cur[1] == "ර" and not cur[2]:      # රු and රූ are drawn as ර + ැ, ර + ෑ
                sign = {"ැ": "ු", "ෑ": "ූ"}.get(sign, sign)
            cur[2] += sign
        else:
            close()
            if problems is not None and (pre or isinstance(g, int)):
                problems[(pre, g)] += 1
            out.append(pre + (g if isinstance(g, str) else _SIGNS.get(g, "\ufffd")))
            pre = ""
    close()
    if pre:
        if problems is not None:
            problems[(pre, "end")] += 1
        out.append(pre)
    return unicodedata.normalize("NFC", "".join(out))


# ── page → words ─────────────────────────────────────────────────────────────
def page_lines(page):
    """[(baseline, [run])]; a run is a list of (x0, x1, glyph) as drawn."""
    runs = []
    for span in page.get_texttrace():
        sinhala = "IskoolaPota" in span["font"]
        run = []
        for u, gid, (x, y), (x0, _, x1, _) in span["chars"]:
            if sinhala and gid < 0:
                continue                      # rest of a wrong Unicode label
            ch = chr(u)
            glyph = gid if sinhala and gid >= 250 else ch.replace("\u00a0", " ")
            run.append((x, x1, glyph, y))
        if run:
            runs.append(run)
    lines = []
    for run in sorted(runs, key=lambda r: r[0][3]):
        if lines and run[0][3] - lines[-1][0] <= LINE_TOL:
            lines[-1][1].append(run)
        else:
            lines.append((run[0][3], [run]))
    return [(y, sorted(rs, key=lambda r: r[0][0])) for y, rs in lines]


_TOKEN = re.compile(r"\d+(?:[.,/]\d+)*|[½¼¾]|[A-Za-z]+(?:[.'’-][A-Za-z]+)*"
                    r"|[\u0d80-\u0dff\u200d]+|\S")


def page_words(page, problems=None):
    """[(baseline, [(x0, x1, block, text)])] with punctuation split off."""
    out, block = [], 0
    for y, runs in page_lines(page):
        words, cur, end = [], [], None        # word = list of (x0, x1, glyph)
        for run in runs:
            for k, (x0, x1, glyph, _) in enumerate(run):
                if glyph == " " and k + 1 < len(run) and run[k + 1][0] - x0 < 0.5:
                    continue                  # a joiner, drawn without width
                if glyph == " " or (cur and x0 - end > WORD_GAP):
                    if cur:
                        words.append(cur)
                    cur = []
                if glyph != " ":
                    cur.append((x0, x1, glyph))
                    end = max(x1, end if len(cur) > 1 else x1)
        if cur:
            words.append(cur)
        row, last = [], None
        for w in words:
            x0, x1 = w[0][0], max(c[1] for c in w)
            text = decode([c[2] for c in w], problems)
            if last is None or x0 - last > BLOCK_GAP:
                block += 1
            last = x1
            for m in _TOKEN.finditer(text):
                row.append((x0 + (x1 - x0) * m.start() / len(text), x1, block, m.group()))
        if row:
            out.append((y, row))
    return out


def page_rows(page, number, problems=None):
    w, h = page.rect.width, page.rect.height
    rows = []
    for y, words in page_words(page, problems):
        if y / h > 0.9 and re.fullmatch(r"\d{1,4}", "".join(t[3] for t in words)):
            continue                          # printed page number
        rows.append({"y": round((y - 9) / h, 3),
                     "w": [[round(x / w, 3), b, 0, t] for x, _, b, t in words]})
    return {"page": number, "w": round(w), "h": round(h), "rows": rows}


def as_ocr(numbers) -> dict:
    """The pages in the layout of a Cloud Vision batch file, for the scripts
    that read reference tables (mahakashaya, pratinidhi, materia medica)."""
    import fitz
    doc, responses = fitz.open(PDF), []
    for number in numbers:
        page = doc[number - 1]
        w, h = page.rect.width, page.rect.height
        blocks, text = {}, []
        for y, words in page_words(page):
            line = " ".join(t[3] for t in words)
            line = re.sub(r" (?=[.,;:)])|(?<=\() |(?<=:) (?=-)", "", line)
            text.append(line)
            for x, _, b, t in words:
                blocks.setdefault(b, []).append({
                    "boundingBox": {"normalizedVertices": [{"x": x / w, "y": (y - 9) / h}]},
                    "symbols": [{"text": t}]})
        responses.append({
            "context": {"pageNumber": number},
            "fullTextAnnotation": {"text": "\n".join(text), "pages": [{
                "width": round(w), "height": round(h),
                "blocks": [{"paragraphs": [{"words": ws}]} for ws in blocks.values()]}]}})
    return {"responses": responses}


def load_pages(ocr_dir, batch, numbers) -> dict:
    """The exact text of the pages, or their OCR if ocr_dir is given."""
    if ocr_dir is None:
        return as_ocr(numbers)
    return json.loads((Path(ocr_dir) / batch).read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[3])
    ap.add_argument("--page", type=int)
    ap.add_argument("--out", type=Path, default=REPO / "data/rows")
    args = ap.parse_args()
    import fitz
    doc, problems = fitz.open(PDF), Counter()
    if args.page:
        for _, words in page_words(doc[args.page - 1], problems):
            print(" ".join(w[3] for w in words))
    else:
        for a, b in BATCHES:
            pages = [page_rows(doc[p - 1], p, problems) for p in range(a, b + 1)]
            name = f"{(a - 1) // 50 * 50 + 1}-to-{b}"      # formulas start on p. 172
            path = args.out / f"{name}_rows.json"
            path.write_text(json.dumps({"batch": name, "pages": pages},
                                       ensure_ascii=False), encoding="utf-8")
            print(f"wrote {path.name}: {sum(len(p['rows']) for p in pages)} rows")
        text = REPO / "data/text/Pharmacopoeia_Vol_I.txt"
        if args.out == REPO / "data/rows":
            text.parent.mkdir(exist_ok=True)
            text.write_text("\n".join(
                f"=== page {n} ===\n" + "\n".join(
                    " ".join(w[3] for w in ws) for _, ws in page_words(page, problems)) + "\n"
                for n, page in enumerate(doc, 1)), encoding="utf-8")
            print(f"wrote {text.name}")
    if problems:
        print("glyphs that did not fit:", problems.most_common(20))


if __name__ == "__main__":
    main()
