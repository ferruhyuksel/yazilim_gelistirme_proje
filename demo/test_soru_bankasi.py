"""
demo/test_soru_bankasi.py
100 soruluk soru bankasının doğruluğunu sınar:
  - toplam 100 soru, metinler tekrarsız, şık ve cevap anahtarları geçerli
  - her kod sorusunun referans C çözümü derlenir, TÜM testleri geçer ve ölçülen zaman/yer
    karmaşıklığı eğitmenin beklediği sınırın içindedir (tam karmaşıklık puanı alır)
  - geçici veritabanına yükleme 100 soru ekler, ikinci yükleme hiçbir şey eklemez

Çalıştırma (proje kök klasöründen):  python -m demo.test_soru_bankasi
"""

import tempfile
from pathlib import Path

from common.complexity_labels import match_score, normalize_label
from db import database as d
from db import question_bank as qb
from demo import seed_soru_bankasi as seeder
from demo import soru_bankasi as data
from judge import compiler, grader


def _assert(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("[OK]", msg)


def main():
    _assert(data.TOTAL == 100, f"Toplam soru sayısı 100 ({len(data.MULTIPLE_CHOICE)} çoktan seçmeli, "
            f"{len(data.CLASSIC)} klasik, {len(data.CODE)} kodlama)")
    texts = [q[1] for q in data.MULTIPLE_CHOICE] + [q[1] for q in data.CLASSIC] + [q[0] for q in data.CODE]
    _assert(len(set(texts)) == len(texts), "Soru metinleri tekrarsız")
    for cat, text, options, answer in data.MULTIPLE_CHOICE:
        assert len(options) == 4 and len(set(options)) == 4, text
        assert 0 <= answer < len(options), text
    _assert(True, "Her çoktan seçmeli soruda 4 farklı şık ve geçerli bir doğru şık var")
    _assert(all(a.strip() for _, _, a in data.CLASSIC), "Her klasik sorunun beklenen cevabı dolu")

    _assert(compiler.find_compiler() is not None, "C derleyicisi hazır")
    for i, spec in enumerate(data.code_question_specs(), 1):
        cs = spec["code_spec"]
        q = {"size_kind": cs["size_kind"], "expected_time": cs["expected_time"],
             "expected_space": cs["expected_space"]}
        rep = grader.evaluate(spec["reference"], q, cs["tests"])
        title = spec["text"][:55] + "..."
        if not rep["compile"]["ok"]:
            raise AssertionError(f"Kod #{i} derlenmedi: {rep['compile']['errors']}")
        failed = [t for t in rep["tests"] if t["status"] != "passed"]
        if failed:
            raise AssertionError(f"Kod #{i} testleri geçmedi: {failed[0]}")
        c = rep["complexity"]
        t_meas, s_meas = c["time"]["measured"], c["space"]["measured"]
        t_ok = match_score(t_meas, normalize_label(cs["expected_time"])) == 1.0
        s_ok = match_score(s_meas, normalize_label(cs["expected_space"])) == 1.0
        _assert(t_ok and s_ok,
                f"Kod #{i:<2} 5/5 test, zaman {t_meas} (≤ {cs['expected_time']}), "
                f"yer {s_meas} (≤ {cs['expected_space']}) | {title}")

    with tempfile.TemporaryDirectory() as tmp:
        original = d.DB_PATH
        d.DB_PATH = Path(tmp) / "bank.db"
        try:
            first = seeder.seed(verbose=False)
            second = seeder.seed(verbose=False)
            cats = {c["name"]: c["question_count"] for c in qb.list_categories()}
        finally:
            d.DB_PATH = original
    _assert(first == {"added": 100, "skipped": 0, "bank_total": 100},
            f"Boş veritabanına 100 soru yüklendi ({len(cats)} kategori)")
    _assert(second == {"added": 0, "skipped": 100, "bank_total": 100},
            "İkinci yükleme soruları tekrar eklemedi")
    print("  Kategoriler:", ", ".join(f"{k}: {v}" for k, v in sorted(cats.items())))
    print("\nSoru bankası testleri geçti.")


if __name__ == "__main__":
    main()
