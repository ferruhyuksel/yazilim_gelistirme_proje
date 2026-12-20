"""
db/test_birlestir.py
İki veritabanını birleştirme aracı (db/birlestir.py) testi.
Çalıştırma (proje kök klasöründen):  python -m db.test_birlestir
"""

import tempfile
from pathlib import Path

from db import birlestir
from db import database as d
from db import exams as ex
from db import question_bank as qb
from db import reports
from db import submissions as sub


def _assert(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("[OK]", msg)


def _make(path, students, extra_question, exam_title, answers):
    d.DB_PATH = path
    d.init_db()
    cat = qb.add_category("Ortak Kategori")
    q1 = qb.add_question(qb.TYPE_MULTIPLE_CHOICE, "Ortak soru?", category_id=cat,
                         options=["a", "b"], answer_key=1, default_points=10)
    q2 = qb.add_question(qb.TYPE_CLASSIC, extra_question, answer_key="x", default_points=10)
    ids = [d.create_user(u, "sifre_" + u, d.ROLE_STUDENT, u.title(), "3") for u in students]
    exam = ex.create_exam(exam_title, 30, [(q1, 10), (q2, 10)])
    ex.publish_exam(exam)
    for sid, (mc, text) in zip(ids, answers):
        sub.submit_exam(exam, sid, {q1: mc, q2: text})
    return exam


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        base, extra, out = tmp / "once.db", tmp / "sonra.db", tmp / "birlesik.db"
        _make(base, ["hacer", "talha", "ortak"], "Sadece eski soru?", "Vize",
              [(1, "x"), (0, "y"), (1, "x")])
        _make(extra, ["fevzi", "ortak"], "Sadece yeni soru?", "Vize",
              [(1, "y"), (0, "x")])
        # 'ortak' iki tarafta da var: EK'te farklı şifre kullan
        d.DB_PATH = extra
        d.change_password(d.authenticate("ortak", "sifre_ortak")["id"], "sifre_ortak", "baska_sifre")

        counts = birlestir.merge(base, extra, out)
        # ek veritabanı: egitmen + fevzi + ortak -> egitmen ve ortak eşleşir, fevzi eklenir
        _assert(counts["users"] == 1 and counts["users_matched"] == 2,
                f"Kullanıcılar adıyla eşleşti, yalnızca yeni olan eklendi ({counts})")
        _assert(counts["questions"] == 1 and counts["categories"] == 0,
                "Ortak soru ve kategori tekrar eklenmedi, yalnızca yeni soru eklendi")
        _assert(counts["exams"] == 1 and counts["submissions"] == 2 and counts["answers"] == 4,
                "Ek veritabanının sınavı, gönderimleri ve cevapları eklendi")

        d.DB_PATH = out
        for user, password in (("hacer", "sifre_hacer"), ("talha", "sifre_talha"),
                               ("fevzi", "sifre_fevzi"), ("ortak", "sifre_ortak")):
            _assert(d.authenticate(user, password) is not None, f"{user} kendi şifresiyle giriş yapabiliyor")
        _assert(d.authenticate("ortak", "baska_sifre") is None,
                "İki tarafta da olan kullanıcıda esas veritabanının şifresi geçerli")
        titles = sorted(e["title"] for e in ex.list_exams())
        _assert(titles == ["Vize", "Vize" + birlestir.SUFFIX], f"Aynı adlı sınav ayırt edildi: {titles}")
        texts = {q["text"] for q in qb.list_questions()}
        _assert({"Ortak soru?", "Sadece eski soru?", "Sadece yeni soru?"} == texts, "Sorular birleşti")
        new_exam = next(e for e in ex.list_exams() if e["title"].endswith(birlestir.SUFFIX))
        rows = {r["username"]: r["total_score"] for r in sub.list_submissions(new_exam["id"])}
        # fevzi: çoktan seçmeli doğru + klasik yanlış = 10; ortak: tersi = 10
        _assert(rows == {"fevzi": 10.0, "ortak": 10.0},
                f"Eklenen gönderimler doğru öğrenciye ve puanla bağlandı: {rows}")
        rep = reports.exam_report(new_exam["id"])
        _assert(rep["overall"]["student_count"] == 2, "Eklenen sınavın raporu oluşturuldu")
        _assert(base.stat().st_size > 0 and extra.stat().st_size > 0, "Girdi dosyaları yerinde duruyor")
        try:
            birlestir.merge(base, extra, base)
            raise AssertionError("Girdi dosyasının üstüne yazılmamalıydı")
        except ValueError:
            _assert(True, "Çıktı olarak girdi dosyası verilince reddedildi")
    print("\nBirleştirme testleri geçti.")


if __name__ == "__main__":
    main()
