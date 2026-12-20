"""
server/server.py
Eğitmen bilgisayarında çalışan TCP sunucusu.

- Ana thread dışında bir "accept" thread'i yeni bağlantıları kabul eder.
- Her istemci için ayrı bir thread istekleri okur, işler ve yanıtlar.
- Kimlik doğrulama TOKEN ile yapılır. Token yalnızca girişin yapıldığı bağlantıda
  geçerlidir. Kullanıcı kimliği istemciden alınmaz, token'dan sunucu bulur.
- Rol sunucuda sabitlenir: ağdan gelen kayıt isteği her zaman ÖĞRENCİ oluşturur.
- Bağlantı koparsa oturum hemen silinmez, "askıda" kalır. İstemci yeni bir bağlantıdan
  RESUME isteğiyle (token ile) aynı oturumu sürdürür; böylece WiFi kesintisinde öğrenci
  sınavdan atılmaz. Askıdaki oturum SESSION_RESUME_SECONDS sonra silinir.
- "Derle ve test et" (RUN_CODE) arka planda çalışır: istek hemen job_id ile döner, istemci
  sonucu RUN_RESULT ile sorar. Böylece uzun süren bir kod denemesi aynı bağlantıdaki
  sınav gönderimini bekletmez.
"""

import logging
import os
import secrets
import socket
import threading
import time
from datetime import datetime
from pathlib import Path

from common import protocol as p
from common.paths import log_dir as app_log_dir
from db import database as db
from db import exams as exam_db
from db import question_bank as qb_db
from db import submissions as sub_db
from judge import grader
from judge.compiler import warm_up
from server.grading import GradingWorker

log = logging.getLogger("sinav.server")

# Gönderim logları proje kökündeki (exe'den çalışırken exe'nin yanındaki) logs/ klasörüne yazılır
DEFAULT_LOG_DIR = app_log_dir()


MAX_CONCURRENT_RUNS = 2   # aynı anda en fazla bu kadar öğrenci kodu derlenip çalıştırılır
SESSION_RESUME_SECONDS = 12 * 3600   # bağlantısı kopan oturum bu kadar süre sürdürülebilir
RUN_JOB_KEEP_SECONDS = 15 * 60       # sonucu alınmayan kod denemeleri bu süre sonra silinir


class RequestError(Exception):
    """İsteğin reddedilme sebebi. Mesajı istemciye aynen iletilir."""

    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


