"""Build-time smoke test for the bundled offline Tesseract runtime."""
from pathlib import Path
import sys
import tempfile

import fitz

bundle = Path("dist/AOF-Desk").resolve()
if not (bundle / "tesseract" / "tesseract.exe").is_file():
    raise SystemExit("Bundled Tesseract executable is missing.")
sys._MEIPASS = str(bundle)

from aofdesk.services.ocr import ocr_pdf_page_data  # noqa: E402

with tempfile.TemporaryDirectory(prefix="aofdesk-ocr-smoke-") as folder:
    pdf_path = Path(folder) / "ocr-smoke.pdf"
    document = fitz.open()
    page = document.new_page(width=595, height=842)
    page.insert_text((72, 120), "AOF DESK OCR TEST 12345", fontsize=26)
    document.save(pdf_path)
    document.close()

    result = ocr_pdf_page_data(pdf_path, 0, languages="eng+urd")
    recognized = str(result.get("text", "")).upper()
    if "AOF" not in recognized or "12345" not in recognized:
        raise SystemExit(
            "Bundled OCR smoke test failed. Recognized text was: " + recognized
        )
    print("Bundled offline Tesseract smoke test passed:", recognized)
