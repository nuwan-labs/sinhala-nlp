"""Write cached numbers into SEQ caption fields so captions show numbers before Word updates fields."""
import re, sys, zipfile, shutil
src = sys.argv[1]; tmp = src + ".tmp"
zin = zipfile.ZipFile(src); zout = zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED)
for item in zin.infolist():
    data = zin.read(item.filename)
    if item.filename == "word/document.xml":
        x = data.decode("utf-8"); cnt = {}
        def rep(m):
            lab = m.group(1); cnt[lab] = cnt.get(lab, 0) + 1
            return (f'<w:instrText xml:space="preserve">SEQ {lab} \\* ARABIC</w:instrText><w:fldChar w:fldCharType="separate"/></w:r>'
                    f'<w:r><w:t>{cnt[lab]}</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/>')
        x = re.sub(r'<w:instrText xml:space="preserve">SEQ (\w+)</w:instrText><w:fldChar w:fldCharType="separate"/><w:fldChar w:fldCharType="end"/>', rep, x)
        print("captions:", cnt)
        data = x.encode("utf-8")
    zout.writestr(item, data)
zout.close(); shutil.move(tmp, src)
