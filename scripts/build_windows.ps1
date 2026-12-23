$ErrorActionPreference = "Stop"
python -m pip install "setuptools==80.9.0" "wheel==0.45.1"
if ($LASTEXITCODE -ne 0) { throw "Failed to install pinned Python build tooling." }

python -m pip install -r requirements-win.lock
if ($LASTEXITCODE -ne 0) { throw "Failed to install the pinned Windows dependency lock." }

python -m pip install --no-deps --no-build-isolation -e .
if ($LASTEXITCODE -ne 0) { throw "Failed to install AOF Desk from the pinned environment." }

python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Pinned dependency consistency check failed." }

python -m pytest -vv --durations=20 --timeout=120 --timeout-method=thread
if ($LASTEXITCODE -ne 0) { throw "Automated tests failed. Windows packaging has been stopped." }

python -m ruff check --select E4,E7,E9,F,B src tests
if ($LASTEXITCODE -ne 0) { throw "Ruff lint checks failed. Windows packaging has been stopped." }

# Bundle only the OCR runtime and the two language models used by this app.
$TesseractPackageVersion = "5.5.3.20260724"
choco install tesseract --version=$TesseractPackageVersion --yes --no-progress --allow-downgrade
if ($LASTEXITCODE -ne 0) { throw "Tesseract installation failed." }
$Tess = "C:\Program Files\Tesseract-OCR"
if (!(Test-Path "$Tess\tesseract.exe")) { throw "Tesseract installation not found." }
$TesseractVersion = (& "$Tess\tesseract.exe" --version 2>&1 | Select-Object -First 1)
if ($TesseractVersion -notmatch "5\.5\.3") { throw "Unexpected Tesseract version: $TesseractVersion (expected 5.5.3)." }

# Let PyInstaller's PySide6/PyMuPDF hooks collect only imported modules and required Qt plugins.
# Broad --collect-all flags copied unused Qt modules, PDF helpers, and package data into the portable bundle.
$PyInstallerArgs = @(
    "--noconfirm", "--clean", "--windowed", "--name", "AOF-Desk",
    "--exclude-module", "PySide6.Qt3DCore",
    "--exclude-module", "PySide6.Qt3DAnimation",
    "--exclude-module", "PySide6.Qt3DExtras",
    "--exclude-module", "PySide6.Qt3DInput",
    "--exclude-module", "PySide6.Qt3DLogic",
    "--exclude-module", "PySide6.Qt3DRender",
    "--exclude-module", "PySide6.QtCharts",
    "--exclude-module", "PySide6.QtDataVisualization",
    "--exclude-module", "PySide6.QtGraphs",
    "--exclude-module", "PySide6.QtLocation",
    "--exclude-module", "PySide6.QtMultimedia",
    "--exclude-module", "PySide6.QtNetworkAuth",
    "--exclude-module", "PySide6.QtNfc",
    "--exclude-module", "PySide6.QtPdf",
    "--exclude-module", "PySide6.QtPositioning",
    "--exclude-module", "PySide6.QtQml",
    "--exclude-module", "PySide6.QtQuick",
    "--exclude-module", "PySide6.QtQuick3D",
    "--exclude-module", "PySide6.QtRemoteObjects",
    "--exclude-module", "PySide6.QtScxml",
    "--exclude-module", "PySide6.QtSensors",
    "--exclude-module", "PySide6.QtSerialPort",
    "--exclude-module", "PySide6.QtSpatialAudio",
    "--exclude-module", "PySide6.QtSql",
    "--exclude-module", "PySide6.QtTest",
    "--exclude-module", "PySide6.QtWebChannel",
    "--exclude-module", "PySide6.QtWebEngineCore",
    "--exclude-module", "PySide6.QtWebEngineWidgets",
    "--exclude-module", "PySide6.QtWebSockets",
    "--exclude-module", "PySide6.QtXmlPatterns",
    "--exclude-module", "torch",
    "--exclude-module", "torchvision",
    "--exclude-module", "easyocr",
    "--exclude-module", "matplotlib",
    "--exclude-module", "pandas",
    "--exclude-module", "IPython",
    "--exclude-module", "pytest",
    "--exclude-module", "ruff",
    "--add-data", "assets;assets",
    "--collect-all", "onnxruntime",
    "--collect-all", "cv2",
    "--collect-all", "lynxtsr",
    "--collect-all", "indra_ocr",
    "--collect-all", "huggingface_hub",
    # Indra receives in-memory image arrays; its PDFium PDF reader is not used.
    # Keep pypdfium2 installed as an Indra dependency, but do not collect its entire package tree.
    # PyInstaller has a dedicated NumPy hook; avoid copying the entire package tree.
    "--hidden-import", "win32com.client",
    "src/aofdesk/__main__.py"
)
python -m PyInstaller @PyInstallerArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller packaging failed." }

