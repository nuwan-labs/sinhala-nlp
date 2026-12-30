"""
pdf_numbers.py
──────────────
Find numbers that OCR misread, using the PDF's own text layer.

The Vol I source PDF is a born-digital Word export, so its digits are exact.
(Its Sinhala letters are not usable directly: the font's Unicode table is
broken.) Google Cloud Vision misreads some digits; most often "2 යි" becomes
"28" and "½" becomes "2".

Every OCR token that holds a digit is compared with the PDF word printed at
the same place on the page. The differences are written to
data/rows/number_corrections.json, which extract_pharma_v4.py applies. The
row files stay a faithful copy of the OCR.

Each correction is {page, y, x, ocr, pdf}: `y` is the row and `x`/`ocr` the
token as stored in the row file. `pdf` is the replacement; "" deletes the
token; `ocr` = "" inserts a number the OCR missed.

USAGE
  pip install pymupdf
  python pipeline/pdf_numbers.py
"""
from __future__ import annotations
import glob
import json
import re
from pathlib import Path

import pymupdf

REPO = Path(__file__).resolve().parent.parent
PDF = REPO / "data" / "source" / "Pharmacopoeia_Vol_I.pdf"
OUT = REPO / "data" / "rows" / "number_corrections.json"

Y_SHIFT = 0.003    # OCR boxes start this much lower than PDF boxes
Y_TOL = 0.0085     # half a line
X_LEFT = 0.012     # an OCR token may start this far left of the PDF word
X_RIGHT = 0.004
FOOTER_Y = 0.915   # page numbers
LABEL_X_MAX = 0.25  # right edge of the label column (extract_pharma_v4)

GLYPHS = {"½": "1/2", "¼": "1/4", "¾": "3/4", "⁄": "/"}
NUM = re.compile(r"\d+(?:[./]\d+)*(?:-\d+(?:[./]\d+)*)*")


def numbers(text: str) -> list[str]:
    for glyph, plain in GLYPHS.items():
        text = text.replace(glyph, plain)
    return NUM.findall(text)


def pdf_numbers(page) -> list[dict]:
    """Every number on the page with the box of the word that holds it."""
    w, h = page.rect.width, page.rect.height
    out = []
    words = [list(q[:5]) for q in page.get_text("words")]
    for q, nxt in zip(words, words[1:]):            # "1/" "2" set as two words
        if re.search(r"\d/$", q[4]) and nxt[4][:1].isdigit() and abs(q[1] - nxt[1]) < 2:
            q[2], q[4], nxt[4] = nxt[2], q[4] + nxt[4], ""
    for x0, y0, x1, _y1, text in words:
        nums = numbers(text)
        if nums and y0 / h < FOOTER_Y:
            out.append({"x0": x0 / w, "x1": x1 / w, "y": y0 / h + Y_SHIFT,
                        "nums": nums})
    return out


def page_corrections(page_num: int, rows: list[dict], words: list[dict]):
    fixes, unmatched = [], []
    hits = {i: [] for i in range(len(words))}      # PDF word → OCR tokens
    for row in rows:
        for token in row["w"]:
            x, text = token[0], token[3]
            if not re.search(r"[\d½¼¾]", text):
                continue
            near = [i for i, q in enumerate(words)
                    if abs(q["y"] - row["y"]) < Y_TOL
                    and q["x0"] - X_LEFT <= x <= q["x1"] + X_RIGHT]
            if not near:
                unmatched.append((row["y"], x, text))
                continue
            # prefer the word that starts closest to the token
            best = min(near, key=lambda i: abs(words[i]["x0"] - x))
            exact = [i for i in near if numbers(text) == words[i]["nums"]]
            hits[exact[0] if exact else best].append((row["y"], x, text))

    def fix(y, x, ocr, pdf):
        fixes.append({"page": page_num, "y": y, "x": x, "ocr": ocr, "pdf": pdf})
        if "/" in pdf:                  # "1 / 2" for "1 1/2": drop the slash
            for row in rows:
                if row["y"] == y:
                    for t in row["w"]:
                        if t[3] in ("/", "⁄") and abs(t[0] - x) < 0.015:
                            fixes.append({"page": page_num, "y": y, "x": t[0],
                                          "ocr": t[3], "pdf": ""})

    for i, tokens in hits.items():
        word = words[i]
        if not tokens:                              # OCR missed the number
            shifted = next((u for u in unmatched if numbers(u[2]) == word["nums"]
                            and abs(u[0] - word["y"]) < 0.05
                            and abs(u[1] - word["x0"]) < 0.025), None)
            if shifted:                             # read, but a little displaced
                unmatched.remove(shifted)
                continue
            row = min(rows, key=lambda r: abs(r["y"] - word["y"]), default=None)
            if row and abs(row["y"] - word["y"]) < Y_TOL:
                fix(row["y"], round(word["x0"], 3), "", " ".join(word["nums"]))
            continue
        tokens.sort(key=lambda t: t[1])
        read = [n for t in tokens for n in numbers(t[2])]
        if read == word["nums"]:
            continue
        if len(tokens) == len(word["nums"]):
            for (y, x, text), num in zip(tokens, word["nums"]):
                if numbers(text) != [num]:
                    fix(y, x, text, num)
        elif any(numbers(t[2]) == word["nums"] for t in tokens):
            keep = next(t for t in tokens if numbers(t[2]) == word["nums"])
            for y, x, text in tokens:               # right number plus debris
                if (y, x, text) != keep:
                    fix(y, x, text, "")
        else:                                       # one number split or joined
            (y, x, text), rest = tokens[0], tokens[1:]
            fix(y, x, text, " ".join(word["nums"]))
            for ry, rx, rtext in rest:
                fix(ry, rx, rtext, "")
    # No number is printed here: a letter read as a digit ("යි." as "8.").
    # The label column is left alone.
    for y, x, text in unmatched:
        if x >= LABEL_X_MAX:
            fix(y, x, text, "")
    return fixes, [u for u in unmatched if u[1] < LABEL_X_MAX]


def main():
    doc = pymupdf.open(PDF)
    fixes, unmatched = [], []
    for path in sorted(glob.glob(str(REPO / "data" / "rows" / "*_rows.json"))):
        for page in json.load(open(path, encoding="utf-8"))["pages"]:
            f, u = page_corrections(page["page"], page["rows"],
                                    pdf_numbers(doc[page["page"] - 1]))
            fixes += sorted(f, key=lambda c: (c["y"], c["x"], c["ocr"]))
            unmatched += [[page["page"], *t] for t in u]
    with open(OUT, "w", encoding="utf-8") as out:
        out.write('{"corrections": [\n')
        out.write(",\n".join(json.dumps(c, ensure_ascii=False) for c in fixes))
        out.write("\n]}\n")
    print(f"{len(fixes)} corrections → {OUT.relative_to(REPO)}")
    print(f"{len(unmatched)} OCR tokens with no number printed there:", unmatched)


if __name__ == "__main__":
    main()
