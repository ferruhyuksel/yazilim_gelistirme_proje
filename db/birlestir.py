"""
db/birlestir.py
İki sınav sistemi veritabanını birleştirir (ör. kurulumdan önceki ve sonraki veritabanı).

    python -m db.birlestir ESAS.db EK.db CIKTI.db

ESAS veritabanı olduğu gibi kopyalanır, EK veritabanındaki veriler üstüne eklenir:
  - kategoriler adına, sorular (tür + metin) ikilisine göre eşleşir; eşleşmeyenler eklenir
    (test senaryolarıyla birlikte)
  - kullanıcılar kullanıcı adına göre eşleşir; iki tarafta da olan kullanıcının ESAS'taki
    şifresi ve bilgileri geçerlidir, yalnızca EK'te olanlar şifre hash'leriyle aynen eklenir
  - EK'teki sınavlar, sınav soruları, gönderimler, cevaplar ve log kayıtları yeni numaralarla
    eklenir (aynı adlı sınav varsa adına " (2. veritabanı)" eklenir)
Hiçbir giriş dosyası değiştirilmez.
"""

import shutil
import sqlite3
import sys
from pathlib import Path

SUFFIX = " (2. veritabanı)"


def _columns(conn, table):
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]


def _insert(conn, table, row, overrides):
    """row: kaynak satır (sqlite3.Row), id hariç tüm sütunlar kopyalanır; overrides ile değişir."""
    cols = [c for c in row.keys() if c != "id"]
    values = [overrides.get(c, row[c]) for c in cols]
    cur = conn.execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                       values)
    return cur.lastrowid


def merge(base_path, extra_path, out_path):
    """Birleştirilmiş veritabanını out_path'e yazar, eklenenlerin sayılarını döner."""
    base_path, extra_path, out_path = Path(base_path), Path(extra_path), Path(out_path)
    if out_path.resolve() in (base_path.resolve(), extra_path.resolve()):
        raise ValueError("Çıktı dosyası girdilerden farklı olmalı.")
    shutil.copy2(base_path, out_path)
    out = sqlite3.connect(out_path)
    out.row_factory = sqlite3.Row
    src = sqlite3.connect(f"file:{extra_path.as_posix()}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    counts = dict(categories=0, questions=0, test_cases=0, users=0, users_matched=0, exams=0,
                  exam_questions=0, submissions=0, answers=0, logs=0)
    try:
        for table in ("users", "categories", "questions", "test_cases", "exams", "exam_questions",
                      "submissions", "answers", "logs"):
            if set(_columns(out, table)) != set(_columns(src, table)):
                raise ValueError(f"'{table}' tablosunun yapısı iki veritabanında farklı. Önce iki "
                                 "veritabanını da uygulamanın aynı sürümüyle açın.")

        cat_map = {}
        existing = {r["name"]: r["id"] for r in out.execute("SELECT id, name FROM categories")}
        for r in src.execute("SELECT * FROM categories"):
            if r["name"] not in existing:
                existing[r["name"]] = _insert(out, "categories", r, {})
                counts["categories"] += 1
            cat_map[r["id"]] = existing[r["name"]]

        user_map = {}
        existing = {r["username"]: r["id"] for r in out.execute("SELECT id, username FROM users")}
        for r in src.execute("SELECT * FROM users ORDER BY id"):
            if r["username"] in existing:
                counts["users_matched"] += 1
            else:
                existing[r["username"]] = _insert(out, "users", r, {})
                counts["users"] += 1
            user_map[r["id"]] = existing[r["username"]]

        q_map = {}
        existing = {(r["type"], r["text"]): r["id"] for r in out.execute("SELECT id, type, text FROM questions")}
        for r in src.execute("SELECT * FROM questions ORDER BY id"):
            key = (r["type"], r["text"])
            if key not in existing:
                new_id = _insert(out, "questions", r, {
                    "category_id": cat_map.get(r["category_id"]),
                    "created_by": user_map.get(r["created_by"])})
                for t in src.execute("SELECT * FROM test_cases WHERE question_id = ?", (r["id"],)):
                    _insert(out, "test_cases", t, {"question_id": new_id})
                    counts["test_cases"] += 1
                existing[key] = new_id
                counts["questions"] += 1
            q_map[r["id"]] = existing[key]

        exam_map = {}
        titles = {r["title"] for r in out.execute("SELECT title FROM exams")}
        for r in src.execute("SELECT * FROM exams ORDER BY id"):
            title = r["title"] if r["title"] not in titles else r["title"] + SUFFIX
            titles.add(title)
            exam_map[r["id"]] = _insert(out, "exams", r, {"title": title,
                                                          "created_by": user_map.get(r["created_by"])})
            counts["exams"] += 1
        for r in src.execute("SELECT * FROM exam_questions"):
            out.execute("INSERT INTO exam_questions (exam_id, question_id, points, position) VALUES (?, ?, ?, ?)",
                        (exam_map[r["exam_id"]], q_map[r["question_id"]], r["points"], r["position"]))
            counts["exam_questions"] += 1

        sub_map = {}
        for r in src.execute("SELECT * FROM submissions ORDER BY id"):
            sub_map[r["id"]] = _insert(out, "submissions", r, {
                "exam_id": exam_map[r["exam_id"]], "student_id": user_map[r["student_id"]]})
            counts["submissions"] += 1
        for r in src.execute("SELECT * FROM answers ORDER BY id"):
            _insert(out, "answers", r, {"submission_id": sub_map[r["submission_id"]],
                                        "question_id": q_map[r["question_id"]]})
            counts["answers"] += 1
        for r in src.execute("SELECT * FROM logs ORDER BY id"):
            _insert(out, "logs", r, {"student_id": user_map.get(r["student_id"]),
                                     "exam_id": exam_map.get(r["exam_id"])})
            counts["logs"] += 1

        out.commit()
        problems = out.execute("PRAGMA foreign_key_check").fetchall()
        integrity = out.execute("PRAGMA integrity_check").fetchone()[0]
        if problems or integrity != "ok":
            raise ValueError(f"Birleştirilen veritabanı tutarsız: {integrity}, {len(problems)} bağlantı hatası")
    except Exception:
        out.close()
        src.close()
        out_path.unlink(missing_ok=True)
        raise
    out.close()
    src.close()
    return counts


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(2)
    result = merge(*sys.argv[1:])
    print("Birleştirildi:", ", ".join(f"{k}={v}" for k, v in result.items()))
