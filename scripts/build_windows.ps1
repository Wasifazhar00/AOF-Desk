$ErrorActionPreference = "Stop"
python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Failed to upgrade pip." }

python -m pip install -e ".[dev]"
if ($LASTEXITCODE -ne 0) { throw "Failed to install AOF Desk build dependencies." }

python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Automated tests failed. Windows packaging has been stopped." }

python -m ruff check --select E4,E7,E9,F src tests
if ($LASTEXITCODE -ne 0) { throw "Ruff lint checks failed. Windows packaging has been stopped." }

# Bundle only the OCR runtime and the two language models used by this app.
choco install tesseract --yes --no-progress
if ($LASTEXITCODE -ne 0) { throw "Tesseract installation failed." }
$Tess = "C:\Program Files\Tesseract-OCR"
if (!(Test-Path "$Tess\tesseract.exe")) { throw "Tesseract installation not found." }

# Let PyInstaller's PySide6/PyMuPDF hooks collect only imported modules and required Qt plugins.
# Broad --collect-all flags copied unused Qt modules, PDF helpers, and package data into the portable bundle.
python -m PyInstaller --noconfirm --clean --windowed --name AOF-Desk src/aofdesk/__main__.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller packaging failed." }

$Bundle = "dist\AOF-Desk\tesseract"
New-Item -ItemType Directory -Force -Path "$Bundle\tessdata" | Out-Null
Copy-Item "$Tess\tesseract.exe" $Bundle -Force
Get-ChildItem "$Tess\*.dll" -ErrorAction SilentlyContinue | Copy-Item -Destination $Bundle -Force
Invoke-WebRequest "https://github.com/tesseract-ocr/tessdata_best/raw/main/eng.traineddata" -OutFile "$Bundle\tessdata\eng.traineddata"
Invoke-WebRequest "https://github.com/tesseract-ocr/tessdata_best/raw/main/urd.traineddata" -OutFile "$Bundle\tessdata\urd.traineddata"
if (!(Test-Path "$Bundle\tesseract.exe")) { throw "Tesseract binary missing from final bundle." }
if (!(Test-Path "$Bundle\tessdata\eng.traineddata")) { throw "English OCR model missing." }
if (!(Test-Path "$Bundle\tessdata\urd.traineddata")) { throw "Urdu OCR model missing." }

choco install innosetup --yes --no-progress
if ($LASTEXITCODE -ne 0) { throw "Inno Setup installation failed." }
$Iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (!(Test-Path $Iscc)) { $Iscc = "$env:ProgramFiles\Inno Setup 6\ISCC.exe" }
if (!(Test-Path $Iscc)) { throw "Inno Setup compiler not found." }
& $Iscc "installer\AOF-Desk.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed." }
if (!(Test-Path "dist\installer\AOF-Desk-Setup-x64.exe")) { throw "Installer output missing." }
