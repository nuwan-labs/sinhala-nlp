"""
substance.py
────────────
Which substance does a printed ingredient line name?

"ශෝධිත ටංකණ" is borax (purified), "ලෞහ භස්මය" is iron ash, "ශතපුෂ්ප ක්වාථය"
is śatapuṣpa (as a decoction) and "සමභාගව ගත යුතු ය" is no substance at all.
An earlier rule took one Sanskrit word of the line, so different substances met
in nodes such as "purified", "ash" or "root".
"""
from __future__ import annotations
import re
import unicodedata
from collections import Counter

# How the substance is processed. Kept on the edge as `form`.
FORMS = {
    "ශෝධිත": "purified", "ශුද්ධ": "purified", "ශූද්ධ": "purified", "ශෝදත": "purified",
    "චූර්ණ": "powder", "චූර්ණය": "powder",
    "කල්ක": "paste", "කල්කය": "paste",
    "ක්වාථ": "decoction", "ක්වාථය": "decoction", "කෂාය": "decoction",
    "යුෂ": "juice", "යූෂ": "juice", "යුෂය": "juice", "ස්වරස": "juice", "ස්වරසය": "juice", "ඉස්ම": "juice",
    "ලේපය": "paste",
}
ASH = ("භස්මය", "භස්මො", "භස්මස", "භෂ්මය", "භස්ම", "භෂ්ම")

# Parts of a plant. "අශෝක පොතු" is still aśoka.
PARTS = frozenset("""මුල් මුලේ මුල අල පොතු කොළ මල් ඇට ගෙඩි දළු කරල් බීජ ඵල පත්‍ර දඬු
    ලෙලි නැටි මූල සහමුලින් පංචාංගය පත් ඇටමද මද""".split())

# Words that say how much or how, not what.
_NOT_NAMES = frozenset("""
    සමභාගව සමභාග සමබාගව සමභාගවයි සම භාගව සමාන සමව සමානව බරට බරක් බරකි බරක බරින් බර එකින් එක
    ප්‍රත්‍යෙකව ප්‍රත්‍යෙක ප්‍රත්‍යකව මිලිතව මිලිත බැගින් බැගිනි එකතුව මදට මදටිය
    මේ මෙම මේවා මේවායේ මෙය එය ඒ යන යනු සියල්ල සියල්ලෙන්ම සියලු සියළු සියල්ලේම ද්‍රව්‍ය
    ද්‍රව්‍යය ද්‍රව්‍යයන් වර්ග කර්ෂය කර්ෂ පලම පලං අර්ධ මනා නැලිය තුලාව යි යී ය වේ වෙයි ද
    ගත ගන්න ගන්නේ ගනු ගෙන ගැනේ යුතු යුතුය යුතුයි ගතයුතු ගන්නේය කිරා විස්ස පමණ අවශ්‍ය
    සහ හා මෙන් දෙගුණයයි දෙගුණයකි ගුණයයි ගුණයකි ගුණය ගුණයක් සිව් සිවු දෙගුණ බැද වෙන වෙනම වෙන්ව
    ඝන ප්‍රතිනිධි ප්‍ර නි අභාවයෙහි යථා යෝග්‍ය ප්‍රමාණයක් ප්‍රමාණයෙනි එකයි සඳහා ශේෂය
    වගෙන් යොදා වන්නේ දෙගුණයක් පාදයට පාකයක් වීමෙන් සුණු යුෂයෙන් සිඳුනාට අරිෂ්ටය පොට්ටනි චූර්ණකොට කකාරා
    සම්බාගව අමුවෙන් ආදි ආදිය හෝ ගත් විශේෂ සිඳ එම කලඳ සතර ශීත හය
    පෙරාගන්න ශෝධනය ඉතිරි අර්ධයක් අට දෙබරක් ස්වල්පයක්
""".split())
# A line with one of these is a sentence, not a list of names.
_VERBS = frozenset("""
    යුතු යුතුය යුතුයි ගතයුතු ගන්න ගන්නේ ගනු ගෙන ගැනේ කොට කර කළ කරන්න කරන්නේ කරනු කරගත් සාදා දමා
    අඹරා මිරිකා සිඳුවා සිඳුවනු කොටා තබා තබන්න පෙරා වියලා සෝදා මිශ්‍ර නස යෙදේ වූ කල්හි කල
    පිළියෙල යෙදිය යෙදීම සිඳී ගිය ලැබේ බීමට කෑ එක් පසු පසුය අයත් සන්ධාන සිට දක්වා
    යෝදා පෙඟවීමට තම්බාගත් කරන්නේය ගරා ගසා බහා සිඳවා බැදගත් කපා බා ගත්තාට සිඳවන්න
""".split())
_EXCEPT = frozenset(("හැර", "රහිතව", "නොමැත", "නියමය", "වෙනුවට"))
# Indications that ran into the ingredient list.
_DISEASES = frozenset("අර්ශස් අතීසාර ග්‍රහණි වමනය".split())
_VAGUE = frozenset(("විෂ",))          # "විෂ ( වච්චනාවි )": the name is in the bracket
# Sinhala words that only look like Sanskrit ones: කිරි is milk, not kiri "boar".
_HOMOGRAPHS = frozenset("කිරි මී වරා වේලා කංසා තල".split())
_LETTER = re.compile("[\u0d85-\u0dc6]")


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "").replace("ලොෟහ", "ලෞහ")


