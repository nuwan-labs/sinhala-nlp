"""
extract_pharma_v3.py
────────────────────
Deterministic state machine for Ayurvedic pharmacopoeia pages.
Reads row-level compact JSON produced by shrink_ocr_v4.py.

INPUT FORMATS (auto-detected from JSON keys)
─────────────────────────────────────────────
  Single page  {"page": N, "rows": [...]}
  Pair         {"page_a": [...], "page_b": [...]}
  Batch        {"batch": "151-to-200", "pages": [{"page":N,"rows":[...]}, ...]}

BATCH MODE
──────────
All pages in a batch file are processed in sequence.  Cross-page continuation
entries (entries with no entry number at the top of a page) are automatically
merged into the last entry of the preceding page.  Every output entry carries
a "source_page" field for traceability.

Output schema (batch):
  {
    "batch":        "151-to-200",
    "entries":      [ {"source_page": 172, "අංකය": 1, ...}, ... ],
    "partial_tail": "..."          ← unresolved rows from the last page
  }

COLUMN ZONES  (x normalised to [0, 1])
───────────────────────────────────────
  x < 0.15            ENTRY_NUM   entry numbers  "44.", "45."
  0.15 ≤ x < 0.25     LABEL       field labels   "සංස්කරණය", "යෝගය"
  0.25 ≤ x < 0.32     SEP         OCR artefacts  ": -"
  x ≥ 0.32            CONTENT     all meaningful content

USAGE
─────
  python extract_pharma_v3.py <rows.json> [output.json]
  python extract_pharma_v3.py --pair <pair_rows.json> [output.json]  # legacy
"""

import json, re, sys
from decimal import Decimal
from pathlib import Path

# Numbers the OCR misread, found by pdf_numbers.py from the PDF's text layer.
CORRECTIONS_PATH = (Path(__file__).resolve().parent.parent
                    / 'data' / 'rows' / 'number_corrections.json')

# ── Zone thresholds ────────────────────────────────────────────────────────
ENTRY_NUM_X    = 0.15
LABEL_X_MAX    = 0.25
SEP_X_MAX      = 0.32
CONTENT_X      = 0.32
NAME_COL_GAP   = 0.15   # x-gap OR block_id change → new ingredient column
SHARED_QTY_X   = 0.45   # unit word at x > this → shared-quantity row
X_PRIMARY_INGR = 0.50   # right edge of primary ingredient-name zone
STRANDED_X     = 0.70   # minimum x for a stranded last-ingredient word

# ── Vocabulary ─────────────────────────────────────────────────────────────
UNIT_WORDS = {
    # Indian system
    'තෝලා',       # 12 g
    'තෝල',        # alternate spelling of තෝලා
    'කර්ෂ',       # 15 g  (Lankan) / 16 g (Indian)
    'කර්ෂා',      # alternate spelling
    'පල',         # 60 g  (also: පලං)
    'ශාණ',        # 4 g
    'මාෂ',        # 1 g
    'මාෂක',       # alternate spelling
    'කෝල',        # 8 g   (2 shana)
    'භාග',        # parts / ratio unit
    # Lankan solid/weight scale
    'රක්තිකා',    # 125 mg
    'ගුංජා',      # 125 mg (OCR may read ගංජා → corrected below)
    'මංචාඩි',     # 250 mg
    'කලං',        # 5 g
    'කලන්',       # alternate spelling of කලං
    'අඩපලං',      # 30 g
    'පලං',        # 60 g  (same as පල)
    'ප්‍රසෘති',   # 120 g
    'අර්ධශරාව',   # 240 g
    'ශරාව',       # 480 g
    'ප්‍රස්ථ',    # 960 g
    'නැලි',       # = ප්‍රස්ථ (960 g / 960 ml)
    'ආඪක',        # 3840 g
    'ද්‍රෝණ',     # 15360 g
    'තුලා',       # 6000 g  (=100 palam)
    'පලම්',       # = පල / පලං variant
    # Volume / liquid units
    'ලීටර්',      # litre (volume equivalent, like ග්‍රෑ for solids)
    'ලී',         # abbreviated litre
    'සේරු',       # traditional liquid measure
    'පත',         # liquid measure (= අර්ධශරාව)
    'කුඩව',       # small measure
    'බෝ',         # traditional measure
    'බෝතල',       # bottle measure
    # Imperial / colonial units
    'රාත්තල්',    # pound (British era)
    'ග්‍රෑම්ස්',  # grams (English loanword variant)
    # Time-based dosage units that appear as quantities
    'රා',         # රා. abbreviation (used in some formulas)
    # Teaspoon (two tokens merged before detection)
    'තේ හැඳි',    # teaspoon
}

