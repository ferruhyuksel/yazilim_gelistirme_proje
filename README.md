# Yerel Ağ Üzerinden Sınav ve C Kod Değerlendirme Uygulaması

Programlama laboratuvarı dersleri için geliştirilmiş masaüstü sınav, ödev ve C kod değerlendirme uygulamasıdır. Eğitmen bilgisayarı yerel ağ (LAN/WiFi) üzerinde sunucu olarak çalışır; öğrenciler istemci uygulamasıyla bağlanıp çoktan seçmeli, klasik ve C kodlama sorularını çözer.

## Gereksinimler

- Python 3.10 veya üzeri
- Python paketleri: `PySide6`, `bcrypt`
- Eğitmen bilgisayarında C derleyicisi (`gcc`, `clang`, Windows MSVC veya Python paketi olarak `ziglang`)

Öğrenci bilgisayarlarında C derleyicisi ve veritabanı gerekmez; derleme ve test işlemleri sunucuda yapılır.

## Kurulum

```bash
python -m venv .venv
```

Sanal ortamı etkinleştirip bağımlılıkları kurun:

Windows (PowerShell):
```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Linux:
```bash
source .venv/bin/activate
pip install -r requirements.txt
```

Eğitmen bilgisayarında sistemde `gcc` veya başka bir C derleyicisi yoksa alternatif olarak:
```bash
pip install ziglang
```
İstenirse kullanılacak derleyici `SINAV_CC` ortam değişkeniyle de belirtilebilir.

## Çalıştırma

Eğitmen uygulaması (sunucuyu ve veritabanını başlatır):
```bash
python main_instructor.py
```
Varsayılan eğitmen hesabı: `egitmen` / `egitmen123` (ilk girişte şifre değişikliği zorunludur; yeni şifre belirlenmeden panel açılmaz).

Öğrenci uygulaması:
```bash
python main_student.py
```
Bağlantı ekranına eğitmen bilgisayarının yerel IP adresi ve port (`5050`) girilir.

Yerel ağda bağlantı engellenirse eğitmen bilgisayarında `5050/tcp` portuna izin verilmelidir (ör. Linux'ta `sudo ufw allow 5050/tcp`).

## Hazır soru bankası ve demo

- 100 soruluk soru bankası (56 çoktan seçmeli, 29 klasik, 15 C kodlama; 7 kategori):
  `python -m demo.seed_soru_bankasi` ya da `SinavSistemi.exe --soru-yukle`. Aynı soruyu iki kez eklemez.
- Sunum için demo sınavı: `python -m demo.seed_demo` ya da `SinavSistemi.exe --demo-yukle`.

## Logo

Ekranlarda gösterilen Kocaeli Üniversitesi logosu `assets/kou_logo.png` dosyasından okunur
(kare, şeffaf arka planlı PNG önerilir). Dosya yoksa yerine "KOÜ" yazılı bir rozet çizilir.
Exe'yi yeniden oluşturmadan değiştirmek için dosyayı exe'nin yanındaki `assets` klasörüne koymak yeterlidir.

## Testler

Proje kök klasöründen çalıştırılır:

```bash
python -m db.test_db
python -m db.test_question_bank
python -m db.test_exams
python -m db.test_submissions
python -m server.test_server
python -m server.test_server_exams
python -m server.test_server_submit
python -m judge.test_judge
python -m server.test_server_code
python -m server.test_server_resume
python -m server.test_isterler
python -m demo.test_soru_bankasi
```

## Klasör Yapısı

- `main_instructor.py`, `main_student.py` — eğitmen ve öğrenci giriş noktaları
- `common/` — TCP/JSON protokol tanımları, ağ yardımcıları, karmaşıklık etiketleri
- `db/` — SQLite şeması, kullanıcılar, soru bankası, sınavlar, gönderimler, sınıf/karmaşıklık raporları
- `server/` — çok iş parçacıklı TCP sunucusu ve arka plan kod değerlendirme kuyruğu
- `client/` — öğrenci TCP istemcisi ve ağ servisleri
- `judge/` — C derleyici tespiti/derleme, test çalıştırıcı, zaman/yer karmaşıklığı ölçümü ve puanlama
- `ui/` — PySide6 arayüz pencereleri ve bileşenleri
- `logs/` — gönderim ve kod değerlendirme günlükleri (`submissions.log`)

## Bilinen sınırlar

- Öğrenci C kodları eğitmen bilgisayarında ayrı bir sanal makine veya konteyner içinde değil, doğrudan işletim sistemi süreci olarak çalıştırılır. Süre aşımı, bellek sınırı ve çıktı limiti yalnızca hatalı veya aşırı kaynak tüketen kodları durdurmak içindir; tam bir güvenlik kum havuzu değildir.
- Zaman ve yer karmaşıklığı analizi deneysel ölçüme dayalıdır. Çok küçük/hızlı programlar ölçüm gürültüsünün altında kalabilir; bu durumda sistem en küçük anlamlı sınıfı (`O(1)`) bildirir ve ölçüm notunu rapora ekler.
- Karmaşıklık analizi tanımlı girdi şablonlarıyla (`N`, `dizi`, `metin`) çalışır; sorunun girdi biçimi seçilen şablonla uyumlu olmalıdır.
- Öğrenci uygulaması bağlantı koparsa kendiliğinden yeniden bağlanır ve oturumu sürdürür (tekrar giriş gerekmez). Eğitmen uygulaması yeniden başlatılırsa oturumlar silinir, öğrenci tekrar giriş yapar; uygulama açık kaldıkça cevaplar korunur.
- Aynı kullanıcı adıyla birden fazla bilgisayardan eşzamanlı giriş engellenmemektedir.
- Yayınlanan sınavlar ağdaki tüm öğrencilere açılır; sınıf ayrımı sonuç ve raporlama aşamasında yapılır.
