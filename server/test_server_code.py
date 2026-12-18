"""
server/test_server_code.py
Uçtan uca canlı çoklu öğrenci testi:
  - Eğitmen sunucusu (ExamServer) + geçici SQLite veritabanı + log klasörü
  - Karma sınav: 1 çoktan seçmeli + 1 klasik + 1 C kodlama sorusu (örnek + gizli testler)
  - 2 farklı sınıftan (3A, 3B) 3 öğrenci aynı anda bağlanır:
      * Öğrenci 1 (3A): önce hatalı kodla run_code -> derleme hatası; sonra O(n)/O(1) kodla
        run_code -> tüm testler geçer (gizli test içeriği sızmaz) -> sınavı gönderir.
      * Öğrenci 2 (3A): O(n²) zamanlı doğru çalışan kod gönderir -> karmaşıklık puanı düşer.
      * Öğrenci 3 (3B): kısmi doğru kod gönderir -> kısmi test puanı alır.
  - Arka plan değerlendirme (GradingWorker), sınıf bazlı raporlama (db/reports.py), HTML/CSV
    çıktıları ve submissions.log kayıtları doğrulanır.

Çalıştırma (proje kökünden):
    python -m server.test_server_code
"""

import json
import tempfile
from pathlib import Path

from client.network_auth_service import NetworkAuthService
from client.network_client import NetworkClient
from client.network_exam_service import NetworkExamService
from db import database as d
from db import exams as ex
from db import question_bank as qb
from db import reports
from db import submissions as sub
from judge import complexity as cx
from judge import compiler
from server.server import ExamServer


