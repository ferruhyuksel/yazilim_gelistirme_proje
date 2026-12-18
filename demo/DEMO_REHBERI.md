# Sunum ve Demo Rehberi

## 1. Sunum Öncesi Hazırlık

Eğitmen bilgisayarında bir kez çalıştırılır:
```bash
python -m demo.seed_demo
```
Bu komut veritabanına 2 kategori (`Algoritma Analizi`, `C Programlama`), 3 soru ve taslak olarak **"Programlama Lab - Demo Sınavı"** (100 puan, 30 dk) ekler.

Ardından eğitmen uygulaması başlatılır:
```bash
python main_instructor.py
```
- Genel bakış sekmesinde yerel IP adresi, port `5050` ve C derleyicisinin yeşil olarak göründüğü kontrol edilir.
- Sınavlar sekmesinden **"Programlama Lab - Demo Sınavı"** seçilip **Yayınla** butonuna basılır.

## 2. Sınav İçeriği

| Soru | Tür | Puan | Not |
|------|-----|------|-----|
| 1 | Çoktan seçmeli | 20 | Doğru şık: `B) O(log n)` |
| 2 | Klasik | 20 | Beklenen cevap: `O(n log n)` |
| 3 | C kodlama | 60 | Dizideki en büyük mutlak fark (`|a[i] - a[j]|`), beklenen: `O(n)` zaman, `O(1)` yer, ağırlıklar: %60 doğruluk / %25 zaman / %15 yer, 2 örnek + 3 gizli test |

## 3. Öğrenci Senaryoları

Öğrenci bilgisayarlarında `python main_student.py` açılıp eğitmen IP'sine bağlanılır. Farklı sınıflardan (ör. `3A` ve `3B`) kayıt olunarak sınıf bazlı raporlama da gösterilir.

### Gösterim Sırası

1. **Gerçek zamanlı derleme hatası (`demo/cozumler/1_derleme_hatasi.c`):**
   - Öğrenci editöre bu kodu yapıştırıp **Derle ve test et** butonuna basar.
   - Noktalı virgül hatası satır numarasıyla anında ekranda görünür.

2. **Öğrenci 1 (Sınıf `3A`) — Optimal çözüm (`demo/cozumler/2_optimal_on_o1.c`):**
   - Soru 1: `O(log n)` (20 puan)
   - Soru 2: `o(n log n)` (birebir eşleşme -> otomatik 20 puan)
   - Soru 3: `2_optimal_on_o1.c` -> **Derle ve test et** ile 5/5 test geçer (gizli testlerin girdisi/çıktısı görünmez).
   - Teslim sonrası ölçülen: `O(n)` zaman, `O(1)` yer -> **60 / 60** (Toplam **100 / 100**).

3. **Öğrenci 2 (Sınıf `3A`) — Fazla bellek kullanan çözüm (`demo/cozumler/3_dizi_on_on.c`):**
   - Soru 1: `O(log n)` (20 puan)
   - Soru 2: `Merge sort bol ve yonet ile n log n calisir` (birebir aynı değil -> eğitmenin elle puanlamasına düşer)
   - Soru 3: `3_dizi_on_on.c` -> 5/5 test geçer, zaman `O(n)` ama dizi ayırdığı için yer `O(n)` ölçülür -> yer karmaşıklığından puan kırılır: **51 / 60**.

4. **Öğrenci 3 (Sınıf `3B`) — Kaba kuvvet çözüm (`demo/cozumler/4_kabakuvvet_on2.c`):**
   - Soru 1: `O(log n)` (20 puan)
   - Soru 2: `O(n log n)` (20 puan)
   - Soru 3: `4_kabakuvvet_on2.c` -> 5/5 test geçer ama iç içe döngü yüzünden zaman `O(n²)`, yer `O(n)` ölçülür -> karmaşıklık puanı 0 gelir: **36 / 60** (Toplam **76 / 100**).
   - *Vurgulanacak nokta:* Öğrenci 1, 2 ve 3'ün hepsi 5/5 testten geçmesine rağmen algoritmik verimliliğe göre 60, 51 ve 36 puan alır.

5. **Öğrenci 4 (Sınıf `3B`, isteğe bağlı) — Kısmi doğru çözüm (`demo/cozumler/5_kismi_hatali.c`):**
   - `min` ve `max` başlangıcı `0` alındığı için yalnızca 1/5 test geçer -> **12 / 60**.

## 4. Eğitmen Ekranında Gösterilecekler

- **Sonuçlar sekmesi:** Öğrencilerin puanları, bekleyen klasik cevap uyarısı.
- **Cevapları incele ve puanla:**
  - Öğrenci 2'nin klasik sorusuna elle puan verilmesi.
  - Kod cevabında tek raporda derleme + test tablosu + karmaşıklık karşılaştırması + `n` ölçüm tablosu + puan dökümü.
- **Sınıf ve karmaşıklık raporu:** `3A` ve `3B` sınıf karşılaştırması, HTML olarak tarayıcıda açma ve CSV (Excel) dışa aktarım.
- **Loglar sekmesi:** `KOD_DENEME`, `GONDERIM` ve `KOD_PUANLANDI` kayıtları.
