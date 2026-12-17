"""
db/reports.py
Raporlama (yalnızca eğitmen tarafı).

  exam_report(exam_id)            -> sınav özeti: genel, sınıf bazlı, öğrenci bazlı, soru bazlı
  answer_report_html(answer)      -> bir KOD cevabının tek raporu: derleme + test + karmaşıklık + puan
  exam_report_html(exam_id)       -> tüm sınavın raporu (HTML, tarayıcıda açılır / yazdırılır)
  exam_report_csv(exam_id)        -> öğrenci bazlı tablo (Excel için)

Sınıf adı boş olan öğrenciler "Sınıfsız" grubunda toplanır.
"""

import csv
import html
import io
from datetime import datetime

from common.complexity_labels import CLASSES, match_score, normalize_label
from db import exams as exam_db
from db import question_bank as qb
from db import submissions as sub_db

NO_CLASS = "Sınıfsız"


# --------------------------------------------------------------------------
# Hesaplama
# --------------------------------------------------------------------------

def _avg(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def _count_classes(labels):
    counts = {}
    for label in labels:
        if label:
            counts[label] = counts.get(label, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: CLASSES.index(kv[0]) if kv[0] in CLASSES else 99))


def _student_row(sub, answers):
    code = [a for a in answers if a["type"] == qb.TYPE_CODE]
    done = [a for a in code if a["code_status"] in ("done", "manual")]
    tests_passed = sum(a["tests_passed"] or 0 for a in done)
    tests_total = sum(a["tests_total"] or 0 for a in done)

    comp_checks = []
    for a in done:
        for measured, expected in ((a["time_class"], a["expected_time"]),
                                   (a["space_class"], a["expected_space"])):
            m = match_score(measured, normalize_label(expected))
            if m is not None:
                comp_checks.append(m)
    return {
        "submission_id": sub["id"],
        "student_id": sub["student_id"],
        "username": sub["username"],
        "full_name": sub["full_name"],
        "class_name": sub["class_name"] or NO_CLASS,
        "submitted_at": sub["submitted_at"],
        "score": sub["total_score"],
        "max_score": sub["max_score"],
        "percent": (100.0 * sub["total_score"] / sub["max_score"]) if sub["max_score"] else 0.0,
        "question_count": len(answers),
        "correct_count": sum(1 for a in answers if a["is_correct"]),
        "mcq_correct": sum(1 for a in answers if a["type"] == qb.TYPE_MULTIPLE_CHOICE and a["is_correct"]),
        "mcq_total": sum(1 for a in answers if a["type"] == qb.TYPE_MULTIPLE_CHOICE),
        "code_total": len(code),
        "code_evaluated": len(done),
        "code_evaluating": sum(1 for a in code if a["code_status"] == "pending"),
        "tests_passed": tests_passed,
        "tests_total": tests_total,
        "test_rate": (100.0 * tests_passed / tests_total) if tests_total else None,
        "exec_ms": _avg([a["exec_ms"] for a in done]),
        "max_exec_ms": max([a["exec_ms"] for a in done if a["exec_ms"] is not None], default=None),
        "peak_kb": max([a["peak_kb"] for a in done if a["peak_kb"] is not None], default=None),
        "time_classes": [a["time_class"] for a in done],
        "space_classes": [a["space_class"] for a in done],
        "complexity_ok": (100.0 * sum(comp_checks) / len(comp_checks)) if comp_checks else None,
        "pending": sub["pending_count"],
    }


def _group_stats(name, rows):
    """Bir sınıfın (ya da tüm sınavın) özet istatistikleri."""
    n = len(rows)
    total_q = sum(r["question_count"] for r in rows)
    tests_p = sum(r["tests_passed"] for r in rows)
    tests_t = sum(r["tests_total"] for r in rows)
    return {
        "name": name,
        "student_count": n,
        "avg_score": _avg([r["score"] for r in rows]),
        "max_score": rows[0]["max_score"] if rows else 0,
        "avg_percent": _avg([r["percent"] for r in rows]),
        "highest": max((r["score"] for r in rows), default=None),
        "lowest": min((r["score"] for r in rows), default=None),
        "correct_rate": (100.0 * sum(r["correct_count"] for r in rows) / total_q) if total_q else None,
        "avg_correct": _avg([r["correct_count"] for r in rows]),
        "question_count": rows[0]["question_count"] if rows else 0,
        "test_rate": (100.0 * tests_p / tests_t) if tests_t else None,
        "avg_exec_ms": _avg([r["exec_ms"] for r in rows]),
        "avg_peak_kb": _avg([r["peak_kb"] for r in rows]),
        "complexity_ok": _avg([r["complexity_ok"] for r in rows]),
        "time_classes": _count_classes([c for r in rows for c in r["time_classes"]]),
        "space_classes": _count_classes([c for r in rows for c in r["space_classes"]]),
    }