# Multi-word units: each tuple is a sequence of consecutive OCR tokens that
# form a single unit.  They are merged in classify_row before any downstream
# function sees them, so UNIT_WORDS can treat them as a single string.
MULTI_WORD_UNITS = [
    ('තේ', 'හැඳි'),   # teaspoon
]

LABEL_TO_STATE = {
    'යෝගය':       'YOGAYA',
    'සංස්කරණය':   'SANSKARANAYA',
    'ප්‍රයෝග':    'PRAYOGA',
    'අනුපාන':     'ANUPANA',
    'මාත්‍රාව':   'MATRAVA',
}

FIELD_KEY = {
    'SANSKARANAYA': 'සංස්කරණය',
    'PRAYOGA':      'ප්‍රයෝග',
    'ANUPANA':      'අනුපාන',
    'MATRAVA':      'මාත්‍රාව',
    'SAYU':         'සටහන',
}

# All states that trigger a state transition (used in the main loop hot-path)
_TRANSITION_STATES = frozenset(FIELD_KEY) | {'YOGAYA'}

# ── Word accessors  (row word = [x, block_id, para_id, text]) ──────────────
_OCR_CORRECTIONS = {'ගංජා': 'ගුංජා'}

def wx(w): return w[0]
def wb(w): return w[1]
def wt(w): t = w[3]; return _OCR_CORRECTIONS.get(t, t)

# ── Zone helpers ───────────────────────────────────────────────────────────
_ENUM_RE = re.compile(r'^\d+\.?$')
_AMT_RE  = re.compile(r'^[\d][0-9./]*$|^1/2$')
_FRAC_RE = re.compile(r'^\d+/\d+$')

# The printed metric equivalent, e.g. "( ග්‍රෑ : 60 )", "( මි : ලී : 960 යි . )",
# "( ලී : 3.84 )".  It is folded into one token before a row is parsed, because
# "ලී" is also a unit word: unfolded, it was taken for a second ingredient.
METRIC      = '\ue010'      # private-use text of a folded [x, block, para, …] token
_MILLI_RE   = re.compile(r'^(මි|මී)\.?$')
_GRAM_RE    = re.compile(r'^ග්‍රෑ(ම්|ම්ස්)?$')
_LITRE_RE   = re.compile(r'^(ලී|ලි|ලීටර්)$')
_DECIMAL_RE = re.compile(r'^\d+(\.\d+)?\.?$')
_PUNCT      = frozenset(':.,-–—()=&')

def _merge_multi_word_units(cw):
    """
    Scan content words for consecutive tokens that form a known multi-word unit
    (e.g. ['තේ', 'හැඳි']) and replace them with a single synthetic word whose
    text is the joined string ('තේ හැඳි'), preserving the first token's x /
    block_id / para_id.  This lets UNIT_WORDS contain the joined form as a
    plain string without changing any other detection logic.
    """
    if not cw or not MULTI_WORD_UNITS:
        return cw
    result, i = [], 0
    while i < len(cw):
        for unit_tup in MULTI_WORD_UNITS:
            n = len(unit_tup)
            if i + n <= len(cw) and tuple(wt(cw[i+j]) for j in range(n)) == unit_tup:
                # Merge: keep first word's spatial/block metadata, join text
                merged = [cw[i][0], cw[i][1], cw[i][2], ' '.join(unit_tup)]
                result.append(merged)
                i += n
                break
        else:
            result.append(cw[i])
            i += 1
    return result

