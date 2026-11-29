"""Fetch + clean the Sinhala Wikipedia baseline (general-domain, encyclopaedic).

    python -m research.fetch_wiki            # downloads dump if absent, writes
                                             # data/baselines/siwiki_docs.jsonl

Each output line is one article: {"title", "text"}; markup stripped with
mwparserfromhell; redirects, non-article namespaces, and articles with <50
Sinhala-script tokens are dropped.  Deterministic given the dump file.
"""
from __future__ import annotations
import bz2, json, re, sys, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import mwparserfromhell

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "baselines"
DUMP = OUT / "siwiki.xml.bz2"
URL = "https://dumps.wikimedia.org/siwiki/latest/siwiki-latest-pages-articles.xml.bz2"
SIN = re.compile(r"[඀-෿]")


def clean(wikitext: str) -> str:
    try:
        code = mwparserfromhell.parse(wikitext)
        for t in code.filter_templates(recursive=False):
            try:
                code.remove(t)
            except ValueError:
                pass
        txt = code.strip_code(normalize=True, collapse=True)
    except Exception:
        return ""
    lines = []
    for ln in txt.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith(("|", "{", "!", "*", "#", "=")):
            continue
        if len(SIN.findall(ln)) < 0.5 * len(re.sub(r"\s", "", ln)):
            continue  # mostly non-Sinhala line (tables, refs, latin)
        lines.append(ln)
    return "\n".join(lines)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if not DUMP.exists():
        print("downloading", URL)
        urllib.request.urlretrieve(URL, DUMP)
    n_in = n_out = 0
    with bz2.open(DUMP, "rb") as fh, open(OUT / "siwiki_docs.jsonl", "w", encoding="utf-8") as out:
        title = ns = None
        for ev, el in ET.iterparse(fh, events=("end",)):
            tag = el.tag.rsplit("}", 1)[-1]
            if tag == "title":
                title = el.text
            elif tag == "ns":
                ns = el.text
            elif tag == "page":
                el.clear()
            elif tag == "text":
                n_in += 1
                txt = el.text or ""
                if ns == "0" and not txt.lstrip().lower().startswith(("#redirect", "#යළි")):
                    c = clean(txt)
                    if sum(1 for w in c.split() if SIN.search(w)) >= 50:
                        out.write(json.dumps({"title": title, "text": c}, ensure_ascii=False) + "\n")
                        n_out += 1
                el.clear()
    print(f"pages read {n_in:,}; articles kept {n_out:,}")


if __name__ == "__main__":
    main()