def exam_report(exam_id):
    exam = exam_db.get_exam(exam_id)
    if exam is None:
        raise ValueError("Sınav bulunamadı.")
    subs = sub_db.list_submissions(exam_id)
    students, per_question = [], {}
    all_answers = {}
    for sub in subs:
        answers = sub_db.get_submission_answers(sub["id"])
        all_answers[sub["id"]] = answers
        students.append(_student_row(sub, answers))
        for a in answers:
            pq = per_question.setdefault(a["question_id"], {
                "question_id": a["question_id"], "position": a["position"], "type": a["type"],
                "text": a["text"], "points": a["points"], "answered": 0, "correct": 0,
                "score_sum": 0.0, "count": 0, "tests_passed": 0, "tests_total": 0,
                "time_classes": [], "space_classes": [],
            })
            pq["count"] += 1
            pq["answered"] += 1 if a["given_answer"] is not None else 0
            pq["correct"] += 1 if a["is_correct"] else 0
            pq["score_sum"] += a["score"] or 0
            if a["type"] == qb.TYPE_CODE:
                pq["tests_passed"] += a["tests_passed"] or 0
                pq["tests_total"] += a["tests_total"] or 0
                pq["time_classes"].append(a["time_class"])
                pq["space_classes"].append(a["space_class"])

    by_class = {}
    for row in students:
        by_class.setdefault(row["class_name"], []).append(row)
    classes = [_group_stats(name, rows) for name, rows in sorted(by_class.items())]

    questions = []
    for pq in sorted(per_question.values(), key=lambda q: q["position"] or 0):
        pq["correct_rate"] = 100.0 * pq["correct"] / pq["count"] if pq["count"] else None
        pq["avg_score"] = pq["score_sum"] / pq["count"] if pq["count"] else None
        pq["test_rate"] = (100.0 * pq["tests_passed"] / pq["tests_total"]) if pq["tests_total"] else None
        pq["time_classes"] = _count_classes(pq["time_classes"])
        pq["space_classes"] = _count_classes(pq["space_classes"])
        questions.append(pq)

    return {
        "exam": {"id": exam["id"], "title": exam["title"], "status": exam["status"],
                 "duration_minutes": exam["duration_minutes"], "start_time": exam["start_time"],
                 "question_count": exam["question_count"], "total_points": exam["total_points"]},
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "overall": _group_stats("Tüm sınıflar", students),
        "classes": classes,
        "students": students,
        "questions": questions,
        "_answers": all_answers,     # HTML detay raporu için (dış dünyaya verilmez)
    }


# --------------------------------------------------------------------------
# Biçimlendirme yardımcıları
# --------------------------------------------------------------------------

def _e(x):
    return html.escape("" if x is None else str(x))


def _num(x, digits=1, suffix=""):
    if x is None:
        return "-"
    return f"{x:.{digits}f}{suffix}"


def _fmt_kb(kb):
    if kb is None:
        return "-"
    return f"{kb / 1024:.1f} MB" if kb >= 1024 else f"{kb:.0f} KB"


def _counts_text(counts):
    return ", ".join(f"{k} ×{v}" for k, v in counts.items()) or "-"


STATUS_TR = {"passed": "Geçti", "failed": "Yanlış çıktı", "timeout": "Süre aşıldı",
             "crash": "Çalışma hatası", "memory": "Bellek aşıldı", "output_limit": "Çıktı çok uzun"}


# --------------------------------------------------------------------------
# Tek bir kod cevabının raporu: derleme + test + karmaşıklık (+ puan dökümü)
# --------------------------------------------------------------------------