def _entry_zone(rw): return [w for w in rw if wx(w) < ENTRY_NUM_X]
def _label_zone(rw): return [w for w in rw if ENTRY_NUM_X <= wx(w) < LABEL_X_MAX]

def _content_words(rw):
    """
    Content-zone words, sorted left→right.

    Normally the content zone starts at CONTENT_X (0.32), but some pages
    have a left ingredient column or formula-name prefix at x ≈ 0.311 — just
    inside the SEP zone (0.25–0.32).  Excluding the whole SEP zone would
    silently drop those words.

    Rule applied per word:
      x < LABEL_X_MAX (0.25)         → always exclude  (entry-num / label zones)
      LABEL_X_MAX ≤ x < CONTENT_X    → exclude only actual separator tokens
                                        (':', '-', '–', '—'); keep everything else
      x ≥ CONTENT_X (0.32)           → always include
    """
    _SEPS = frozenset((':', '-', '–', '—'))
    result = []
    for w in rw:
        x = wx(w)
        if x < LABEL_X_MAX:
            continue
        if x < CONTENT_X:                    # SEP zone
            if wt(w) in _SEPS:
                continue                     # genuine separator artefact
        result.append(w)
    return sorted(result, key=wx)

def to_text(ws): return ' '.join(wt(w) for w in ws if wt(w) != METRIC).strip()

def _fold_metrics(cw):
    """
    Replace each printed metric equivalent by one token
    [x, block_id, para_id, METRIC, grams, litres].

    Milligrams and millilitres are converted, so the values are always grams
    and litres.  A range ("250 - 500") or an unreadable number is folded with
    no value.  Litres without a bracket count only after another unit
    ("ජලය ලීටර් 2" keeps ලීටර් as its unit).
    """
    texts = [wt(w) for w in cw]
    out, i, n = [], 0, len(cw)
    seen_unit = False
    while i < n:
        j = i
        bracket = texts[j] in ('(', '=')
        if bracket: j += 1
        milli = j < n and bool(_MILLI_RE.match(texts[j]))
        if milli:
            j += 1
            while j < n and texts[j] in (':', '.'): j += 1
        gram  = j < n and bool(_GRAM_RE.match(texts[j]))
        litre = j < n and bool(_LITRE_RE.match(texts[j]))
        if not (gram or (litre and (bracket or milli or seen_unit))):
            seen_unit = seen_unit or texts[i] in UNIT_WORDS
            out.append(cw[i]); i += 1
            continue
        j += 1
        while j < n and texts[j] in (':', '.'): j += 1
        value = None
        if j < n and texts[j][0].isdigit():
            if _DECIMAL_RE.match(texts[j]): value = Decimal(texts[j].rstrip('.'))
            j += 1
            if j < n and texts[j][0] in '-–—':      # a range has no single value
                value = None
                while j < n and texts[j] != ')': j += 1
        while j < n and texts[j] in ('යි', '.', 'යි.'): j += 1
        if j < n and texts[j] == ')': j += 1
        if value is not None:
            if milli: value /= 1000
            value = f'{value.normalize():f}'
        out.append([wx(cw[i]), wb(cw[i]), cw[i][2], METRIC,
                    value if gram else None, value if litre else None])
        i = j
    return out

# ── Row classifier ─────────────────────────────────────────────────────────
def classify_row(rw):
    """Return (state_label, content_word_list) for a row."""
    cw = _merge_multi_word_units(_content_words(rw))

    en = _entry_zone(rw)
    if en and _ENUM_RE.match(wt(en[0])):
        return 'ENTRY_HEADER', cw

    lz = _label_zone(rw)
    if lz:
        labels = [wt(w) for w in lz]
        first  = labels[0]
        if first == 'සැ' and ':' in labels:
            return 'SAYU', cw
        if first in LABEL_TO_STATE:
            return LABEL_TO_STATE[first], cw

    return 'CONTINUATION', cw

