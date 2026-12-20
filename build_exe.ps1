# SinavSistemi.exe ve SinavSistemi_Kurulum.exe oluşturma betiği (proje kök klasöründen):
#   powershell -ExecutionPolicy Bypass -File build_exe.ps1
#
# Sonuç (proje klasöründe):
#   SinavSistemi_Kurulum.exe  -> dağıtılacak TEK dosya. Çift tıklanınca uygulamayı kurar,
#                                masaüstüne kısayol ekler ve açar.
#   SinavSistemi.exe + SinavSistemi_dosyalari\  -> kurulmadan çalışan sürüm (geliştirme için).
# Hangisi açılırsa açılsın veritabanı ve loglar %LOCALAPPDATA%\SinavSistemi klasöründedir.

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$python = ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "Sanal ortam bulunamadi, olusturuluyor..."
    py -m venv .venv
}
& $python -m pip install -r requirements.txt ziglang pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Paket kurulumu basarisiz." }

# 1) Uygulama (klasörlü paket, KOÜ logolu ikon)
& $python -m PyInstaller SinavSistemi.spec --noconfirm --clean --distpath build\dist --workpath build\work
if ($LASTEXITCODE -ne 0) { throw "PyInstaller (uygulama) basarisiz." }

# 2) Kurulum paketi: uygulama dosyalarını tek zip'e koy, sürüm damgası ekle
New-Item -ItemType Directory -Force build\installer | Out-Null
$surum = (Get-Date -Format "yyyy.MM.dd-HHmmss")
try { $surum = "$surum-" + (git rev-parse --short HEAD) } catch {}
[IO.File]::WriteAllText("$PSScriptRoot\build\installer\surum.txt", $surum)
& $python -c "import sys, zipfile, pathlib; src = pathlib.Path(sys.argv[1]); out = zipfile.ZipFile(sys.argv[2], 'w', zipfile.ZIP_DEFLATED, compresslevel=6); [out.write(p, p.relative_to(src)) for p in sorted(src.rglob('*')) if p.is_file()]; out.close()" build\dist\SinavSistemi build\installer\app_payload.zip
if ($LASTEXITCODE -ne 0) { throw "Kurulum paketi olusturulamadi." }

# 3) Tek dosyalık kurulum programı
& $python -m PyInstaller installer\Kurulum.spec --noconfirm --distpath build\dist_kurulum --workpath build\work_kurulum
if ($LASTEXITCODE -ne 0) { throw "PyInstaller (kurulum) basarisiz." }

# 4) Çıktıları proje köküne taşı
foreach ($p in "SinavSistemi_dosyalari", "SinavSistemi.exe", "SinavSistemi_Kurulum.exe") {
    if (Test-Path $p) { Remove-Item -Recurse -Force $p }
}
Move-Item "build\dist\SinavSistemi\SinavSistemi.exe" "SinavSistemi.exe"
Move-Item "build\dist\SinavSistemi\SinavSistemi_dosyalari" "SinavSistemi_dosyalari"
Move-Item "build\dist_kurulum\SinavSistemi_Kurulum.exe" "SinavSistemi_Kurulum.exe"
Remove-Item -Recurse -Force "build"

& .\SinavSistemi.exe --self-test | Out-Null
Get-Content "$env:LOCALAPPDATA\SinavSistemi\logs\self_test.txt" -Encoding UTF8
Write-Host ("Hazir: $PSScriptRoot\SinavSistemi_Kurulum.exe ({0:N0} MB)" -f ((Get-Item SinavSistemi_Kurulum.exe).Length / 1MB))
