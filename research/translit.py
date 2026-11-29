"""Deterministic Sinhala-script transliteration.

  to_iso(text)   -> ISO 15919 Latin (the common script RQ4 bridges into)
  to_slp1(word)  -> SLP1 (for Monier-Williams headword lookup); returns None
                    when the word contains a Sinhala-only sound with no
                    Sanskrit counterpart (ä, ǣ, prenasalised stops, f).

Inherent vowel 'a' is written unless suppressed by al-lakuna (virama) or
replaced by a vowel sign.  ZWJ (used for rakaransaya / yansaya) is dropped.
"""
from __future__ import annotations

from . import common as C

# consonant -> (iso, slp1)
CONS = {
    "ක": ("k", "k"), "ඛ": ("kh", "K"), "ග": ("g", "g"), "ඝ": ("gh", "G"), "ඞ": ("ṅ", "N"),
    "ඟ": ("n̆g", None), "ච": ("c", "c"), "ඡ": ("ch", "C"), "ජ": ("j", "j"), "ඣ": ("jh", "J"),
    "ඤ": ("ñ", "Y"), "ඥ": ("jñ", "jY"), "ඦ": ("n̆j", None), "ට": ("ṭ", "w"), "ඨ": ("ṭh", "W"),
    "ඩ": ("ḍ", "q"), "ඪ": ("ḍh", "Q"), "ණ": ("ṇ", "R"), "ඬ": ("n̆ḍ", None), "ත": ("t", "t"),
    "ථ": ("th", "T"), "ද": ("d", "d"), "ධ": ("dh", "D"), "න": ("n", "n"), "ඳ": ("n̆d", None),
    "ප": ("p", "p"), "ඵ": ("ph", "P"), "බ": ("b", "b"), "භ": ("bh", "B"), "ම": ("m", "m"),
    "ඹ": ("m̆b", None), "ය": ("y", "y"), "ර": ("r", "r"), "ල": ("l", "l"), "ව": ("v", "v"),
    "ශ": ("ś", "S"), "ෂ": ("ṣ", "z"), "ස": ("s", "s"), "හ": ("h", "h"), "ළ": ("ḷ", "L"),
    "ෆ": ("f", None),
}
# independent vowel -> (iso, slp1)
VOW = {
    "අ": ("a", "a"), "ආ": ("ā", "A"), "ඇ": ("æ", None), "ඈ": ("ǣ", None), "ඉ": ("i", "i"),
    "ඊ": ("ī", "I"), "උ": ("u", "u"), "ඌ": ("ū", "U"), "ඍ": ("r̥", "f"), "ඎ": ("r̥̄", "F"),
    "ඏ": ("l̥", "x"), "ඐ": ("l̥̄", "X"), "එ": ("e", "e"), "ඒ": ("ē", "e"), "ඓ": ("ai", "E"),
    "ඔ": ("o", "o"), "ඕ": ("ō", "o"), "ඖ": ("au", "O"),
}
# dependent vowel sign -> (iso, slp1)
SIGN = {
    "ා": ("ā", "A"), "ැ": ("æ", None), "ෑ": ("ǣ", None), "ි": ("i", "i"), "ී": ("ī", "I"),
    "ු": ("u", "u"), "ූ": ("ū", "U"), "ෘ": ("r̥", "f"), "ෲ": ("r̥̄", "F"), "ෟ": ("l̥", "x"),
    "ෳ": ("l̥̄", "X"), "ෙ": ("e", "e"), "ේ": ("ē", "e"), "ෛ": ("ai", "E"), "ො": ("o", "o"),
    "ෝ": ("ō", "o"), "ෞ": ("au", "O"),
}
OTHER = {"ං": ("ṁ", "M"), "ඃ": ("ḥ", "H"), "ඁ": ("m̐", "~")}
VIRAMA = "්"


def _translit(word: str, which: int):
    w = C.nfc(word).replace(C.ZWJ, "")
    out = []
    i = 0
    while i < len(w):
        ch = w[i]
        if ch in CONS:
            out.append(CONS[ch][which])
            nxt = w[i + 1] if i + 1 < len(w) else ""
            if nxt == VIRAMA:
                i += 2
                continue
            if nxt in SIGN:
                out.append(SIGN[nxt][which])
                i += 2
                continue
            out.append("a")
            i += 1
            continue
        if ch in VOW:
            out.append(VOW[ch][which])
        elif ch in OTHER:
            out.append(OTHER[ch][which])
        elif ch in SIGN:            # stray sign (OCR): keep its vowel
            out.append(SIGN[ch][which])
        elif ch == VIRAMA:
            pass
        else:
            out.append(ch)
        i += 1
    if which == 1 and any(o is None for o in out):
        return None
    return "".join(o for o in out if o is not None)


def to_iso(text: str) -> str:
    return " ".join(_translit(t, 0) for t in text.split())


def to_slp1(word: str):
    return _translit(word, 1)


_ISO2IAST = [("r̥̄", "ṝ"), ("r̥", "ṛ"), ("l̥̄", "ḹ"), ("l̥", "ḷ"), ("ē", "e"), ("ō", "o"), ("ṁ", "ṃ")]


def to_iast(text: str) -> str:
    """IAST (the convention ByT5-Sanskrit was trained on).  Differs from ISO
    15919 only in long e/o, vocalic r/l and anusvara; Sinhala-only sounds keep
    their ISO letters (æ, ǣ, n̆g, ...), which no Sanskrit model has seen."""
    s = to_iso(text)
    for a, b in _ISO2IAST:
        s = s.replace(a, b)
    return s
