"""
installer/kurulum.py
SinavSistemi_Kurulum.exe: tek dosyalık kurulum programı (build_exe.ps1 oluşturur).

Çift tıklanınca:
  1. Uygulamayı  %LOCALAPPDATA%\\Programs\\SinavSistemi  klasörüne kurar (yönetici izni gerekmez).
     Aynı sürüm zaten kuruluysa dosyaları yeniden açmaz; yeni sürümde yalnızca program dosyaları
     değişir. Veritabanı ve loglar kurulum klasöründe değil %LOCALAPPDATA%\\SinavSistemi
     klasöründedir; kurulum onlara dokunmaz.
  2. İlk kurulumda 100 soruluk soru bankasını yükler.
  3. Masaüstüne ve Başlat menüsüne "Sınav Sistemi" kısayolu, Başlat menüsüne de
     "Sınav Sistemi'ni kaldır" kısayolu oluşturur.
  4. Uygulamayı Windows'un "Ayarlar > Uygulamalar > Yüklü uygulamalar" listesine kaydeder;
     oradan "Kaldır" denebilir (common/uninstall.py).
  5. Uygulamayı açar.

Test/otomasyon seçenekleri:
  --hedef KLASOR           kurulum klasörü (varsayılan: %LOCALAPPDATA%\\Programs\\SinavSistemi)
  --kisayol-klasoru KLASOR  kısayolları masaüstü/Başlat menüsü yerine bu klasöre yaz
  --acma                   kurulumdan sonra uygulamayı açma
  --kimlik AD              Yüklü uygulamalar kayıt anahtarı (varsayılan SinavSistemi; testler için)
  --sessiz                 pencere göstermeden kur (sonuç kurulum_sonuc.txt dosyasına yazılır)
"""

import os
import queue
import shutil
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

APP_NAME = "Sınav Sistemi"
EXE_NAME = "SinavSistemi.exe"
CONTENTS_DIR = "SinavSistemi_dosyalari"
PAYLOAD = "app_payload.zip"
VERSION_FILE = "surum.txt"
_NO_WINDOW = 0x08000000


def _resource(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


def _arg(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return default


def data_db_path():
    """Uygulamanın veritabanı (common/paths.py data_dir ile aynı kural)."""
    custom = os.environ.get("SINAV_VERI_KLASORU")
    if custom:
        base = Path(custom)
    else:
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        base = Path(local) / "SinavSistemi"
    return base / "db" / "exam_system.db"


def default_target():
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "Programs" / "SinavSistemi"


class InstallError(Exception):
    """Kullanıcıya gösterilebilir kurulum hatası."""


# ---------------------------------------------------------------------------
# Kurulum adımları
# ---------------------------------------------------------------------------

def payload_version():
    path = _resource(VERSION_FILE)
    return path.read_text(encoding="utf-8").strip() if path.exists() else "bilinmiyor"


def installed_version(target):
    path = target / VERSION_FILE
    return path.read_text(encoding="utf-8").strip() if path.exists() else None


def extract(target, progress):
    """Program dosyalarını kurar. Veritabanına ve loglara dokunmaz."""
    payload = _resource(PAYLOAD)
    if not payload.exists():
        raise InstallError("Kurulum dosyası bozuk: uygulama paketi bulunamadı.")
    target.mkdir(parents=True, exist_ok=True)
    exe = target / EXE_NAME
    try:
        if exe.exists():
            exe.unlink()          # uygulama açıksa Windows silmeye izin vermez
    except PermissionError:
        raise InstallError(f"{APP_NAME} şu an açık. Uygulamayı kapatıp kurulumu tekrar çalıştır.")
    shutil.rmtree(target / CONTENTS_DIR, ignore_errors=True)
    with zipfile.ZipFile(payload) as zf:
        members = zf.infolist()
        total = sum(m.file_size for m in members) or 1
        done = 0
        for m in members:
            zf.extract(m, target)
            done += m.file_size
            progress(done / total)
    (target / VERSION_FILE).write_text(payload_version(), encoding="utf-8")


def seed_questions(target):
    """İlk kurulumda hazır soru bankasını yükler (aynı soruyu iki kez eklemez)."""
    subprocess.run([str(target / EXE_NAME), "--soru-yukle"], cwd=str(target),
                   creationflags=_NO_WINDOW, timeout=300, check=False)


def _shortcut_dirs():
    override = _arg("--kisayol-klasoru")
    if override:
        Path(override).mkdir(parents=True, exist_ok=True)
        return {"Masaüstü": override, "Başlat menüsü": override}
    script = ("[Environment]::GetFolderPath('Desktop'); "
              "[Environment]::GetFolderPath('Programs')")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True,
                         text=True, creationflags=_NO_WINDOW, timeout=60).stdout.split("\n")
    lines = [line.strip() for line in out if line.strip()]
    if len(lines) < 2:
        raise InstallError("Masaüstü klasörü bulunamadı.")
    return {"Masaüstü": lines[0], "Başlat menüsü": lines[1]}


def create_shortcuts(target):
    """Masaüstü ve Başlat menüsü kısayolları (WScript.Shell ile .lnk) ve Başlat menüsünde
    'Sınav Sistemi'ni kaldır'. Oluşanların yolunu döner."""
    exe = target / EXE_NAME
    dirs = _shortcut_dirs()
    items = [(place, Path(folder) / f"{APP_NAME}.lnk", "") for place, folder in dirs.items()]
    items.append(("Kaldırma", Path(dirs["Başlat menüsü"]) / f"{APP_NAME}'ni kaldır.lnk", "--kaldir"))
    created = []
    for place, lnk, arguments in items:
        if lnk in created:
            continue
        env = dict(os.environ, SINAV_LNK=str(lnk), SINAV_EXE=str(exe), SINAV_DIR=str(target),
                   SINAV_ARGS=arguments)
        script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:SINAV_LNK); "
                  "$s.TargetPath = $env:SINAV_EXE; $s.Arguments = $env:SINAV_ARGS; "
                  "$s.WorkingDirectory = $env:SINAV_DIR; "
                  "$s.IconLocation = $env:SINAV_EXE + ',0'; "
                  "$s.Description = 'Sınav ve C Kod Değerlendirme Sistemi'; $s.Save()")
        result = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                 "-Command", script], env=env, capture_output=True, text=True,
                                creationflags=_NO_WINDOW, timeout=60)
        if result.returncode != 0 or not lnk.exists():
            raise InstallError(f"{place} kısayolu oluşturulamadı: {result.stderr.strip()[:200]}")
        created.append(lnk)
    return created


