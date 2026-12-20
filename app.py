"""
app.py
Tek giriş noktası: SinavSistemi.exe bu dosyadan üretilir (bkz. SinavSistemi.spec).

Açılışta "Eğitmen" / "Öğrenci" seçim ekranı gelir. Komut satırı seçenekleri:
    SinavSistemi.exe --egitmen       doğrudan eğitmen uygulaması
    SinavSistemi.exe --ogrenci       doğrudan öğrenci uygulaması
    SinavSistemi.exe --demo-yukle    demo sınavını veritabanına ekler (sunum için, bir kez)
    SinavSistemi.exe --soru-yukle    100 soruluk hazır soru bankasını ekler (tekrar eklemez)
    SinavSistemi.exe --self-test     derleyici, veritabanı ve PDF dışa aktarmayı sınar,
                                     sonucu logs/self_test.txt dosyasına yazar

Kaynak koddan da çalışır:  python app.py
"""

import logging
import sys
import traceback

from common.paths import app_dir, is_frozen, log_dir


def _setup_logging():
    handlers = [logging.StreamHandler()] if sys.stderr else []
    try:
        log_dir().mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_dir() / "app.log", encoding="utf-8"))
    except OSError:
        pass
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(name)s: %(message)s", datefmt="%Y-%m-%d %H:%M:%S")


def _install_excepthook():
    """Beklenmeyen hatada exe sessizce kapanmasın: hata loglanır ve kullanıcıya gösterilir."""
    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        logging.getLogger("sinav.app").error("Beklenmeyen hata:\n%s", text)
        try:
            from PySide6.QtWidgets import QApplication
            from ui.message_box import show_error
            if QApplication.instance() is not None:
                show_error(None, "Beklenmeyen hata",
                           f"{exc}\n\nAyrıntı logs/app.log dosyasına yazıldı.")
        except Exception:
            pass
    sys.excepthook = hook


# ---------------------------------------------------------------------------
# Komut satırı işleri
# ---------------------------------------------------------------------------

def self_test():
    """Exe'nin bu bilgisayarda çalışacağını doğrular. 0: başarılı, 1: sorun var."""
    import tempfile
    from pathlib import Path

    lines, ok = [], True

    def check(name, func):
        nonlocal ok
        try:
            detail = func()
            lines.append(f"[OK]   {name}: {detail}")
        except Exception as e:  # noqa: BLE001
            ok = False
            lines.append(f"[HATA] {name}: {e}")

    def db_check():
        from db import database as db
        db.init_db()
        return str(db.DB_PATH)

    def compiler_check():
        from judge.compiler import find_compiler
        info = find_compiler()
        if info is None:
            raise RuntimeError("C derleyicisi bulunamadı")
        return f"{info.name} ({info.command[0]})"

    def judge_check():
        from judge import grader
        code = ("#include <stdio.h>\nint main(void){int n; long long s=0,x;"
                "if(scanf(\"%d\",&n)!=1)return 0; for(int i=0;i<n;i++){scanf(\"%lld\",&x);s+=x;}"
                "printf(\"%lld\\n\",s); return 0;}\n")
        tests = [{"input": "3\n1 2 3\n", "expected_output": "6\n", "is_sample": 1}]
        q = {"size_kind": "array", "expected_time": "O(n)", "expected_space": "O(1)",
             "w_correct": 60, "w_time": 20, "w_space": 20}
        rep = grader.evaluate(code, q, tests)
        if not rep["compile"]["ok"]:
            raise RuntimeError("derleme hatası: " + rep["compile"]["errors"])
        c = rep["complexity"]
        return (f"test {rep['passed']}/{rep['total']}, zaman {c['time']['measured']}, "
                f"yer {c['space']['measured']}")

    def pdf_check():
        from PySide6.QtWidgets import QApplication
        from ui.pdf_export import html_to_pdf, log_report_html
        app = QApplication.instance() or QApplication([])  # noqa: F841
        path = Path(tempfile.gettempdir()) / "sinav_self_test.pdf"
        html_to_pdf(log_report_html(["2026-01-01 10:00:00 | GONDERIM | sinav=#1 \"Test\" | "
                                     "ogrenci=test (Test) | ip=127.0.0.1"]), path)
        size = path.stat().st_size
        path.unlink()
        return f"{size} bayt"

    check("Uygulama klasörü", lambda: str(app_dir()))
    check("Veritabanı", db_check)
    check("C derleyicisi", compiler_check)
    check("Derleme + test + karmaşıklık", judge_check)
    check("PDF dışa aktarma", pdf_check)
    lines.append("SONUÇ: " + ("BAŞARILI" if ok else "SORUN VAR"))
    report = "\n".join(lines)
    log_dir().mkdir(parents=True, exist_ok=True)
    (log_dir() / "self_test.txt").write_text(report + "\n", encoding="utf-8")
    if sys.stdout:
        print(report)
    return 0 if ok else 1


