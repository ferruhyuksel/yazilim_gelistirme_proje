# -*- mode: python ; coding: utf-8 -*-
# PyInstaller yapılandırması: SinavSistemi_Kurulum.exe (tek dosya kurulum programı)
# build_exe.ps1 önce uygulamayı (SinavSistemi.spec) oluşturur, onu build\installer\app_payload.zip
# olarak paketler, sonra bu dosyayla kurulum programını üretir.
import os

a = Analysis(
    ["kurulum.py"],
    pathex=[os.path.abspath(os.path.join(SPECPATH, ".."))],   # common/uninstall.py için proje kökü
    datas=[
        ("../build/installer/app_payload.zip", "."),
        ("../build/installer/surum.txt", "."),
        ("../assets/kou_logo.ico", "."),
    ],
    excludes=["PySide6", "shiboken6", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="SinavSistemi_Kurulum",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon="../assets/kou_logo.ico",
)