def launch(target):
    subprocess.Popen([str(target / EXE_NAME)], cwd=str(target), close_fds=True,
                     creationflags=0x00000008 | 0x00000200)   # DETACHED_PROCESS | NEW_PROCESS_GROUP


def install(target, progress=lambda f: None, status=lambda t: None):
    """Tüm kurulum. Döner: {'installed': yeni kurulum yapıldı mı, 'shortcuts': [...]}"""
    first_time = not data_db_path().exists()
    up_to_date = (installed_version(target) == payload_version()
                  and (target / EXE_NAME).exists() and (target / CONTENTS_DIR).exists())
    if not up_to_date:
        status("Dosyalar kopyalanıyor...")
        extract(target, progress)
    progress(1.0)
    if first_time or not up_to_date:
        # Soru bankası yüklemesi aynı soruyu iki kez eklemez; güncellemede de güvenle çalışır
        status("Soru bankası hazırlanıyor...")
        seed_questions(target)
    status("Kısayollar oluşturuluyor...")
    shortcuts = create_shortcuts(target)
    status("Yüklü uygulamalara kaydediliyor...")
    from common import uninstall
    uninstall.register(target, _arg("--kimlik") or uninstall.APP_ID, payload_version(), shortcuts)
    return {"installed": not up_to_date, "first_time": first_time, "shortcuts": shortcuts}


# ---------------------------------------------------------------------------
# Pencere
# ---------------------------------------------------------------------------

def run_gui(target, open_after):
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.title(f"{APP_NAME} Kurulumu")
    root.resizable(False, False)
    try:
        root.iconbitmap(str(_resource("kou_logo.ico")))
    except tk.TclError:
        pass
    frame = ttk.Frame(root, padding=24)
    frame.pack()
    ttk.Label(frame, text=f"{APP_NAME} kuruluyor", font=("Segoe UI", 14, "bold")).pack(anchor="w")
    status_var = tk.StringVar(value="Hazırlanıyor...")
    ttk.Label(frame, textvariable=status_var, width=52).pack(anchor="w", pady=(8, 8))
    bar = ttk.Progressbar(frame, length=420, maximum=100)
    bar.pack()
    ttk.Label(frame, text=f"Klasör: {target}", foreground="#5B6677").pack(anchor="w", pady=(10, 0))

    events = queue.Queue()

    def worker():
        try:
            result = install(target, lambda f: events.put(("progress", f)),
                             lambda t: events.put(("status", t)))
            events.put(("done", result))
        except InstallError as e:
            events.put(("error", str(e)))
        except Exception as e:  # noqa: BLE001
            events.put(("error", f"Beklenmeyen hata: {e}"))

    def poll():
        try:
            while True:
                kind, value = events.get_nowait()
                if kind == "progress":
                    bar["value"] = value * 100
                elif kind == "status":
                    status_var.set(value)
                elif kind == "error":
                    messagebox.showerror(f"{APP_NAME} Kurulumu", value)
                    root.destroy()
                    return
                elif kind == "done":
                    status_var.set("Kurulum tamamlandı, uygulama açılıyor..." if open_after
                                   else "Kurulum tamamlandı.")
                    if open_after:
                        launch(target)
                    root.after(1200, root.destroy)
                    return
        except queue.Empty:
            pass
        root.after(100, poll)

    threading.Thread(target=worker, daemon=True).start()
    root.after(100, poll)
    root.mainloop()


def main():
    target = Path(_arg("--hedef") or default_target())
    open_after = "--acma" not in sys.argv
    if "--sessiz" in sys.argv:
        try:
            result = install(target)
            text = (f"OK kuruldu={result['installed']} ilk={result['first_time']} "
                    f"kisayollar={[str(p) for p in result['shortcuts']]}")
            code = 0
        except InstallError as e:
            text, code = f"HATA {e}", 1
        (target.parent / "kurulum_sonuc.txt").write_text(text, encoding="utf-8")
        if open_after and code == 0:
            launch(target)
        return code
    run_gui(target, open_after)
    return 0


if __name__ == "__main__":
    sys.exit(main())
