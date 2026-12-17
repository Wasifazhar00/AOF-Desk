$ErrorActionPreference = "Stop"
python -m pip install --upgrade pip
pip install -e ".[dev]"
pytest
choco install tesseract --yes --no-progress
$Tess = "C:\Program Files\Tesseract-OCR"
if (!(Test-Path "$Tess\tesseract.exe")) { throw "Tesseract installation not found." }
pyinstaller --noconfirm --clean --windowed --name AOF-Desk --collect-all PySide6 --collect-all fitz --collect-all openpyxl src/aofdesk/__main__.py
$Bundle = "dist\AOF-Desk\tesseract"
New-Item -ItemType Directory -Force -Path "$Bundle\tessdata" | Out-Null
Copy-Item "$Tess\*" $Bundle -Recurse -Force
Invoke-WebRequest "https://github.com/tesseract-ocr/tessdata_best/raw/main/eng.traineddata" -OutFile "$Bundle\tessdata\eng.traineddata"
Invoke-WebRequest "https://github.com/tesseract-ocr/tessdata_best/raw/main/urd.traineddata" -OutFile "$Bundle\tessdata\urd.traineddata"
if (!(Test-Path "$Bundle\tesseract.exe")) { throw "Tesseract binary missing from final bundle." }
