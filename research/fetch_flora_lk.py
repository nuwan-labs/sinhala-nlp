"""Polite crawl of floraofsrilanka.com species pages (facts only), cached raw HTML.

    python -m research.fetch_flora_lk        # -> data/external/flora_lk/species.jsonl

Rate: one request per 1.5 s; resumes from the cache.  The site is 'All rights
reserved': the extracted table stays private (not redistributed).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import requests

from . import common as C

BASE = "https://floraofsrilanka.com"
OUT = C.DATA / "external" / "flora_lk"
H = {"User-Agent": "AcademicKGBuilder/0.1 (low-volume academic research; python-requests)"}
FIELDS = ["Genus", "Group", "Family", "Common sinhala name", "Habit", "Origin", "Conservation status",
          "Legal status", "Similar species", "All vernacular names"]


def get(url, path):
    if path.exists():
        return path.read_text(encoding="utf-8")
    for k in range(4):
        try:
            r = requests.get(url, headers=H, timeout=40)
            if r.status_code == 200:
                path.write_text(r.text, encoding="utf-8"); time.sleep(1.5); return r.text
            time.sleep(5 * (k + 1))
        except Exception:
            time.sleep(5 * (k + 1))
    return None


def text(html):
    html = re.sub(r"(?s)<script.*?</script>|<style.*?</style>", "", html)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", html))


def parse(sid, html):
    t = text(html)
    rec = {"id": sid, "url": f"{BASE}/species/{sid}"}
    m = re.search(r"Botanical Name\s*\|?\s*/\s*\|?\s*(.*?)\s*\|\s*\|?\s*Genus", t)
    rec["botanical_name"] = re.sub(r"[|\s]+", " ", m.group(1)).strip() if m else None
    seg = t[t.find("Botanical Name"):t.find("Featured image")].replace(":", " ")
    seg = seg[seg.find("Genus"):]
    for i, f in enumerate(FIELDS):
        a = seg.find(f + " ")
        if a < 0:
            continue
        rest = seg[a + len(f):]
        nxt = [rest.find(" " + g + " ") for g in FIELDS[i + 1:] if rest.find(" " + g + " ") >= 0]
        val = rest[: min(nxt)] if nxt else rest
        val = re.sub(r"\s*\|\s*", " | ", val).strip(" |:")
        rec[f.lower().replace(" ", "_")] = val or None
    sy = t.find("Synonyms"); rf = t.find("References", sy)
    rec["synonyms_block"] = t[sy:rf].strip(" |") if sy > 0 else None
    return rec


def main():
    (OUT / "html").mkdir(parents=True, exist_ok=True)
    ids = {}
    first = get(f"{BASE}/species", OUT / "html" / "list_1.html")
    last = max(int(x) for x in re.findall(r"page=(\d+)", first))
    for p in range(1, last + 1):
        h = first if p == 1 else get(f"{BASE}/species?page={p}", OUT / "html" / f"list_{p}.html")
        for sid in re.findall(r'href="https://floraofsrilanka.com/species/(\d+)"', h or ""):
            ids[sid] = 1
    print(len(ids), "species ids", flush=True)
    out = []
    for k, sid in enumerate(sorted(ids, key=int)):
        h = get(f"{BASE}/species/{sid}", OUT / "html" / f"sp_{sid}.html")
        if h:
            out.append(parse(sid, h))
        if k % 200 == 0:
            print(k, len(out), flush=True)
    C.write_jsonl(OUT / "species.jsonl", out)
    print("done", len(out), sum(1 for r in out if r.get("common_sinhala_name")), "with Sinhala name")


if __name__ == "__main__":
    main()
