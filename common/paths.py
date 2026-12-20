"""
common/paths.py
Uygulamanın dosya yolları. Kaynak koddan (python main_instructor.py) da, PyInstaller ile
üretilen exe'den (SinavSistemi.exe) de çalışırken aynı yerleri gösterir.

  app_dir()       : kalıcı verilerin (veritabanı, loglar) durduğu klasör.
                    Kaynak koddan: proje kökü. Exe'den: exe'nin bulunduğu klasör.
                    Exe proje köküne konduğunda ikisi aynı veritabanını ve logları kullanır.
  resource_dir()  : uygulamayla birlikte gelen salt okunur dosyalar (demo çözümleri vb.).
"""

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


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


def db_dir():
    path = app_dir() / "db"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_dir():
    return app_dir() / "logs"