# ── Ingredient helpers ─────────────────────────────────────────────────────
def split_name_columns(cw):
    """
    Split name-only content words into separate ingredient name strings.
    Splits on x-gap > NAME_COL_GAP OR on OCR block_id change.
    Block_id change catches multi-word ingredient names that shrink the gap
    below the threshold (e.g. 3-column layouts).
    """
    if not cw: return []
    groups, grp = [], [cw[0]]
    for i in range(1, len(cw)):
        if wx(cw[i]) - wx(cw[i-1]) > NAME_COL_GAP or wb(cw[i]) != wb(cw[i-1]):
            groups.append(to_text(grp)); grp = []
        grp.append(cw[i])
    groups.append(to_text(grp))
    return [g for g in groups if g]

_NUMBER_WORDS = {
    'භාගය': '1/2', 'එක': '1', 'දෙක': '2', 'තුන': '3', 'හතර': '4', 'පහ': '5',
    'හය': '6', 'හත': '7', 'අට': '8', 'නවය': '9', 'දහය': '10',
}

def _amount(texts):
    """
    First number in texts, joined with a fraction after it ("1 1/2").  The
    amount may also be spelled out right after the unit ("පලම් දහය").
    """
    if texts and texts[0] in _NUMBER_WORDS: return _NUMBER_WORDS[texts[0]]
    for i, t in enumerate(texts):
        if re.match(r'^\d+-\d+$', t): return t      # "64-16": boil 64 down to 16
        if _AMT_RE.match(t):
            t = t.rstrip('.')
            if t.isdigit() and i + 1 < len(texts) and _FRAC_RE.match(texts[i + 1]):
                return f'{t} {texts[i + 1]}'
            return t
    return None

def parse_ingredient(cw):
    """
    Parse content words (metrics folded) → (name, unit, amount, grams, litres).
    Returns None if cw is empty.
    Returns (text, None, None, None, None) if there is no unit and no metric.

    The unit may be missing when only the metric is printed ("තලතෙල් 1 යි
    ( ග්‍රෑ : 60 )").
    """
    if not cw: return None
    texts    = [wt(w) for w in cw]
    unit_idx = next((i for i, t in enumerate(texts) if t in UNIT_WORDS), None)
    met_idx  = texts.index(METRIC) if METRIC in texts else None
    if unit_idx is None and met_idx is None:
        return to_text(cw), None, None, None, None

    if unit_idx is None or (met_idx is not None and met_idx < unit_idx):
        end = met_idx                       # drop "1 යි ." between name and metric
        while end and (texts[end - 1] in _PUNCT or texts[end - 1] == 'යි'
                       or texts[end - 1].startswith('බැග')      # "each"
                       or _AMT_RE.match(texts[end - 1])):
            end -= 1
        metric = cw[met_idx]
        return (to_text(cw[:end]), None, _amount(texts[end:met_idx]),
                metric[4], metric[5])

    tail_end = next((i for i in range(unit_idx + 1, len(texts))
                     if texts[i] in UNIT_WORDS), len(texts))
    tail     = cw[unit_idx + 1:tail_end]
    metric   = next((w for w in tail if wt(w) == METRIC), None)
    before   = [wt(w) for w in tail[:tail.index(metric)]] if metric else [wt(w) for w in tail]
    return (to_text(cw[:unit_idx]), texts[unit_idx], _amount(before),
            metric[4] if metric else None, metric[5] if metric else None)

def _second_pair(cw):
    """Words of a second "name unit amount" on a row, or [] if there is none."""
    texts = [wt(w) for w in cw]
    first = next((i for i, t in enumerate(texts) if t in UNIT_WORDS), None)
    if first is None: return []
    second = next((i for i in range(first + 1, len(texts))
                   if texts[i] in UNIT_WORDS), None)
    if second is None: return []
    metric = [i for i in range(first + 1, second) if texts[i] == METRIC]
    start  = metric[-1] + 1 if metric else second - 1
    while start < second and texts[start] in _PUNCT: start += 1
    return cw[start:] if start > first else cw[second:]

