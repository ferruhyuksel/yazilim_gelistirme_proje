"""
db/submissions.py
Öğrenci cevaplarının kabulü, puanlama ve eğitmenin elle puanlaması.

Puanlama kuralı:
  çoktan seçmeli : gönderim anında otomatik (şık sırası, cevap anahtarıyla karşılaştırılır)
  klasik         : cevap beklenen cevapla BİREBİR aynıysa (büyük/küçük harf ve fazla boşluk
                   farkı yok sayılır) gönderim anında otomatik TAM PUAN verilir. Dolu ama
                   farklı cevap 0 puanla ve graded = 0 ("bekliyor") kaydedilir, eğitmen
                   grade_answer ile elle puanlar. Boş cevap 0 ve graded = 1'dir.
                   Otomatik verilen puan da eğitmen tarafından değiştirilebilir.
                   (Otomatik puanlanan satırda graded_at boştur, elle puanlananda doludur.)
Toplam puan (submissions.total_score) her puanlamada yeniden hesaplanır.

Gönderim kuralları (hepsi sunucu tarafında, istemciye güvenilmez):
  - Sınav 'published' olmalı ve bitiş zamanı + SUBMIT_GRACE_SECONDS geçmemiş olmalı.
    (Tolerans, son saniyedeki otomatik gönderimin ağ gecikmesiyle kaybolmasını önler.
     Eğitmen sınavı elle sonlandırdıysa tolerans yoktur, sınav 'closed' olur.)
  - Her öğrenci bir sınava yalnızca bir kez cevap gönderebilir.
  - Cevaplar sınavın sorularına ait ve türüne uygun olmalıdır.
  - Öğrenciye puan DÖNMEZ.

Cevap biçimi (answers sözlüğü, anahtar soru id'si):
  çoktan seçmeli : şık sırası (0, 1, 2...) ya da None (boş)
  klasik         : metin ya da None (boş)

Tüm doğrulama hataları, kullanıcıya gösterilebilir mesajlı ValueError olarak fırlatılır.
"""

import json
import math
import sqlite3
from datetime import datetime, timedelta

from common.complexity_labels import normalize_label
from db.database import get_connection
from db.exams import SUBMIT_GRACE_SECONDS, _TIME_FMT
from db.question_bank import TYPE_CLASSIC, TYPE_CODE, TYPE_MULTIPLE_CHOICE

MAX_ANSWER_LENGTH = 5000
MAX_CODE_LENGTH = 20000


# --------------------------------------------------------------------------
# Otomatik puanlama (yalnızca çoktan seçmeli) ve ipucu
# --------------------------------------------------------------------------

def is_correct(question, given):
    """Çoktan seçmeli sorunun şıkkı doğru mu? Klasik sorular için her zaman False
    (onlar için matches_expected kullanılır, geri kalanı eğitmen puanlar)."""
    if given is None or question["type"] != TYPE_MULTIPLE_CHOICE:
        return False
    return given == int(question["answer_key"])


def normalize_text(text):
    """Karşılaştırma için: fazla boşlukları sil, Türkçe büyük/küçük harf farkını yok say."""
    text = " ".join(str(text).split())
    return text.replace("İ", "i").replace("I", "ı").lower()


def matches_expected(question, given):
    """Klasik cevap beklenen cevapla birebir aynı mı (büyük/küçük harf ve boşluk önemsiz)?
    Aynıysa gönderim anında otomatik tam puan verilir."""
    if given is None or question["type"] != TYPE_CLASSIC:
        return False
    return normalize_text(given) == normalize_text(question["answer_key"])


# --------------------------------------------------------------------------
# Cevap doğrulama
# --------------------------------------------------------------------------

def _validate_code_answer(value):
    """Kod cevabı: metin ya da {code, time_claim, space_claim} sözlüğü. Boş kod None olur."""
    claims = {"time_claim": None, "space_claim": None}
    if isinstance(value, dict):
        code = value.get("code")
        for key in claims:
            raw = value.get(key)
            if raw in (None, "", "-"):
                continue
            label = normalize_label(raw)
            if label is None:
                raise ValueError("Geçersiz cevap verisi.")
            claims[key] = label
    else:
        code = value
    if code is None:
        return None
    if not isinstance(code, str):
        raise ValueError("Geçersiz cevap verisi.")
    if not code.strip():
        return None
    if len(code) > MAX_CODE_LENGTH:
        raise ValueError(f"Kod en fazla {MAX_CODE_LENGTH} karakter olabilir.")
    return {"code": code, **claims}


