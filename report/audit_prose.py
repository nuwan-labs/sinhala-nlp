"""Prose audit for AI-writing patterns, after blader/humanizer (Wikipedia: Signs of AI writing)
and AIScientists-Dev/academic-humanizer. Usage: python report/audit_prose.py report/Interim_Report_24440612.docx"""
import re,sys
from docx import Document
from docx.oxml.ns import qn
d=Document(sys.argv[1]); paras=[]; zone='front'
for el in d.element.body.iterchildren():
    if el.tag!=qn('w:p'): continue
    t=''.join(x.text or '' for x in el.iter(qn('w:t'))).strip()
    pp=el.find(qn('w:pPr')); sty=''
    if pp is not None and pp.find(qn('w:pStyle')) is not None: sty=pp.find(qn('w:pStyle')).get(qn('w:val'))
    if t=='Abstract': zone='body'
    if t=='Table of Contents': zone='skip'
    if t=='1 Introduction': zone='body'
    if t=='References' and zone=='body': break
    if zone=='body' and t and not sty.startswith('Heading') and sty!='Caption': paras.append(t)
text='\n'.join(paras)
sents=[s.strip() for p in paras for s in re.split(r'(?<=[.?!])\s+(?=[A-Z(])',p) if s.strip()]
def show(name,hits):
    print(f"\n## {name}: {len(hits)}"); [print("  -",h[:170]) for h in hits[:40]]
show("em dash (—)",[s for s in sents if '—' in s])
show("en dash used as dash (spaced or between words, not ranges/compound names)",[s for s in sents if re.search(r'\s–\s',s)])
vocab=r'\b(actually|additionally|align with|bolster\w*|crucial|deep dive|delve\w*|enduring|enhanc\w*|garner\w*|highlight\w*|interplay|intricat\w*|key|landscape|meticulous\w*|pivotal|quietly|showcas\w*|tapestry|testament|underscor\w*|valuable|vibrant|leverag\w*|foster\w*|realm|seamless\w*|moreover|furthermore|notably|importantly|comprehensive|extensive|numerous|various|novel|paves?|sheds? light|paramount|bridg\w* the gap|first of its kind|for the first time|to the best of our knowledge|serves? as|stands? as|plays? a|at its core|in order to|it is worth|robust\w*)\b'
show("AI vocabulary / hype / filler",[s for s in sents if re.search(vocab,s,re.I)])
show("contrast 'not X but Y' / 'rather than'",[s for s in sents if re.search(r'\bnot (just|only|merely)\b|\brather than\b|\binstead\b',s,re.I)])
show("novelty claims ('first')",[s for s in sents if re.search(r'\bfirst\b',s) and not re.search(r'first task|epoch',s)])
show("shallow -ing tail after comma",[s for s in sents if re.search(r',\s(highlighting|underscoring|emphasizing|ensuring|reflecting|showing|making|suggesting|indicating|demonstrating)\b',s)])
show("hedging by vagueness",[s for s in sents if re.search(r'\b(somewhat|relatively|fairly|quite|to some extent|largely|almost)\b',s,re.I)])
show("over-claiming verbs",[s for s in sents if re.search(r'\b(prove[sd]?|demonstrat\w+|establish\w*|confirm\w*|guarantee\w*|significant\w*)\b',s,re.I)])
long=[s for s in sents if len(s.split())>32]
show("overlong sentences (>32 words)",[f"[{len(s.split())}w] {s}" for s in long])
show("doc-about-doc (§25)",[s for s in sents if re.search(r'\bThis (chapter|section|report)\b|\bChapters? \d.*(cover|describe|present|report)',s)])
show("triads 'X, Y and Z' (check need)",[s for s in sents if len(re.findall(r'\b\w+, \w+ and \w+\b',s))>=1][:15])
print("\nsentences:",len(sents),"words:",len(text.split()))