def _split_brackets(text: str) -> tuple[str, list[str]]:
    """(text outside brackets, [texts inside])."""
    inside = re.findall(r"\(([^()]*)", text)
    outside = re.sub(r"\([^()]*\)?", " ", text).replace(")", " ")
    return outside, inside


def _names(words: list[str]) -> list[str]:
    return [w for w in words if len(w) > 1 and w not in ("ක්", "යි")
            and _LETTER.search(w) and w not in _NOT_NAMES]


def _words(text: str) -> list[str]:
    return [w.strip(".-–=*:'\"") for w in text.split() if w.strip(".-–=*:'\"")]


def common_names(surfaces, minimum=4) -> frozenset:
    """Names that stand alone on at least `minimum` ingredient lines."""
    count = Counter(r["name"] for s in surfaces for r in read(s))
    return frozenset(n for n, c in count.items() if c >= minimum)


def _in_sentence(text: str, known) -> list[dict]:
    """Ingredients inside an instruction: well-known names only. A list part
    without a verb counts; otherwise the line must name exactly one."""
    if any(w in _EXCEPT for w in _words(text)):
        return []
    listed = [r for part in text.split(",") if not any(w in _VERBS for w in _words(part))
              for r in read(part) if r["name"] in known]
    if len(listed) > 1:
        return listed
    words = [w for w in _words(text) if w in known]
    return read(words[0]) if len(set(words)) == 1 else []


def read(surface: str, known=frozenset()) -> list[dict]:
    """The substances of one printed line, each
    {name, words, form, synonyms, ash}; [] if the line names none."""
    text = nfc(surface)
    outside, inside = _split_brackets(text)
    if any(w in _DISEASES for w in _words(outside)):
        return []
    sentence = any(w in _VERBS for w in _words(outside))
    parts = [p for p in outside.split(",") if _names(_words(p))]
    if len(parts) > 1:
        if sentence:
            return _in_sentence(outside, known)
        return [r for p in parts for r in read(p, known)]
    left, *right = outside.split("=")
    synonyms = [s for s in inside if "ප්‍රතිනිධි" not in s and "ප්‍ර ." not in s
                and "අභාවයෙහි" not in s] + right
    left = re.split(r"\sහෝ\s", left)[0]
    words = _names(_words(left))
    if (not words or words[0] in _VAGUE and len(words) == 1) and synonyms:
        return read(synonyms[0])
    form = None if sentence else next((FORMS[w] for w in words if w in FORMS), None)
    core = [w for w in words if w not in FORMS]
    if not core:
        return []
    if sentence and len([w for w in core if w not in _VERBS and w not in PARTS]) > 1:
        return _in_sentence(outside, known)
    core = [w for w in core if w not in _VERBS]
    if not core or all(w in PARTS for w in core):
        return []
    ash = next((a for a in ASH if core[-1].endswith(a)), None)
    if ash:
        base = core[-1][:-len(ash)]
        core = core[:-1] + ([base] if base else [])
        if not core:
            return []
    return [{"name": " ".join(core) + (" භස්ම" if ash else ""), "words": core,
             "form": form, "ash": bool(ash),
             "synonyms": [" ".join(_names(_words(s))) for s in synonyms]}]


def word_index(lexicon: dict) -> tuple[dict, dict]:
    """(whole, direct): {name: (lemma, gloss, method)}. `whole` holds names the
    lexicon resolved as a complete line; `direct` single words found in the
    dictionary as they stand. Guessed splits and glossary matches of a word
    inside a longer line are left out."""
    whole, direct = {}, {}
    for surface, rec in lexicon.items():
        words = rec.get("words") or []
        for w in words:
            if (not w.get("lemma") or w["word"] in _HOMOGRAPHS
                    or w["word"] in FORMS or w["word"] in PARTS or w["word"] in ASH):
                continue
            entry = (w["lemma"], w.get("gloss") or "", w.get("method"))
            if len(words) == 1:
                whole[nfc(surface)] = entry
            if w.get("method") == "direct" and "+" not in w["lemma"]:
                direct.setdefault(nfc(w["word"]), entry)
    return whole, direct


def lemma_of(item: dict, index):
    """(lemma, gloss, method) if one Sanskrit word covers the whole name, or a
    synonym printed beside it; else (None, None, None)."""
    whole, direct = index
    if item["ash"]:
        hit = direct.get(" ".join(item["words"]))
        return (f"{hit[0]} bhasma", hit[1], hit[2]) if hit else (None, None, None)
    main = [w for w in item["words"] if w not in PARTS]
    for name in (item["name"], main[0] if len(main) == 1 else None, *item["synonyms"]):
        if name in direct:
            return direct[name]
        if name in whole and name == item["name"]:
            return whole[name]
    return None, None, None
