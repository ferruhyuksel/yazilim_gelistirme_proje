"""
judge/grader.py
Bir C çözümünü uçtan uca değerlendirir: derle -> test senaryolarını çalıştır ->
(isteğe bağlı) zaman/yer karmaşıklığını ölç -> puanla.

Puanlama (compute_score), sorunun sınavdaki puanı P için:
    doğruluk  = P * w_doğruluk/100 * (geçen/toplam test)
    zaman     = P * w_zaman/100    * uygunluk_zaman * (geçen/toplam)
    yer       = P * w_yer/100      * uygunluk_yer   * (geçen/toplam)
    uygunluk  = 1.0 (ölçülen <= beklenen), 0.5 (bir sınıf kötü), 0.0 (daha kötü)
Beklenen karmaşıklık tanımlı olmayan ya da ölçülemeyen bir parçanın ağırlığı doğruluğa
eklenir (öğrenci eğitmenin hatası yüzünden puan kaybetmesin). Karmaşıklık puanı geçen test
oranıyla çarpılır: hiç doğru çalışmayan hızlı kod karmaşıklık puanı almaz.
"""

import shutil
import tempfile

from judge import complexity as cx
from judge.compiler import compile_c, describe
from judge.runner import STATUS_OK, run_program

TEST_TIME_LIMIT = 2.0
SHOW_LIMIT = 600     # raporda gösterilen girdi/çıktı en fazla bu kadar karakter

STATUS_LABELS = {
    "passed": "Geçti", "failed": "Yanlış çıktı", "timeout": "Süre aşıldı",
    "crash": "Çalışma hatası", "memory": "Bellek aşıldı", "output_limit": "Çıktı çok uzun",
}


def _lines(text):
    rows = [row.rstrip() for row in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while rows and not rows[-1]:
        rows.pop()
    return rows


def outputs_match(actual, expected):
    """Satır sonu boşlukları ve sondaki boş satırlar önemsiz."""
    return _lines(actual) == _lines(expected)


def _clip(text):
    text = text or ""
    return text if len(text) <= SHOW_LIMIT else text[:SHOW_LIMIT] + "…"


def run_tests(exe_path, tests):
    results = []
    for i, test in enumerate(tests, 1):
        r = run_program(exe_path, test["input"], timeout=TEST_TIME_LIMIT)
        if r.status == STATUS_OK:
            status = "passed" if outputs_match(r.stdout, test["expected_output"]) else "failed"
        else:
            status = r.status
        results.append({
            "name": f"Test {i}", "sample": bool(test.get("is_sample")), "status": status,
            "time_ms": round(r.wall_ms, 1), "peak_kb": round(r.peak_kb, 1),
            "input": _clip(test["input"]), "expected": _clip(test["expected_output"]),
            "actual": _clip(r.stdout),
        })
    return results


def evaluate(code, question, tests, analyze_complexity=True, progress=None):
    """Tam değerlendirme raporunu (sözlük) döner. Hata fırlatmaz."""
    report = {
        "compile": {"ok": False, "errors": "", "compiler": describe() or "-", "ms": 0,
                    "warnings": ""},
        "tests": [], "passed": 0, "total": len(tests), "complexity": None,
        "max_time_ms": 0.0, "max_peak_kb": 0.0,
    }
    workdir = tempfile.mkdtemp(prefix="sinav_")
    try:
        comp = compile_c(code, workdir)
        report["compile"] = {"ok": comp.ok, "errors": comp.errors, "compiler": comp.compiler,
                             "ms": comp.ms, "warnings": comp.warnings}
        if not comp.ok:
            return report

        if progress:
            progress("Test senaryoları çalıştırılıyor")
        report["tests"] = run_tests(comp.exe_path, tests)
        report["passed"] = sum(1 for t in report["tests"] if t["status"] == "passed")
        if report["tests"]:
            report["max_time_ms"] = max(t["time_ms"] for t in report["tests"])
            report["max_peak_kb"] = max(t["peak_kb"] for t in report["tests"])

        kind = question.get("size_kind") or cx.KIND_NONE
        if analyze_complexity and kind != cx.KIND_NONE and report["passed"] > 0:
            if progress:
                progress("Karmaşıklık ölçülüyor")
            analysis = cx.analyze(cx.measure(comp.exe_path, kind))
            analysis["expected_time"] = cx.normalize_label(question.get("expected_time"))
            analysis["expected_space"] = cx.normalize_label(question.get("expected_space"))
            report["complexity"] = analysis
        return report
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def compute_score(report, question, points):
    """Rapor + soru ayarlarından puan dökümü üretir (saf fonksiyon, test edilebilir)."""
    total = report.get("total") or 0
    ratio = (report.get("passed", 0) / total) if total else 0.0
    w_c = float(question.get("w_correct", 100))
    w_t = float(question.get("w_time", 0))
    w_s = float(question.get("w_space", 0))

    analysis = report.get("complexity")
    t_match = s_match = None
    if analysis and analysis.get("ok"):
        t_match = cx.match_score(analysis["time"]["measured"], analysis.get("expected_time"))
        s_match = cx.match_score(analysis["space"]["measured"], analysis.get("expected_space"))

    eff_c = w_c + (0 if t_match is not None else w_t) + (0 if s_match is not None else w_s)
    correct = points * eff_c / 100.0 * ratio
    time_part = points * w_t / 100.0 * t_match * ratio if t_match is not None else None
    space_part = points * w_s / 100.0 * s_match * ratio if s_match is not None else None
    score = round(correct + (time_part or 0) + (space_part or 0), 2)
    score = min(score, points)
    return {
        "max": points, "total": score, "ratio": round(ratio, 4),
        "correct": round(correct, 2),
        "time": None if time_part is None else round(time_part, 2),
        "space": None if space_part is None else round(space_part, 2),
        "time_match": t_match, "space_match": s_match,
        "weights": {"correct": round(eff_c, 2), "time": w_t if t_match is not None else 0,
                    "space": w_s if s_match is not None else 0},
    }


def student_view(report):
    """Öğrenciye gösterilecek kısım: derleme + test sonuçları. Gizli testlerin girdisi,
    beklenen ve gerçek çıktısı ile karmaşıklık sonuçları İÇERMEZ."""
    tests = []
    for t in report.get("tests", []):
        item = {"name": t["name"], "sample": t["sample"], "status": t["status"],
                "label": STATUS_LABELS.get(t["status"], t["status"]), "time_ms": t["time_ms"]}
        if t["sample"]:
            item.update({"input": t["input"], "expected": t["expected"], "actual": t["actual"]})
        tests.append(item)
    comp = report["compile"]
    return {
        "compile": {"ok": comp["ok"], "errors": comp["errors"], "warnings": comp.get("warnings", ""),
                    "compiler": comp["compiler"]},
        "tests": tests, "passed": report["passed"], "total": report["total"],
    }
