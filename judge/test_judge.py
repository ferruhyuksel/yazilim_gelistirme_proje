"""
judge/test_judge.py
Yargılama motoru testleri: derleme, çalıştırma, test senaryoları, zaman/yer karmaşıklığı
analizi ve ağırlıklı puanlama.

Çalıştırma (proje kökünden):
    python -m judge.test_judge
"""

import math
import tempfile

from judge import complexity as cx
from judge import compiler, grader, runner


def _assert(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print(f"[OK] {msg}")


def test_labels_and_scoring():
    _assert(cx.normalize_label("o(n^2)") == "O(n²)", "normalize_label O(n^2) -> O(n²)")
    _assert(cx.normalize_label("O(N log N)") == "O(n log n)", "normalize_label O(N log N)")
    _assert(cx.normalize_label("O(1)") == "O(1)", "normalize_label O(1)")
    _assert(cx.normalize_label("bilinmeyen") is None, "normalize_label bilinmeyen -> None")

    _assert(cx.match_score("O(1)", "O(n)") == 1.0, "Beklenenden iyi karmaşıklık -> 1.0")
    _assert(cx.match_score("O(n)", "O(n)") == 1.0, "Beklenenle aynı karmaşıklık -> 1.0")
    _assert(cx.match_score("O(n log n)", "O(n)") == 0.5, "Bir sınıf kötü karmaşıklık -> 0.5")
    _assert(cx.match_score("O(n²)", "O(n)") == 0.0, "İki sınıf kötü karmaşıklık -> 0.0")

    # Yapay eğrilerle sınıflandırıcı testi
    ns = [64, 128, 256, 512, 1024, 2048]
    for expected, fn in (
        ("O(1)", lambda n: 20.0),
        ("O(n)", lambda n: 0.1 * n),
        ("O(n log n)", lambda n: 0.02 * n * math.log2(n)),
        ("O(n²)", lambda n: 0.001 * n * n),
    ):
        pts = [(n, fn(n)) for n in ns]
        label, _, _ = cx.classify(pts, floor=4.0, models=cx._models())
        _assert(label == expected, f"Yapay eğri sınıflandırma: {expected} -> {label}")

    # Puanlama testi
    q = {"w_correct": 60, "w_time": 20, "w_space": 20}
    rep_full = {
        "passed": 4, "total": 4,
        "complexity": {
            "ok": True,
            "expected_time": "O(n)", "expected_space": "O(1)",
            "time": {"measured": "O(n)"}, "space": {"measured": "O(1)"},
        },
    }
    b1 = grader.compute_score(rep_full, q, 50.0)
    _assert(b1["total"] == 50.0, f"Tam test + uygun karmaşıklık = {b1['total']}/50")

    rep_slow = {
        "passed": 2, "total": 4,
        "complexity": {
            "ok": True,
            "expected_time": "O(n)", "expected_space": "O(1)",
            "time": {"measured": "O(n²)"}, "space": {"measured": "O(1)"},
        },
    }
    b2 = grader.compute_score(rep_slow, q, 50.0)
    # 50 * 0.6 * 0.5 + 0 + 50 * 0.2 * 1.0 * 0.5 = 15 + 5 = 20
    _assert(b2["total"] == 20.0, f"Yarım test + kötü zaman + iyi yer = {b2['total']}/50")

    # Beklenen karmaşıklık yoksa ağırlık doğruluğa eklenir
    rep_no_cx = {"passed": 3, "total": 4, "complexity": None}
    b3 = grader.compute_score(rep_no_cx, q, 40.0)
    _assert(b3["total"] == 30.0, f"Karmaşıklık yoksa tüm ağırlık doğrulukta = {b3['total']}/40")


def test_real_c_compiler():
    info = compiler.find_compiler(refresh=True)
    if info is None:
        print("[ATLANDI] Sistemde C derleyicisi bulunamadı; gerçek derleme testleri atlandı.")
        return
    print(f"--- Gerçek C derleyici testleri ({info.name}) ---")

    # 1. Derleme hatası
    with tempfile.TemporaryDirectory() as d:
        res = compiler.compile_c("int main(void) { int x = ; return 0; }", d)
        _assert(not res.ok and bool(res.errors), "Söz dizimi hatası derlemede yakalandı")

    # Derleyici önbelleği ısıtma: bir kez çalışır, başarıyla biter
    compiler.warm_up(background=False)
    status = compiler.warm_up_status()
    _assert(status["done"] and status["ok"], f"Derleyici önbelleği hazırlandı ({status['ms']} ms)")
    compiler.warm_up(background=False)   # ikinci çağrı yeniden derlemez
    _assert(compiler.warm_up_status() == status, "Önbellek ısıtma süreç başına bir kez çalıştı")

    # zig'in geçici önbellek hatası yeniden denenir; öğrencinin söz dizimi hatası denenmez
    if compiler.find_compiler().family == "zig":
        import subprocess
        real_run = subprocess.run
        calls = {"n": 0}

        def flaky_run(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                return subprocess.CompletedProcess(
                    args[0], 1, b"", b"error: sub-compilation of mingw-w64 libmingw32.lib failed\n"
                                     b"note: checking cache failed: manifest_create Unexpected\n")
            return real_run(*args, **kwargs)

        compiler.subprocess.run = flaky_run
        try:
            with tempfile.TemporaryDirectory() as d:
                ok = compiler.compile_c("int main(void) { return 0; }\n", d)
            calls["n"] = 99   # sonraki çağrılar gerçek derleyiciye gider
            with tempfile.TemporaryDirectory() as d:
                bad = compiler.compile_c("int main(void) { int x = ; }\n", d)
        finally:
            compiler.subprocess.run = real_run
        _assert(ok.ok, "zig önbellek hatası yeniden denenince derleme başarılı oldu")
        _assert(not bad.ok and calls["n"] == 100, "Öğrencinin söz dizimi hatası yeniden denenmedi")

    # 2. Doğru çalışan program + test senaryoları + O(n) zaman / O(1) yer
    code_linear = r"""
#include <stdio.h>
int main(void) {
    int n;
    if (scanf("%d", &n) != 1) return 0;
    long long s = 0;
    for (int i = 0; i < n; i++) {
        long long x;
        scanf("%lld", &x);
        s += x;
    }
    printf("%lld\n", s);
    return 0;
}
"""
    tests = [
        {"input": "3\n1 2 3\n", "expected_output": "6\n", "is_sample": True},
        {"input": "4\n10 20 30 40\n", "expected_output": "100\n", "is_sample": False},
    ]
    q = {"size_kind": cx.KIND_ARRAY, "expected_time": "O(n)", "expected_space": "O(1)",
         "w_correct": 60, "w_time": 20, "w_space": 20}
    rep = grader.evaluate(code_linear, q, tests, analyze_complexity=True)
    _assert(rep["compile"]["ok"], "Doğru C kodu derlendi")
    _assert(rep["passed"] == 2 and rep["total"] == 2, f"Testler geçti ({rep['passed']}/{rep['total']})")
    _assert(rep["complexity"] is not None and rep["complexity"]["ok"], "Karmaşıklık analizi tamamlandı")
    t_lin = rep["complexity"]["time"]["measured"]
    s_lin = rep["complexity"]["space"]["measured"]
    _assert(t_lin in ("O(1)", "O(n)", "O(n log n)"), f"Doğrusal kod zaman sınıfı: {t_lin}")
    _assert(s_lin == "O(1)", f"Sabit bellekli kod yer sınıfı: {s_lin}")

    # 3. O(n²) zaman + O(n) bellekli kod
    code_quad = r"""
#include <stdio.h>
#include <stdlib.h>
int main(void) {
    int n;
    if (scanf("%d", &n) != 1) return 0;
    long long *a = (long long*)malloc((size_t)n * sizeof(long long) * 8);
    if (!a) return 1;
    long long s = 0;
    for (int i = 0; i < n; i++) {
        scanf("%lld", &a[i]);
        a[i + n] = a[i];
        s += a[i];
    }
    volatile long long sink = 0;
    for (int i = 0; i < n; i++)
        for (int j = 0; j < n; j++)
            sink += (i ^ j);
    printf("%lld\n", s);
    free(a);
    return 0;
}
"""
    rep2 = grader.evaluate(code_quad, q, tests, analyze_complexity=True)
    _assert(rep2["compile"]["ok"] and rep2["passed"] == 2, "O(n²) kod derlendi ve testleri geçti")
    t_quad = rep2["complexity"]["time"]["measured"]
    _assert(t_quad in ("O(n²)", "O(n³)"), f"Karesel kod zaman sınıfı: {t_quad}")
    # Süre sınırına erken takılan yavaş kodun O(n) belleği ek bellek ölçümüyle yakalanmalı
    s_quad = rep2["complexity"]["space"]["measured"]
    _assert(s_quad == "O(n)", f"Yavaş kodun dizi belleği ek ölçümle bulundu: {s_quad}")

    # 3b. O(n²) zaman ama diziyi saklamayan (sabit bellekli) kod: ek ölçüm yanlış alarm vermemeli
    code_quad_const = r"""
#include <stdio.h>
int main(void) {
    int n;
    if (scanf("%d", &n) != 1) return 0;
    long long s = 0, x;
    for (int i = 0; i < n; i++) { scanf("%lld", &x); s += x; }
    volatile long long sink = 0;
    for (int i = 0; i < n; i++)
        for (int j = 0; j < n; j++)
            sink += (i ^ j);
    printf("%lld\n", s);
    return 0;
}
"""
    rep3 = grader.evaluate(code_quad_const, q, tests, analyze_complexity=True)
    s_const = rep3["complexity"]["space"]["measured"]
    _assert(s_const == "O(1)", f"Diziyi saklamayan yavaş kodun yer sınıfı: {s_const}")

    # 4. Sonsuz döngü -> timeout
    code_inf = "int main(void) { while (1) {} return 0; }\n"
    with tempfile.TemporaryDirectory() as d:
        c = compiler.compile_c(code_inf, d)
        _assert(c.ok, "Sonsuz döngü kodu derlendi")
        r = runner.run_program(c.exe_path, "", timeout=0.4)
        _assert(r.status == runner.STATUS_TIMEOUT, f"Sonsuz döngü zaman aşımında kesildi ({r.status})")


def main():
    test_labels_and_scoring()
    test_real_c_compiler()
    print("\nTüm judge testleri geçti.")


if __name__ == "__main__":
    main()
