"""
server/grading.py
Kod cevaplarını arka planda değerlendiren tek iş parçacıklı kuyruk.

Neden tek iş parçacığı? Karmaşıklık analizi süre/bellek ÖLÇER; aynı anda birden fazla analiz
çalışırsa ölçümler birbirini bozar. Gönderim anı hızlı kalsın diye (öğrenci beklemesin)
değerlendirme gönderimden sonra kuyrukta yapılır. Uygulama kapanıp açılırsa 'pending'
kalan cevaplar yeniden kuyruğa alınır.
"""

import logging
import queue
import threading

from db import submissions as sub_db
from judge import grader
from judge.compiler import find_compiler

log = logging.getLogger("sinav.grading")


class GradingWorker:
    def __init__(self, on_done=None):
        """on_done(answer_id, job, report, breakdown, error): bir cevap bitince çağrılır
        (log dosyasına yazmak için)."""
        self._queue = queue.Queue()
        self._thread = None
        self._running = False
        self._on_done = on_done
        self.current = None       # şu an değerlendirilen answer_id (arayüz/test için)

    @property
    def backlog(self):
        return self._queue.qsize() + (1 if self.current is not None else 0)

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="grader")
        self._thread.start()
        for answer_id in sub_db.pending_code_answer_ids():
            self._queue.put(answer_id)

    def stop(self):
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def enqueue(self, answer_id):
        self._queue.put(answer_id)

    def wait_idle(self, timeout=60.0):
        """Kuyruk boşalana kadar bekler (testler için). Boşaldıysa True."""
        import time
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.backlog == 0:
                return True
            time.sleep(0.1)
        return self.backlog == 0

    def _loop(self):
        while self._running:
            try:
                answer_id = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            self.current = answer_id
            try:
                self._grade(answer_id)
            except Exception:
                log.exception("Değerlendirme işçisinde beklenmeyen hata")
            finally:
                self.current = None

    def _grade(self, answer_id):
        job = sub_db.get_code_job(answer_id)
        if job is None or job["code_status"] != "pending":
            return
        report = breakdown = error = None
        if find_compiler() is None:
            error = ("Sunucuda C derleyicisi bulunamadı (gcc kurun ya da 'pip install ziglang'). "
                     "Derleyici kurulunca cevabı 'Yeniden değerlendir' ile puanlayabilirsiniz.")
        else:
            try:
                report = grader.evaluate(job["code"], job, job["tests"])
                breakdown = grader.compute_score(report, job, job["points"])
            except Exception as e:   # yargılama motoru hatası öğrencinin suçu değil
                log.exception("Kod değerlendirilemedi")
                error = f"Değerlendirme hatası: {e}"
        sub_db.save_code_result(answer_id, report, breakdown, error)
        if self._on_done:
            try:
                self._on_done(answer_id, job, report, breakdown, error)
            except Exception:
                log.exception("on_done geri çağrısı başarısız")