def load_demo():
    from demo import seed_demo
    seed_demo.seed()
    return 0


def load_question_bank():
    from demo import seed_soru_bankasi
    seed_soru_bankasi.seed()
    return 0


# ---------------------------------------------------------------------------
# Rol seçim ekranı
# ---------------------------------------------------------------------------

def _chooser(on_choose):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

    win = QWidget()
    win.setObjectName("appChooser")
    win.setAttribute(Qt.WA_StyledBackground, True)   # temadaki açık arka plan uygulansın
    win.setWindowTitle("Sınav Sistemi")
    win.setMinimumSize(640, 560)

    from ui.branding import UNIVERSITY, logo_label
    logo = logo_label(110)
    uni = QLabel(UNIVERSITY)
    uni.setObjectName("chooserUni")
    uni.setAlignment(Qt.AlignCenter)
    title = QLabel("Sınav ve C Kod Değerlendirme Sistemi")
    title.setObjectName("pageTitle")
    title.setAlignment(Qt.AlignCenter)
    hint = QLabel("Bu bilgisayarda hangi uygulamayı açmak istiyorsun?")
    hint.setObjectName("countLabel")
    hint.setAlignment(Qt.AlignCenter)

    def card(heading, text, button_text, role):
        frame = QFrame()
        frame.setObjectName("card")
        h = QLabel(heading)
        h.setObjectName("sectionTitle")
        t = QLabel(text)
        t.setWordWrap(True)
        b = QPushButton(button_text)
        b.setProperty("variant", "primary")
        b.setCursor(Qt.PointingHandCursor)
        b.setObjectName(f"choose_{role}")
        b.clicked.connect(lambda: on_choose(role, win))
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)
        lay.addWidget(h)
        lay.addWidget(t, stretch=1)
        lay.addWidget(b)
        return frame

    cards = QHBoxLayout()
    cards.setSpacing(18)
    cards.addWidget(card("Eğitmen", "Sunucuyu başlatır; soru bankası, sınav, sonuçlar, raporlar "
                         "ve loglar bu bilgisayarda tutulur.", "Eğitmen olarak aç", "egitmen"))
    cards.addWidget(card("Öğrenci", "Eğitmen bilgisayarına yerel ağ üzerinden bağlanır, "
                         "sınavı çözer ve gönderir.", "Öğrenci olarak aç", "ogrenci"))

    root = QVBoxLayout(win)
    root.setContentsMargins(36, 32, 36, 32)
    root.setSpacing(14)
    root.addWidget(logo)
    root.addWidget(uni)
    root.addWidget(title)
    root.addWidget(hint)
    root.addLayout(cards, stretch=1)
    return win


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    _setup_logging()
    _install_excepthook()
    if "--self-test" in argv:
        return self_test()
    if "--demo-yukle" in argv:
        return load_demo()
    if "--soru-yukle" in argv:
        return load_question_bank()

    from PySide6.QtWidgets import QApplication
    from ui.theme import STYLESHEET
    app = QApplication(sys.argv[:1])
    app.setStyleSheet(STYLESHEET)
    from ui.branding import app_icon
    app.setWindowIcon(app_icon())   # tüm pencerelerin başlık çubuğu ve görev çubuğu simgesi
    holder = {}

    def launch(role, chooser=None):
        if role == "egitmen":
            import main_instructor
            holder["controller"] = main_instructor.start(app)
        else:
            import main_student
            holder["controller"] = main_student.start(app)
        if chooser is not None:
            chooser.close()

    if "--egitmen" in argv:
        launch("egitmen")
    elif "--ogrenci" in argv:
        launch("ogrenci")
    else:
        holder["chooser"] = _chooser(launch)
        holder["chooser"].show()
    logging.getLogger("sinav.app").info("Uygulama açıldı (%s)", "exe" if is_frozen() else "kaynak")
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