def answer_report_html(answer):
    """answer: sub_db.get_submission_answers() satırı (kod sorusu). Qt'nin RichText alt kümesiyle
    ve tarayıcıyla uyumlu HTML parçası döner."""
    report = answer.get("report")
    status = answer.get("code_status")
    if status == "pending":
        return "<p><b>Değerlendiriliyor...</b> Sonuç birkaç saniye içinde burada görünür.</p>"
    if not report:
        return "<p>Bu cevap için rapor yok (cevap boş olabilir).</p>"
    if "error" in report and "compile" not in report:
        return ("<p style='color:#B3261E'><b>Otomatik değerlendirme yapılamadı:</b> "
                f"{_e(report['error'])}</p><p>Cevabı elle puanlayabilirsiniz.</p>")

    out = []
    comp = report["compile"]
    mark = "<span style='color:#1E7A46'>✓ Başarılı</span>" if comp["ok"] else \
        "<span style='color:#B3261E'>✗ Hata</span>"
    out.append(f"<h3>1. Derleme</h3><p>{mark} &nbsp; Derleyici: {_e(comp['compiler'])}, "
               f"{_e(comp['ms'])} ms</p>")
    if comp.get("errors"):
        out.append(f"<pre style='color:#B3261E'>{_e(comp['errors'])}</pre>")
    elif comp.get("warnings"):
        out.append(f"<pre style='color:#B45309'>{_e(comp['warnings'])}</pre>")

    out.append(f"<h3>2. Test senaryoları: {report['passed']} / {report['total']} geçti</h3>")
    if report["tests"]:
        out.append("<table border='1' cellspacing='0' cellpadding='4'>"
                   "<tr><th>Test</th><th>Tür</th><th>Sonuç</th><th>Süre</th><th>Bellek</th></tr>")
        for t in report["tests"]:
            color = "#1E7A46" if t["status"] == "passed" else "#B3261E"
            out.append(f"<tr><td>{_e(t['name'])}</td><td>{'Örnek' if t['sample'] else 'Gizli'}</td>"
                       f"<td style='color:{color}'>{_e(STATUS_TR.get(t['status'], t['status']))}</td>"
                       f"<td>{t['time_ms']:.0f} ms</td><td>{_fmt_kb(t['peak_kb'])}</td></tr>")
        out.append("</table>")
        failing = [t for t in report["tests"] if t["status"] == "failed"][:3]
        for t in failing:
            out.append(f"<p><b>{_e(t['name'])}</b> beklenen / gerçek çıktı:</p>"
                       f"<pre>{_e(t['expected'])}</pre><pre style='color:#B3261E'>{_e(t['actual'])}</pre>")
    elif not comp["ok"]:
        out.append("<p>Kod derlenemediği için test çalıştırılmadı.</p>")

    out.append("<h3>3. Karmaşıklık analizi</h3>")
    cx = report.get("complexity")
    if not cx:
        reason = ("Bu soru için analiz kapalı." if answer.get("size_kind") in (None, "none")
                  else "Hiçbir test geçmediği için ölçülmedi.")
        out.append(f"<p>{reason}</p>")
    elif not cx.get("ok"):
        out.append(f"<p style='color:#B45309'>Ölçülemedi: {_e(cx.get('stopped'))}</p>")
    else:
        score = report.get("score") or {}
        rows = (("Zaman", cx["time"], cx.get("expected_time"), answer.get("claim_time"),
                 score.get("time_match")),
                ("Yer (bellek)", cx["space"], cx.get("expected_space"), answer.get("claim_space"),
                 score.get("space_match")))
        out.append("<table border='1' cellspacing='0' cellpadding='4'><tr><th></th>"
                   "<th>Eğitmen beklentisi</th><th>Ölçülen</th><th>Öğrenci beyanı</th>"
                   "<th>Uygunluk</th></tr>")
        for name, block, expected, claim, match in rows:
            verdict = "-" if match is None else {1.0: "Uygun", 0.5: "Bir sınıf kötü"}.get(match, "Uygun değil")
            out.append(f"<tr><td><b>{name}</b></td><td>{_e(expected or 'belirtilmedi')}</td>"
                       f"<td><b>{_e(block['measured'])}</b></td><td>{_e(claim or '-')}</td>"
                       f"<td>{verdict}</td></tr>")
        out.append("</table>")
        out.append(f"<p>Zaman: {_e(cx['time']['note'])}<br>Yer: {_e(cx['space']['note'])}"
                   + (f"<br>Ölçüm şuradan sonra durdu: {_e(cx.get('stopped'))}" if cx.get("stopped") else "")
                   + "</p>")
        samples_t, samples_s = cx["time"]["samples"], cx["space"]["samples"]
        if samples_t:
            out.append("<table border='1' cellspacing='0' cellpadding='3'><tr><th>Girdi boyutu n</th>"
                       "<th>Toplam süre (ms)</th><th>Net süre (ms)</th><th>Bellek (KB)</th>"
                       "<th>Net bellek (KB)</th></tr>")
            for st, ss in zip(samples_t, samples_s):
                out.append(f"<tr><td>{st['n']}</td><td>{st['value']}</td><td>{st['net']}</td>"
                           f"<td>{ss['value']:.0f}</td><td>{ss['net']:.0f}</td></tr>")
            out.append("</table><p style='color:#5B6677'>Net = taban (en küçük girdi) ölçümü çıkarılmış değer."
                       "</p>")

    score = report.get("score")
    if score:
        w = score["weights"]
        out.append("<h3>4. Puan dökümü</h3><table border='1' cellspacing='0' cellpadding='4'>"
                   "<tr><th>Bileşen</th><th>Ağırlık</th><th>Puan</th></tr>"
                   f"<tr><td>Doğruluk ({report['passed']}/{report['total']} test)</td>"
                   f"<td>%{w['correct']:g}</td><td>{score['correct']:g}</td></tr>"
                   f"<tr><td>Zaman karmaşıklığı</td><td>%{w['time']:g}</td>"
                   f"<td>{'-' if score['time'] is None else format(score['time'], 'g')}</td></tr>"
                   f"<tr><td>Yer karmaşıklığı</td><td>%{w['space']:g}</td>"
                   f"<td>{'-' if score['space'] is None else format(score['space'], 'g')}</td></tr>"
                   f"<tr><td><b>Toplam</b></td><td></td><td><b>{score['total']:g} / {score['max']:g}</b></td></tr>"
                   "</table>")
    return "".join(out)