# Provision all AI weights locally. The installed application never contacts Hugging Face.
$ModelRoot = "dist\AOF-Desk\_internal\models"
$LynxWeights = Join-Path $ModelRoot "lynxtsr"
$IndraWeights = Join-Path $ModelRoot "indra_default"
New-Item -ItemType Directory -Force -Path $LynxWeights | Out-Null
$LynxFiles = @(
    @{ Name = "eyes_splitter.onnx"; Url = "https://huggingface.co/torvexlabs/lynxtsr/resolve/main/eyes_splitter.onnx"; Sha256 = "49fce9ac7aed286352c6590e5e3fd954039b309ada764f92d6a0c49566402198" },
    @{ Name = "head.onnx"; Url = "https://huggingface.co/torvexlabs/lynxtsr/resolve/main/head.onnx"; Sha256 = "f1e88cd6255c7083ce0a49fbd0210949686a0be921984e21e5507d9b114103bb" }
)
foreach ($Model in $LynxFiles) {
    $Target = Join-Path $LynxWeights $Model.Name
    Invoke-WebRequest $Model.Url -OutFile $Target
    $Actual = (Get-FileHash -Algorithm SHA256 $Target).Hash.ToLowerInvariant()
    if ($Actual -ne $Model.Sha256) { throw "LynxTSR model hash mismatch: $($Model.Name)" }
}
python scripts/copy_lynxtsr_license.py --output $LynxWeights
if ($LASTEXITCODE -ne 0) { throw "LynxTSR licence and NOTICE files could not be packaged." }
python scripts/fetch_indra_default.py --output $IndraWeights
if ($LASTEXITCODE -ne 0) { throw "Indra multilingual offline model provisioning failed." }
Copy-Item "docs\INDRA_MODEL_LICENSE.txt" (Join-Path $IndraWeights "LICENSE") -Force
Copy-Item "docs\INDRA_PERSONAL_USE.md" (Join-Path $IndraWeights "PERSONAL_USE_NOTICE.txt") -Force
python scripts/smoke_test_ai_engines.py --lynxtsr $LynxWeights --indra-default $IndraWeights
if ($LASTEXITCODE -ne 0) { throw "Bundled CPU AI model smoke test failed." }

$Bundle = "dist\AOF-Desk\tesseract"
New-Item -ItemType Directory -Force -Path "$Bundle\tessdata\configs" | Out-Null
Copy-Item "$Tess\tesseract.exe" $Bundle -Force
# Tesseract's TSV output mode is a config file, not a built-in switch.
# Ship the matching config alongside the language models; otherwise the
# binary can start but return no usable TSV rows in the frozen application.
$TsvConfig = Join-Path $Tess "tessdata\configs\tsv"
if (!(Test-Path $TsvConfig)) { throw "Tesseract TSV config is missing from the installed package: $TsvConfig" }
Copy-Item $TsvConfig "$Bundle\tessdata\configs\tsv" -Force
Get-ChildItem "$Tess\*.dll" -ErrorAction SilentlyContinue | Copy-Item -Destination $Bundle -Force
$TessdataCommit = "e12c65a915945e4c28e237a9b52bc4a8f39a0cec"
Invoke-WebRequest "https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/$TessdataCommit/eng.traineddata" -OutFile "$Bundle\tessdata\eng.traineddata"
Invoke-WebRequest "https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/$TessdataCommit/urd.traineddata" -OutFile "$Bundle\tessdata\urd.traineddata"
if (!(Test-Path "$Bundle\tesseract.exe")) { throw "Tesseract binary missing from final bundle." }
if (!(Test-Path "$Bundle\tessdata\eng.traineddata")) { throw "English OCR model missing." }
if (!(Test-Path "$Bundle\tessdata\urd.traineddata")) { throw "Urdu OCR model missing." }
$LanguageCheck = & "$Bundle\tesseract.exe" --tessdata-dir "$Bundle\tessdata" --list-langs 2>&1
$LanguageCheckText = $LanguageCheck -join "`n"
if ($LASTEXITCODE -ne 0 -or ($LanguageCheckText -notmatch "(?i)\beng\b") -or ($LanguageCheckText -notmatch "(?i)\burd\b")) {
    throw "Bundled Tesseract cannot load both required language models: $LanguageCheckText"
}
python scripts/smoke_test_ocr.py
if ($LASTEXITCODE -ne 0) { throw "Bundled Tesseract failed its real PDF OCR smoke test." }

