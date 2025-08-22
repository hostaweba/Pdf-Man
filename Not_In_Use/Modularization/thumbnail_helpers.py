import os
import hashlib
import fitz  # PyMuPDF


# ---------------------------
# Data / thumbnails helpers
# ---------------------------
DATA_FILE = "pdfs.json"
THUMB_DIR = "thumbnails"
os.makedirs(THUMB_DIR, exist_ok=True)

def thumbnail_path_for(pdf_path: str) -> str:
    h = hashlib.md5(os.path.abspath(pdf_path).encode("utf-8")).hexdigest()
    return os.path.join(THUMB_DIR, f"{h}.png")

def make_thumbnail(pdf_path: str) -> str:
    tpath = thumbnail_path_for(pdf_path)
    if os.path.exists(tpath):
        return tpath
    try:
        doc = fitz.open(pdf_path)
        page = doc.load_page(0)
        mat = fitz.Matrix(2.0, 2.0)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        pix.save(tpath)
        return tpath
    except Exception:
        return ""

def page_count(pdf_path: str) -> int:
    try:
        return fitz.open(pdf_path).page_count
    except Exception:
        return 0