"""
db/question_bank.py
Soru bankası: kategoriler ve sorular (ekleme, düzenleme, silme, listeleme).

Soru türleri:
  multiple_choice : options = şık listesi, answer_key = doğru şıkkın SIRASI ("0", "1", ...)
  classic         : options yok, answer_key = beklenen cevap metni
  (code türü final aşamasında eklenecek)

Güvenlik kuralları:
  - Bir sınavda kullanılan soru SİLİNEMEZ (silmek öğrenci cevaplarını da silerdi).
  - Yayınlanmış veya kapanmış bir sınavdaki soru DÜZENLENEMEZ (puanlama bozulurdu).
Tüm doğrulama hataları, kullanıcıya gösterilebilir mesajlı ValueError olarak fırlatılır.
"""

import json
import sqlite3

from common.complexity_labels import KIND_NONE, SIZE_KINDS, normalize_label
from db.database import get_connection

TYPE_MULTIPLE_CHOICE = "multiple_choice"
TYPE_CLASSIC = "classic"
TYPE_CODE = "code"
QUESTION_TYPES = (TYPE_MULTIPLE_CHOICE, TYPE_CLASSIC, TYPE_CODE)
TYPE_LABELS = {
    TYPE_MULTIPLE_CHOICE: "Çoktan seçmeli",
    TYPE_CLASSIC: "Klasik",
    TYPE_CODE: "C kodlama",
}

MIN_OPTIONS = 2
MAX_OPTIONS = 6
MAX_CATEGORY_NAME = 60
MAX_POINTS = 1000
MAX_TESTS = 30
MAX_TEST_TEXT = 20000      # bir test girdisi/çıktısı en fazla bu kadar karakter
MAX_STARTER = 5000
DEFAULT_WEIGHTS = (70.0, 15.0, 15.0)   # doğruluk, zaman, yer (yüzde)

# list_questions için: kategorisi olmayan soruları süz
UNCATEGORIZED = -1


# --------------------------------------------------------------------------
# Kategoriler
# --------------------------------------------------------------------------

def _clean_category_name(name):
    name = (name or "").strip()
    if not name:
        raise ValueError("Kategori adı boş olamaz.")
    if len(name) > MAX_CATEGORY_NAME:
        raise ValueError(f"Kategori adı en fazla {MAX_CATEGORY_NAME} karakter olabilir.")
    return name


def _category_name_taken(conn, name, exclude_id=None):
    row = conn.execute(
        "SELECT id FROM categories WHERE name = ? COLLATE NOCASE AND id IS NOT ?",
        (name, exclude_id),
    ).fetchone()
    return row is not None


def list_categories():
    """Her kategori için soru sayısıyla birlikte, ada göre sıralı liste."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT c.id, c.name, COUNT(q.id) AS question_count "
            "FROM categories c LEFT JOIN questions q ON q.category_id = c.id "
            "GROUP BY c.id ORDER BY c.name COLLATE NOCASE"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def add_category(name):
    name = _clean_category_name(name)
    conn = get_connection()
    try:
        if _category_name_taken(conn, name):
            raise ValueError("Bu kategori zaten var.")
        cur = conn.execute("INSERT INTO categories (name) VALUES (?)", (name,))
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def rename_category(category_id, name):
    name = _clean_category_name(name)
    conn = get_connection()
    try:
        if _category_name_taken(conn, name, exclude_id=category_id):
            raise ValueError("Bu kategori zaten var.")
        cur = conn.execute(
            "UPDATE categories SET name = ? WHERE id = ?", (name, category_id)
        )
        if cur.rowcount == 0:
            raise ValueError("Kategori bulunamadı.")
        conn.commit()
    finally:
        conn.close()


def delete_category(category_id):
    """Kategoriyi siler. Sorular silinmez, 'kategorisiz' olur.
    Kategorisiz kalan soru sayısını döner."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM questions WHERE category_id = ?", (category_id,)
        ).fetchone()
        cur = conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))
        if cur.rowcount == 0:
            raise ValueError("Kategori bulunamadı.")
        conn.commit()
        return row["n"]
    finally:
        conn.close()


# --------------------------------------------------------------------------
# Sorular
# --------------------------------------------------------------------------

