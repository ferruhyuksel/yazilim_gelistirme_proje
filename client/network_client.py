"""
client/network_client.py
Öğrenci tarafında sunucuyla konuşan düşük seviyeli istemci.

Bağlantı koparsa (WiFi kesintisi, sunucu yanıt vermedi...) sunucu adresi ve oturum token'ı
saklanır. Sonraki istekte istemci kendiliğinden yeniden bağlanır ve RESUME isteğiyle aynı
oturumu sürdürür; öğrencinin tekrar giriş yapması gerekmez. Yeniden bağlanma denemeleri
RECONNECT_INTERVAL saniyede birle sınırlıdır (arayüz her seferinde beklemesin diye).
Tekrarlanması zararsız istekler (liste, sınav paketi, sonuç sorgusu) bağlantı koptuğunda
yeniden bağlanıp BİR kez daha denenir. Sınav gönderimi gibi istekler otomatik tekrarlanmaz:
ilk deneme sunucuya ulaşmış olabilir, kullanıcı tekrar dener.
"""

import socket
import threading
import time

from common import protocol


class ServerError(Exception):
    """Sunucu isteği reddetti. Mesajı kullanıcıya gösterilebilir. code: protocol.ERR_* ya da None."""

    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


# Bağlantı koptuğunda yeniden bağlanıp tekrar denenmesi güvenli istekler
_RETRY_SAFE = {protocol.PING, protocol.LIST_EXAMS, protocol.GET_EXAM, protocol.RUN_RESULT,
               protocol.LOGOUT}


class NetworkClient:
    CONNECT_TIMEOUT = 4.0     # ilk bağlanma bekleme süresi (sn)
    RECONNECT_TIMEOUT = 2.0   # otomatik yeniden bağlanma bekleme süresi (sn)
    RECONNECT_INTERVAL = 3.0  # iki otomatik yeniden bağlanma denemesi arası en az (sn)
    REQUEST_TIMEOUT = 15.0    # bir isteğin yanıt bekleme süresi (sn)

    def __init__(self):
        self._sock = None
        self._lock = threading.Lock()
        self._address = None          # (host, port): kopunca yeniden bağlanmak için
        self._last_reconnect = 0.0
        self.token = None

    @property
    def is_connected(self):
        return self._sock is not None

    def connect(self, host, port):
        """Bağlanır. Başarısız olursa kullanıcıya gösterilebilir mesajlı ConnectionError fırlatır."""
        self.close()
        sock = self._open(host, port, self.CONNECT_TIMEOUT)
        with self._lock:
            self._sock = sock
            self._address = (host, port)
            self.token = None

    def _open(self, host, port, timeout):
        try:
            sock = socket.create_connection((host, port), timeout=timeout)
        except socket.timeout:
            raise ConnectionError(
                "Sunucuya bağlanılamadı (zaman aşımı). IP adresini ve aynı ağda olduğunu kontrol et."
            )
        except ConnectionRefusedError:
            raise ConnectionError(
                "Sunucu bağlantıyı reddetti. Eğitmen uygulaması açık ve giriş yapılmış mı?"
            )
        except socket.gaierror:
            raise ConnectionError("Geçersiz sunucu adresi.")
        except OSError as e:
            raise ConnectionError(f"Sunucuya bağlanılamadı: {e}")
        sock.settimeout(self.REQUEST_TIMEOUT)
        return sock

    def close(self):
        """Bağlantıyı bilerek kapatır (sunucu değiştirme, uygulamadan çıkış). Yeniden bağlanmaz."""
        with self._lock:
            self._drop_socket()
            self._address = None
            self.token = None

    def _drop_socket(self):
        """Soketi kapatır ama adres ve token'ı saklar (otomatik yeniden bağlanma için)."""
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._sock = None

    def _reconnect(self):
        """self._lock tutulurken çağrılır. Yeniden bağlanır, token varsa oturumu sürdürür."""
        if self._address is None:
            raise ConnectionError("Sunucuya bağlı değilsin.")
        now = time.monotonic()
        if now - self._last_reconnect < self.RECONNECT_INTERVAL:
            raise ConnectionError("Sunucuyla bağlantı koptu, yeniden bağlanmaya çalışılıyor.")
        self._last_reconnect = now
        sock = self._open(*self._address, self.RECONNECT_TIMEOUT)
        self._sock = sock
        if self.token is None:
            return
        response = self._exchange(protocol.RESUME, {}, None)
        if not isinstance(response, dict) or not response.get("ok"):
            # Oturum sunucuda bulunamadı (ör. eğitmen uygulaması yeniden başlatıldı): bağlantı
            # açık kalır ama kullanıcının tekrar giriş yapması gerekir.
            self.token = None
            message = response.get("error") if isinstance(response, dict) else None
            raise ServerError(message or "Oturumun sona erdi, lütfen tekrar giriş yap.",
                              protocol.ERR_SESSION)

    def _exchange(self, type_, data, timeout):
        """self._lock tutulurken çağrılır. Tek istek-yanıt; hata olursa soketi bırakır."""
        try:
            self._sock.settimeout(timeout or self.REQUEST_TIMEOUT)
            protocol.send_message(
                self._sock, {"type": type_, "data": data or {}, "token": self.token}
            )
            response = protocol.recv_message(self._sock)
            self._sock.settimeout(self.REQUEST_TIMEOUT)
            return response
        except socket.timeout:
            # Geç gelen yanıt sonraki isteğe karışmasın diye bağlantı bırakılır
            self._drop_socket()
            raise ConnectionError("Sunucu yanıt vermedi, yeniden bağlanılacak.")
        except (OSError, protocol.ProtocolError):
            self._drop_socket()
            raise ConnectionError("Sunucuyla bağlantı koptu.")

    def request(self, type_, data=None, timeout=None):
        """İstek gönderip yanıtın 'data' kısmını döner. timeout: bu istek için yanıt bekleme
        süresi. Sunucu reddederse ServerError, bağlantı sorunu olursa ConnectionError fırlatır."""
        with self._lock:
            if self._sock is None:
                self._reconnect()
            try:
                response = self._exchange(type_, data, timeout)
            except ConnectionError:
                if type_ not in _RETRY_SAFE:
                    raise
                self._last_reconnect = 0.0   # hemen bir kez yeniden bağlanmayı dene
                self._reconnect()
                response = self._exchange(type_, data, timeout)
        if not isinstance(response, dict) or not response.get("ok"):
            if isinstance(response, dict):
                raise ServerError(response.get("error") or "Bilinmeyen sunucu hatası.",
                                  response.get("code"))
            raise ServerError("Bilinmeyen sunucu hatası.")
        return response.get("data") or {}
