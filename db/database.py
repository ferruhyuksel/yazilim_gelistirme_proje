"""
db/database.py
SQLite veritabanı katmanı: şema, kullanıcı yönetimi, giriş doğrulama.

Bu dosya sadece EĞİTMEN bilgisayarında kullanılır. Öğrenci uygulaması
veritabanına doğrudan erişmez, sunucu üzerinden konuşur.
"""

import sqlite3
from pathlib import Path

import bcrypt

from common.paths import db_dir

# Veritabanı dosyası db/ klasöründe durur (.gitignore *.db'yi dışlar). Exe'den çalışırken
# exe'nin yanındaki db/ klasörü kullanılır (bkz. common/paths.py).
DB_PATH = db_dir() / "exam_system.db"

# Rol sabitleri (diğer modüller de bunları kullanacak)
ROLE_INSTRUCTOR = "instructor"
ROLE_STUDENT = "student"

# Varsayılan eğitmen hesabı. İlk girişten sonra mutlaka değiştirilmeli.
DEFAULT_INSTRUCTOR_USERNAME = "egitmen"
DEFAULT_INSTRUCTOR_PASSWORD = "egitmen123"

MIN_PASSWORD_LENGTH = 6

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash BLOB    NOT NULL,
    role          TEXT    NOT NULL CHECK (role IN ('instructor', 'student')),
    full_name     TEXT    NOT NULL,
    class_name    TEXT,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    -- 1: kullanıcı bir sonraki girişte şifresini değiştirmek zorunda (varsayılan eğitmen hesabı)
    must_change_password INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS categories (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

-- type: 'multiple_choice' | 'classic' | 'code' (code, final aşamasında kullanılacak)
-- options: çoktan seçmeli için şıklar (JSON listesi), diğer tiplerde NULL
-- answer_key: çoktan seçmelide doğru şık, klasikte beklenen cevap
CREATE TABLE IF NOT EXISTS questions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    type           TEXT    NOT NULL CHECK (type IN ('multiple_choice', 'classic', 'code')),
    category_id    INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    text           TEXT    NOT NULL,
    options        TEXT,
    answer_key     TEXT,
    default_points REAL    NOT NULL DEFAULT 10,
    created_by     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at     TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    -- yalnızca 'code' (C programlama) soruları için:
    expected_time  TEXT,                      -- beklenen zaman karmaşıklığı, örn. 'O(n)'
    expected_space TEXT,                      -- beklenen yer karmaşıklığı
    size_kind      TEXT,                      -- analiz girdi türü: none | n | array | string
    w_correct      REAL    NOT NULL DEFAULT 70,   -- puan ağırlıkları (yüzde, toplam 100)
    w_time         REAL    NOT NULL DEFAULT 15,
    w_space        REAL    NOT NULL DEFAULT 15,
    starter_code   TEXT                       -- öğrenci editöründe başlangıç kodu
);

-- Kod sorularının test senaryoları. is_sample=1 olanlar öğrenciye (girdi + beklenen
-- çıktı olarak) gösterilir, diğerleri gizlidir: öğrenci yalnızca geçti/kaldı görür.
CREATE TABLE IF NOT EXISTS test_cases (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id     INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    input           TEXT    NOT NULL DEFAULT '',
    expected_output TEXT    NOT NULL DEFAULT '',
    is_sample       INTEGER NOT NULL DEFAULT 0,
    position        INTEGER NOT NULL DEFAULT 0
);

-- status: 'draft' | 'published' | 'closed'
CREATE TABLE IF NOT EXISTS exams (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    title            TEXT    NOT NULL,
    duration_minutes INTEGER NOT NULL CHECK (duration_minutes > 0),
    start_time       TEXT,
    status           TEXT    NOT NULL DEFAULT 'draft'
                             CHECK (status IN ('draft', 'published', 'closed')),
    created_by       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at       TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS exam_questions (
    exam_id     INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    points      REAL    NOT NULL,
    position    INTEGER NOT NULL,
    PRIMARY KEY (exam_id, question_id)
);

-- Bir öğrenci bir sınava yalnızca bir kez gönderim yapabilir
CREATE TABLE IF NOT EXISTS submissions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id      INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    submitted_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    total_score  REAL    NOT NULL DEFAULT 0,
    UNIQUE (exam_id, student_id)
);