def _is_ingr_name(text):
    """True if text looks like a short ingredient name (not a quantity)."""
    if not text or ',' in text: return False
    words = text.split()
    first = words[0]
    return (len(words) <= 3
            and first not in UNIT_WORDS
            and not first[0].isdigit()
            and first not in {'(', '–', '—', '_'})

def _is_inline_instruction(group_text, row_words):
    """
    True when a name-only group in YOGAYA is an in-text instruction
    ("සමභාගව ගත යුතු ය .") rather than an ingredient name.

    Two conditions must both hold:
      (a) The full row has no words in the primary ingredient column (x < 0.50).
          Every legitimate ingredient row has at least one name anchored there.
      (b) The group reads like a sentence: ends with "." and is ≥ 4 words,
          or contains the instruction marker "යුතු".
    """
    if any(CONTENT_X <= wx(w) < X_PRIMARY_INGR for w in row_words):
        return False   # left-column anchor present → keep all groups
    text  = group_text.strip()
    words = text.split()

    # Explicit "equal-parts" instruction tokens — always an instruction
    # regardless of position or punctuation.
    _EQUAL_PARTS = frozenset({
        'සමභාගව', 'සමබාගව', 'සමභාගවයි',           # "in equal parts"
        'මදට', 'මදටිය',                             # "manchadi each" (dosage note)
    })
    if any(tok in _EQUAL_PARTS for tok in words):
        return True

    # Sentence-like text: ends with punctuation AND is long or contains "යුතු"
    if not (text.endswith('.') or text.endswith('යි') or text.endswith('වේ')):
        return False
    return len(words) >= 4 or 'යුතු' in text

def extract_stranded(rw):
    """
    On a SANSKARANAYA-transition row, return a stranded last-ingredient word
    if one exists: a single-word OCR block entirely at x ≥ STRANDED_X.
    """
    by_block = {}
    for w in rw: by_block.setdefault(wb(w), []).append(w)
    for w in (w for w in rw if wx(w) >= STRANDED_X):
        blk = by_block[wb(w)]
        if len(blk) == 1 and all(wx(b) >= STRANDED_X for b in blk) and _is_ingr_name(wt(w)):
            return wt(w)
    return None

# ── Entry / ingredient builders ────────────────────────────────────────────
def _new_entry(num):
    e = {'අංකය': num, 'යෝග නාමය': '', 'යෝගය': []}
    for fk in FIELD_KEY.values(): e[fk] = ''
    return e

def _make_ing(name, unit=None, amount=None, grams=None, litres=None):
    name = name.strip().rstrip(' –—-(').strip()
    ing  = {'ද්‍රව්‍යය': name}
    if unit or amount:
        ing['ප්‍රමාණය'] = ' '.join(p for p in [unit, amount, 'යි'] if p)
    if grams:
        ing['ග්‍රෑ'] = f'ග්‍රෑ : {grams} යි'
    if litres:
        ing['ලී'] = f'ලීටර් : {litres} යි'
    return ing

_SINHALA_LETTER = re.compile('[\u0d85-\u0dc6]')
_QTY_KEYS       = ('ප්‍රමාණය', 'ග්‍රෑ', 'ලී')

def _add_ing(entry, ing):
    """
    Append an ingredient.  One without a name (a list number, a bracket, a
    quantity printed on its own line) is not an ingredient: what it says about
    quantity goes to the ingredient above if that has none, else it is dropped.
    """
    words = [w for w in ing['ද්‍රව්‍යය'].split() if w not in ('ය', 'යි')]
    if _SINHALA_LETTER.search(' '.join(words)):
        entry['යෝගය'].append(ing)
        return
    if not entry['යෝගය']: return
    above  = entry['යෝගය'][-1]
    metric = {k: ing[k] for k in _QTY_KEYS[1:] if k in ing}
    if not any(k in above for k in _QTY_KEYS):
        above.update({k: ing[k] for k in _QTY_KEYS if k in ing})
    elif metric and _QTY_KEYS[0] not in ing and not any(k in above for k in _QTY_KEYS[1:]):
        above.update(metric)

