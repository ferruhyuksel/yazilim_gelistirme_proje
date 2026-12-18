"""
demo/seed_demo.py
Sunum için hazır soru bankası ve taslak demo sınavını veritabanına yükler.

Çalıştırma (proje kökünden):
    python -m demo.seed_demo
"""

from pathlib import Path

from db import database as db
from db import exams as exam_db
from db import question_bank as qb

EXAM_TITLE = "Programlama Lab - Demo Sınavı"

STARTER_CODE = """#include <stdio.h>

int main(void) {
    int n;
    if (scanf("%d", &n) != 1) return 0;

    return 0;
}
"""

CODE_QUESTION_TEXT = (
    "İlk satırda eleman sayısı N (1 <= N <= 1000000), ikinci satırda aralarında boşluk "
    "bulunan N adet tam sayı verilmektedir. Dizideki herhangi iki eleman arasındaki en büyük "
    "mutlak farkı (|a[i] - a[j]|) ekrana yazdıran C programını yazınız."
)

CODE_TESTS = [
    {"input": "5\n3 9 1 7 4\n", "expected_output": "8\n", "is_sample": True},
    {"input": "4\n-5 -1 -9 -2\n", "expected_output": "8\n", "is_sample": True},
    {"input": "1\n42\n", "expected_output": "0\n", "is_sample": False},
    {"input": "6\n100 100 100 100 100 100\n", "expected_output": "0\n", "is_sample": False},
    {"input": "6\n-1000 500 250 -200 1500 0\n", "expected_output": "2500\n", "is_sample": False},
]


def _get_or_create_category(name):
    for cat in qb.list_categories():
        if cat["name"].lower() == name.lower():
            return cat["id"]
    return qb.add_category(name)


def seed():
    db.init_db()
    instructor = db.get_user_by_username(db.DEFAULT_INSTRUCTOR_USERNAME)
    creator_id = instructor["id"] if instructor else None

    for existing in exam_db.list_exams():
        if existing["title"] == EXAM_TITLE:
            print(f"'{EXAM_TITLE}' zaten veritabanında mevcut (exam_id={existing['id']}).")
            return existing["id"]

    cat_algo = _get_or_create_category("Algoritma Analizi")
    cat_c = _get_or_create_category("C Programlama")

    q_mc = qb.add_question(
        qb.TYPE_MULTIPLE_CHOICE,
        "Sıralı bir dizide ikili arama (Binary Search) algoritmasının en kötü durum zaman karmaşıklığı nedir?",
        category_id=cat_algo,
        options=["O(1)", "O(log n)", "O(n)", "O(n log n)"],
        answer_key=1,
        default_points=20,
        created_by=creator_id,
    )

    q_classic = qb.add_question(
        qb.TYPE_CLASSIC,
        "Merge Sort (Birleştirmeli Sıralama) algoritmasının en kötü durum zaman karmaşıklığını yazınız.",
        category_id=cat_algo,
        answer_key="O(n log n)",
        default_points=20,
        created_by=creator_id,
    )

    ref_path = Path(__file__).resolve().parent / "cozumler" / "2_optimal_on_o1.c"
    ref_code = ref_path.read_text(encoding="utf-8") if ref_path.exists() else ""

    q_code = qb.add_question(
        qb.TYPE_CODE,
        CODE_QUESTION_TEXT,
        category_id=cat_c,
        answer_key=ref_code,
        default_points=60,
        created_by=creator_id,
        code_spec={
            "expected_time": "O(n)",
            "expected_space": "O(1)",
            "size_kind": "array",
            "w_correct": 60,
            "w_time": 25,
            "w_space": 15,
            "starter_code": STARTER_CODE,
            "tests": CODE_TESTS,
        },
    )

    exam_id = exam_db.create_exam(
        EXAM_TITLE,
        duration_minutes=30,
        items=[(q_mc, 20), (q_classic, 20), (q_code, 60)],
        created_by=creator_id,
    )
    print(f"Demo sınavı oluşturuldu: '{EXAM_TITLE}' (exam_id={exam_id}, 3 soru, 100 puan).")
    print("Eğitmen uygulamasını açıp Sınavlar sekmesinden yayınlayabilirsiniz.")
    return exam_id


if __name__ == "__main__":
    seed()
