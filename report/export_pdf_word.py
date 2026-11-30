"""Export a Word-edited copy of the report to PDF with LibreOffice.

Word may save the TOC / list-of-figures / list-of-tables fields inside content
controls with empty results, which LibreOffice cannot update. This script leaves
the .docx untouched and, in the PDF only, inserts fresh indexes under the
'Table of Contents', 'List of Figures' and 'List of Tables' headings.
Usage: python report/export_pdf_word.py in.docx out.pdf
"""
import os, subprocess, sys, time, uno
from com.sun.star.beans import PropertyValue

def prop(n, v):
    p = PropertyValue(); p.Name = n; p.Value = v; return p

src, out = (os.path.abspath(a) for a in sys.argv[1:3])
proc = subprocess.Popen(["soffice", "--headless", "--invisible", "--nologo", "--norestore",
                         "-env:UserInstallation=file:///tmp/lo_profile_report",
                         "--accept=socket,host=127.0.0.1,port=2083;urp;"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try:
        local = uno.getComponentContext()
        res = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
        ctx = res.resolve("uno:socket,host=127.0.0.1,port=2083;urp;StarOffice.ComponentContext"); break
    except Exception:
        time.sleep(1)
desk = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
doc = desk.loadComponentFromURL(uno.systemPathToFileUrl(src), "_blank", 0, (prop("Hidden", True),))
text = doc.getText()

def find_para(title):
    en = text.createEnumeration()
    while en.hasMoreElements():
        p = en.nextElement()
        if p.supportsService("com.sun.star.text.Paragraph") and p.getString().strip() == title:
            return p
    return None

if doc.getDocumentIndexes().getCount() == 0:
    for title, kind, label in [("Table of Contents", "com.sun.star.text.ContentIndex", None),
                               ("List of Figures", "com.sun.star.text.IllustrationsIndex", "Figure"),
                               ("List of Tables", "com.sun.star.text.IllustrationsIndex", "Table")]:
        p = find_para(title)
        if p is None:
            print("heading not found:", title); continue
        idx = doc.createInstance(kind)
        idx.setPropertyValue("Title", "")
        if label:
            idx.setPropertyValue("CreateFromLabels", True)
            idx.setPropertyValue("LabelCategory", label)
        else:
            idx.setPropertyValue("CreateFromOutline", True)
            idx.setPropertyValue("Level", 3)
        cur = text.createTextCursorByRange(p.getEnd())
        text.insertTextContent(cur, idx, False)

ps = doc.getStyleFamilies().getByName("ParagraphStyles")
for name in ["Contents 1", "Contents 2", "Contents 3", "Figure Index 1", "Table index 1", "Illustration Index 1"]:
    if ps.hasByName(name):
        st = ps.getByName(name); st.CharFontName = "Arial"; st.CharHeight = 12.0; st.ParaBottomMargin = 0
        if name == "Contents 1":
            st.CharWeight = 150.0; st.ParaTopMargin = 0
for _ in range(2):
    doc.getTextFields().refresh()
    ix = doc.getDocumentIndexes()
    for i in range(ix.getCount()):
        ix.getByIndex(i).update()
print("indexes:", doc.getDocumentIndexes().getCount())
doc.storeToURL(uno.systemPathToFileUrl(out), (prop("FilterName", "writer_pdf_Export"),))
doc.close(True)
try:
    desk.terminate()
except Exception:
    pass
proc.wait(timeout=30)
print("pdf:", out)