_DITTO = frozenset(('"', '”', '“', ',,', '„', "''"))

def _expand_ditto(cw, last_unit):
    """Replace a ditto mark in the unit column by the unit used above it."""
    out = []
    for i, w in enumerate(cw):
        if (last_unit and wt(w) in _DITTO and wx(w) > SHARED_QTY_X
                and i + 1 < len(cw) and wt(cw[i + 1])[:1].isdigit()):
            w = [*w[:3], last_unit]
        out.append(w)
    return out

def _append_text(entry, fkey, text):
    if not text: return
    sep = ' ' if entry[fkey] else ''
    entry[fkey] += sep + text

# ── State machine ──────────────────────────────────────────────────────────
def extract_rows(rows, initial_state='PARTIAL', initial_fkey=None):
    """
    Process a list of row dicts and return:
      {'partial_tail': str, 'entries': [entry_dict, ...]}
    """
    entries, partial = [], []
    current     = None
    state       = 'PARTIAL'
    active_fkey = None
    last_unit   = None # unit a ditto mark stands for
    pending     = []   # name-only ingredient stubs waiting for a quantity

    def push():
        if current:
            if pending:          # name-only ingredients with no quantity yet
                flush_pending()  # flush them as-is before closing the entry
            for k, v in current.items():
                if isinstance(v, str): current[k] = v.strip()
            entries.append(current)

    def flush_pending(unit=None, amount=None, grams=None, litres=None):
        for stub in pending:
            _add_ing(current, _make_ing(stub, unit, amount, grams, litres))
        pending.clear()

    for row in rows:
        rw            = row['w']
        row_type, cw  = classify_row(rw)

        # ── Entry header ─────────────────────────────────────────────────
        if row_type == 'ENTRY_HEADER':
            push()
            num     = int(wt(_entry_zone(rw)[0]).rstrip('.'))
            current = _new_entry(num)
            current['යෝග නාමය'] = to_text(cw)
            state, active_fkey  = 'ENTRY_HEADER', None
            last_unit           = None
            pending.clear()
            continue

        # ── Bootstrap: rows before any entry on this page ────────────────
        if current is None:
            if row_type in LABEL_TO_STATE.values():
                current         = _new_entry(None)
                current['සටහන'] = '(continued from previous page)'
                state           = row_type
                active_fkey     = FIELD_KEY.get(state)
                if cw and active_fkey:
                    _append_text(current, active_fkey, to_text(cw))
                continue
            elif row_type == 'SAYU':
                current         = _new_entry(None)
                current['සටහන'] = '(continued from previous page)'
                state, active_fkey = 'SAYU', FIELD_KEY['SAYU']
                if cw: _append_text(current, active_fkey, to_text(cw))
                continue
            elif row_type == 'YOGAYA':
                current         = _new_entry(None)
                current['සටහන'] = '(continued from previous page)'
                state, active_fkey = 'YOGAYA', None
                continue
            elif row_type == 'CONTINUATION' and initial_state not in ('PARTIAL',):
                # The page starts with unlabelled rows that continue the
                # previous page's active state (e.g. ingredient names in
                # YOGAYA, or text in PRAYOGA).  Create a continuation entry
                # and fall through to the normal dispatch so the row is
                # processed in the correct state.
                current         = _new_entry(None)
                current['සටහන'] = '(continued from previous page)'
                state           = initial_state
                active_fkey     = initial_fkey
                # No continue — fall through to dispatch below
            else:
                partial.append(to_text(rw))
                continue

        # ── State transitions ─────────────────────────────────────────────
        if row_type in _TRANSITION_STATES:
            if state == 'YOGAYA':
                flush_pending()

            if row_type == 'SANSKARANAYA':
                stranded = extract_stranded(rw)
                if stranded:
                    _add_ing(current, _make_ing(stranded))
                    cw = [w for w in cw if wt(w) != stranded]

            state       = row_type
            active_fkey = FIELD_KEY.get(state)

            # Text-field transition: append content and move to next row.
            # YOGAYA has no active_fkey, so falls through to dispatch below.
            if active_fkey:
                if cw: _append_text(current, active_fkey, to_text(cw))
                continue

        # ── Dispatch ──────────────────────────────────────────────────────
        if state == 'ENTRY_HEADER':
            if row_type == 'CONTINUATION' and cw:
                current['යෝග නාමය'] += ' ' + to_text(cw)

        elif state == 'YOGAYA':
            if not cw:
                continue

            cw        = _fold_metrics(_expand_ditto(cw, last_unit))
            first_cw  = cw[0]
            last_unit = next((wt(w) for w in cw if wt(w) in UNIT_WORDS), last_unit)

            # Shared-quantity row: unit is the FIRST content word, far right
            if ((wt(first_cw) in UNIT_WORDS or wt(first_cw) == METRIC)
                    and wx(first_cw) > SHARED_QTY_X):
                parsed = parse_ingredient(cw)
                if parsed:
                    flush_pending(parsed[1], parsed[2], parsed[3], parsed[4])

            else:
                parsed = parse_ingredient(cw)
                if parsed is None:
                    continue
                name, unit, amount, grams, litres = parsed

                if unit is None and not any(wt(w) == METRIC for w in cw):
                    # Name-only: split into columns, filter inline instructions
                    for n in split_name_columns(cw):
                        if not _is_inline_instruction(n, rw):
                            pending.append(n)

                elif pending:
                    # Pending names get this row's quantity
                    flush_pending(unit, amount, grams, litres)
                    if name:
                        _add_ing(current, _make_ing(name, unit, amount, grams, litres))

                else:
                    _add_ing(current, _make_ing(name, unit, amount, grams, litres))
                    # Two-column layout: check for a second name+qty pair on
                    # the same row (e.g. "රසසින්දුර භාග 2 කස්තුරි භාග 1")
                    r2 = parse_ingredient(_second_pair(cw))
                    if r2 and r2[1] and any(ch.isalpha() for ch in r2[0]):
                        _add_ing(current, _make_ing(*r2))

        elif active_fkey:
            if cw:
                _append_text(current, active_fkey, to_text(cw))

    push()
    return {'partial_tail': ' '.join(partial).strip(),
            'entries':      entries,
            'final_state':  state,
            'final_fkey':   active_fkey}

