# İlerleme Durumu

## Teknoloji
Python 3 + PySide6 + SQLite + socket/threading + JSON + C derleyici (gcc / clang / MSVC / ziglang)

## Karar Verilenler
- Eğitmen hesabı sabit (egitmen / egitmen123, ilk girişte değiştirilecek).
- Öğrenci hesabı: kayıt ekranından öğrenci kendisi kaydolur (sınıf bilgisiyle).
- Mimari: iki ayrı uygulama. Eğitmen uygulaması DB + sunucu + C yargılama motorunu çalıştırır,
  öğrenci uygulaması DB ve derleyici içermez, sadece sunucuya bağlanır.
- Protokol: TCP, 4 bayt uzunluk başlığı + UTF-8 JSON. Port 5050.
- Kimlik: giriş sonrası token. Token yalnızca girişin yapıldığı bağlantıda geçerli,
  kullanıcı kimliği istemciden değil token'dan bulunur.
- Ağdan gelen kayıt isteği rolü her zaman "öğrenci" yapar (sunucuda sabit).
- Arayüz, servis katmanı üzerinden konuşur: LocalAuthService (eğitmen) ve
  NetworkAuthService (öğrenci) aynı metotlara sahip.
- Kod değerlendirme: gönderilen C kodları sunucuda tek iş parçacıklı kuyrukta (GradingWorker)
  sırayla değerlendirilir, böylece süre ve bellek ölçümleri birbirini etkilemez.
- Karmaşıklık değerleri yalnızca sistem tarafından hesaplanır; öğrenci bu değerleri girmez
  veya değiştiremez.

## Tamamlananlar
- [x] Aşama 0: Kurulum ve klasör yapısı
- [x] Aşama 1a: DB şeması + kullanıcı/giriş (db/database.py, test: python -m db.test_db)
- [x] Aşama 1b: Giriş/kayıt ekranları, oturum, rol yönlendirme, ortak tema, uyarı pencereleri
- [x] Aşama 2a: Ağ katmanı (common/protocol.py, server/server.py, client/network_client.py,
      client/network_auth_service.py). Test: python -m server.test_server
- [x] Aşama 2b: main_instructor.py (sunucu + canlı istemci listesi), main_student.py (bağlan + giriş)
- [x] Aşama 3: Soru bankası (db/question_bank.py, test: python -m db.test_question_bank;
      eğitmen panelinde 'Soru bankası' sekmesi, kategori yönetimi)
- [x] Aşama 4: Sınav oluşturma ve dağıtım (db/exams.py; testler: python -m db.test_exams,
      python -m server.test_server_exams; eğitmende 'Sınavlar' sekmesi, öğrencide canlı sınav listesi)
- [x] Aşama 5: Öğrenci sınav çözme ekranı (ui/exam_taking_dialog.py: çoktan seçmeli, klasik,
      geri sayım, cevap gönderimi)
- [x] Aşama 6: Cevap toplama, sunucuda süre kontrolü, sonuçlar ekranı, klasik soruların
      elle puanlanması, loglar sekmesi (db/submissions.py, ui/results_view.py,
      ui/grading_dialog.py, ui/log_view.py)
- [x] Final 1-4: C kodlama sorusu desteği, test senaryoları (örnek/gizli), öğrenci kod editörü,
      gerçek zamanlı derleme ve test (judge/compiler.py, judge/runner.py, judge/grader.py,
      ui/code_spec_editor.py, ui/code_widgets.py)
- [x] Final 5-6: Otomatik zaman ve yer (bellek) karmaşıklığı analizi ve ağırlıklı puanlama
      (judge/complexity.py, common/complexity_labels.py, server/grading.py)
- [x] Final 7-8: Tek ekranda derleme/test/karmaşıklık raporu ve sınıf bazlı HTML/CSV raporlama
      (db/reports.py, ui/report_dialog.py)
- [x] Yerel çoklu öğrenci entegrasyon testi (python -m judge.test_judge, python -m server.test_server_code)