CREATE TABLE IF NOT EXISTS answers (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    submission_id INTEGER NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
    question_id   INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    given_answer  TEXT,
    score         REAL    NOT NULL DEFAULT 0,
    is_correct    INTEGER NOT NULL DEFAULT 0,
    -- graded = 0: eğitmenin elle puanlaması bekleniyor (dolu klasik cevaplar)
    graded        INTEGER NOT NULL DEFAULT 1,
    graded_at     TEXT,
    -- yalnızca kod cevapları için (_migrate eski veritabanlarına da ekler):
    code_status   TEXT,      -- NULL | 'pending' (değerlendiriliyor) | 'done' | 'error'
    code_report   TEXT,      -- derleme + test + karmaşıklık raporu (JSON)
    tests_passed  INTEGER,
    tests_total   INTEGER,
    time_class    TEXT,      -- ölçülen zaman karmaşıklığı
    space_class   TEXT,      -- ölçülen yer karmaşıklığı
    exec_ms       REAL,      -- en uzun test çalışma süresi
    peak_kb       REAL       -- en yüksek bellek
);

CREATE TABLE IF NOT EXISTS logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    exam_id    INTEGER REFERENCES exams(id) ON DELETE SET NULL,
    event      TEXT    NOT NULL,
    created_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""


# --------------------------------------------------------------------------
# Bağlantı ve kurulum
# --------------------------------------------------------------------------

def get_connection():
    """Her çağrıda yeni bağlantı döner. Sunucu thread'leri bağlantıyı paylaşmasın diye
    her işlem kendi bağlantısını açıp kapatır."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _migrate(conn):
    """Eski sürümlerde oluşturulmuş veritabanlarına sonradan eklenen sütunları ekler.
    (CREATE TABLE IF NOT EXISTS mevcut tabloya dokunmaz, o yüzden gerekli.)
    Eski cevap satırları 'puanlandı' (graded = 1) sayılır."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(answers)")}
    if "graded" not in columns:
        conn.execute("ALTER TABLE answers ADD COLUMN graded INTEGER NOT NULL DEFAULT 1")
    if "graded_at" not in columns:
        conn.execute("ALTER TABLE answers ADD COLUMN graded_at TEXT")
    for name, ddl in (
        ("code_status", "TEXT"), ("code_report", "TEXT"), ("tests_passed", "INTEGER"),
        ("tests_total", "INTEGER"), ("time_class", "TEXT"), ("space_class", "TEXT"),
        ("exec_ms", "REAL"), ("peak_kb", "REAL"),
    ):
        if name not in columns:
            conn.execute(f"ALTER TABLE answers ADD COLUMN {name} {ddl}")

    ucolumns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if "must_change_password" not in ucolumns:
        conn.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")
        # Eski veritabanında varsayılan eğitmen şifresi hâlâ değiştirilmemişse zorunlu yap
        row = conn.execute("SELECT id, password_hash FROM users WHERE username = ?",
                           (DEFAULT_INSTRUCTOR_USERNAME,)).fetchone()
        if row is not None and verify_password(DEFAULT_INSTRUCTOR_PASSWORD, row["password_hash"]):
            conn.execute("UPDATE users SET must_change_password = 1 WHERE id = ?", (row["id"],))

    qcolumns = {row["name"] for row in conn.execute("PRAGMA table_info(questions)")}
    for name, ddl in (
        ("expected_time", "TEXT"), ("expected_space", "TEXT"), ("size_kind", "TEXT"),
        ("w_correct", "REAL NOT NULL DEFAULT 70"), ("w_time", "REAL NOT NULL DEFAULT 15"),
        ("w_space", "REAL NOT NULL DEFAULT 15"), ("starter_code", "TEXT"),
    ):
        if name not in qcolumns:
            conn.execute(f"ALTER TABLE questions ADD COLUMN {name} {ddl}")