# Generate the manifest after every offline payload file has been copied.
python scripts/write_asset_manifest.py --bundle-root "dist\AOF-Desk\_internal"
if ($LASTEXITCODE -ne 0) { throw "Offline asset hash manifest generation failed." }

# Launch the frozen application itself after all bundled assets are present.
# A process that exits during startup indicates a missing import, Qt plugin,
# or bundled runtime dependency that source-level smoke tests cannot catch.
$AppExe = (Resolve-Path "dist\AOF-Desk\AOF-Desk.exe").Path
$StartupStdout = Join-Path $env:TEMP "aofdesk-startup-smoke-out.txt"
$StartupStderr = Join-Path $env:TEMP "aofdesk-startup-smoke-err.txt"
$AppProcess = Start-Process -FilePath $AppExe -WorkingDirectory (Split-Path $AppExe) `
    -PassThru -WindowStyle Hidden -RedirectStandardOutput $StartupStdout `
    -RedirectStandardError $StartupStderr
try {
    Start-Sleep -Seconds 12
    $AppProcess.Refresh()
    if ($AppProcess.HasExited) {
        $StartupError = if (Test-Path $StartupStderr) { Get-Content $StartupStderr -Raw } else { "" }
        throw "Packaged AOF Desk exited during startup (exit code $($AppProcess.ExitCode)). $StartupError"
    }
    Write-Host "Packaged AOF Desk remained running for the 12-second startup smoke test."
}
finally {
    if ($AppProcess -and !$AppProcess.HasExited) {
        Stop-Process -Id $AppProcess.Id -Force -ErrorAction SilentlyContinue
    }
    Remove-Item $StartupStdout, $StartupStderr -Force -ErrorAction SilentlyContinue
}

choco install innosetup --yes --no-progress
if ($LASTEXITCODE -ne 0) { throw "Inno Setup installation failed." }
$Iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (!(Test-Path $Iscc)) { $Iscc = "$env:ProgramFiles\Inno Setup 6\ISCC.exe" }
if (!(Test-Path $Iscc)) { throw "Inno Setup compiler not found." }
& $Iscc "installer\AOF-Desk.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed." }
if (!(Test-Path "dist\installer\AOF-Desk-Setup-x64.exe")) { throw "Installer output missing." }

