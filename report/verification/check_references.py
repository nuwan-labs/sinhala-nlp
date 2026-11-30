import re,json,urllib.request,urllib.parse,difflib,time,sys
js=open('report/build_report.js').read()
block=js[js.index('const refs = ['):js.index('];',js.index('const refs = ['))]
refs=re.findall(r'^  "(.*)",?$', block, re.M)
out=[]
for r in refs:
    m=re.search(r"\(\d{4}[a-z]?\) '([^']+)'", r) or re.search(r"\(\d{4}[a-z]?\) \*([^*]+)\*", r)
    title=m.group(1) if m else r[:80]
    yr=re.search(r'\((\d{4})',r).group(1)
    q=urllib.parse.quote(title)
    try:
        d=json.load(urllib.request.urlopen(f"https://api.crossref.org/works?query.bibliographic={q}&rows=3&select=title,author,issued,container-title,page,DOI,type,event", timeout=30))
        items=d['message']['items']
    except Exception as e:
        items=[]; print('ERR',e,file=sys.stderr)
    best=None;bs=0
    for it in items:
        t=(it.get('title') or [''])[0]; s=difflib.SequenceMatcher(None,t.lower(),title.lower()).ratio()
        if s>bs: bs,best=s,it
    rec={'ref':r,'title':title,'year':yr,'score':round(bs,2)}
    if best:
        rec.update(cr_title=(best.get('title') or [''])[0], cr_year=(best.get('issued',{}).get('date-parts') or [[None]])[0][0],
                   cr_venue=(best.get('container-title') or [''])[0], cr_pages=best.get('page'), doi=best.get('DOI'),
                   cr_authors=[a.get('family','') for a in best.get('author',[])][:8])
    out.append(rec); time.sleep(0.4)
json.dump(out,open(sys.argv[1],'w'),ensure_ascii=False,indent=1)
for o in out:
    flag='OK ' if o['score']>=0.9 else '?? '
    print(flag, o['score'], o['year'], '|', o['title'][:70], '\n      CR:', o.get('cr_year'), '|', (o.get('cr_title') or '')[:70], '|', (o.get('cr_venue') or '')[:50], '|', o.get('cr_pages'), '|', ','.join(o.get('cr_authors') or [])[:60])
