"""
installer/test_kaldirma.py
Kaldırma testi (yalnızca Windows): kayıt, kısayol, veri ve program klasörünün silinmesi.
Gerçek kurulumun kaydına (SinavSistemi) dokunmaz; test kaydı SinavSistemiBirimTest adını kullanır.
Çalıştırma (proje kök klasöründen):  python -m installer.test_kaldirma
"""

import tempfile
import time
from pathlib import Path

from common import uninstall

TEST_ID = "SinavSistemiBirimTest"


def _assert(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("[OK]", msg)


def main():
    root = Path(tempfile.mkdtemp(prefix="kaldirma testi "))   # boşluklu yol: tırnak sorunu yakalansın
    app = root / "Program Klasörü"
    data = root / "veri"
    (app / "SinavSistemi_dosyalari").mkdir(parents=True)
    (app / uninstall.EXE_NAME).write_bytes(b"x")
    (app / "SinavSistemi_dosyalari" / "a.bin").write_bytes(b"x" * 1000)
    (data / "db").mkdir(parents=True)
    (data / "db" / "exam_system.db").write_bytes(b"db")
    lnk = root / "Sınav Sistemi.lnk"
    lnk.write_text("kısayol", encoding="utf-8")

    uninstall.register(app, TEST_ID, "1.0-test", [lnk])
    _assert(uninstall.is_registered(TEST_ID), "Yüklü uygulamalar kaydı oluşturuldu")
    _assert(uninstall.read_info(app)["kayit_anahtari"] == TEST_ID, "Kurulum bilgisi dosyası yazıldı")
    _assert('"' in uninstall.removal_command(app) and "\\\"" not in uninstall.removal_command(app),
            "Silme komutu cmd'nin anlayacağı tırnaklarla oluşturuldu")

    done = uninstall.uninstall(app, delete_data=False, data_dir=data)
    _assert(not uninstall.is_registered(TEST_ID), "Kayıt silindi")
    _assert(not lnk.exists(), "Kısayol silindi")
    _assert(data.exists(), "Veriler varsayılan olarak korundu")
    for _ in range(40):
        if not app.exists():
            break
        time.sleep(0.5)
    _assert(not app.exists(), "Program klasörü (boşluklu ve Türkçe karakterli yol) arka planda silindi")
    print("   ", "; ".join(done))

    # Verilerle birlikte kaldırma
    app.mkdir()
    (app / uninstall.EXE_NAME).write_bytes(b"x")
    uninstall.register(app, TEST_ID, "1.0-test", [])
    uninstall.uninstall(app, delete_data=True, data_dir=data)
    _assert(not data.exists(), "--verileri-sil ile veriler de silindi")
    for _ in range(40):
        if not app.exists():
            break
        time.sleep(0.5)
    _assert(not app.exists() and not uninstall.is_registered(TEST_ID), "İkinci kaldırma da tamamlandı")
    try:
        uninstall.uninstall(root / "yok", data_dir=data)
        raise AssertionError("Kurulmamış kopya kaldırılmamalıydı")
    except ValueError:
        _assert(True, "Kurulum programıyla kurulmamış kopya kaldırılmadı")
    print("\nKaldırma testleri geçti.")


if __name__ == "__main__":
    main()