class ExamServer:
    def __init__(self, host="0.0.0.0", port=p.DEFAULT_PORT, log_dir=None):
        self.host = host
        self.port = port
        self.log_dir = Path(log_dir) if log_dir else DEFAULT_LOG_DIR
        self._log_lock = threading.Lock()
        self._sock = None
        self._thread = None
        self._running = False
        self._lock = threading.Lock()   # _clients, _conns, _sessions için
        self._clients = {}   # client_id -> bilgi sözlüğü (arayüzde gösterilir)
        self._conns = {}     # client_id -> soket
        # token -> {"user": {...}, "cid": client_id ya da None (askıda), "detached_at": monotonic}
        self._sessions = {}
        self._runs = {}      # job_id -> kod denemesi durumu (bkz. _h_run_code)
        self._next_id = 1
        self._run_slots = threading.BoundedSemaphore(MAX_CONCURRENT_RUNS)
        self.grader = GradingWorker(self._on_code_graded)
        self._handlers = {
            p.PING: self._h_ping,
            p.LOGIN: self._h_login,
            p.REGISTER: self._h_register,
            p.CHANGE_PASSWORD: self._h_change_password,
            p.LOGOUT: self._h_logout,
            p.LIST_EXAMS: self._h_list_exams,
            p.GET_EXAM: self._h_get_exam,
            p.SUBMIT_EXAM: self._h_submit_exam,
            p.RUN_CODE: self._h_run_code,
            p.RUN_RESULT: self._h_run_result,
            p.RESUME: self._h_resume,
        }

    # ------------------------------------------------------------------
    # Başlat / durdur
    # ------------------------------------------------------------------

    @property
    def is_running(self):
        return self._running

    def start(self):
        """Dinlemeye başlar. Port kullanımdaysa OSError fırlatır."""
        if self._running:
            return
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if os.name != "nt":
            # Linux/macOS: kapanan sunucunun portu (TIME_WAIT) hemen yeniden kullanılabilsin.
            # Windows'ta SO_REUSEADDR, port BAŞKA bir programda açıkken bile ikinci kez
            # bağlanmaya izin verir (iki eğitmen uygulaması aynı portu paylaşır, öğrenciler
            # rastgele birine düşer). Bu yüzden Windows'ta kullanılmaz; ikinci kopya hata alır.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((self.host, self.port))
            sock.listen(50)
        except OSError:
            sock.close()
            raise
        sock.settimeout(0.5)  # accept() periyodik uyanıp durdurma bayrağına baksın
        self.port = sock.getsockname()[1]
        self._sock = sock
        self._running = True
        self._thread = threading.Thread(target=self._accept_loop, daemon=True, name="accept")
        self._thread.start()
        self.grader.start()
        # İlk öğrenci derlemesi beklemesin diye derleyici önbelleği arka planda hazırlanır
        warm_up(background=True)
        log.info("Sunucu başladı: %s:%s", self.host, self.port)

    def stop(self):
        with self._lock:
            if not self._running:
                return
            self._running = False
            conns = list(self._conns.values())
            self._sessions.clear()
        self.grader.stop()
        # accept() beklerken soketi doğrudan kapatmak portu hemen serbest bırakmaz.
        # Önce uyandır, thread bitsin, sonra kapat: stop() döndüğünde port kapalıdır.
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        try:
            self._sock.close()
        except OSError:
            pass
        for conn in conns:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            conn.close()
        log.info("Sunucu durduruldu.")

    def get_clients(self):
        """Bağlı istemcilerin anlık kopyasını döner (arayüz için)."""
        with self._lock:
            return [dict(c) for c in self._clients.values()]

    # ------------------------------------------------------------------
    # Bağlantı yönetimi
    # ------------------------------------------------------------------

    def _accept_loop(self):
        while self._running:
            try:
                conn, addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            conn.settimeout(None)
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            with self._lock:
                cid = self._next_id
                self._next_id += 1
                self._conns[cid] = conn
                self._clients[cid] = {
                    "address": addr[0],
                    "port": addr[1],
                    "username": None,
                    "connected_at": datetime.now().strftime("%H:%M:%S"),
                }
            log.info("Bağlandı: %s:%s (#%d)", addr[0], addr[1], cid)
            threading.Thread(
                target=self._handle_client, args=(conn, cid), daemon=True,
                name=f"client-{cid}",
            ).start()

    def _handle_client(self, conn, cid):
        try:
            while self._running:
                try:
                    request = p.recv_message(conn)
                except (OSError, p.ProtocolError):  # ConnectionError de OSError'dır
                    break
                response = self._dispatch(request, cid)
                try:
                    p.send_message(conn, response)
                except OSError:
                    break
        finally:
            self._drop_client(cid)

    def _drop_client(self, cid):
        with self._lock:
            conn = self._conns.pop(cid, None)
            info = self._clients.pop(cid, None)
            # Oturum silinmez, askıya alınır: istemci yeniden bağlanıp RESUME ile sürdürebilir
            for session in self._sessions.values():
                if session["cid"] == cid:
                    session["cid"] = None
                    session["detached_at"] = time.monotonic()
            self._purge_unlocked()
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass
        if info:
            log.info("Ayrıldı: %s:%s (#%d)", info["address"], info["port"], cid)

    def _purge_unlocked(self):
        """Süresi geçen askıdaki oturumları ve sonucu alınmayan kod denemelerini siler.
        self._lock tutulurken çağrılır."""
        now = time.monotonic()
        for token in [t for t, s in self._sessions.items()
                      if s["cid"] is None and now - s["detached_at"] > SESSION_RESUME_SECONDS]:
            del self._sessions[token]
        for job_id in [j for j, r in self._runs.items()
                       if r["status"] != "running" and now - r["finished_at"] > RUN_JOB_KEEP_SECONDS]:
            del self._runs[job_id]

    # ------------------------------------------------------------------
    # İstek işleme
    # ------------------------------------------------------------------

    def _dispatch(self, request, cid):
        if not isinstance(request, dict) or not isinstance(request.get("type"), str):
            return p.error_response("Geçersiz istek.")
        data = request.get("data") or {}
        if not isinstance(data, dict):
            return p.error_response("Geçersiz istek verisi.")
        handler = self._handlers.get(request["type"])
        if handler is None:
            return p.error_response("Bilinmeyen istek türü.")
        try:
            return p.ok_response(handler(data, request.get("token"), cid))
        except (RequestError, ValueError) as e:  # ValueError: veritabanı doğrulama hataları
            return p.error_response(str(e), getattr(e, "code", None))
        except Exception:
            log.exception("İstek işlenirken beklenmeyen hata")
            return p.error_response("Sunucuda beklenmeyen bir hata oluştu.")

    @staticmethod
    def _str(data, key):
        value = data.get(key)
        if not isinstance(value, str):
            raise RequestError(f"Eksik veya geçersiz alan: {key}")
        return value

    def _auth(self, token, cid):
        """Token geçerliyse oturumu döner. Token başka bir bağlantıdan geldiyse reddedilir."""
        with self._lock:
            session = self._sessions.get(token) if isinstance(token, str) else None
        if session is None or session["cid"] != cid:
            raise RequestError("Oturum geçersiz, lütfen tekrar giriş yap.", p.ERR_SESSION)
        return session

    def _require_student(self, token, cid):
        """Giriş yapılmış VE rolü öğrenci olmalı. Rol token'dan bulunur, istemciden alınmaz."""
        session = self._auth(token, cid)
        if session["user"]["role"] != db.ROLE_STUDENT:
            raise RequestError("Bu işlem yalnızca öğrenciler içindir.")
        return session

    # --- işleyiciler (handler) ---

    def _h_ping(self, data, token, cid):
        return {}

    def _h_login(self, data, token, cid):
        username = self._str(data, "username")
        password = self._str(data, "password")
        if not username.strip() or not password:
            raise RequestError("Kullanıcı adı ve şifre boş olamaz.")
        user = db.authenticate(username, password)
        if user is None:
            raise RequestError("Kullanıcı adı veya şifre hatalı.")
        new_token = secrets.token_hex(16)
        with self._lock:
            for old in [t for t, s in self._sessions.items() if s["cid"] == cid]:
                del self._sessions[old]
            self._sessions[new_token] = {"user": user, "cid": cid, "detached_at": None}
            if cid in self._clients:
                self._clients[cid]["username"] = user["username"]
        log.info("Giriş: %s (#%d)", user["username"], cid)
        return {"user": user, "token": new_token}

    def _h_resume(self, data, token, cid):
        """Bağlantı koptuktan sonra yeni bağlantıda aynı oturumu sürdürür. Eski bağlantı
        hâlâ açık görünüyorsa (WiFi kopunca sunucu bunu hemen fark etmeyebilir) oturum yeni
        bağlantıya taşınır, eski bağlantı artık bu token'ı kullanamaz."""
        with self._lock:
            self._purge_unlocked()
            session = self._sessions.get(token) if isinstance(token, str) else None
            if session is None:
                raise RequestError("Oturumun sona erdi, lütfen tekrar giriş yap.", p.ERR_SESSION)
            for old in [t for t, s in self._sessions.items() if s["cid"] == cid and t != token]:
                del self._sessions[old]
            old_cid = session["cid"]
            session["cid"] = cid
            session["detached_at"] = None
            if old_cid in self._clients:
                self._clients[old_cid]["username"] = None
            if cid in self._clients:
                self._clients[cid]["username"] = session["user"]["username"]
        log.info("Oturum sürdürüldü: %s (#%d)", session["user"]["username"], cid)
        return {"user": session["user"]}

    def _h_register(self, data, token, cid):
        class_name = data.get("class_name")
        if class_name is not None and not isinstance(class_name, str):
            raise RequestError("Eksik veya geçersiz alan: class_name")
        # Rol burada SABİTLENİR. İstemci ne gönderirse göndersin öğrenci oluşur.
        db.create_user(
            self._str(data, "username"),
            self._str(data, "password"),
            db.ROLE_STUDENT,
            self._str(data, "full_name"),
            (class_name or "").strip() or None,
        )
        return {}

    def _h_change_password(self, data, token, cid):
        session = self._auth(token, cid)
        ok = db.change_password(
            session["user"]["id"],  # kimlik token'dan gelir, istemciye güvenilmez
            self._str(data, "old_password"),
            self._str(data, "new_password"),
        )
        if not ok:
            raise RequestError("Mevcut şifre hatalı.")
        return {}

    def _h_logout(self, data, token, cid):
        with self._lock:
            for t in [t for t, s in self._sessions.items() if s["cid"] == cid or t == token]:
                del self._sessions[t]
            if cid in self._clients:
                self._clients[cid]["username"] = None
        return {}

    def _h_list_exams(self, data, token, cid):
        session = self._require_student(token, cid)
        return {"exams": exam_db.list_active_exams(session["user"]["id"])}

    def _h_get_exam(self, data, token, cid):
        session = self._require_student(token, cid)
        exam_id = data.get("exam_id")
        if not isinstance(exam_id, int) or isinstance(exam_id, bool):
            raise RequestError("Eksik veya geçersiz alan: exam_id")
        # Cevap anahtarsız öğrenci paketi (ayrıntı: db/exams.py)
        return {"exam": exam_db.get_exam_for_student(exam_id, session["user"]["id"])}

    def _h_submit_exam(self, data, token, cid):
        session = self._require_student(token, cid)
        user = session["user"]
        exam_id = data.get("exam_id")
        if not isinstance(exam_id, int) or isinstance(exam_id, bool):
            raise RequestError("Eksik veya geçersiz alan: exam_id")
        answers = data.get("answers")
        if not isinstance(answers, dict):
            raise RequestError("Eksik veya geçersiz alan: answers")

        with self._lock:
            address = self._clients.get(cid, {}).get("address", "?")
        who = f"ogrenci={user['username']} ({user['full_name']}) | ip={address}"

        try:
            result = sub_db.submit_exam(exam_id, user["id"], answers)
        except ValueError as e:
            title = sub_db.exam_title(exam_id) or "?"
            sub_db.add_log(user["id"], exam_id, f"rejected: {e}")
            self._write_submission_log("REDDEDILDI", exam_id, title, who, f"neden={e}")
            raise
        extra = "gec=evet (tolerans icinde)" if result["late"] else ""
        if result["code_answer_ids"]:
            extra = (extra + " " if extra else "") + f"kod_cevabi={len(result['code_answer_ids'])}"
        self._write_submission_log("GONDERIM", exam_id, result["exam_title"], who, extra)
        for answer_id in result["code_answer_ids"]:   # puanlama arka planda
            self.grader.enqueue(answer_id)
        # Puan ve doğru sayısı bilerek ÖĞRENCİYE DÖNMEZ (sınav sürerken cevap sızmasın).
        return {"submitted_at": result["submitted_at"]}

    def _h_run_code(self, data, token, cid):
        """Öğrencinin kod denemesini (derle + testlerle çalıştır) arka planda BAŞLATIR ve
        hemen {"job_id"} döner; sonuç RUN_RESULT ile alınır. Gönderim sayılmaz, puan etkilenmez.
        Bir öğrencinin aynı anda tek denemesi çalışabilir. Sonuç yalnızca derleme ve test
        geçti/kaldı bilgisidir; gizli testlerin girdisi/beklenen çıktısı ve karmaşıklık
        sonuçları öğrenciye dönmez."""
        session = self._require_student(token, cid)
        user = session["user"]
        exam_id = data.get("exam_id")
        question_id = data.get("question_id")
        for name, value in (("exam_id", exam_id), ("question_id", question_id)):
            if not isinstance(value, int) or isinstance(value, bool):
                raise RequestError(f"Eksik veya geçersiz alan: {name}")
        code = self._str(data, "code")

        exam = exam_db.get_exam(exam_id)
        if exam is None or exam["status"] != exam_db.STATUS_PUBLISHED or not exam["remaining_seconds"]:
            raise RequestError("Bu sınav şu an açık değil.")
        if not any(q["question_id"] == question_id and q["type"] == qb_db.TYPE_CODE
                   for q in exam["questions"]):
            raise RequestError("Bu soru bu sınavda bir kod sorusu değil.")
        question = qb_db.get_question(question_id)
        tests = qb_db.get_tests(question_id)

        job_id = secrets.token_hex(8)
        with self._lock:
            address = self._clients.get(cid, {}).get("address", "?")
            self._purge_unlocked()
            if any(r["user_id"] == user["id"] and r["status"] == "running"
                   for r in self._runs.values()):
                raise RequestError("Önceki kod denemen hâlâ çalışıyor, sonucunu bekle.")
            self._runs[job_id] = {"user_id": user["id"], "status": "running",
                                  "result": None, "error": None, "finished_at": None}
        who = f"ogrenci={user['username']} ({user['full_name']}) | ip={address}"
        threading.Thread(
            target=self._run_job,
            args=(job_id, code, question, tests, exam_id, exam["title"], question_id, who),
            daemon=True, name=f"run-{job_id}",
        ).start()
        return {"job_id": job_id}

    def _run_job(self, job_id, code, question, tests, exam_id, title, question_id, who):
        result = error = None
        try:
            with self._run_slots:
                report = grader.evaluate(code, question, tests, analyze_complexity=False)
            result = grader.student_view(report)
            outcome = ("derleme_hatasi" if not report["compile"]["ok"]
                       else f"test={report['passed']}/{report['total']}")
            self._write_submission_log("KOD_DENEME", exam_id, title, who,
                                       f"soru=#{question_id} {outcome}")
        except Exception:
            log.exception("Kod denemesi çalıştırılamadı")
            error = "Kod denemesi sunucuda çalıştırılamadı. Tekrar dene."
        with self._lock:
            job = self._runs.get(job_id)
            if job is not None:
                job.update(status="error" if error else "done", result=result, error=error,
                           finished_at=time.monotonic())

    def _h_run_result(self, data, token, cid):
        """Kod denemesinin durumu: {"status": "running"} ya da {"status": "done", "result"}.
        Sonuç bir kez alınınca silinir. Öğrenci yalnızca kendi denemesini sorabilir."""
        session = self._require_student(token, cid)
        job_id = data.get("job_id")
        with self._lock:
            job = self._runs.get(job_id) if isinstance(job_id, str) else None
            if job is None or job["user_id"] != session["user"]["id"]:
                raise RequestError("Kod denemesi bulunamadı, tekrar dene.")
            if job["status"] == "running":
                return {"status": "running"}
            del self._runs[job_id]
        if job["error"]:
            raise RequestError(job["error"])
        return {"status": "done", "result": job["result"]}

    def _on_code_graded(self, answer_id, job, report, breakdown, error):
        """Arka plan değerlendirmesi bitince logs/submissions.log dosyasına bir satır yazar."""
        title = sub_db.exam_title(job["exam_id"]) or "?"
        who = f"ogrenci_id={job['student_id']}"
        if error:
            self._write_submission_log("KOD_HATA", job["exam_id"], title, who,
                                       f"soru=#{job['question_id']} neden={error}")
            return
        analysis = report.get("complexity") or {}
        t = (analysis.get("time") or {}).get("measured") or "-"
        s = (analysis.get("space") or {}).get("measured") or "-"
        derleme = "ok" if report["compile"]["ok"] else "HATA"
        self._write_submission_log(
            "KOD_PUANLANDI", job["exam_id"], title, who,
            f"soru=#{job['question_id']} derleme={derleme} test={report['passed']}/{report['total']} "
            f"zaman={t} yer={s} puan={breakdown['total']:g}/{breakdown['max']:g}")

    def _write_submission_log(self, kind, exam_id, title, who, extra=""):
        """logs/submissions.log dosyasına tek satır ekler. Yazılamazsa sunucu etkilenmez."""
        one_line = lambda text: " ".join(str(text).split())
        parts = [datetime.now().strftime("%Y-%m-%d %H:%M:%S"), kind,
                 f'sinav=#{exam_id} "{one_line(title)}"', one_line(who)]
        if extra:
            parts.append(one_line(extra))
        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            with self._log_lock, open(self.log_dir / "submissions.log", "a", encoding="utf-8") as f:
                f.write(" | ".join(parts) + "\n")
        except OSError:
            log.exception("Gönderim logu yazılamadı")
