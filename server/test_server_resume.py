"""
server/test_server_resume.py
Ağ dayanıklılığı testleri:
  * "Derle ve test et" arka planda çalışır; uzun süren bir kod denemesi sırasında aynı
    bağlantıdan yapılan sınav gönderimi beklemez.
  * Bir öğrencinin aynı anda tek kod denemesi olur, başkasının denemesini soramaz.
  * Bağlantı koparsa istemci kendiliğinden yeniden bağlanır ve oturumu (tekrar giriş
    yapmadan) sürdürür; çıkış yapılmış ya da sunucu yeniden başlatılmışsa sürdüremez.
  * Aynı sınava ikinci gönderim ayrı bir hata koduyla (already_submitted) reddedilir.
Çalıştırma (proje kök klasöründen):  python -m server.test_server_resume
"""

import socket
import tempfile
import threading
import time
from pathlib import Path

from client.network_auth_service import NetworkAuthService
from client.network_client import NetworkClient, ServerError
from client.network_exam_service import NetworkExamService, ServiceError
from common import protocol
from db import database as d
from db import exams as ex
from db import question_bank as qb
from judge import compiler
from server.server import ExamServer


def _assert(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("[OK]", msg)


def _student(port, username, class_name="3A"):
    client = NetworkClient()
    client.connect("127.0.0.1", port)
    auth = NetworkAuthService(client)
    auth.register_student(username, "sifre123", username.title(), class_name)
    auth.login(username, "sifre123")
    client.RECONNECT_INTERVAL = 0.2   # testte beklemeyi kısalt
    return client, auth, NetworkExamService(client)


def _break_connection(client):
    """Ağ kopmasını taklit eder: soket istemcinin haberi olmadan kapanır."""
    client._sock.shutdown(socket.SHUT_RDWR)


def main():
    _assert(compiler.find_compiler(refresh=True) is not None, "C derleyicisi hazır")
    with tempfile.TemporaryDirectory() as tmp:
        d.DB_PATH = Path(tmp) / "resume.db"
        d.init_db()
        tests = [{"input": f"{i}\n", "expected_output": f"{i}\n", "is_sample": 0} for i in range(4)]
        q_code = qb.add_question(qb.TYPE_CODE, "Sayıyı yazdır", default_points=50, code_spec={
            "tests": tests, "size_kind": "none", "expected_time": None, "expected_space": None,
            "w_correct": 100, "w_time": 0, "w_space": 0})
        q_mc = qb.add_question(qb.TYPE_MULTIPLE_CHOICE, "2+2?", options=["3", "4"],
                               answer_key=1, default_points=50)
        exam_id = ex.create_exam("Dayanıklılık", 30, [(q_mc, 50), (q_code, 50)])
        ex.publish_exam(exam_id)

        server = ExamServer(host="127.0.0.1", port=0, log_dir=Path(tmp) / "logs")
        server.start()
        try:
            c1, a1, es1 = _student(server.port, "ali")
            c2, a2, es2 = _student(server.port, "veli")

            # 1. Uzun kod denemesi sürerken gönderim beklememeli
            slow = "int main(void) { for (;;) {} }\n"   # her test 2 sn zaman aşımı
            run_done = {}

            def run():
                started = time.perf_counter()
                run_done["result"] = es1.run_code(exam_id, q_code, slow)
                run_done["seconds"] = time.perf_counter() - started

            th = threading.Thread(target=run)
            th.start()
            time.sleep(1.0)

            # 2. Aynı öğrencinin ikinci denemesi reddedilir
            try:
                c1.request(protocol.RUN_CODE, {"exam_id": exam_id, "question_id": q_code,
                                               "code": slow})
                raise AssertionError("İkinci eşzamanlı deneme reddedilmeliydi")
            except ServerError as e:
                _assert("hâlâ çalışıyor" in str(e), f"Eşzamanlı ikinci kod denemesi: {e}")

            started = time.perf_counter()
            es1.submit_exam(exam_id, {q_mc: 1, q_code: "int main(void){return 0;}"})
            waited = time.perf_counter() - started
            _assert(waited < 2.0, f"Kod denemesi sürerken gönderim beklemedi ({waited:.2f} sn)")
            th.join(60)
            _assert("result" in run_done and run_done["result"]["passed"] == 0,
                    f"Arka plandaki kod denemesi tamamlandı ({run_done.get('seconds', 0):.1f} sn, "
                    "tümü zaman aşımı)")

            # 3. Başka öğrenci bu öğrencinin denemesini soramaz
            job = c1.request(protocol.RUN_CODE, {"exam_id": exam_id, "question_id": q_code,
                                                 "code": "int main(void){return 0;}"})["job_id"]
            try:
                c2.request(protocol.RUN_RESULT, {"job_id": job})
                raise AssertionError("Başkasının denemesi okunmamalıydı")
            except ServerError as e:
                _assert(True, f"Başka öğrencinin kod denemesi okunamadı: {e}")

            # 4. Aynı sınava ikinci gönderim -> already_submitted kodu
            try:
                es1.submit_exam(exam_id, {q_mc: 0})
                raise AssertionError("İkinci gönderim reddedilmeliydi")
            except ServiceError as e:
                _assert(e.code == protocol.ERR_ALREADY_SUBMITTED and not e.connection_lost,
                        f"İkinci gönderim hata koduyla reddedildi ({e.code})")

            # 5. Bağlantı koparsa istemci yeniden bağlanıp oturumu sürdürür
            token_before = c2.token
            _break_connection(c2)
            exams = es2.list_exams()
            _assert(c2.token == token_before and any(e["id"] == exam_id for e in exams),
                    "Bağlantı koptu, istemci tekrar giriş yapmadan oturumu sürdürdü")
            time.sleep(0.3)
            _assert(any(c["username"] == "veli" for c in server.get_clients()),
                    "Sürdürülen oturum sunucu listesinde göründü")

            # 6. Kopma sırasında gönderim: ilk deneme hata verir, ikinci deneme yeni bağlantıyla geçer
            _break_connection(c2)
            try:
                es2.submit_exam(exam_id, {q_mc: 1})
                first_ok = True
            except ServiceError as e:
                first_ok = False
                _assert(e.connection_lost, f"Kopuk bağlantıda gönderim hatası: {e}")
            if not first_ok:
                time.sleep(0.3)
                es2.submit_exam(exam_id, {q_mc: 1})
            _assert(True, "Bağlantı geri gelince gönderim kabul edildi")

            # 7. Çıkış yapılmış oturum sürdürülemez
            a2.logout()
            _break_connection(c2)
            c2.token = token_before   # eski token'ı zorla kullanmayı dene
            try:
                es2.list_exams()
                raise AssertionError("Çıkış yapılmış oturum sürdürülmemeliydi")
            except ServiceError as e:
                _assert(e.code == protocol.ERR_SESSION, f"Çıkış sonrası oturum sürdürülemedi: {e}")

            # 8. Sunucu yeniden başlatılırsa oturum yoktur, istemci giriş ister
            port = server.port
            server.stop()
            server = ExamServer(host="127.0.0.1", port=port, log_dir=Path(tmp) / "logs")
            server.start()
            time.sleep(0.3)
            try:
                es1.list_exams()
                raise AssertionError("Yeni sunucuda eski oturum geçerli olmamalı")
            except ServiceError as e:
                _assert(e.code == protocol.ERR_SESSION and c1.token is None,
                        f"Sunucu yeniden başlayınca oturum yenilenemedi: {e}")
            a1.login("ali", "sifre123")
            _assert(es1.list_exams() is not None, "Tekrar giriş yapınca istemci çalışmaya devam etti")
        finally:
            server.stop()

    print("\nTüm dayanıklılık testleri geçti.")


if __name__ == "__main__":
    main()