def init_db():
    """Tabloları oluşturur, eski veritabanlarını günceller ve yoksa varsayılan eğitmen
    hesabını ekler. Birden fazla kez çağrılması güvenlidir."""
    conn = get_connection()
    try:
        conn.executescript(SCHEMA)
        _migrate(conn)
        conn.commit()
    finally:
        conn.close()

    if get_user_by_username(DEFAULT_INSTRUCTOR_USERNAME) is None:
        # Herkesin bildiği varsayılan şifre: ilk girişte değiştirilmesi zorunludur
        create_user(
            DEFAULT_INSTRUCTOR_USERNAME,
            DEFAULT_INSTRUCTOR_PASSWORD,
            ROLE_INSTRUCTOR,
            "Eğitmen",
            must_change_password=True,
        )


# --------------------------------------------------------------------------
# Şifre işlemleri
# --------------------------------------------------------------------------

def _validate_password(password):
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Şifre en az {MIN_PASSWORD_LENGTH} karakter olmalı.")
    # bcrypt en fazla 72 bayt destekler
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Şifre çok uzun (en fazla 72 bayt).")


def hash_password(password):
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())


def verify_password(password, password_hash):
    try:
        return bcrypt.checkpw(password.encode("utf-8"), bytes(password_hash))
    except ValueError:
        return False


# --------------------------------------------------------------------------
# Kullanıcı işlemleri
# --------------------------------------------------------------------------

def create_user(username, password, role, full_name, class_name=None,
                must_change_password=False):
    """Yeni kullanıcı ekler, kullanıcı id'sini döner.
    Kullanıcı adı alınmışsa veya veri geçersizse ValueError fırlatır."""
    username = username.strip()
    full_name = full_name.strip()

    if not username:
        raise ValueError("Kullanıcı adı boş olamaz.")
    if not full_name:
        raise ValueError("Ad soyad boş olamaz.")
    if role not in (ROLE_INSTRUCTOR, ROLE_STUDENT):
        raise ValueError("Geçersiz rol.")
    _validate_password(password)

    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, role, full_name, class_name, "
            "must_change_password) VALUES (?, ?, ?, ?, ?, ?)",
            (username, hash_password(password), role, full_name, class_name,
             1 if must_change_password else 0),
        )
        conn.commit()
        return cur.lastrowid
    except sqlite3.IntegrityError:
        raise ValueError("Bu kullanıcı adı zaten kullanılıyor.")
    finally:
        conn.close()


def get_user_by_username(username):
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT * FROM users WHERE username = ?", (username.strip(),)
        ).fetchone()
    finally:
        conn.close()


def authenticate(username, password):
    """Giriş doğrulama. Başarılıysa kullanıcıyı sözlük olarak (şifre hash'i HARİÇ),
    başarısızsa None döner. Hangisinin yanlış olduğu bilerek belli edilmez."""
    user = get_user_by_username(username)
    if user is None or not verify_password(password, user["password_hash"]):
        return None
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "full_name": user["full_name"],
        "class_name": user["class_name"],
        "must_change_password": bool(user["must_change_password"]),
    }


def change_password(user_id, old_password, new_password):
    """Eski şifre doğruysa şifreyi değiştirir ve 'değiştirmek zorunda' bayrağını kaldırır.
    Başarılıysa True döner. Yeni şifre eskisiyle aynıysa ValueError."""
    _validate_password(new_password)
    if new_password == old_password:
        raise ValueError("Yeni şifre mevcut şifreyle aynı olamaz.")
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT password_hash FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if row is None or not verify_password(old_password, row["password_hash"]):
            return False
        conn.execute(
            "UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?",
            (hash_password(new_password), user_id),
        )
        conn.commit()
        return True
    finally:
        conn.close()


def list_students(class_name=None):
    """Öğrencileri listeler (eğitmen ekranı için). Şifre hash'i dönmez."""
    conn = get_connection()
    try:
        query = ("SELECT id, username, full_name, class_name FROM users "
                 "WHERE role = 'student'")
        params = ()
        if class_name:
            query += " AND class_name = ?"
            params = (class_name,)
        return [dict(r) for r in conn.execute(query + " ORDER BY full_name", params)]
    finally:
        conn.close()
