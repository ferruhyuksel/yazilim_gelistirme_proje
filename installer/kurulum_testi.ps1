# Kurulum + kaldırma testi (gerçek Windows ortamında, kullanıcının kurulumuna/verilerine dokunmadan).
$proje = Split-Path $PSScriptRoot -Parent
$kt = Join-Path $proje "build\kt"   # build\ git'e girmez
if (Test-Path $kt) { Remove-Item -Recurse -Force $kt }
New-Item -ItemType Directory $kt | Out-Null
$env:SINAV_VERI_KLASORU = Join-Path $kt "veri"          # gerçek veriler yerine test klasörü
$hedef = Join-Path $kt "SinavSistemi"
$kisayol = Join-Path $kt "kisayol"
$anahtar = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SinavSistemiTest"

Write-Host "=== 1) Kurulum"
$p = Start-Process (Join-Path $proje "SinavSistemi_Kurulum.exe") -ArgumentList "--sessiz", "--acma", "--hedef", "`"$hedef`"", "--kisayol-klasoru", "`"$kisayol`"", "--kimlik", "SinavSistemiTest" -Wait -PassThru
Write-Host "kurulum exit=$($p.ExitCode): $(Get-Content (Join-Path $kt 'kurulum_sonuc.txt') -Encoding UTF8)"
Write-Host "kisayollar:"; Get-ChildItem $kisayol | ForEach-Object { "  " + $_.Name }
$k = Get-ItemProperty $anahtar -ErrorAction SilentlyContinue
if ($k) { Write-Host "Yuklu uygulamalar kaydi: $($k.DisplayName) | surum $($k.DisplayVersion) | $([math]::Round($k.EstimatedSize/1024)) MB"; Write-Host "  kaldirma komutu: $($k.UninstallString)" } else { Write-Host "KAYIT YOK" -ForegroundColor Red }
Write-Host "kurulum_bilgisi.json var: $(Test-Path (Join-Path $hedef 'kurulum_bilgisi.json'))"
Write-Host "test veri klasorunde veritabani: $(Test-Path (Join-Path $env:SINAV_VERI_KLASORU 'db\exam_system.db'))"

Write-Host "=== 2) Uygulama acikken kaldirma reddedilmeli"
$acik = Start-Process (Join-Path $hedef "SinavSistemi.exe") -PassThru
Start-Sleep 4
$p = Start-Process (Join-Path $hedef "SinavSistemi.exe") -ArgumentList "--kaldir", "--sessiz" -Wait -PassThru
Write-Host "acikken kaldirma exit=$($p.ExitCode) (1 beklenir), kayit hala var: $(Test-Path $anahtar)"
Stop-Process -Id $acik.Id -Force
Start-Sleep 2

Write-Host "=== 3) Kaldirma (verilerle birlikte)"
$p = Start-Process (Join-Path $hedef "SinavSistemi.exe") -ArgumentList "--kaldir", "--sessiz", "--verileri-sil" -Wait -PassThru
Write-Host "kaldirma exit=$($p.ExitCode)"
Start-Sleep 7
Write-Host "kayit silindi: $(-not (Test-Path $anahtar))"
Write-Host "kisayollar silindi: $(-not (Get-ChildItem $kisayol -ErrorAction SilentlyContinue))"
Write-Host "program klasoru silindi: $(-not (Test-Path $hedef))"
Write-Host "test verileri silindi: $(-not (Test-Path $env:SINAV_VERI_KLASORU))"
Remove-Item Env:\SINAV_VERI_KLASORU
Write-Host "gercek kurulum kaydina dokunulmadi (varsa): $(Test-Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SinavSistemi')"
Write-Host "TEST BITTI"
