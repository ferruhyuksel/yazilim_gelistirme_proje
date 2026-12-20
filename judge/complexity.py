"""
judge/complexity.py
Ölçüme dayalı zaman ve yer (bellek) karmaşıklığı tahmini.

Yöntem: öğrenci programı giderek büyüyen girdi boyutlarıyla (n = başlangıç, ×2, ×2 ...)
çalıştırılır. Her boyutta çalışma süresi ve en yüksek bellek ölçülür. Boş/küçük girdideki
ölçüm (süreç başlatma maliyeti) çıkarılır. Sonra ölçülen değerler aday büyüme
fonksiyonlarına (1, log n, n, n log n, n², n³) logaritmik ölçekte uydurulur, en küçük
hatalı aday seçilir (hatalar yakınsa DAHA BASİT sınıf tercih edilir).

Bellek için ek ölçüm: yavaş (ör. O(n²)) bir program süre sınırına erken takıldığından küçük
girdilerde kalır ve O(n) bellek bile ölçüm eşiğini geçemez. Bu durumda büyütme bellek için
sürdürülür: program kısa bir süre sınırıyla çalıştırılır, süre dolunca öldürülür ve o ana kadarki
en yüksek bellek kaydedilir (girdiyi okuyup belleği ayırmak genelde ilk milisaniyelerde olur).
Bu noktalar yalnızca yer karmaşıklığında kullanılır, süre hesabına girmez.

Sınırlar (rapor için): ölçüm bir tahmindir. Çok hızlı programlar ölçüm gürültüsünün
altında kalır ve "O(1)" raporlanır (O(1) ile O(log n) ayırt edilemez). Süre ölçümü
bilgisayarın o anki yüküne duyarlıdır.
"""

import math
import random
import string
import time
from dataclasses import dataclass, field

from common.complexity_labels import (  # noqa: F401  (başka modüller buradan da alır)
    CLASSES, KIND_ARRAY, KIND_LABELS, KIND_N, KIND_NONE, KIND_STRING, SIZE_KINDS,
    match_score, normalize_label, rank,
)
from judge.runner import STATUS_OK, STATUS_TIMEOUT, run_program

_START = {KIND_N: 16, KIND_ARRAY: 256, KIND_STRING: 256}
_CAP = {KIND_N: 2 ** 30, KIND_ARRAY: 2 ** 20, KIND_STRING: 2 ** 20}

PER_RUN_TIMEOUT = 4.0     # ölçüm koşusu zaman aşımı (sn)
STOP_AFTER_MS = 700.0     # net süre bunu aşınca büyütmeyi bırak
TOTAL_BUDGET_S = 30.0     # bir analiz için toplam süre bütçesi
TIME_FLOOR_MS = 4.0       # bunun altındaki net süreler gürültü sayılır
MEM_FLOOR_KB = 128.0      # bunun altındaki net bellek farkı gürültü sayılır
MEM_PROBE_TIMEOUT = 1.0   # ek bellek ölçümünde bir koşunun süre sınırı (sn)
MEM_PROBE_MAX_RUNS = 6    # ek bellek ölçümünde en fazla koşu sayısı
MEM_PROBE_TARGET_KB = 8 * 1024   # net bellek bu kadarı geçince ek ölçüm yeterli


# ---------------------------------------------------------------------------
# Girdi üretimi
# ---------------------------------------------------------------------------

_input_cache = {}


def make_input(kind, n):
    key = (kind, n)
    if key in _input_cache:
        return _input_cache[key]
    rng = random.Random(1000003 + n)
    if kind == KIND_N:
        text = f"{n}\n"
    elif kind == KIND_ARRAY:
        text = f"{n}\n" + " ".join(str(rng.randint(0, 1_000_000)) for _ in range(n)) + "\n"
    elif kind == KIND_STRING:
        text = f"{n}\n" + "".join(rng.choices(string.ascii_lowercase, k=n)) + "\n"
    else:
        raise ValueError("Geçersiz girdi türü.")
    if len(_input_cache) > 12:
        _input_cache.clear()
    _input_cache[key] = text
    return text


# ---------------------------------------------------------------------------
# Ölçüm
# ---------------------------------------------------------------------------