# --------------------------------------------------------------------------
# Sınav raporu (HTML / CSV)
# --------------------------------------------------------------------------

_CSS = ("body{font-family:Segoe UI,Arial,sans-serif;margin:32px;color:#1B2433}"
        "h1{font-size:26px}h2{margin-top:32px;border-bottom:2px solid #1F5FBF;padding-bottom:4px}"
        "h3{margin:14px 0 6px}table{border-collapse:collapse;margin:8px 0}"
        "th,td{border:1px solid #D3D9E3;padding:5px 10px;text-align:left}th{background:#F2F4F8}"
        "pre{background:#F7F9FC;border:1px solid #D3D9E3;padding:8px;overflow:auto}"
        ".muted{color:#5B6677}")


def _group_row(g):
    return (f"<tr><td>{_e(g['name'])}</td><td>{g['student_count']}</td>"
            f"<td>{_num(g['avg_score'], 2)} / {g['max_score']:g}</td><td>{_num(g['avg_percent'], 1, '%')}</td>"
            f"<td>{_num(g['highest'], 2)} / {_num(g['lowest'], 2)}</td>"
            f"<td>{_num(g['avg_correct'], 1)} / {g['question_count']}</td>"
            f"<td>{_num(g['correct_rate'], 1, '%')}</td><td>{_num(g['test_rate'], 1, '%')}</td>"
            f"<td>{_num(g['avg_exec_ms'], 0, ' ms')}</td><td>{_fmt_kb(g['avg_peak_kb'])}</td>"
            f"<td>{_num(g['complexity_ok'], 0, '%')}</td>"
            f"<td>{_e(_counts_text(g['time_classes']))}</td><td>{_e(_counts_text(g['space_classes']))}</td></tr>")