# ── Cross-page continuation merge ──────────────────────────────────────────
def _merge_continuation(entries_a, entries_b):
    """
    If entries_b starts with a None-numbered (continuation) entry, merge its
    fields into the last entry of entries_a.  Mutates both lists in place.
    """
    if not (entries_a and entries_b and entries_b[0]['අංකය'] is None):
        return
    cont = entries_b.pop(0)
    last = entries_a[-1]
    for fk in FIELD_KEY.values():
        if cont.get(fk):
            sep = ' ' if last.get(fk) else ''
            last[fk] = (last.get(fk, '') + sep + cont[fk]).strip()
    last['යෝගය'].extend(cont.get('යෝගය', []))

# ── Processing modes ────────────────────────────────────────────────────────
def _process_single(data):
    """Single-page format: {"page": N, "rows": [...]}."""
    r = extract_rows(data['rows'])
    r['source_page'] = data.get('page')
    return r

def _process_pair(data):
    """Pair format: {"page_a": [...], "page_b": [...]}."""
    ra = extract_rows(data['page_a'])
    rb = extract_rows(data['page_b'])
    _merge_continuation(ra['entries'], rb['entries'])
    return {
        'source_pages': data.get('pages', [None, None]),
        'entries':      ra['entries'] + rb['entries'],
        'partial_tail': ra.get('partial_tail', ''),
    }