@dataclass
class Measurement:
    kind: str
    points: list = field(default_factory=list)   # [(n, süre_ms, bellek_kb)]
    mem_points: list = field(default_factory=list)   # yalnızca bellek için ek ölçüm [(n, bellek_kb)]
    base_ms: float = 0.0
    base_kb: float = 0.0
    noise_ms: float = 0.0
    stopped: str = ""        # büyütmenin neden durduğu (insan okur)
    ok: bool = True          # en az bir ölçüm alınabildi mi


def measure(exe_path, kind, budget_s=TOTAL_BUDGET_S, progress=None):
    """Programı büyüyen girdilerle çalıştırır, Measurement döner."""
    result = Measurement(kind=kind)
    if kind not in _START:
        result.ok = False
        result.stopped = "Karmaşıklık analizi bu soru için kapalı."
        return result

    # Taban ölçümü: çok küçük girdi
    tiny = make_input(kind, 1 if kind != KIND_N else 1)
    base = [run_program(exe_path, tiny, timeout=PER_RUN_TIMEOUT) for _ in range(5)]
    if any(r.status != STATUS_OK for r in base):
        # Üretilen girdi programın beklediği biçimle uyuşmuyor ya da program çöküyor
        result.ok = False
        result.stopped = "Program en küçük analiz girdisinde bile çalışmadı."
        return result
    walls = [r.wall_ms for r in base]
    result.base_ms = min(walls)
    result.noise_ms = max(walls) - min(walls)
    result.base_kb = min(r.peak_kb for r in base)

    deadline = time.perf_counter() + budget_s
    n = _START[kind]
    cap = _CAP[kind]
    while n <= cap:
        if time.perf_counter() > deadline:
            result.stopped = "Zaman bütçesi doldu."
            break
        text = make_input(kind, n)
        prev_ms = result.points[-1][1] if result.points else 0.0
        reps = 3 if prev_ms < 100 else 1
        runs = []
        failed = None
        for _ in range(reps):
            r = run_program(exe_path, text, timeout=PER_RUN_TIMEOUT)
            if r.status != STATUS_OK:
                failed = r.status
                break
            runs.append(r)
        if failed:
            result.stopped = {
                "timeout": f"n={n} için süre aşıldı.",
                "memory": f"n={n} için bellek sınırı aşıldı.",
                "crash": f"n={n} için program çöktü.",
            }.get(failed, f"n={n} için program durdu ({failed}).")
            break
        wall = min(r.wall_ms for r in runs)
        peak = min(r.peak_kb for r in runs)
        result.points.append((n, wall, peak))
        if progress:
            progress(n, wall, peak)
        net = wall - result.base_ms
        if net > STOP_AFTER_MS:
            result.stopped = "Süre yeterince uzadı."
            break
        n *= 4 if net < 2.0 else 2
    else:
        result.stopped = "En büyük girdi boyutuna ulaşıldı."
        return result

    if result.points:
        # ek ölçüm için kısa bir ek süre: zaman bütçesi dolduğu için de bellek ölçülemeyebilir
        _probe_memory(exe_path, kind, result, n, cap,
                      max(deadline, time.perf_counter()) + MEM_PROBE_MAX_RUNS * MEM_PROBE_TIMEOUT)
    return result


def _probe_memory(exe_path, kind, result, n, cap, deadline):
    """Süre yüzünden büyütme erken durduysa bellek ölçümünü daha büyük girdilerle sürdürür.
    Koşu süre sınırında öldürülebilir; o ana kadarki en yüksek bellek kaydedilir."""
    if max(kb for _, _, kb in result.points) - result.base_kb >= MEM_PROBE_TARGET_KB:
        return   # bellek zaten yeterince büyüdü, ek ölçüme gerek yok
    n = max(n, result.points[-1][0] * 2)
    runs = 0
    while n <= cap and runs < MEM_PROBE_MAX_RUNS and time.perf_counter() < deadline:
        r = run_program(exe_path, make_input(kind, n), timeout=MEM_PROBE_TIMEOUT)
        runs += 1
        if r.status not in (STATUS_OK, STATUS_TIMEOUT):
            break   # bellek sınırı ya da çökme: bu boyuttan sonrası ölçülemez
        result.mem_points.append((n, r.peak_kb))
        if r.peak_kb - result.base_kb >= MEM_PROBE_TARGET_KB:
            break
        n *= 2