def _validate_code_spec(spec):
    """Kod sorusunun ek ayarlarını doğrular. Dönen sözlük veritabanına yazılır.
    spec: {tests: [{input, expected_output, is_sample}], expected_time, expected_space,
           size_kind, w_correct, w_time, w_space, starter_code}"""
    spec = spec or {}
    tests = []
    for t in spec.get("tests") or []:
        inp = t.get("input") or ""
        out = t.get("expected_output") or ""
        if not isinstance(inp, str) or not isinstance(out, str):
            raise ValueError("Test senaryosu geçersiz.")
        if not out.strip():
            raise ValueError("Her test senaryosunun beklenen çıktısı dolu olmalı.")
        if len(inp) > MAX_TEST_TEXT or len(out) > MAX_TEST_TEXT:
            raise ValueError(f"Test girdisi/çıktısı en fazla {MAX_TEST_TEXT} karakter olabilir.")
        tests.append({"input": inp, "expected_output": out, "is_sample": 1 if t.get("is_sample") else 0})
    if not tests:
        raise ValueError("Kod sorusunda en az bir test senaryosu olmalı.")
    if len(tests) > MAX_TESTS:
        raise ValueError(f"En fazla {MAX_TESTS} test senaryosu eklenebilir.")

    size_kind = spec.get("size_kind") or KIND_NONE
    if size_kind not in SIZE_KINDS:
        raise ValueError("Geçersiz analiz girdi türü.")
    expected = {}
    for key in ("expected_time", "expected_space"):
        raw = spec.get(key)
        if raw in (None, "", "-"):
            expected[key] = None
        else:
            label = normalize_label(raw)
            if label is None:
                raise ValueError("Beklenen karmaşıklık tanınmıyor: " + str(raw))
            expected[key] = label
    if size_kind == KIND_NONE and (expected["expected_time"] or expected["expected_space"]):
        raise ValueError("Beklenen karmaşıklık seçildiyse bir analiz girdi türü de seçilmeli.")

    try:
        weights = tuple(float(spec.get(k, d)) for k, d in
                        zip(("w_correct", "w_time", "w_space"), DEFAULT_WEIGHTS))
    except (TypeError, ValueError):
        raise ValueError("Puan ağırlıkları sayı olmalı.")
    if any(w < 0 for w in weights) or abs(sum(weights) - 100.0) > 0.01:
        raise ValueError("Puan ağırlıkları (doğruluk + zaman + yer) toplamı 100 olmalı.")

    starter = spec.get("starter_code") or ""
    if len(starter) > MAX_STARTER:
        raise ValueError(f"Başlangıç kodu en fazla {MAX_STARTER} karakter olabilir.")
    return {
        "tests": tests, "size_kind": size_kind, "w_correct": weights[0], "w_time": weights[1],
        "w_space": weights[2], "starter_code": starter, **expected,
    }


def _validate_question(qtype, text, options, answer_key, points, code_spec=None):
    """Doğrular ve veritabanına yazılacak (tür, metin, options_json, anahtar, puan, kod_ayarları) döner."""
    if qtype not in QUESTION_TYPES:
        raise ValueError("Geçersiz soru türü.")
    text = (text or "").strip()
    if not text:
        raise ValueError("Soru metni boş olamaz.")
    try:
        points = float(points)
    except (TypeError, ValueError):
        raise ValueError("Puan geçerli bir sayı olmalı.")
    if not 0 < points <= MAX_POINTS:
        raise ValueError(f"Puan 0'dan büyük ve en fazla {MAX_POINTS} olmalı.")

    if qtype == TYPE_CODE:
        # answer_key: isteze bağlı örnek (referans) çözüm. Öğrenciye ASLA gönderilmez.
        return (qtype, text, None, (answer_key or "").strip(), points, _validate_code_spec(code_spec))

    if qtype == TYPE_MULTIPLE_CHOICE:
        opts = [str(o).strip() for o in (options or [])]
        if not MIN_OPTIONS <= len(opts) <= MAX_OPTIONS:
            raise ValueError(f"Şık sayısı {MIN_OPTIONS} ile {MAX_OPTIONS} arasında olmalı.")
        if any(not o for o in opts):
            raise ValueError("Boş şık olamaz. Doldur ya da şıkkı kaldır.")
        if len({o.casefold() for o in opts}) != len(opts):
            raise ValueError("Şıklar birbirinden farklı olmalı.")
        try:
            index = int(answer_key)
        except (TypeError, ValueError):
            raise ValueError("Doğru şıkkı seçmelisin.")
        if not 0 <= index < len(opts):
            raise ValueError("Doğru şıkkı seçmelisin.")
        return (qtype, text, json.dumps(opts, ensure_ascii=False), str(index), points, None)

    key = (answer_key or "").strip()
    if not key:
        raise ValueError("Beklenen cevap boş olamaz.")
    return (qtype, text, None, key, points, None)


def _row_to_dict(row):
    q = dict(row)
    q["options"] = json.loads(q["options"]) if q["options"] else None
    return q


_SELECT = (
    "SELECT q.id, q.type, q.category_id, c.name AS category_name, q.text, "
    "q.options, q.answer_key, q.default_points, q.created_by, q.created_at, "
    "q.expected_time, q.expected_space, q.size_kind, q.w_correct, q.w_time, q.w_space, "
    "q.starter_code, "
    "(SELECT COUNT(*) FROM test_cases t WHERE t.question_id = q.id) AS test_count "
    "FROM questions q LEFT JOIN categories c ON c.id = q.category_id "
)


def _exams_using(conn, question_id):
    return conn.execute(
        "SELECT e.id, e.title, e.status FROM exam_questions eq "
        "JOIN exams e ON e.id = eq.exam_id WHERE eq.question_id = ? ORDER BY e.id",
        (question_id,),
    ).fetchall()