## Sıradaki
- [ ] Gerçek LAN/WiFi testi (en az 2-3 farklı bilgisayar ile eğitmen + öğrenciler)
- [ ] Demo sınavı ve örnek C çözümlerinin hazırlanması
- [ ] Final raporu (IEEE formatında, en az 4 sayfa, akış/UML/class diyagramları, kaba kod)

## Notlar (rapor için)
- Klasik soru puanlama: beklenen cevapla birebir aynıysa (büyük/küçük harf ve fazla boşluk önemsiz)
  gönderim anında otomatik tam puan; dolu ama farklıysa graded=0 (bekliyor) ve eğitmen elle puanlar;
  boş cevap 0. Otomatik puanlanan satırda graded_at boş, elle puanlananda dolu. Eğitmen otomatik
  puanı da değiştirebilir.
- Kod sorusu puanlama: toplam puan = doğruluk (geçen test oranı) + zaman karmaşıklığı + yer
  karmaşıklığı ağırlıklarına göre hesaplanır (varsayılan 70/15/15, eğitmen soruda değiştirir).
  Ölçülen karmaşıklık beklenenden iyi veya eşitse 1.0, bir sınıf kötüyse 0.5, daha kötüyse 0 katsayı.
- Karmaşıklık analizi: artan girdi boyutlarıyla (n, array, string) program tekrarlı çalıştırılır,
  taban süre/bellek düşülüp log-uzayında model uydurularak O(1), O(log n), O(n), O(n log n),
  O(n²), O(n³) sınıflarından en uygunu seçilir.
- Dağıtım: öğrenci uygulaması sunucuya 3 sn'de bir sorar (polling); yayınlanan sınav birkaç
  saniye içinde görünür.
- Süre: yayınlanma anı = başlangıç, bitiş = başlangıç + süre. Süreyi sunucu hesaplar, süre
  dolunca sınav otomatik kapanır (son saniye ağ gecikmesi için kısa tolerans mevcut).
- Gizlilik: öğrenci paketinde cevap anahtarı, referans çözüm, gizli testler ve beklenen
  karmaşıklık yer almaz (testlerle doğrulanıyor).
- Yaşam döngüsü: taslak -> yayında -> kapandı. Yalnızca taslak düzenlenir. Gönderimi olan veya
  yayındaki sınav silinemez.
- Güvenlik: şifreler bcrypt ile hash'li, her DB işlemi kendi bağlantısını açar, sunucuda paylaşılan
  durum Lock ile korunur.
- Güvenlik duvarı: sınıfta 5050/tcp engellenirse Linux'ta "sudo ufw allow 5050/tcp", Windows'ta
  5050 TCP gelen kuralı açılmalıdır.
- Ağ dayanıklılığı: bağlantı koparsa oturum sunucuda askıya alınır (12 saat), istemci sonraki
  istekte kendiliğinden yeniden bağlanıp RESUME ile oturumu sürdürür. Kod denemesi (RUN_CODE)
  arka planda çalışır, istemci sonucu RUN_RESULT ile sorar; böylece uzun bir deneme sınav
  gönderimini bekletmez. Tekrar gönderimde sunucu 'already_submitted' kodu döner, istemci
  ilk denemenin ulaştığını anlar. Test: python -m server.test_server_resume
- Bellek analizi: yavaş (ör. O(n²)) kod süre sınırına erken takıldığında bellek, kısa süre
  sınırlı ek koşularla daha büyük girdilerde ölçülür (süre dolunca süreç öldürülür, o ana
  kadarki en yüksek bellek alınır). Bu noktalar yalnızca yer karmaşıklığında kullanılır.
- Bilinen sınırlar: aynı kullanıcının iki bilgisayardan eşzamanlı girişi engellenmiyor, giriş
  denemesi sınırlaması yok, sınavlar tüm öğrencilere gider (sınıf filtresi raporlamada yapılır),
  öğrenci C kodu eğitmen bilgisayarında işletim sistemi yetkisiyle çalışır (tam sandbox değil).