def _validate_answer(question, value):
    """Cevabı doğrular, temizlenmiş halini döner (boş cevap None olur)."""
    if question["type"] == TYPE_CODE:
        return _validate_code_answer(value)
    if value is None:
        return None
    if question["type"] == TYPE_MULTIPLE_CHOICE:
        options = json.loads(question["options"])
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < len(options):
            raise ValueError("Geçersiz cevap verisi.")
        return value
    if not isinstance(value, str):
        raise ValueError("Geçersiz cevap verisi.")
    value = value.strip()
    if not value:
        return None
    if len(value) > MAX_ANSWER_LENGTH:
        raise ValueError(f"Bir cevap en fazla {MAX_ANSWER_LENGTH} karakter olabilir.")
    return value


# --------------------------------------------------------------------------
# Gönderim
# --------------------------------------------------------------------------

def submit_exam(exam_id, student_id, answers, now=None):
    """Cevapları kabul eder, otomatik puanlanabilenleri puanlar ve kaydeder.
    Dönen sözlük: submission_id, submitted_at, late (tolerans içinde gelen), total_score,
    max_score, exam_title, correct_count (otomatik doğru sayılanlar), pending_count (elle
    puanlanmayı bekleyen klasik cevap sayısı). Sunucu bunların yalnızca submitted_at kısmını öğrenciye iletir."""
    if not isinstance(answers, dict):
        raise ValueError("Geçersiz cevap verisi.")
    now = now or datetime.now()

    conn = get_connection()
    try:
        exam = conn.execute(
            "SELECT id, title, status, start_time, duration_minutes FROM exams WHERE id = ?",
            (exam_id,),
        ).fetchone()
        if exam is None:
            raise ValueError("Sınav bulunamadı.")
        if exam["status"] == "draft":
            raise ValueError("Bu sınav henüz yayınlanmadı.")
        if exam["status"] != "published" or not exam["start_time"]:
            raise ValueError("Bu sınav kapandığı için cevapların kabul edilmedi.")
        end = datetime.strptime(exam["start_time"], _TIME_FMT) + timedelta(
            minutes=exam["duration_minutes"])
        if now > end + timedelta(seconds=SUBMIT_GRACE_SECONDS):
            raise ValueError("Süre dolduğu için cevapların kabul edilmedi.")
        late = now > end

        questions = conn.execute(
            "SELECT q.id, q.type, q.options, q.answer_key, eq.points "
            "FROM exam_questions eq JOIN questions q ON q.id = eq.question_id "
            "WHERE eq.exam_id = ? ORDER BY eq.position",
            (exam_id,),
        ).fetchall()
        by_id = {q["id"]: q for q in questions}

        clean = {}
        for key, value in answers.items():
            try:
                question_id = int(key)
            except (TypeError, ValueError):
                raise ValueError("Geçersiz cevap verisi.")
            if question_id not in by_id:
                raise ValueError("Geçersiz cevap verisi.")
            clean[question_id] = _validate_answer(by_id[question_id], value)

        rows = []
        total = max_score = 0.0
        correct_count = pending_count = 0
        for q in questions:
            given = clean.get(q["id"])
            if q["type"] == TYPE_CODE:
                # Kod: puanı arka planda yargılama motoru verir (derle, test et, karmaşıklık ölç).
                has_code = given is not None
                score, correct = 0.0, False
                graded = 0 if has_code else 1
                stored = given["code"] if has_code else None
                extra = ("pending" if has_code else None,
                         given["time_claim"] if has_code else None,
                         given["space_claim"] if has_code else None)
            else:
                # Çoktan seçmeli: şık doğru mu. Klasik: beklenen cevapla birebir aynı mı.
                correct = is_correct(q, given) or matches_expected(q, given)
                score = q["points"] if correct else 0.0
                # Dolu ama beklenen cevapla aynı olmayan klasik cevabın puanını eğitmen verecek
                graded = 0 if (q["type"] == TYPE_CLASSIC and given is not None and not correct) else 1
                stored = None if given is None else str(given)
                extra = (None, None, None)
            total += score
            max_score += q["points"]
            correct_count += 1 if correct else 0
            pending_count += 1 - graded
            rows.append((q["id"], stored, score, int(correct), graded, q["type"]) + extra)

        submitted_at = now.strftime(_TIME_FMT)
        try:
            cur = conn.execute(
                "INSERT INTO submissions (exam_id, student_id, submitted_at, total_score) "
                "VALUES (?, ?, ?, ?)",
                (exam_id, student_id, submitted_at, total),
            )
        except sqlite3.IntegrityError:
            raise ValueError("Bu sınava zaten cevap gönderdin.")
        code_answer_ids = []
        for question_id, given, score, correct, graded, qtype, status, claim_t, claim_s in rows:
            ans = conn.execute(
                "INSERT INTO answers (submission_id, question_id, given_answer, score, "
                "is_correct, graded, code_status, claim_time, claim_space) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (cur.lastrowid, question_id, given, score, correct, graded, status,
                 claim_t, claim_s),
            )
            if status == "pending":
                code_answer_ids.append(ans.lastrowid)
        conn.execute(
            "INSERT INTO logs (student_id, exam_id, event, created_at) VALUES (?, ?, ?, ?)",
            (student_id, exam_id, "submitted_late" if late else "submitted", submitted_at),
        )
        conn.commit()
        return {
            "submission_id": cur.lastrowid, "submitted_at": submitted_at, "late": late,
            "total_score": total, "max_score": max_score, "exam_title": exam["title"],
            "correct_count": correct_count, "pending_count": pending_count,
            "code_answer_ids": code_answer_ids,
        }
    finally:
        conn.close()


