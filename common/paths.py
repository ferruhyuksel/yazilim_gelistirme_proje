"""
common/paths.py
Uygulamanın dosya yolları.

  data_dir()      : veritabanı (db\\) ve logların (logs\\) durduğu TEK klasör. Uygulama nereden
                    açılırsa açılsın (kurulumla gelen exe, proje klasöründeki exe, kaynak kod)
                    aynı bilgisayarda hep aynı veriyi kullanır:
                        Windows : %LOCALAPPDATA%\\SinavSistemi
                        diğer   : ~/.local/share/SinavSistemi
                    SINAV_VERI_KLASORU ortam değişkeniyle başka bir klasör seçilebilir.
  app_dir()       : programın kendisinin durduğu klasör (exe'nin klasörü ya da proje kökü).
  resource_dir()  : uygulamayla birlikte gelen salt okunur dosyalar (logo, demo çözümleri vb.).

Eski sürümler veritabanını exe'nin yanındaki db\\ klasöründe tutuyordu. Ortak klasörde henüz
veritabanı yoksa ve exe'nin yanında eski bir veritabanı varsa, ilk açılışta oraya kopyalanır
(eski dosya silinmez).
"""

import os
import shutil
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_FILE = "exam_system.db"
_migrated = {"done": False}


def is_frozen():
    """Exe (PyInstaller) içinden mi çalışıyoruz?"""
    return bool(getattr(sys, "frozen", False))


def app_dir():
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return _PROJECT_ROOT


def resource_dir():
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", app_dir()))
    return _PROJECT_ROOT


def data_dir():
    custom = os.environ.get("SINAV_VERI_KLASORU")
    if custom:
        return Path(custom)
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "SinavSistemi"
    return Path.home() / ".local" / "share" / "SinavSistemi"


def _migrate_legacy(data):
    """Ortak klasörde veritabanı yoksa, exe'nin yanındaki eski veritabanını ve logları kopyalar."""
    if _migrated["done"]:
        return
    _migrated["done"] = True
    new_db = data / "db" / DB_FILE
    old_db = app_dir() / "db" / DB_FILE
    if new_db.exists() or not old_db.is_file():
        return
    try:
        new_db.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(old_db, new_db)
        old_logs = app_dir() / "logs"
        if old_logs.is_dir():
            (data / "logs").mkdir(parents=True, exist_ok=True)
            for f in old_logs.glob("*.log"):
                target = data / "logs" / f.name
                if not target.exists():
                    shutil.copy2(f, target)
    except OSError:
        pass   # kopyalanamazsa uygulama boş bir veritabanıyla açılır, eski dosya yerinde kalır


def db_dir():
    data = data_dir()
    _migrate_legacy(data)
    path = data / "db"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_dir():
    return data_dir() / "logs"
