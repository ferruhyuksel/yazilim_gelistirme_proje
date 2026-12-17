"""
client/network_exam_service.py
Öğrenci uygulamasının sınav servisi: aktif sınavları listeler, sınav paketini alır.
"""

from client.network_client import ServerError
from common import protocol


class ServiceError(Exception):
    """connection_lost=True ise sunucuyla bağlantı kopmuştur (tekrar denemek işe yaramaz)."""

    def __init__(self, message, connection_lost=False):
        super().__init__(message)
        self.connection_lost = connection_lost


class NetworkExamService:
    RUN_CODE_TIMEOUT = 120.0   # derleme + testler uzun sürebilir

    def __init__(self, client):
        self.client = client

    def _call(self, type_, data=None, timeout=None):
        try:
            return self.client.request(type_, data, timeout=timeout)
        except ConnectionError as e:
            raise ServiceError(str(e), connection_lost=True)
        except ServerError as e:
            raise ServiceError(str(e))

    def list_exams(self):
        """Şu an açık sınavlar: [{id, title, duration_minutes, question_count,
        total_points, remaining_seconds, submitted}, ...]"""
        return self._call(protocol.LIST_EXAMS)["exams"]

    def get_exam(self, exam_id):
        """Sınav paketi (cevap anahtarı içermez)."""
        return self._call(protocol.GET_EXAM, {"exam_id": exam_id})["exam"]

    def run_code(self, exam_id, question_id, code):
        """C kodunu sunucuda derletip test senaryolarıyla çalıştırır (gönderim değildir).
        Döner: {compile: {ok, errors, warnings}, tests: [...], passed, total}."""
        return self._call(protocol.RUN_CODE,
                          {"exam_id": exam_id, "question_id": question_id, "code": code},
                          timeout=self.RUN_CODE_TIMEOUT)["result"]

    def submit_exam(self, exam_id, answers):
        """Cevapları gönderir. answers: {soru_id: şık sırası (int) ya da metin (str) ya da None;
        kod sorularında metin ya da {code, time_claim, space_claim}}.
        Başarılıysa {'submitted_at': ...} döner, reddedilirse ServiceError fırlatır."""
        payload = {str(question_id): value for question_id, value in answers.items()}
        return self._call(protocol.SUBMIT_EXAM, {"exam_id": exam_id, "answers": payload})
