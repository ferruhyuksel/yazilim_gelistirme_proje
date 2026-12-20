"""
server/test_isterler.py
Ödev dokümanındaki (2026-2027 Güz, Yazılım Geliştirme I) Vize ve Final isterlerini uçtan uca
sınayan kabul testi. Her satır hangi isteri doğruladığını yazar.

Senaryo: eğitmen soru bankası ve sınav hazırlar, sunucu tüm ağ arayüzlerinde (0.0.0.0) dinler,
4 öğrenci iki sınıftan (3A, 3B) aynı anda bağlanır, sınavı çözer (çoktan seçmeli + klasik +
C kodu), cevaplar toplanır, otomatik puanlanır, karmaşıklık ölçülür, raporlar ve loglar
(PDF dahil) üretilir.

Çalıştırma (proje kök klasöründen):  python -m server.test_isterler
"""

import json
import os
import sqlite3
import tempfile
import threading
from datetime import datetime, timedelta
from pathlib import Path

from client.network_auth_service import NetworkAuthService
from client.network_client import NetworkClient
from client.network_exam_service import NetworkExamService, ServiceError
from common.net_utils import get_local_ip
from db import database as d
from db import exams as ex
from db import question_bank as qb
from db import reports
from db import submissions as sub
from judge import compiler
from server.server import ExamServer
from ui.auth_service import AuthError

ROOT = Path(__file__).resolve().parent.parent
SOLUTIONS = ROOT / "demo" / "cozumler"
_count = {"ok": 0}


def ister(code, cond, msg):
    if not cond:
        raise AssertionError(f"[{code}] {msg}")
    _count["ok"] += 1
    print(f"[OK] {code:<9} {msg}")


def read_solution(name):
    return (SOLUTIONS / name).read_text(encoding="utf-8")


def connect_student(host, port, username, full_name, class_name):
    client = NetworkClient()
    client.connect(host, port)
    auth = NetworkAuthService(client)
    auth.register_student(username, "sifre123", full_name, class_name)
    user = auth.login(username, "sifre123")
    return client, auth, NetworkExamService(client), user


CODE_TESTS = [
    {"input": "5\n3 9 1 7 4\n", "expected_output": "8\n", "is_sample": True},
    {"input": "4\n-5 -1 -9 -2\n", "expected_output": "8\n", "is_sample": True},
    {"input": "1\n42\n", "expected_output": "0\n", "is_sample": False},
    {"input": "6\n100 100 100 100 100 100\n", "expected_output": "0\n", "is_sample": False},
    {"input": "6\n-1000 500 250 -200 1500 0\n", "expected_output": "2500\n", "is_sample": False},
]