def _write_code_spec(conn, question_id, spec):
    conn.execute(
        "UPDATE questions SET expected_time = ?, expected_space = ?, size_kind = ?, "
        "w_correct = ?, w_time = ?, w_space = ?, starter_code = ? WHERE id = ?",
        (spec["expected_time"], spec["expected_space"], spec["size_kind"], spec["w_correct"],
         spec["w_time"], spec["w_space"], spec["starter_code"] or None, question_id),
    )
    conn.execute("DELETE FROM test_cases WHERE question_id = ?", (question_id,))
    for position, t in enumerate(spec["tests"], start=1):
        conn.execute(
            "INSERT INTO test_cases (question_id, input, expected_output, is_sample, position) "
            "VALUES (?, ?, ?, ?, ?)",
            (question_id, t["input"], t["expected_output"], t["is_sample"], position),
        )


def get_tests(question_id, samples_only=False):
    """Kod sorusunun test senaryoları (sunucu/eğitmen kullanır). samples_only: yalnızca örnekler."""
    conn = get_connection()
    try:
        query = ("SELECT id, input, expected_output, is_sample, position FROM test_cases "
                 "WHERE question_id = ? ")
        if samples_only:
            query += "AND is_sample = 1 "
        return [dict(r) for r in conn.execute(query + "ORDER BY position", (question_id,))]
    finally:
        conn.close()


def add_question(qtype, text, category_id=None, options=None, answer_key=None,
                 default_points=10, created_by=None, code_spec=None):
    """Soru ekler, id'sini döner."""
    values = _validate_question(qtype, text, options, answer_key, default_points, code_spec)
    spec = values[-1]
    values = values[:-1]
    conn = get_connection()
    try:
        try:
            cur = conn.execute(
                "INSERT INTO questions (type, text, options, answer_key, default_points, "
                "category_id, created_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
                values + (category_id, created_by),
            )
        except sqlite3.IntegrityError:
            raise ValueError("Kategori bulunamadı.")
        if spec is not None:
            _write_code_spec(conn, cur.lastrowid, spec)
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def update_question(question_id, qtype, text, category_id=None, options=None,
                    answer_key=None, default_points=10, code_spec=None):
    values = _validate_question(qtype, text, options, answer_key, default_points, code_spec)
    spec = values[-1]
    values = values[:-1]
    conn = get_connection()
    try:
        if conn.execute("SELECT 1 FROM questions WHERE id = ?", (question_id,)).fetchone() is None:
            raise ValueError("Soru bulunamadı.")
        locked = [e for e in _exams_using(conn, question_id) if e["status"] != "draft"]
        if locked:
            titles = ", ".join(e["title"] for e in locked)
            raise ValueError(
                f"Bu soru yayınlanmış veya kapanmış sınavda kullanılıyor ({titles}), "
                "değiştirilemez. İstersen soruyu kopyalayıp yenisini düzenle."
            )
        try:
            conn.execute(
                "UPDATE questions SET type = ?, text = ?, options = ?, answer_key = ?, "
                "default_points = ?, category_id = ? WHERE id = ?",
                values + (category_id, question_id),
            )
        except sqlite3.IntegrityError:
            raise ValueError("Kategori bulunamadı.")
        if spec is not None:
            _write_code_spec(conn, question_id, spec)
        else:
            conn.execute("DELETE FROM test_cases WHERE question_id = ?", (question_id,))
        conn.commit()
    finally:
        conn.close()


def delete_question(question_id):
    conn = get_connection()
    try:
        used = _exams_using(conn, question_id)
        if used:
            titles = ", ".join(e["title"] for e in used)
            raise ValueError(
                f"Bu soru şu sınavlarda kullanılıyor: {titles}. "
                "Silmeden önce sınavlardan çıkarılmalı."
            )
        cur = conn.execute("DELETE FROM questions WHERE id = ?", (question_id,))
        if cur.rowcount == 0:
            raise ValueError("Soru bulunamadı.")
        conn.commit()
    finally:
        conn.close()


def get_question(question_id):
    """Soruyu döner. Kod sorusunda tüm test senaryoları 'tests' anahtarında gelir."""
    conn = get_connection()
    try:
        row = conn.execute(_SELECT + "WHERE q.id = ?", (question_id,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    q = _row_to_dict(row)
    if q["type"] == TYPE_CODE:
        q["tests"] = get_tests(question_id)
    return q


def list_questions(category_id=None, qtype=None, search=None):
    """Filtreli soru listesi (yeniden eskiye).
    category_id: None = hepsi, UNCATEGORIZED = kategorisizler, sayı = o kategori."""
    query = _SELECT
    where, params = [], []
    if category_id == UNCATEGORIZED:
        where.append("q.category_id IS NULL")
    elif category_id is not None:
        where.append("q.category_id = ?")
        params.append(category_id)
    if qtype is not None:
        where.append("q.type = ?")
        params.append(qtype)
    if where:
        query += "WHERE " + " AND ".join(where) + " "
    query += "ORDER BY q.id DESC"

    conn = get_connection()
    try:
        questions = [_row_to_dict(r) for r in conn.execute(query, params)]
    finally:
        conn.close()

    needle = (search or "").strip().casefold()
    if needle:
        questions = [q for q in questions if needle in q["text"].casefold()]
    return questions
