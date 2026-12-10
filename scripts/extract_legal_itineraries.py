#!/usr/bin/env python3
"""Extract the street itineraries from the pinned legal source, not a new search."""
import hashlib
import pathlib
import subprocess
import tempfile
import urllib.request
import fitz

URL="https://ibague.gov.co/portal/admin/archivos/normatividad/2026/69845-RES-20261009145629.pdf"
SHA="fe718cac309bcc34dd75cec28140f9c99cd7f77ad8971b8e1778f56bc3ba41a1"
def main():
    req=urllib.request.Request(URL,headers={"User-Agent":"Mozilla/5.0","Referer":"https://ibague.gov.co/portal/seccion/normatividad/index.php"})
    with urllib.request.urlopen(req,timeout=60) as f:
        blob=f.read(40_000_000)
    if hashlib.sha256(blob).hexdigest()!=SHA:
        raise ValueError("Legal PDF differs from the verified frequency source")
    doc=fitz.open(stream=blob,filetype="pdf")
    out=pathlib.Path("build/legal-itineraries")
    out.mkdir(parents=True,exist_ok=True)
    (out/"005549.pdf").write_bytes(blob)
    pages=[]
    # Article 1 begins on page 2; frequency tables start on page 9.
    for i in range(1,min(8,len(doc))):
        page=doc[i]
        raw=page.get_text(sort=True)
        mode="text"
        if len(raw.strip())<80:
            mode="OCR_UNREVIEWED"
            with tempfile.TemporaryDirectory() as d:
                p=pathlib.Path(d)/"page.png"
                page.get_pixmap(matrix=fitz.Matrix(2.4,2.4),alpha=False).save(str(p))
                raw=subprocess.run(["tesseract",str(p),"stdout","-l","spa","--psm","6"],capture_output=True,text=True,check=True,timeout=100).stdout
        entry=f"===== PAGE {i+1} {mode} =====\n{raw}"
        pages.append(entry)
        print(entry,flush=True)
    (out/"article1.txt").write_text("\n\n".join(pages),encoding="utf-8")
if __name__=="__main__":
    main()
