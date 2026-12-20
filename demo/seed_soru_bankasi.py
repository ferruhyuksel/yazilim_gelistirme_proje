"""
demo/seed_soru_bankasi.py
demo/soru_bankasi.py içindeki 100 soruyu (kategorileriyle) soru bankasına ekler.

Çalıştırma (proje kök klasöründen):  python -m demo.seed_soru_bankasi
Exe ile:                              SinavSistemi.exe --soru-yukle

Tekrar çalıştırmak güvenlidir: aynı metinli soru zaten bankadaysa yeniden eklenmez.
Kod sorularında referans çözüm, cevap anahtarı alanında saklanır (öğrenciye gönderilmez).
"""

from db import database as db
from db import question_bank as qb
from demo import soru_bankasi as data


def _category_ids():
    existing = {c["name"]: c["id"] for c in qb.list_categories()}
    names = {item[0] for item in data.MULTIPLE_CHOICE + data.CLASSIC} | {data.CAT_CODE}
    for name in sorted(names):
        if name not in existing:
            existing[name] = qb.add_category(name)
    return existing


def seed(verbose=True):
    """Eksik soruları ekler. Döner: {'added', 'skipped', 'bank_total'}."""
    db.init_db()
    cats = _category_ids()
    existing_texts = {q["text"] for q in qb.list_questions()}
    added = skipped = 0

    def add(text, **kwargs):
        nonlocal added, skipped
        if text in existing_texts:
            skipped += 1
            return
        qb.add_question(text=text, **kwargs)
        existing_texts.add(text)
        added += 1

    for cat, text, options, answer in data.MULTIPLE_CHOICE:
        add(text, qtype=qb.TYPE_MULTIPLE_CHOICE, category_id=cats[cat], options=options,
            answer_key=answer, default_points=data.MC_POINTS)
    for cat, text, answer in data.CLASSIC:
        add(text, qtype=qb.TYPE_CLASSIC, category_id=cats[cat], answer_key=answer,
            default_points=data.CLASSIC_POINTS)
    for spec in data.code_question_specs():
        add(spec["text"], qtype=qb.TYPE_CODE, category_id=cats[data.CAT_CODE],
            answer_key=spec["reference"], default_points=data.CODE_POINTS,
            code_spec=spec["code_spec"])

    total = len(qb.list_questions())
    if verbose:
        print(f"Soru bankası: {added} soru eklendi, {skipped} soru zaten vardı. "
              f"Bankadaki toplam soru: {total}.")
    return {"added": added, "skipped": skipped, "bank_total": total}


if __name__ == "__main__":
    seed()
