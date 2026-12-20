# SinavSistemi.exe oluşturma betiği (proje kök klasöründen çalıştırılır):
#   powershell -ExecutionPolicy Bypass -File build_exe.ps1
#
# Sonuç: proje klasöründe SinavSistemi.exe ve yanında SinavSistemi_dosyalari\ klasörü.
# Exe proje klasöründe olduğu için kaynak kodla aynı db\ ve logs\ klasörlerini kullanır.
# Başka bilgisayara (öğrenci bilgisayarları) kopyalarken exe ile birlikte
# SinavSistemi_dosyalari klasörü de kopyalanmalıdır.

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$python = ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "Sanal ortam bulunamadi, olusturuluyor..."
    py -m venv .venv
}
& $python -m pip install -r requirements.txt ziglang pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Paket kurulumu basarisiz." }

& $python -m PyInstaller SinavSistemi.spec --noconfirm --clean --distpath build\dist --workpath build\work
if ($LASTEXITCODE -ne 0) { throw "PyInstaller basarisiz." }

# Exe ve yanındaki klasörü proje köküne taşı
if (Test-Path "SinavSistemi_dosyalari") { Remove-Item -Recurse -Force "SinavSistemi_dosyalari" }
if (Test-Path "SinavSistemi.exe") { Remove-Item -Force "SinavSistemi.exe" }
Move-Item "build\dist\SinavSistemi\SinavSistemi.exe" "SinavSistemi.exe"
Move-Item "build\dist\SinavSistemi\SinavSistemi_dosyalari" "SinavSistemi_dosyalari"
Remove-Item -Recurse -Force "build"

& .\SinavSistemi.exe --self-test | Out-Null
Get-Content "logs\self_test.txt" -Encoding UTF8
Write-Host "Hazir: $PSScriptRoot\SinavSistemi.exe"
