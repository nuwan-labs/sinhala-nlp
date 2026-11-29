"""Polite crawl of instituteofayurveda.org plant pages (facts only), cached raw HTML.

    python -m research.fetch_ioa      # -> data/external/ioa/plants.jsonl
Same URL scheme as nuwan-labs/ayurvedic-explorer's scraper, with caching, retries,
a source URL and retrieval date per record.  Private use only.
"""
from __future__ import annotations

import datetime
import re
import time

import requests

from . import common as C

LIST = "http://www.instituteofayurveda.org/plants/plants_list.php?s=Scientific_name&L={}"
DETAIL = "http://www.instituteofayurveda.org/plants/plants_detail.php?i={}&s=Scientific_name&L={}"
OUT = C.DATA / "external" / "ioa"
H = {"User-Agent": "AcademicKGBuilder/0.1 (low-volume academic research; python-requests)"}
LABELS = ["Scientific Synonyms", "Previous name used in the website", "Family name", "English name", "Sinhala name",
          "Tamil name", "Sanskrit name", "Conservation status", "Description", "Native Distribution Status",
          "Edible parts", "Treatment for", "Parts used in Treatment", "Related Medical Properties", "Further Information"]


def get(url, path):
    if path.exists():
        return path.read_text(encoding="utf-8", errors="ignore")
    for k in range(4):
        try:
            r = requests.get(url, headers=H, timeout=40)
            if r.status_code == 200:
                r.encoding = r.apparent_encoding or "utf-8"
                path.write_text(r.text, encoding="utf-8"); time.sleep(1.5); return r.text
        except Exception:
            pass
        time.sleep(5 * (k + 1))
    return None


def parse(pid, letter, html):
    t = re.sub(r"(?s)<script.*?</script>|<style.*?</style>", "", html)
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", t))
    t = re.sub(r"(\|\s*)+", "| ", t)
    rec = {"id": pid, "url": DETAIL.format(pid, letter), "retrieved": datetime.date.today().isoformat()}
    m = re.search(r"\|\s*([A-Z][a-z]+ [a-z][^|]{2,80}?)\s*\|\s*Scientific Synonyms", t)
    rec["scientific_name"] = m.group(1).replace("*", "").strip() if m else None
    for i, lab in enumerate(LABELS[:-1]):
        a = t.find(lab + ":")
        if a < 0:
            continue
        b = t.find(LABELS[i + 1] + ":", a)
        v = t[a + len(lab) + 1: b if b > 0 else a + 600].strip(" |")
        v = [x.strip() for x in v.split("|") if x.strip() and x.strip() != "-->"]
        rec[lab.lower().replace(" ", "_")] = None if not v or v == ["Available soon"] else v
    return rec


def main():
    (OUT / "html").mkdir(parents=True, exist_ok=True)
    ids = {}
    for L in [chr(c) for c in range(65, 91)]:
        h = get(LIST.format(L), OUT / "html" / f"list_{L}.html") or ""
        m = re.search(r"scientificArray\s*=\s*Array\((.*?)\);", h, re.S)
        e = re.findall(r"'(.*?)'", m.group(1)) if m else []
        for i in range(0, len(e) - 1, 2):
            if e[i].isdigit():
                ids.setdefault(e[i], L)
    print(len(ids), "plant ids", flush=True)
    out = []
    for k, (pid, L) in enumerate(sorted(ids.items(), key=lambda x: int(x[0]))):
        h = get(DETAIL.format(pid, L), OUT / "html" / f"p_{pid}.html")
        if h:
            out.append(parse(pid, L, h))
        if k % 100 == 0:
            print(k, len(out), flush=True)
            C.write_jsonl(OUT / "plants.jsonl", out)
    C.write_jsonl(OUT / "plants.jsonl", out)
    print("done", len(out), sum(1 for r in out if r.get("sinhala_name")), "with Sinhala name")


if __name__ == "__main__":
    main()
