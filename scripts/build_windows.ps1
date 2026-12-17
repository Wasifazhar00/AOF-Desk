$ErrorActionPreference = "Stop"
python -m pip install --upgrade pip
pip install -e ".[dev]"
pytest
choco install tesseract --yes --no-progress
$Tess = "C:\Program Files\Tesseract-OCR"
if (!(Test-Path "$Tess\tesseract.exe")) { throw "Tesseract installation not found." }
New-Item -ItemType Directory -Force -Path "dist\AOF-Desk\tesseract\tessdata" | Out-Null
Copy-Item "$Tess\*" "dist\AOF-Desk\tesseract\" -Recurse -Force
$Data = "dist\AOF-Desk\tesseract\tessdata"
Invoke-WebRequest "https://github.com/tesseract-ocr/tessdata_best/raw/main/eng.traineddata" -OutFile "$Data\eng.traineddata"
Invoke-WebRequest "https://github.com/tesseract-ocr/tessdata_best/raw/main/urd.traineddata" -OutFile "$Data\urd.traineddata"
pyinstaller --noconfirm --clean --windowed --name AOF-Desk --collect-all PySide6 --collect-all fitz --collect-all openpyxl src/aofdesk/__main__.py
Copy-Item "dist\AOF-Desk\tesseract" "dist\AOF-Desk\AOF-Desk\tesseract" -Recurse -Force