def exam_title(exam_id):
    conn = get_connection()
    try:
        row = conn.execute("SELECT title FROM exams WHERE id = ?", (exam_id,)).fetchone()
        return row["title"] if row else None
    finally:
        conn.close()


def add_log(student_id, exam_id, event):
    """logs tablosuna bir olay yazar (örn. reddedilen gönderim)."""
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO logs (student_id, exam_id, event, created_at) VALUES (?, ?, ?, ?)",
            (student_id, exam_id, event, datetime.now().strftime(_TIME_FMT)),
        )
        conn.commit()
    finally:
        conn.close()


# --------------------------------------------------------------------------
# Eğitmen: elle puanlama
# --------------------------------------------------------------------------

def grade_answer(answer_id, points):
    """Klasik bir cevaba eğitmenin verdiği puanı kaydeder ve gönderimin toplamını yeniler.
    Daha önce puanlanmış cevap tekrar puanlanabilir. Yeni toplam puanı döner."""
    try:
        points = float(points)
    except (TypeError, ValueError):
        raise ValueError("Puan geçerli bir sayı olmalı.")
    if not math.isfinite(points):
        raise ValueError("Puan geçerli bir sayı olmalı.")
    points = round(points, 2)

    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT a.id, a.submission_id, a.question_id, a.given_answer, q.type, "
            "eq.points AS max_points, s.exam_id, s.student_id "
            "FROM answers a JOIN questions q ON q.id = a.question_id "
            "JOIN submissions s ON s.id = a.submission_id "
            "LEFT JOIN exam_questions eq ON eq.exam_id = s.exam_id AND eq.question_id = a.question_id "
            "WHERE a.id = ?",
            (answer_id,),
        ).fetchone()
        if row is None:
            raise ValueError("Cevap bulunamadı.")
        if row["type"] not in (TYPE_CLASSIC, TYPE_CODE):
            raise ValueError("Yalnızca klasik ve kod soruları elle puanlanır.")
        if row["given_answer"] is None:
            raise ValueError("Boş cevap puanlanamaz.")
        if row["max_points"] is None:
            raise ValueError("Bu soru artık sınavda değil.")
        max_points = row["max_points"]
        if not 0 <= points <= max_points:
            raise ValueError(f"Puan 0 ile {max_points:g} arasında olmalı.")

        now = datetime.now().strftime(_TIME_FMT)
        conn.execute(
            "UPDATE answers SET score = ?, is_correct = ?, graded = 1, graded_at = ?, "
            "code_status = CASE WHEN code_status IS NULL THEN NULL ELSE 'manual' END WHERE id = ?",
            (points, int(points >= max_points), now, answer_id),
        )
        conn.execute(
            "UPDATE submissions SET total_score = "
            "(SELECT COALESCE(SUM(score), 0) FROM answers WHERE submission_id = ?) WHERE id = ?",
            (row["submission_id"], row["submission_id"]),
        )
        conn.execute(
            "INSERT INTO logs (student_id, exam_id, event, created_at) VALUES (?, ?, ?, ?)",
            (row["student_id"], row["exam_id"],
             f"graded: soru #{row['question_id']} = {points:g}/{max_points:g}", now),
        )
        conn.commit()
        return conn.execute("SELECT total_score FROM submissions WHERE id = ?",
                            (row["submission_id"],)).fetchone()["total_score"]
    finally:
        conn.close()


