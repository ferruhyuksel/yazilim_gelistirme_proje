# -*- mode: python ; coding: utf-8 -*-
# PyInstaller yapılandırması: SinavSistemi.exe
# Oluşturma (proje kökünden):  powershell -ExecutionPolicy Bypass -File build_exe.ps1
# (betik ayrıca tek dosyalık kurulum programını, SinavSistemi_Kurulum.exe'yi de üretir)
#
# Çıktı "klasörlü" (onedir) pakettir: SinavSistemi.exe + SinavSistemi_dosyalari/ klasörü.
# Tek dosyalı (onefile) paket seçilmedi: içindeki C derleyicisi (zig, binlerce dosya) her
# açılışta geçici klasöre çıkarılacağı için uygulama çok yavaş açılırdı.
from PyInstaller.utils.hooks import collect_all

zig_datas, zig_binaries, zig_hidden = collect_all("ziglang")

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=zig_binaries,
    datas=zig_datas + [("demo/cozumler", "demo/cozumler"), ("assets", "assets")],
    hiddenimports=zig_hidden + ["main_instructor", "main_student", "demo.seed_demo",
                                "demo.seed_soru_bankasi"],
    excludes=["tkinter", "pytest", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
              "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtMultimedia", "PySide6.Qt3DCore",
              "PySide6.QtCharts", "PySide6.QtPdf"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SinavSistemi",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon="assets/kou_logo.ico",        # exe ve kısayol simgesi: KOÜ logosu
    contents_directory="SinavSistemi_dosyalari",
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="SinavSistemi",
)
