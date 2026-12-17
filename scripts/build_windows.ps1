$ErrorActionPreference = "Stop"
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pytest -q

# Tesseract is bundled so end users do not install Python or OCR dependencies.
choco install tesseract --yes --no-progress
$Tess = "C:\Program Files\Tesseract-OCR"
if (!(Test-Path "$Tess\tesseract.exe")) { throw "Tesseract installation not found." }

python -m PyInstaller --noconfirm --clean --windowed --name AOF-Desk --collect-all PySide6 --collect-all fitz --collect-all openpyxl src/aofdesk/__main__.py

$Bundle = "dist\AOF-Desk\tesseract"
New-Item -ItemType Directory -Force -Path "$Bundle\tessdata" | Out-Null
Copy-Item "$Tess\*" $Bundle -Recurse -Force
Invoke-WebRequest "https://github.com/tesseract-ocr/tessdata_best/raw/main/eng.traineddata" -OutFile "$Bundle\tessdata\eng.traineddata"
Invoke-WebRequest "https://github.com/tesseract-ocr/tessdata_best/raw/main/urd.traineddata" -OutFile "$Bundle\tessdata\urd.traineddata"
if (!(Test-Path "$Bundle\tesseract.exe")) { throw "Tesseract binary missing from final bundle." }

choco install innosetup --yes --no-progress
$Iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (!(Test-Path $Iscc)) { $Iscc = "$env:ProgramFiles\Inno Setup 6\ISCC.exe" }
if (!(Test-Path $Iscc)) { throw "Inno Setup compiler not found." }
& $Iscc "installer\AOF-Desk.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed." }
if (!(Test-Path "dist\installer\AOF-Desk-Setup-x64.exe")) { throw "Installer output missing." }