def _process_batch(data):
    """
    Batch format: {"batch": "...", "pages": [{"page": N, "rows": [...]}, ...]}.

    Pages are processed sequentially.  Each page's continuation entry is
    merged into the last entry of the previous page.  Every output entry
    carries a "source_page" field.
    """
    all_entries   = []
    last_partial  = ''

    prev_state = 'PARTIAL'   # final state of the previous page
    prev_fkey  = None        # final active_fkey of the previous page

    for pg in data['pages']:
        result  = extract_rows(pg['rows'],
                               initial_state=prev_state,
                               initial_fkey=prev_fkey)
        entries = result['entries']

        for e in entries:
            e['source_page'] = pg['page']

        _merge_continuation(all_entries, entries)
        all_entries.extend(entries)
        last_partial = result.get('partial_tail', '')

        prev_state = result['final_state']
        prev_fkey  = result['final_fkey']

    return {
        'batch':        data.get('batch'),
        'entries':      all_entries,
        'partial_tail': last_partial,
    }

# ── Number corrections ──────────────────────────────────────────────────────
def _load_corrections():
    if not CORRECTIONS_PATH.exists(): return {}
    by_page = {}
    for c in json.loads(CORRECTIONS_PATH.read_text(encoding='utf-8'))['corrections']:
        by_page.setdefault(c['page'], []).append(c)
    return by_page

def _correct_rows(rows, fixes):
    """Apply number corrections to the rows of one page (see pdf_numbers.py)."""
    for c in fixes:
        row = next((r for r in rows if r['y'] == c['y']), None)
        words = row['w'] if row else []
        if c['ocr']:
            hit = next((i for i, w in enumerate(words)
                        if w[0] == c['x'] and w[3] == c['ocr']), None)
            if hit is None:
                raise ValueError(f'number correction does not match the rows: {c}')
            if c['pdf']: words[hit] = [*words[hit][:3], c['pdf']]
            else:        del words[hit]
        else:
            if not words:
                raise ValueError(f'number correction does not match the rows: {c}')
            at = sum(w[0] <= c['x'] for w in words)
            words.insert(at, [c['x'], *words[max(at - 1, 0)][1:3], c['pdf']])

# ── Auto-detect format and dispatch ────────────────────────────────────────
def process_file(path):
    """Load a rows JSON file, auto-detect its format, and return structured output."""
    with open(path, encoding='utf-8') as f:
        data = json.load(f)

    # Batch: {"batch": "...", "pages": [{"page": N, "rows": [...]}, ...]}
    if ('pages' in data
            and isinstance(data['pages'], list)
            and data['pages']
            and 'rows' in data['pages'][0]):
        corrections = _load_corrections()
        for pg in data['pages']:
            _correct_rows(pg['rows'], corrections.get(pg['page'], []))
        return _process_batch(data)

    # Pair: {"page_a": [...], "page_b": [...]}
    if 'page_a' in data:
        return _process_pair(data)

    # Single page: {"page": N, "rows": [...]}
    return _process_single(data)

# ── CLI ────────────────────────────────────────────────────────────────────
def main():
    args = sys.argv[1:]
    if not args: print(__doc__); sys.exit(1)

    # Legacy --pair flag still accepted (format is now auto-detected)
    if args[0] == '--pair':
        args = args[1:]

    inp = args[0]
    out = args[1] if len(args) >= 2 else None

    result = process_file(inp)

    if out is None:
        stem = Path(inp).stem.replace('_rows', '')
        out  = stem + '_structured.json'

    with open(out, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    n    = len(result.get('entries', []))
    mode = ('batch'  if 'batch'        in result else
            'pair'   if 'source_pages' in result else 'single')
    print(f'✓ {out}  ({n} entries, {mode} mode)')

if __name__ == '__main__': main()
