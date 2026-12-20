"""
common/uninstall.py
Kurulum kaydı ve kaldırma (yalnızca Windows, yalnızca kurulum programıyla kurulmuş kopyalar).

Kurulum programı (installer/kurulum.py):
  - uygulamayı "Ayarlar > Uygulamalar > Yüklü uygulamalar" listesine kaydeder
    (HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\SinavSistemi; yönetici izni gerekmez)
  - kurulum klasörüne kurulum_bilgisi.json yazar (kayıt anahtarı ve kısayolların yerleri)
Kaldırma (SinavSistemi.exe --kaldir, ya da Yüklü uygulamalar > Kaldır):
  - kısayolları ve kaydı siler, istenirse veritabanını ve logları da siler
  - uygulama kapandıktan birkaç saniye sonra kurulum klasörünü siler
"""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

APP_ID = "SinavSistemi"
DISPLAY_NAME = "Sınav Sistemi"
PUBLISHER = "Kocaeli Üniversitesi - Yazılım Geliştirme I"
REG_BASE = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
INFO_FILE = "kurulum_bilgisi.json"
EXE_NAME = "SinavSistemi.exe"
_NO_WINDOW = 0x08000000
_DETACHED = 0x00000008


def _reg_path(app_id):
    return REG_BASE + "\\" + app_id


def register(target, app_id, version, shortcuts):
    """Kurulumu Windows'un yüklü uygulamalar listesine kaydeder ve kurulum bilgisini yazar."""
    import winreg
    target = Path(target)
    exe = target / EXE_NAME
    size_kb = sum(f.stat().st_size for f in target.rglob("*") if f.is_file()) // 1024
    values = {
        "DisplayName": DISPLAY_NAME,
        "DisplayVersion": version,
        "Publisher": PUBLISHER,
        "DisplayIcon": f'"{exe}",0',
        "InstallLocation": str(target),
        "UninstallString": f'"{exe}" --kaldir',
        "QuietUninstallString": f'"{exe}" --kaldir --sessiz',
    }
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _reg_path(app_id)) as key:
        for name, value in values.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        for name, value in (("NoModify", 1), ("NoRepair", 1), ("EstimatedSize", int(size_kb))):
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
    (target / INFO_FILE).write_text(json.dumps(
        {"kayit_anahtari": app_id, "kisayollar": [str(s) for s in shortcuts]},
        ensure_ascii=False, indent=2), encoding="utf-8")


def is_registered(app_id=APP_ID):
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, _reg_path(app_id)))
        return True
    except FileNotFoundError:
        return False


def read_info(app_dir):
    path = Path(app_dir) / INFO_FILE
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def other_instances_running():
    """Bu süreç dışında çalışan başka SinavSistemi.exe var mı? (kaldırmadan önce kapatılmalı)"""
    try:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE_NAME}", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True, creationflags=_NO_WINDOW,
                             timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    pids = [line.split(",")[1].strip('"') for line in out.splitlines()
            if line.lower().startswith(f'"{EXE_NAME.lower()}"')]
    return any(pid != str(os.getpid()) for pid in pids)


def removal_command(folder):
    """Klasörü birkaç saniye sonra silen cmd komut satırı. Liste değil DÜZ METİN olmalı:
    Python listeyi birleştirirken tırnakları \\" yapar, cmd bunu anlamaz ve rmdir çalışmaz."""
    return f'cmd /c ping -n 4 127.0.0.1 >nul & rmdir /s /q "{folder}"'


def schedule_folder_removal(folder):
    """Çalışan exe kendi klasörünü silemez: süreç kapandıktan sonra silecek bir komut başlatır."""
    return subprocess.Popen(removal_command(folder), cwd=tempfile.gettempdir(),
                            creationflags=_DETACHED | _NO_WINDOW, close_fds=True)


def uninstall(app_dir, delete_data=False, data_dir=None):
    """Kaldırır. Döner: yapılanların listesi (insan okur). Kurulum klasörü, bu süreç kapandıktan
    birkaç saniye sonra arka planda silinir."""
    import winreg
    app_dir = Path(app_dir)
    info = read_info(app_dir)
    if info is None:
        raise ValueError("Bu kopya kurulum programıyla kurulmamış, kaldırılacak bir kurulum yok.")
    done = []
    for lnk in info.get("kisayollar", []):
        try:
            Path(lnk).unlink()
            done.append(f"Kısayol silindi: {lnk}")
        except FileNotFoundError:
            pass
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, _reg_path(info.get("kayit_anahtari", APP_ID)))
        done.append("Yüklü uygulamalar kaydı silindi")
    except FileNotFoundError:
        pass
    if delete_data and data_dir is not None and Path(data_dir).exists():
        shutil.rmtree(data_dir, ignore_errors=True)
        done.append(f"Veriler silindi: {data_dir}")
    schedule_folder_removal(app_dir)
    done.append(f"Program klasörü silinecek: {app_dir}")
    return done