def exam_report_html(exam_id, include_details=True):
    r = exam_report(exam_id)
    ex = r["exam"]
    head = ("<tr><th>Sınıf</th><th>Öğrenci</th><th>Ort. puan</th><th>Ort. %</th><th>En yüksek / düşük</th>"
            "<th>Ort. doğru soru</th><th>Doğruluk oranı</th><th>Test geçme oranı</th>"
            "<th>Ort. süre</th><th>Ort. bellek</th><th>Karmaşıklık uygunluğu</th>"
            "<th>Zaman sınıfları</th><th>Yer sınıfları</th></tr>")
    parts = [f"<html><head><meta charset='utf-8'><title>{_e(ex['title'])} - Rapor</title>"
             f"<style>{_CSS}</style></head><body>",
             f"<h1>Sınav raporu: {_e(ex['title'])}</h1>",
             f"<p class='muted'>Süre: {ex['duration_minutes']} dk &nbsp; Soru: {ex['question_count']} "
             f"&nbsp; Toplam puan: {ex['total_points']:g} &nbsp; Rapor zamanı: {r['generated_at']}</p>",
             "<h2>Genel ve sınıf bazlı özet</h2><table>", head, _group_row(r["overall"])]
    parts += [_group_row(g) for g in r["classes"]]
    parts.append("</table>")

    parts.append("<h2>Öğrenci bazlı sonuçlar</h2><table><tr><th>Öğrenci</th><th>Sınıf</th><th>Puan</th>"
                 "<th>Doğru soru</th><th>Test geçen</th><th>En uzun çalışma</th><th>En yüksek bellek</th>"
                 "<th>Zaman sınıfı</th><th>Yer sınıfı</th><th>Karmaşıklık uygunluğu</th></tr>")
    for s in r["students"]:
        parts.append(
            f"<tr><td>{_e(s['full_name'])}</td><td>{_e(s['class_name'])}</td>"
            f"<td>{s['score']:g} / {s['max_score']:g}</td><td>{s['correct_count']} / {s['question_count']}</td>"
            f"<td>{s['tests_passed']} / {s['tests_total']}</td><td>{_num(s['max_exec_ms'], 0, ' ms')}</td>"
            f"<td>{_fmt_kb(s['peak_kb'])}</td><td>{_e(', '.join(c for c in s['time_classes'] if c) or '-')}</td>"
            f"<td>{_e(', '.join(c for c in s['space_classes'] if c) or '-')}</td>"
            f"<td>{_num(s['complexity_ok'], 0, '%')}</td></tr>")
    parts.append("</table>")

    parts.append("<h2>Soru bazlı sonuçlar</h2><table><tr><th>#</th><th>Tür</th><th>Soru</th><th>Doğru oranı</th>"
                 "<th>Ort. puan</th><th>Test geçme</th><th>Zaman sınıfları</th><th>Yer sınıfları</th></tr>")
    for q in r["questions"]:
        parts.append(
            f"<tr><td>{q['position']}</td><td>{_e(qb.TYPE_LABELS[q['type']])}</td>"
            f"<td>{_e(' '.join(q['text'].split())[:90])}</td><td>{_num(q['correct_rate'], 0, '%')}</td>"
            f"<td>{_num(q['avg_score'], 2)} / {q['points']:g}</td><td>{_num(q['test_rate'], 0, '%')}</td>"
            f"<td>{_e(_counts_text(q['time_classes']))}</td><td>{_e(_counts_text(q['space_classes']))}</td></tr>")
    parts.append("</table>")

    if include_details:
        parts.append("<h2>Kod cevapları: derleme, test ve karmaşıklık raporları</h2>")
        for s in r["students"]:
            for a in r["_answers"][s["submission_id"]]:
                if a["type"] != qb.TYPE_CODE or a["given_answer"] is None:
                    continue
                parts.append(f"<h3>{_e(s['full_name'])} ({_e(s['class_name'])}): Soru {a['position']}</h3>")
                parts.append(answer_report_html(a))
                parts.append(f"<details><summary>Gönderilen kod</summary><pre>{_e(a['given_answer'])}</pre></details>")
    parts.append("</body></html>")
    return "".join(parts)


def exam_report_csv(exam_id):
    r = exam_report(exam_id)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Ogrenci", "Kullanici adi", "Sinif", "Gonderim", "Puan", "Maks puan", "Yuzde",
                "Dogru soru", "Toplam soru", "Gecen test", "Toplam test", "Test orani %",
                "Ort sure ms", "Maks sure ms", "Maks bellek KB", "Zaman sinifi", "Yer sinifi",
                "Karmasiklik uygunlugu %"])
    for s in r["students"]:
        w.writerow([s["full_name"], s["username"], s["class_name"], s["submitted_at"],
                    f"{s['score']:g}", f"{s['max_score']:g}", f"{s['percent']:.1f}",
                    s["correct_count"], s["question_count"], s["tests_passed"], s["tests_total"],
                    _num(s["test_rate"], 1), _num(s["exec_ms"], 0), _num(s["max_exec_ms"], 0),
                    _num(s["peak_kb"], 0), "|".join(c for c in s["time_classes"] if c),
                    "|".join(c for c in s["space_classes"] if c), _num(s["complexity_ok"], 0)])
    return buf.getvalue()
