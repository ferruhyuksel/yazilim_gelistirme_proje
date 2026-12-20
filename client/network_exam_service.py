"""
client/network_exam_service.py
Öğrenci uygulamasının sınav servisi: aktif sınavları listeler, sınav paketini alır,
kod denemesi yapar, cevapları gönderir.
"""

import time

from client.network_client import ServerError
from common import protocol


class ServiceError(Exception):
    """connection_lost=True ise sunucuyla bağlantı kopmuştur (istemci bir sonraki istekte
    kendiliğinden yeniden bağlanmayı dener). code: sunucunun hata kodu (protocol.ERR_*)."""

    def __init__(self, message, connection_lost=False, code=None):
        super().__init__(message)
        self.connection_lost = connection_lost
        self.code = code


class NetworkExamService:
    RUN_CODE_TIMEOUT = 300.0   # bir kod denemesinin sonucunu en fazla bu kadar bekle (sn)
    RUN_POLL_INTERVAL = 0.4    # sonucu kaç saniyede bir sor

    def __init__(self, client):
        self.client = client

    def _call(self, type_, data=None, timeout=None):
        try:
            return self.client.request(type_, data, timeout=timeout)
        except ConnectionError as e:
            raise ServiceError(str(e), connection_lost=True)
        except ServerError as e:
            raise ServiceError(str(e), code=e.code)

    def list_exams(self):
        """Şu an açık sınavlar: [{id, title, duration_minutes, question_count,
        total_points, remaining_seconds, submitted}, ...]"""
        return self._call(protocol.LIST_EXAMS)["exams"]

    def get_exam(self, exam_id):
        """Sınav paketi (cevap anahtarı içermez)."""
        return self._call(protocol.GET_EXAM, {"exam_id": exam_id})["exam"]

    def run_code(self, exam_id, question_id, code):
        """C kodunu sunucuda derletip test senaryolarıyla çalıştırır (gönderim değildir).
        Sunucu denemeyi arka planda yürütür; burada sonuç kısa isteklerle sorulur. Böylece
        bağlantı her sorgu arasında serbest kalır ve aynı anda yapılan sınav gönderimi beklemez.
        Bu metot sonuç gelene kadar bekler (arayüzde ayrı iş parçacığından çağrılır).
        Döner: {compile: {ok, errors, warnings}, tests: [...], passed, total}."""
        job_id = self._call(protocol.RUN_CODE,
                            {"exam_id": exam_id, "question_id": question_id, "code": code})["job_id"]
        deadline = time.monotonic() + self.RUN_CODE_TIMEOUT
        while True:
            time.sleep(self.RUN_POLL_INTERVAL)
            try:
                status = self._call(protocol.RUN_RESULT, {"job_id": job_id})
            except ServiceError as e:
                # Bağlantı kısa süreliğine koptuysa istemci yeniden bağlanır, beklemeye devam et
                if e.connection_lost and time.monotonic() < deadline:
                    continue
                raise
            if status.get("status") == "done":
                return status["result"]
            if time.monotonic() > deadline:
                raise ServiceError("Kod denemesi çok uzun sürdü, tekrar dene.")

    def submit_exam(self, exam_id, answers):
        """Cevapları gönderir. answers: {soru_id: şık sırası (int), metin (str) ya da None}.
        Başarılıysa {'submitted_at': ...} döner, reddedilirse ServiceError fırlatır
        (daha önce gönderildiyse code == protocol.ERR_ALREADY_SUBMITTED)."""
        payload = {str(question_id): value for question_id, value in answers.items()}
        return self._call(protocol.SUBMIT_EXAM, {"exam_id": exam_id, "answers": payload})