# --------------------------------------------------------------------------
# Eğitmen: okuma
# --------------------------------------------------------------------------

_SUBMISSION_SQL = (
    "SELECT s.id, s.exam_id, s.student_id, u.username, u.full_name, u.class_name, "
    "s.submitted_at, s.total_score, "
    "(SELECT COUNT(*) FROM answers a WHERE a.submission_id = s.id AND a.is_correct = 1) "
    "AS correct_count, "
    "(SELECT COUNT(*) FROM answers a WHERE a.submission_id = s.id AND a.graded = 0) "
    "AS pending_count, "
    "(SELECT COUNT(*) FROM answers a WHERE a.submission_id = s.id AND a.code_status = 'pending') "
    "AS evaluating_count, "
    "(SELECT COALESCE(SUM(eq.points), 0) FROM exam_questions eq WHERE eq.exam_id = s.exam_id) "
    "AS max_score "
    "FROM submissions s JOIN users u ON u.id = s.student_id "
)


def list_submissions(exam_id):
    """Bir sınavın gönderimleri: öğrenci, zaman, toplam/maksimum puan, doğru sayısı ve
    puanlanmayı bekleyen cevap sayısı."""
    conn = get_connection()
    try:
        rows = conn.execute(
            _SUBMISSION_SQL + "WHERE s.exam_id = ? ORDER BY s.submitted_at, s.id", (exam_id,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_submission(submission_id):
    conn = get_connection()
    try:
        row = conn.execute(_SUBMISSION_SQL + "WHERE s.id = ?", (submission_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def results_summary(exam_id):
    """Sınav özeti: gönderim sayısı, ortalama, en yüksek/düşük, bekleyen cevap sayısı."""
    rows = list_submissions(exam_id)
    conn = get_connection()
    try:
        max_score = conn.execute(
            "SELECT COALESCE(SUM(points), 0) AS m FROM exam_questions WHERE exam_id = ?",
            (exam_id,),
        ).fetchone()["m"]
    finally:
        conn.close()
    scores = [r["total_score"] for r in rows]
    return {
        "submission_count": len(rows),
        "average_score": sum(scores) / len(scores) if scores else None,
        "highest_score": max(scores) if scores else None,
        "lowest_score": min(scores) if scores else None,
        "max_score": max_score,
        "pending_count": sum(r["pending_count"] for r in rows),
    }


def get_submission_answers(submission_id):
    """Bir gönderimin soru bazında cevapları (sınav sırasıyla). Her satırda answer_id,
    graded (puanlandı mı), score ve points (sorunun bu sınavdaki puanı) bulunur."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT a.id AS answer_id, a.question_id, eq.position, q.type, q.text, q.options, "
            "q.answer_key, a.given_answer, a.score, a.is_correct, a.graded, a.graded_at, "
            "eq.points, a.code_status, a.code_report, a.tests_passed, a.tests_total, "
            "a.time_class, a.space_class, a.exec_ms, a.peak_kb, a.claim_time, a.claim_space, "
            "q.expected_time, q.expected_space, q.size_kind, q.w_correct, q.w_time, q.w_space "
            "FROM answers a JOIN questions q ON q.id = a.question_id "
            "JOIN submissions s ON s.id = a.submission_id "
            "LEFT JOIN exam_questions eq ON eq.exam_id = s.exam_id AND eq.question_id = a.question_id "
            "WHERE a.submission_id = ? ORDER BY eq.position",
            (submission_id,),
        ).fetchall()
    finally:
        conn.close()
    result = []
    for r in rows:
        r = dict(r)
        r["options"] = json.loads(r["options"]) if r["options"] else None
        r["is_correct"] = bool(r["is_correct"])
        r["graded"] = bool(r["graded"])
        r["report"] = json.loads(r["code_report"]) if r.get("code_report") else None
        result.append(r)
    return result


# --------------------------------------------------------------------------
# Kod cevapları: arka planda değerlendirme (server/grading.py kullanır)
# --------------------------------------------------------------------------

def get_code_job(answer_id):
    """Değerlendirilecek kod cevabının tüm bilgisi: kod, soru ayarları, testler, sorunun puanı.
    Cevap yoksa ya da kod cevabı değilse None."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT a.id AS answer_id, a.submission_id, a.question_id, a.given_answer AS code, "
            "a.code_status, s.exam_id, s.student_id, eq.points, q.type, q.expected_time, "
            "q.expected_space, q.size_kind, q.w_correct, q.w_time, q.w_space "
            "FROM answers a JOIN questions q ON q.id = a.question_id "
            "JOIN submissions s ON s.id = a.submission_id "
            "LEFT JOIN exam_questions eq ON eq.exam_id = s.exam_id AND eq.question_id = a.question_id "
            "WHERE a.id = ?", (answer_id,)).fetchone()
        if row is None or row["type"] != TYPE_CODE or row["code"] is None:
            return None
        job = dict(row)
        job["tests"] = [dict(t) for t in conn.execute(
            "SELECT input, expected_output, is_sample FROM test_cases "
            "WHERE question_id = ? ORDER BY position", (row["question_id"],))]
        job["points"] = job["points"] if job["points"] is not None else 0.0
        return job
    finally:
        conn.close()


def pending_code_answer_ids():
    """Henüz değerlendirilmemiş kod cevapları (uygulama yeniden açılınca sıraya alınır)."""
    conn = get_connection()
    try:
        return [r["id"] for r in conn.execute(
            "SELECT id FROM answers WHERE code_status = 'pending' ORDER BY id")]
    finally:
        conn.close()


def requeue_code_answer(answer_id):
    """Kod cevabını yeniden değerlendirmeye alır (eğitmen 'Yeniden değerlendir' dediğinde)."""
    conn = get_connection()
    try:
        cur = conn.execute(
            "UPDATE answers SET code_status = 'pending', graded = 0, graded_at = NULL "
            "WHERE id = ? AND code_status IS NOT NULL", (answer_id,))
        if cur.rowcount == 0:
            raise ValueError("Bu cevap bir kod cevabı değil.")
        conn.commit()
    finally:
        conn.close()


def save_code_result(answer_id, report, breakdown=None, error=None):
    """Yargılama sonucunu kaydeder, gönderimin toplam puanını yeniler, log yazar.
    breakdown: judge.grader.compute_score çıktısı (None ise hata durumu: elle puanlama gerekir).
    Cevap artık 'pending' değilse (eğitmen elle puanladı) hiçbir şey yapmaz, False döner."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT a.submission_id, a.question_id, a.code_status, s.exam_id, s.student_id "
            "FROM answers a JOIN submissions s ON s.id = a.submission_id WHERE a.id = ?",
            (answer_id,)).fetchone()
        if row is None or row["code_status"] != "pending":
            return False
        now = datetime.now().strftime(_TIME_FMT)
        if error is not None or breakdown is None:
            conn.execute(
                "UPDATE answers SET code_status = 'error', code_report = ?, graded = 0 WHERE id = ?",
                (json.dumps({"error": error or "Bilinmeyen hata"}, ensure_ascii=False), answer_id))
            event = f"code_error: soru #{row['question_id']}: {error}"
        else:
            analysis = report.get("complexity") or {}
            time_class = (analysis.get("time") or {}).get("measured")
            space_class = (analysis.get("space") or {}).get("measured")
            report = dict(report, score=breakdown)
            conn.execute(
                "UPDATE answers SET code_status = 'done', code_report = ?, score = ?, "
                "is_correct = ?, graded = 1, graded_at = NULL, tests_passed = ?, tests_total = ?, "
                "time_class = ?, space_class = ?, exec_ms = ?, peak_kb = ? WHERE id = ?",
                (json.dumps(report, ensure_ascii=False), breakdown["total"],
                 int(report["total"] > 0 and report["passed"] == report["total"]
                     and breakdown["total"] >= breakdown["max"]),
                 report["passed"], report["total"], time_class, space_class,
                 report["max_time_ms"], report["max_peak_kb"], answer_id))
            event = (f"code_graded: soru #{row['question_id']} = {breakdown['total']:g}/"
                     f"{breakdown['max']:g} (test {report['passed']}/{report['total']})")
        conn.execute(
            "UPDATE submissions SET total_score = "
            "(SELECT COALESCE(SUM(score), 0) FROM answers WHERE submission_id = ?) WHERE id = ?",
            (row["submission_id"], row["submission_id"]))
        conn.execute(
            "INSERT INTO logs (student_id, exam_id, event, created_at) VALUES (?, ?, ?, ?)",
            (row["student_id"], row["exam_id"], event, now))
        conn.commit()
        return True
    finally:
        conn.close()