# Exercise the actual installer and uninstaller in an isolated runner directory.
# This catches missing installer payloads and broken install-time paths before
# CI publishes the portable and installer artifacts.
$InstallSmokeDir = Join-Path $env:RUNNER_TEMP "AOF-Desk-Install-Smoke"
if (Test-Path $InstallSmokeDir) {
    Remove-Item $InstallSmokeDir -Recurse -Force
}
$InstallerPath = (Resolve-Path "dist\installer\AOF-Desk-Setup-x64.exe").Path
$InstallProcess = Start-Process -FilePath $InstallerPath -ArgumentList @(
    "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR=$InstallSmokeDir"
) -Wait -PassThru
if ($InstallProcess.ExitCode -ne 0) {
    throw "Silent installer validation failed with exit code $($InstallProcess.ExitCode)."
}
$InstalledExe = Join-Path $InstallSmokeDir "AOF-Desk.exe"
if (!(Test-Path $InstalledExe)) { throw "Installer did not place AOF-Desk.exe in the target directory." }
if (!(Test-Path (Join-Path $InstallSmokeDir "tesseract\tesseract.exe"))) {
    throw "Installer omitted the bundled Tesseract executable."
}
foreach ($Language in @("eng", "urd")) {
    if (!(Test-Path (Join-Path $InstallSmokeDir "tesseract\tessdata\$Language.traineddata"))) {
        throw "Installer omitted the $Language OCR language model."
    }
}
$InstalledProcess = Start-Process -FilePath $InstalledExe -WorkingDirectory $InstallSmokeDir `
    -PassThru -WindowStyle Hidden
try {
    Start-Sleep -Seconds 12
    $InstalledProcess.Refresh()
    if ($InstalledProcess.HasExited) {
        throw "Installed AOF Desk exited during startup (exit code $($InstalledProcess.ExitCode))."
    }
    Write-Host "Installed AOF Desk remained running for the 12-second startup smoke test."
}
finally {
    if ($InstalledProcess -and !$InstalledProcess.HasExited) {
        Stop-Process -Id $InstalledProcess.Id -Force -ErrorAction SilentlyContinue
    }
}
$Uninstaller = Join-Path $InstallSmokeDir "unins000.exe"
if (!(Test-Path $Uninstaller)) { throw "Installer did not create its uninstaller." }
$UninstallProcess = Start-Process -FilePath $Uninstaller -ArgumentList @(
    "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"
) -Wait -PassThru
if ($UninstallProcess.ExitCode -ne 0) {
    throw "Silent uninstall validation failed with exit code $($UninstallProcess.ExitCode)."
}
if (Test-Path $InstalledExe) { throw "Uninstaller left AOF-Desk.exe behind." }
Remove-Item $InstallSmokeDir -Recurse -Force -ErrorAction SilentlyContinue

# Report actual distributable footprint and keep it with the portable build.
$PortableFiles = Get-ChildItem "dist\AOF-Desk" -File -Recurse
$PortableBytes = ($PortableFiles | Measure-Object -Property Length -Sum).Sum
$InstallerBytes = (Get-Item "dist\installer\AOF-Desk-Setup-x64.exe").Length
$PortableRoot = (Resolve-Path "dist\AOF-Desk").Path
$TesseractBytes = (Get-ChildItem (Join-Path $PortableRoot "tesseract") -File -Recurse | Measure-Object -Property Length -Sum).Sum
$ModelBytes = (Get-ChildItem (Join-Path $PortableRoot "_internal\models") -File -Recurse | Measure-Object -Property Length -Sum).Sum
$RuntimeBytes = $PortableBytes - $TesseractBytes
$RuntimeBytes -= $ModelBytes
$GroupReport = @(
    "Tesseract runtime and English/Urdu data: $TesseractBytes bytes ($([math]::Round($TesseractBytes / 1MB, 2)) MiB)",
    "Offline AI models: $ModelBytes bytes ($([math]::Round($ModelBytes / 1MB, 2)) MiB)",
    "Remaining Python/Qt runtime: $RuntimeBytes bytes ($([math]::Round($RuntimeBytes / 1MB, 2)) MiB)"
)
$LargestFiles = $PortableFiles | Sort-Object Length -Descending | Select-Object -First 25 | ForEach-Object {
    $RelativePath = $_.FullName.Substring($PortableRoot.Length).TrimStart([char]92)
    "$RelativePath : $([math]::Round($_.Length / 1MB, 2)) MiB"
}
$SizeReport = @(
    "AOF Desk Windows x64 build size report",
    "Portable folder bytes: $PortableBytes",
    "Portable folder MiB: $([math]::Round($PortableBytes / 1MB, 2))",
    "Installer bytes: $InstallerBytes",
    "Installer MiB: $([math]::Round($InstallerBytes / 1MB, 2))",
    "Tesseract package version: $TesseractPackageVersion",
    "Tesseract traineddata commit: $TessdataCommit",
    "OCR languages: eng, urd",
    "LynxTSR: 0.2.0 CPU FP32, SHA-256 verified",
    "Indra OCR: 1.3.1 CPU, default multilingual v1.2.0, modified OpenRAIL-M (personal use)",
    "",
    "Component size breakdown:"
) + $GroupReport + @(
    "",
    "25 largest bundled files:"
) + $LargestFiles
$SizeReport | Set-Content "dist\AOF-Desk\RELEASE-SIZES.txt" -Encoding UTF8
Write-Host ($SizeReport -join "`n")