# ---------------------------------------------------------------------------
# Sınıflandırma
# ---------------------------------------------------------------------------

def _models(include_nlogn=True, include_cubic=True):
    models = [
        ("O(1)", lambda n: 1.0),
        ("O(log n)", lambda n: math.log2(n + 1.0)),
        ("O(n)", lambda n: float(n)),
    ]
    if include_nlogn:
        models.append(("O(n log n)", lambda n: n * math.log2(n + 1.0)))
    models.append(("O(n²)", lambda n: float(n) ** 2))
    if include_cubic:
        models.append(("O(n³)", lambda n: float(n) ** 3))
    return models


def classify(points, floor, models, tie_margin=0.12):
    """points: [(n, y)], y = taban çıkarılmış net değer. (sınıf, hata, kullanılan_nokta_sayısı) döner.
    Gürültü eşiğinin üstündeki noktalar kullanılır; yetersizse (None, ...) döner."""
    sig = [(n, y) for n, y in points if y >= floor]
    if len(sig) < 2:
        return None, 0.0, len(sig)
    if sig[-1][1] / sig[0][1] < 1.35 and sig[-1][0] / sig[0][0] >= 4:
        return "O(1)", 0.0, len(sig)

    scored = []
    for name, f in models:
        resid = [math.log(y) - math.log(f(n)) for n, y in sig]
        mu = sum(resid) / len(resid)
        err = math.sqrt(sum((r - mu) ** 2 for r in resid) / len(resid))
        scored.append((name, err))
    best_err = min(e for _, e in scored)
    # Hata farkı küçükse en basit (listede ilk) sınıf
    for name, err in scored:
        if err <= best_err + tie_margin:
            return name, err, len(sig)
    return scored[0][0], scored[0][1], len(sig)


def analyze(measurement):
    """Measurement -> {'time': {...}, 'space': {...}}  (her biri etiket, örnekler, not içerir)."""
    m = measurement
    out = {"kind": m.kind, "ok": m.ok, "stopped": m.stopped}
    if not m.ok:
        out["time"] = {"measured": None, "note": m.stopped, "samples": []}
        out["space"] = {"measured": None, "note": m.stopped, "samples": []}
        return out

    time_floor = max(TIME_FLOOR_MS, 3.0 * m.noise_ms)
    t_points = [(n, max(0.0, t - m.base_ms)) for n, t, _ in m.points]
    t_label, t_err, t_used = classify(t_points, time_floor, _models())
    if t_label is None:
        t_label = "O(1)"
        t_note = ("Süre ölçüm gürültüsünün altında kaldı (program çok hızlı). "
                  "O(1) veya O(log n) olabilir.")
    else:
        t_note = f"{t_used} anlamlı ölçüm noktasına uydurma (hata {t_err:.2f})."
    out["time"] = {
        "measured": t_label, "note": t_note, "floor": round(time_floor, 2),
        "base": round(m.base_ms, 2),
        "samples": [{"n": n, "value": round(t, 2), "net": round(net, 2)}
                    for (n, t, _), (_, net) in zip(m.points, t_points)],
    }

    mem_raw = [(n, kb) for n, _, kb in m.points] + list(m.mem_points)
    m_points = [(n, max(0.0, kb - m.base_kb)) for n, kb in mem_raw]
    m_label, m_err, m_used = classify(m_points, MEM_FLOOR_KB,
                                      _models(include_nlogn=False, include_cubic=False))
    if m_label is None:
        m_label = "O(1)"
        m_note = "Bellek artışı ölçüm eşiğinin altında kaldı (sabit bellek)."
    else:
        m_note = f"{m_used} anlamlı ölçüm noktasına uydurma (hata {m_err:.2f})."
    if m.mem_points:
        m_note += (f" Süre sınırı nedeniyle bellek {len(m.mem_points)} ek koşuyla daha büyük "
                   "girdilerde ölçüldü.")
    out["space"] = {
        "measured": m_label, "note": m_note, "floor": MEM_FLOOR_KB,
        "base": round(m.base_kb, 1),
        "samples": [{"n": n, "value": round(kb, 1), "net": round(net, 1)}
                    for (n, kb), (_, net) in zip(mem_raw, m_points)],
        "probe_count": len(m.mem_points),
    }
    return out