def _assert(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print(f"[OK] {msg}")


CODE_BROKEN = "int main(void) { printf(\"eksik ;\") return 0; }\n"

CODE_LINEAR = r"""
#include <stdio.h>
int main(void) {
    int n;
    if (scanf("%d", &n) != 1) return 0;
    long long sum = 0;
    for (int i = 0; i < n; i++) {
        long long x;
        scanf("%lld", &x);
        sum += x;
    }
    printf("%lld\n", sum);
    return 0;
}
"""

CODE_QUADRATIC = r"""
#include <stdio.h>
int main(void) {
    int n;
    if (scanf("%d", &n) != 1) return 0;
    long long sum = 0;
    for (int i = 0; i < n; i++) {
        long long x;
        scanf("%lld", &x);
        sum += x;
    }
    volatile long long work = 0;
    for (int i = 0; i < n; i++)
        for (int j = 0; j < n; j++)
            work += (i + j);
    printf("%lld\n", sum);
    return 0;
}
"""

# Yalnızca 1. testi geçen (sabit 6 yazan) hatalı çözüm
CODE_PARTIAL = r"""
#include <stdio.h>
int main(void) {
    printf("6\n");
    return 0;
}
"""


def _connect_student(port, username, full_name, class_name):
    client = NetworkClient()
    client.connect("127.0.0.1", port)
    auth = NetworkAuthService(client)
    auth.register_student(username, "sifre123", full_name, class_name)
    auth.login(username, "sifre123")
    return client, NetworkExamService(client)


def main():
    info = compiler.find_compiler(refresh=True)
    _assert(info is not None, f"C derleyicisi hazır: {info.name if info else 'YOK'}")

    orig_db = d.DB_PATH
    with tempfile.TemporaryDirectory() as tmp:
        d.DB_PATH = Path(tmp) / "test_code.db"
        log_dir = Path(tmp) / "logs"
        d.init_db()
        try:
            # 1. Sorular ve karma sınav oluştur
            q_mc = qb.add_question(
                qb.TYPE_MULTIPLE_CHOICE,
                "C dilinde dinamik bellek ayırma fonksiyonu hangisidir?",
                options=["malloc", "printf", "scanf", "strlen"],
                answer_key=0, default_points=20,
            )
            q_cl = qb.add_question(
                qb.TYPE_CLASSIC,
                "İkili aramanın zaman karmaşıklığı nedir?",
                answer_key="O(log n)", default_points=20,
            )
            q_code = qb.add_question(
                qb.TYPE_CODE,
                "İlk satırda N, ikinci satırda N tam sayı veriliyor. Toplamlarını yazdır.",
                answer_key="/* GIZLI_REFERANS_COZUM */",
                default_points=60,
                code_spec={
                    "tests": [
                        {"input": "3\n1 2 3\n", "expected_output": "6\n", "is_sample": 1},
                        {"input": "4\n10 20 30 40\n", "expected_output": "100\n", "is_sample": 0},
                        {"input": "2\n-5 15\n", "expected_output": "10\n", "is_sample": 0},
                    ],
                    "expected_time": "O(n)",
                    "expected_space": "O(1)",
                    "size_kind": cx.KIND_ARRAY,
                    "w_correct": 60, "w_time": 20, "w_space": 20,
                    "starter_code": "#include <stdio.h>\nint main() { return 0; }\n",
                },
            )
            exam_id = ex.create_exam(
                "Final Canlı Test Sınavı", 30,
                [(q_mc, 20), (q_cl, 20), (q_code, 60)],
            )
            ex.publish_exam(exam_id)
            _assert(True, f"Karma sınav oluşturuldu ve yayınlandı (exam_id={exam_id})")

            server = ExamServer(host="127.0.0.1", port=0, log_dir=log_dir)
            server.start()
            clients = []
            try:
                c1, es1 = _connect_student(server.port, "ali", "Ali Yılmaz", "3A")
                c2, es2 = _connect_student(server.port, "ayse", "Ayşe Demir", "3A")
                c3, es3 = _connect_student(server.port, "mehmet", "Mehmet Kaya", "3B")
                clients = [c1, c2, c3]
                _assert(len(server.get_clients()) == 3, "3 öğrenci aynı anda sunucuya bağlandı")

                # Güvenlik: öğrenci paketinde gizli test veya referans çözüm sızmamalı
                pkg = es1.get_exam(exam_id)
                raw = json.dumps(pkg, ensure_ascii=False)
                _assert("GIZLI_REFERANS_COZUM" not in raw, "Referans çözüm öğrenciye sızmadı")
                _assert("10 20 30 40" not in raw, "Gizli test girdisi öğrenciye sızmadı")
                _assert("expected_time" not in raw, "Beklenen karmaşıklık öğrenciye sızmadı")

                # Gerçek zamanlı derleme: hatalı kod -> derleme hatası
                r_err = es1.run_code(exam_id, q_code, CODE_BROKEN)
                _assert(not r_err["compile"]["ok"] and r_err["compile"]["errors"],
                        "Gerçek zamanlı derleme hatası öğrenciye iletildi")

                # Gerçek zamanlı derleme + test: doğru kod -> 3/3 geçer, gizli test içeriği gizli
                r_ok = es1.run_code(exam_id, q_code, CODE_LINEAR)
                _assert(r_ok["compile"]["ok"] and r_ok["passed"] == 3 and r_ok["total"] == 3,
                        f"Gerçek zamanlı derleme + test: {r_ok['passed']}/{r_ok['total']} geçti")
                hidden_tests = [t for t in r_ok["tests"] if not t["sample"]]
                _assert(len(hidden_tests) == 2 and "input" not in hidden_tests[0],
                        "Gizli testlerin girdisi/çıktısı run_code yanıtında gizli")

                # Öğrenci karmaşıklık alanı gönderemez (yalnızca kod metni kabul edilir)
                rejected = False
                try:
                    es1.submit_exam(exam_id, {q_code: {"code": CODE_LINEAR, "time_claim": "O(1)"}})
                except Exception:
                    rejected = True
                _assert(rejected, "Öğrencinin karmaşıklık değeri göndermesi reddedildi")

                # 3 öğrencinin sınav gönderimi
                es1.submit_exam(exam_id, {
                    q_mc: 0, q_cl: "o(log n)", q_code: CODE_LINEAR,
                })
                es2.submit_exam(exam_id, {
                    q_mc: 0, q_cl: "O(log n)", q_code: CODE_QUADRATIC,
                })
                es3.submit_exam(exam_id, {
                    q_mc: 1, q_cl: "yanlış cevap", q_code: CODE_PARTIAL,
                })
                _assert(True, "3 öğrenci sınavı gönderdi")

                # Arka plan değerlendirmesinin bitmesini bekle
                idle = server.grader.wait_idle(timeout=90.0)
                _assert(idle, "Arka plan kod değerlendirme kuyruğu tamamlandı")

                subs = {s["username"]: s for s in sub.list_submissions(exam_id)}
                s1, s2, s3 = subs["ali"], subs["ayse"], subs["mehmet"]
                print(f"    Ali (3A, O(n)/O(1)):      {s1['total_score']:g} / {s1['max_score']:g}")
                print(f"    Ayşe (3A, O(n²)/O(1)):    {s2['total_score']:g} / {s2['max_score']:g}")
                print(f"    Mehmet (3B, 1/3 test):    {s3['total_score']:g} / {s3['max_score']:g}")

                _assert(s1["total_score"] == 100.0, f"Ali tam puan aldı ({s1['total_score']})")
                _assert(s2["total_score"] < s1["total_score"] and s2["total_score"] >= 80.0,
                        f"Ayşe yavaş algoritma nedeniyle daha düşük puan aldı ({s2['total_score']})")
                _assert(0 < s3["total_score"] < 40.0,
                        f"Mehmet kısmi test puanı aldı ({s3['total_score']})")

                # Sınıf bazlı raporlama + HTML + CSV
                rep = reports.exam_report(exam_id)
                classes = {c["name"]: c for c in rep["classes"]}
                _assert(set(classes.keys()) == {"3A", "3B"},
                        f"Sınıf bazlı rapor oluşturuldu: {list(classes.keys())}")
                _assert(classes["3A"]["student_count"] == 2 and classes["3B"]["student_count"] == 1,
                        "Sınıf öğrenci sayıları doğru")
                html_out = reports.exam_report_html(exam_id, include_details=True)
                csv_out = reports.exam_report_csv(exam_id)
                _assert("Final Canlı Test Sınavı" in html_out and "Karmaşıklık analizi" in html_out,
                        f"HTML raporu üretildi ({len(html_out)} bayt)")
                _assert("Ali Yılmaz" in csv_out and "3A" in csv_out and "3B" in csv_out,
                        f"CSV raporu üretildi ({len(csv_out.splitlines())} satır)")

                # Log dosyası doğrulama
                log_text = (log_dir / "submissions.log").read_text(encoding="utf-8")
                for tag in ("KOD_DENEME", "GONDERIM", "KOD_PUANLANDI"):
                    _assert(tag in log_text, f"submissions.log içinde {tag} kaydı var")
            finally:
                for c in clients:
                    c.close()
                server.stop()
        finally:
            d.DB_PATH = orig_db

    print("\nTüm canlı kodlama & çoklu öğrenci testleri geçti!")


if __name__ == "__main__":
    main()