def main():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    ister("Ön koşul", compiler.find_compiler(refresh=True) is not None, "C derleyicisi hazır")

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        d.DB_PATH = tmp / "isterler.db"
        log_dir = tmp / "logs"
        d.init_db()

        # ---------------- Vize 1: giriş, kimlik doğrulama, rol, veritabanı ----------------
        instructor = d.authenticate(d.DEFAULT_INSTRUCTOR_USERNAME, d.DEFAULT_INSTRUCTOR_PASSWORD)
        ister("Vize-1", instructor and instructor["role"] == d.ROLE_INSTRUCTOR,
              "Varsayılan eğitmen hesabıyla giriş, rol: eğitmen")
        ister("Vize-1", d.authenticate("egitmen", "yanlis") is None, "Yanlış şifre reddedildi")
        raw = sqlite3.connect(d.DB_PATH).execute(
            "SELECT password_hash FROM users WHERE username='egitmen'").fetchone()[0]
        ister("Vize-1", b"egitmen123" not in bytes(raw), "Şifre veritabanında bcrypt ile hash'li")

        # ---------------- Vize 3: soru bankası (ekle, düzenle, sil, kategori) ----------------
        cat_algo = qb.add_category("Algoritma Analizi")
        cat_c = qb.add_category("C Programlama")
        q_tmp = qb.add_question(qb.TYPE_CLASSIC, "Geçici soru", category_id=cat_algo,
                                answer_key="x", default_points=5)
        qb.update_question(q_tmp, qb.TYPE_CLASSIC, "Düzenlenmiş soru", category_id=cat_c,
                           answer_key="y", default_points=7)
        edited = qb.get_question(q_tmp)
        ister("Vize-3", edited["text"] == "Düzenlenmiş soru" and edited["category_id"] == cat_c,
              "Soru düzenlendi ve kategorisi değiştirildi")
        qb.delete_question(q_tmp)
        ister("Vize-3", qb.get_question(q_tmp) is None, "Soru silindi")
        q_mc = qb.add_question(qb.TYPE_MULTIPLE_CHOICE, "İkili aramanın zaman karmaşıklığı?",
                               category_id=cat_algo, options=["O(n)", "O(log n)", "O(n²)", "O(1)"],
                               answer_key=1, default_points=20)
        q_cl = qb.add_question(qb.TYPE_CLASSIC, "Merge sort'un zaman karmaşıklığı nedir?",
                               category_id=cat_algo, answer_key="O(n log n)", default_points=20)
        ister("Vize-3", len(qb.list_questions(category_id=cat_algo)) == 2,
              "Kategoriye göre listeleme (çoktan seçmeli + klasik)")

        # ---------------- Final 1: C kodlama sorusu + test senaryoları + karmaşıklık ----------------
        q_code = qb.add_question(
            qb.TYPE_CODE, "N ve N tam sayı verilir. En büyük |a[i]-a[j]| farkını yazdır.",
            category_id=cat_c, answer_key=read_solution("2_optimal_on_o1.c"), default_points=60,
            code_spec={"tests": CODE_TESTS, "expected_time": "O(n)", "expected_space": "O(1)",
                       "size_kind": "array", "w_correct": 60, "w_time": 25, "w_space": 15,
                       "starter_code": "#include <stdio.h>\nint main(void) {\n    return 0;\n}\n"})
        stored = qb.get_question(q_code)
        ister("Final-1", len(qb.get_tests(q_code)) == 5 and len(qb.get_tests(q_code, True)) == 2,
              "Kodlama sorusu 5 test senaryosuyla (2 örnek, 3 gizli) bankaya eklendi")
        ister("Final-1", stored["expected_time"] == "O(n)" and stored["expected_space"] == "O(1)",
              "Eğitmen beklenen zaman/yer karmaşıklığını tanımladı")
        ister("Hedef-7", (stored["w_correct"], stored["w_time"], stored["w_space"]) == (60, 25, 15),
              "Puan ağırlıkları eğitmen tarafından ayarlandı (60/25/15)")

        # ---------------- Vize 4: sınav oluşturma, süre, dağıtım ----------------
        exam_id = ex.create_exam("Programlama Lab Sınavı", 30, [(q_mc, 20), (q_cl, 20), (q_code, 60)],
                                 created_by=instructor["id"])
        ister("Hedef-8", ex.get_exam(exam_id)["question_count"] == 3,
              "Sınav soru bankasındaki sorulardan oluşturuldu (yeniden kullanım)")
        ister("Eğitmen", ex.get_exam(exam_id)["duration_minutes"] == 30, "Eğitmen sınav süresini belirledi (30 dk)")
        ex.publish_exam(exam_id)

        # ---------------- Vize 2: yerel ağ sunucusu ----------------
        server = ExamServer(host="0.0.0.0", port=0, log_dir=log_dir)
        server.start()
        lan_ip = get_local_ip()
        try:
            probe = NetworkClient()
            probe.connect(lan_ip, server.port)
            probe.close()
            ister("Vize-2", True, f"Sunucu tüm arayüzlerde dinliyor, LAN IP'den bağlanıldı ({lan_ip}:{server.port})")

            # 4 öğrenci, 2 sınıf, aynı anda bağlanır
            specs = [("ali", "Ali Yılmaz", "3A", "2_optimal_on_o1.c", 1, "O(n log n)"),
                     ("ayse", "Ayşe Demir", "3A", "3_dizi_on_on.c", 1, "n log n, merge sort"),
                     ("mehmet", "Mehmet Kaya", "3B", "4_kabakuvvet_on2.c", 1, "o(n log n)"),
                     ("zeynep", "Zeynep Ak", "3B", "5_kismi_hatali.c", 0, "")]
            students = [connect_student(lan_ip, server.port, s[0], s[1], s[2]) for s in specs]
            ister("Vize-1", all(u["role"] == d.ROLE_STUDENT for *_, u in students),
                  "Öğrenciler ağdan kayıt olup giriş yaptı, rolleri sunucuda 'öğrenci' sabitlendi")
            try:
                NetworkAuthService(students[0][0]).login("ali", "yanlis1")
                raise AssertionError("yanlış şifre kabul edildi")
            except AuthError:
                ister("Vize-1", True, "Ağdan yanlış şifreli giriş reddedildi")
            ister("Vize-2", len(server.get_clients()) >= 4, "4 öğrenci bilgisayarı sunucuya aynı anda bağlı")

            # Eş zamanlı dağıtım: 4 öğrenci aynı anda sınav listesini ve paketini alır
            seen, errors = {}, []

            def fetch(i, es):
                try:
                    seen[i] = es.get_exam(es.list_exams()[0]["id"])
                except Exception as e:  # noqa: BLE001
                    errors.append(e)
            threads = [threading.Thread(target=fetch, args=(i, s[2])) for i, s in enumerate(students)]
            [t.start() for t in threads]
            [t.join() for t in threads]
            ister("Vize-4", not errors and len(seen) == 4, "Sınav 4 öğrenciye eş zamanlı dağıtıldı")
            pkg = seen[0]
            raw_pkg = json.dumps(pkg, ensure_ascii=False)
            ister("Vize-5", "answer_key" not in raw_pkg and "-1000 500" not in raw_pkg
                  and "expected_time" not in raw_pkg,
                  "Öğrenci paketinde cevap anahtarı, gizli test ve beklenen karmaşıklık yok")
            ister("Vize-5", 0 < pkg["remaining_seconds"] <= 30 * 60, f"Kalan süre öğrenciye iletildi ({pkg['remaining_seconds']} sn)")
            types = {q["type"] for q in pkg["questions"]}
            ister("Hedef-1", types == {"multiple_choice", "classic", "code"},
                  "Çoktan seçmeli, klasik ve C kodlama soruları aynı sınavda/ekranda")
            code_q = next(q for q in pkg["questions"] if q["type"] == "code")
            ister("Final-1", code_q["starter_code"].startswith("#include") and len(code_q["sample_tests"]) == 2,
                  "Öğrenci kod editörüne başlangıç kodu ve 2 örnek test geldi")

            # ---------------- Final 2-3: gerçek zamanlı derleme ve test ----------------
            es_ali = students[0][2]
            r_err = es_ali.run_code(exam_id, q_code, read_solution("1_derleme_hatasi.c"))
            ister("Final-2", not r_err["compile"]["ok"] and "error" in r_err["compile"]["errors"].lower(),
                  "Derleme hatası öğrenci ekranına iletildi")
            line_info = r_err["compile"]["errors"].splitlines()[0]
            ister("Final-2", "kod.c:" in line_info, f"Hata satır numarasıyla gösterildi ({line_info[:60]})")
            r_ok = es_ali.run_code(exam_id, q_code, read_solution("2_optimal_on_o1.c"))
            hidden = [t for t in r_ok["tests"] if not t["sample"]]
            ister("Final-3", r_ok["passed"] == 5 and r_ok["total"] == 5, "Kod test senaryolarında çalıştı: 5/5 geçti")
            ister("Final-3", all("input" not in t and "expected" not in t for t in hidden)
                  and all("input" in t for t in r_ok["tests"] if t["sample"]),
                  "Örnek testlerin girdi/çıktısı gösterildi, gizli testlerde yalnızca geçti/kaldı")
            ister("Hedef-3", "complexity" not in json.dumps(r_ok),
                  "Karmaşıklık öğrenciye gösterilmiyor / öğrenci tarafından girilmiyor")

            # ---------------- Vize 5-6: cevap gönderme, toplama ----------------
            answers_by_student = {}
            for (client, auth, es, user), (_, _, _, sol, mc, classic) in zip(students, specs):
                answers = {q_mc: mc, q_cl: classic or None, q_code: read_solution(sol)}
                es.submit_exam(exam_id, answers)
                answers_by_student[user["username"]] = answers
            ister("Vize-6", len(sub.list_submissions(exam_id)) == 4, "4 öğrencinin cevapları eğitmende toplandı")
            try:
                students[0][2].submit_exam(exam_id, {q_mc: 0})
                raise AssertionError("ikinci gönderim kabul edildi")
            except ServiceError:
                ister("Vize-6", True, "Aynı öğrencinin ikinci gönderimi reddedildi")

            # ---------------- Hedef 10: süre sonrası gönderim engeli ----------------
            late_exam = ex.create_exam("Süresi dolmuş", 1, [(q_mc, 10)])
            ex.publish_exam(late_exam)
            past = (datetime.now() - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S")
            conn = sqlite3.connect(d.DB_PATH)
            conn.execute("UPDATE exams SET start_time = ? WHERE id = ?", (past, late_exam))
            conn.commit()
            conn.close()
            try:
                students[1][2].submit_exam(late_exam, {q_mc: 1})
                raise AssertionError("süre sonrası gönderim kabul edildi")
            except ServiceError as e:
                ister("Hedef-10", True, f"Süre dolduktan sonra gönderim reddedildi ({e})")

            # Kod cevapları arka planda değerlendirilir
            ister("Final-4", server.grader.wait_idle(600), "Kod cevapları arka planda değerlendirildi")
        finally:
            server.stop()

        # ---------------- Vize 7 + Final 4-6: otomatik puanlama ----------------
        subs = {s["username"]: s for s in sub.list_submissions(exam_id)}
        detail = {u: {a["question_id"]: a for a in sub.get_submission_answers(s["id"])}
                  for u, s in subs.items()}
        ister("Vize-7", all(detail[u][q_mc]["score"] == 20 for u in ("ali", "ayse", "mehmet"))
              and detail["zeynep"][q_mc]["score"] == 0, "Çoktan seçmeli cevap anahtarıyla anında puanlandı")
        ister("Vize-7", detail["ali"][q_cl]["score"] == 20 and detail["mehmet"][q_cl]["score"] == 20,
              "Klasik soru beklenen cevapla aynıysa otomatik tam puan aldı (büyük/küçük harf önemsiz)")
        ister("Vize-7", not detail["ayse"][q_cl]["graded"], "Farklı klasik cevap eğitmenin elle puanlamasına düştü")
        sub.grade_answer(detail["ayse"][q_cl]["answer_id"], 15)
        ister("Vize-7", sub.get_submission(subs["ayse"]["id"])["pending_count"] == 0,
              "Eğitmen klasik cevabı elle puanladı (15/20)")

        code = {u: detail[u][q_code] for u in detail}
        expect = {"ali": ("O(n)", "O(1)", 60.0), "ayse": ("O(n)", "O(n)", 51.0),
                  "mehmet": ("O(n²)", "O(n)", 36.0)}
        for u, (t, s, pts) in expect.items():
            a = code[u]
            ister("Final-5/6", (a["time_class"], a["space_class"]) == (t, s),
                  f"{u}: ölçülen zaman {a['time_class']}, yer {a['space_class']} (demo rehberindeki değerlerle aynı)")
            ister("Hedef-6/7", a["score"] == pts and a["tests_passed"] == 5,
                  f"{u}: 5/5 test, karmaşıklık uygunluğuyla puan {a['score']:g}/60")
        ister("Final-4", code["zeynep"]["tests_passed"] == 1 and code["zeynep"]["score"] == 12.0,
              "Kısmi doğru kod geçen test oranına göre puanlandı (1/5 -> 12/60)")
        ister("Problem", code["ali"]["score"] > code["ayse"]["score"] > code["mehmet"]["score"],
              "Aynı testleri geçen O(n) ve O(n²) çözümler farklı puanlandı")

        # ---------------- Vize 8 + Final 7-8: sonuç ve raporlar ----------------
        totals = {u: sub.get_submission(s["id"])["total_score"] for u, s in subs.items()}
        ister("Vize-8", totals == {"ali": 100.0, "ayse": 86.0, "mehmet": 76.0, "zeynep": 12.0},
              f"Öğrenci bazında toplam puanlar listelendi {totals}")
        rep = reports.exam_report(exam_id)
        classes = {c["name"]: c for c in rep["classes"]}
        ister("Final-8", set(classes) == {"3A", "3B"} and classes["3A"]["student_count"] == 2,
              "Sınıf bazlı rapor: 3A ve 3B gruplandı")
        ister("Hedef-11", abs(rep["overall"]["avg_score"] - 68.5) < 0.01
              and abs(classes["3A"]["avg_score"] - 93.0) < 0.01,
              f"Sınıf ortalamaları hesaplandı (genel {rep['overall']['avg_score']:.1f}, 3A {classes['3A']['avg_score']:.1f})")
        row = {r["username"]: r for r in rep["students"]}
        ister("Hedef-11", row["ali"]["correct_count"] == 3 and row["zeynep"]["correct_count"] == 0,
              "Öğrenci bazında doğru soru sayısı raporlandı")
        ister("Hedef-11", all(row[u]["exec_ms"] is not None and row[u]["peak_kb"] for u in row),
              "Öğrenci bazında çalışma süresi ve bellek raporlandı")
        ister("Final-8", classes["3B"]["time_classes"].get("O(n²)") == 1,
              "Sınıf düzeyinde karmaşıklık dağılımı raporlandı")
        one = reports.answer_report_html(code["mehmet"])
        ister("Final-7", all(k in one for k in ("O(n²)", "Test")) and "derle" in one.lower(),
              "Derleme, test ve karmaşıklık sonuçları tek raporda")
        html_all = reports.exam_report_html(exam_id)
        csv_all = reports.exam_report_csv(exam_id)
        ister("Eğitmen", "Mehmet Kaya" in html_all and len(csv_all.strip().splitlines()) == 5,
              "Karşılaştırmalı HTML ve CSV raporu üretildi")

        # ---------------- Hedef 12: loglar, görüntüleme, PDF ----------------
        log_text = (log_dir / "submissions.log").read_text(encoding="utf-8")
        ister("Hedef-12", log_text.count("| GONDERIM |") == 4 and "REDDEDILDI" in log_text,
              "Gönderim tarih/saatleri log dosyasına yazıldı (4 kabul + redler)")
        ister("Hedef-12", "KOD_PUANLANDI" in log_text and "KOD_DENEME" in log_text,
              "Kod deneme ve puanlama kayıtları logda")

        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])  # noqa: F841
        from ui.log_view import LogView
        from ui.pdf_export import html_to_pdf
        view = LogView(log_dir)
        ister("Hedef-12", "GONDERIM" in view.text.toPlainText(), "Loglar eğitmen arayüzünde görüntülendi")
        pdf_path = tmp / "loglar.pdf"
        count = view.export_pdf(pdf_path)
        head = pdf_path.read_bytes()[:5]
        ister("Yeni", head == b"%PDF-" and count == len(log_text.strip().splitlines()),
              f"Loglar PDF olarak dışa aktarıldı ({count} kayıt, {pdf_path.stat().st_size} bayt)")
        report_pdf = tmp / "rapor.pdf"
        html_to_pdf(html_all, report_pdf, landscape=False)
        ister("Yeni", report_pdf.read_bytes()[:5] == b"%PDF-", "Sınav raporu PDF olarak dışa aktarıldı")

    print(f"\nTüm isterler doğrulandı ({_count['ok']} kontrol).")


if __name__ == "__main__":
    main()
