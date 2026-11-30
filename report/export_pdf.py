"""Open the .docx in LibreOffice, update all indexes (TOC, list of figures/tables) and fields, export PDF."""
import os, subprocess, sys, time
import uno
from com.sun.star.beans import PropertyValue

def prop(n, v):
    p = PropertyValue(); p.Name = n; p.Value = v; return p

src = os.path.abspath(sys.argv[1]); out = os.path.abspath(sys.argv[2])
proc = subprocess.Popen(["soffice", "--headless", "--invisible", "--nologo", "--norestore",
                         "-env:UserInstallation=file:///tmp/lo_profile_report",
                         "--accept=socket,host=127.0.0.1,port=2083;urp;"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ctx = None
for _ in range(60):
    try:
        local = uno.getComponentContext()
        resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
        ctx = resolver.resolve("uno:socket,host=127.0.0.1,port=2083;urp;StarOffice.ComponentContext"); break
    except Exception:
        time.sleep(1)
desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
doc = desktop.loadComponentFromURL(uno.systemPathToFileUrl(src), "_blank", 0, (prop("Hidden", True),))
# Index entry styles (LibreOffice's own names) set to the report's Arial 12 pt
ps = doc.getStyleFamilies().getByName("ParagraphStyles")
for name in ["Contents 1", "Contents 2", "Contents 3", "Figure Index 1", "Table index 1", "Illustration Index 1", "Table of Figures", "TOC1", "TOC2", "TOC3", "TableofFigures"]:
    if ps.hasByName(name):
        st = ps.getByName(name)
        st.CharFontName = "Arial"; st.CharHeight = 12.0
        st.ParaBottomMargin = 100
        if name in ("Contents 1", "TOC1"):
            st.CharWeight = 150.0; st.ParaTopMargin = 200
for _ in range(2):
    doc.getTextFields().refresh()
    idx = doc.getDocumentIndexes()
    for i in range(idx.getCount()):
        idx.getByIndex(i).update()
doc.storeToURL(uno.systemPathToFileUrl(out), (prop("FilterName", "writer_pdf_Export"),))
doc.close(True)
try:
    desktop.terminate()
except Exception:
    pass
proc.wait(timeout=30)
print("pdf:", out)
