"""
indication_terms.py
───────────────────
Find disease terms in Sinhala indication text (`ප්‍රයෝග`).

Used by icd11_tm2_mapper.py, which decides what each surface form means, and
by the KG builder and gazetteer, which look the forms up.
"""
from __future__ import annotations
import json
import re
import unicodedata
from pathlib import Path

# Case and postposition endings on Sinhala nouns, longest first.
ENDINGS = ("යන්ගේ", "යන්හිදී", "යන්හි", "යන්ට", "යනට", "යෙහිදී", "යෙහි",
           "යන්", "යෙන්", "වලට", "යට", "යයි", "යි", "ය", "ට")
NEGATIONS = {"අහිත", "නොයෙදේ"}
_EDGE = " ,.;:!?()[]\"'*-–—"


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


def words(text: str) -> list[str]:
    """Words of the text; punctuation between two words becomes "" so that
    they are not read as one term."""
    out = []
    for raw in nfc(text).split():
        word = raw.strip(_EDGE)
        if raw[0] in _EDGE:
            out.append("")
        if word:
            out.append(word)
            if raw[-1] in _EDGE:
                out.append("")
    return out


def stems(word: str):
    """The word itself, then the word without its ending."""
    yield word
    for ending in ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= 2:
            yield word[: -len(ending)]


def sentences(text: str):
    """Sentences of the text, without those that say "not suitable for" or
    "is not used in"."""
    for sentence in re.split(r"\s\.|\.\s|\.$", nfc(text)):
        if not any(w in NEGATIONS for w in sentence.split()):
            yield sentence


def find_terms(text: str, lookup, ignored) -> list[tuple]:
    """[(surface, lookup(surface))] for the disease terms in text order.

    Two words are tried before one: "විෂම ජ්වර" is intermittent fever, not
    fever. An ignored pair is skipped whole: "යෝනි ශූල" is not abdominal pain."""
    found = []
    for sentence in sentences(text):
        tokens, i = words(sentence), 0
        while i < len(tokens):
            step = 1
            pair = " ".join(tokens[i:i + 2]) if all(tokens[i:i + 2]) else ""
            for surface in (pair, tokens[i]):
                if not surface:
                    continue
                n = 2 if " " in surface else 1
                if any(s in ignored for s in stems(surface)):
                    step = n
                    break
                hit = lookup(surface)
                if hit:
                    found.append((surface, hit))
                    step = n
                    break
            i += step
    return found


def load_lookup(lexicon_dir: Path):
    """(lookup, ignored) for find_terms, from the mapper's output."""
    mapping = json.loads((lexicon_dir / "indication_icd11_tm2.json")
                         .read_text(encoding="utf-8"))
    overrides = json.loads((lexicon_dir / "indication_overrides.json")
                           .read_text(encoding="utf-8"))
    surfaces = {s: lemma for lemma, rec in mapping.items() for s in rec["surfaces"]}
    return surfaces.get, {nfc(s) for s in overrides["ignore"]}
