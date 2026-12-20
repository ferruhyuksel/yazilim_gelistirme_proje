"""
demo/soru_bankasi.py
Programlama Laboratuvarı için hazır 100 soruluk soru bankası verisi:
  56 çoktan seçmeli, 29 klasik, 15 C kodlama sorusu (test senaryoları + beklenen karmaşıklık).

Yüklemek için:  python -m demo.seed_soru_bankasi     (ya da  SinavSistemi.exe --soru-yukle)

Kod sorularının beklenen çıktıları elle yazılmaz: her sorunun Python karşılığı (oracle) çıktıyı
hesaplar, referans C çözümü de aynı çıktıyı vermek zorundadır (demo/test_soru_bankasi.py doğrular).
Klasik soruların cevapları otomatik puanlanabilsin diye kısa ve tek biçimlidir.
"""

CAT_C = "C Temelleri"
CAT_STR = "Diziler ve Stringler"
CAT_PTR = "İşaretçiler ve Bellek"
CAT_ALGO = "Algoritma Analizi"
CAT_SORT = "Sıralama ve Arama"
CAT_DS = "Veri Yapıları"
CAT_CODE = "C Programlama (Kodlama)"

MC_POINTS = 5
CLASSIC_POINTS = 10
CODE_POINTS = 20

# (kategori, soru, şıklar, doğru şık sırası)
MULTIPLE_CHOICE = [
    (CAT_C, "C dilinde bir programın çalışmaya başladığı fonksiyon hangisidir?",
     ["start()", "main()", "init()", "run()"], 1),
    (CAT_C, "printf ile bir tam sayıyı (int) yazdırmak için hangi biçim belirteci kullanılır?",
     ["%f", "%c", "%d", "%s"], 2),
    (CAT_C, "Aşağıdakilerden hangisi C'de geçerli bir değişken adıdır?",
     ["2sayi", "toplam_deger", "int", "ilk-sayi"], 1),
    (CAT_C, "int x = 7 / 2; satırından sonra x'in değeri nedir?",
     ["3.5", "4", "3", "3.0"], 2),
    (CAT_C, "7 % 3 ifadesinin sonucu nedir?",
     ["1", "2", "0", "2.33"], 0),
    (CAT_C, "Aşağıdaki döngülerden hangisi gövdesini koşul ne olursa olsun en az bir kez çalıştırır?",
     ["for", "while", "do-while", "Hiçbiri"], 2),
    (CAT_C, "switch yapısında bir case bloğundan çıkmak için kullanılan anahtar kelime hangisidir?",
     ["continue", "exit", "return", "break"], 3),
    (CAT_C, "C'de sizeof(char) ifadesinin değeri her zaman kaçtır?",
     ["1", "2", "4", "Derleyiciye göre değişir"], 0),
    (CAT_C, "Bir döngünün o anki adımını atlayıp bir sonraki adıma geçmek için hangisi kullanılır?",
     ["break", "continue", "goto", "skip"], 1),
    (CAT_C, "scanf(\"%d\", &x); satırında & işaretinin görevi nedir?",
     ["x'in değerini verir", "x'in bellekteki adresini verir", "x'i sıfırlar", "Mantıksal VE işlemidir"], 1),
    (CAT_C, "Aşağıdakilerden hangisi C'de bir mantıksal operatördür?",
     ["&&", "<<", "%", "^"], 0),
    (CAT_C, "int a = 5; a += 3 * 2; işleminden sonra a'nın değeri nedir?",
     ["16", "11", "13", "10"], 1),
    (CAT_C, "#include <stdio.h> satırı ne işe yarar?",
     ["Programı derler", "Standart giriş/çıkış fonksiyonlarının bildirimlerini ekler",
      "Bellek ayırır", "Programı sonlandırır"], 1),

    (CAT_STR, "int a[10]; dizisinin geçerli son indisi kaçtır?",
     ["10", "9", "11", "1"], 1),
    (CAT_STR, "C'de bir karakter dizisinin (string) sonunu belirten karakter hangisidir?",
     ["'\\n'", "'\\0'", "' ' (boşluk)", "EOF"], 1),
    (CAT_STR, "strlen(\"merhaba\") çağrısı ne döndürür?",
     ["8", "7", "6", "Derleme hatası verir"], 1),
    (CAT_STR, "İki stringi karşılaştırmak için hangi standart fonksiyon kullanılır?",
     ["strcat", "strcpy", "strcmp", "strlen"], 2),
    (CAT_STR, "char s[] = \"abc\"; dizisi bellekte kaç bayt yer kaplar?",
     ["3", "4", "2", "1"], 1),
    (CAT_STR, "int m[3][4]; şeklinde tanımlanan iki boyutlu dizide toplam kaç eleman vardır?",
     ["7", "12", "16", "9"], 1),
    (CAT_STR, "Bir dizi fonksiyona parametre olarak gönderildiğinde fonksiyona aslında ne aktarılır?",
     ["Dizinin tüm elemanlarının kopyası", "Dizinin ilk elemanının adresi",
      "Dizinin uzunluğu", "Dizinin son elemanı"], 1),
    (CAT_STR, "strcpy(hedef, kaynak) fonksiyonu ne yapar?",
     ["İki stringi birleştirir", "kaynak stringini hedef dizisine kopyalar",
      "İki stringi karşılaştırır", "String uzunluğunu bulur"], 1),
    (CAT_STR, "int a[5] = {1, 2}; tanımından sonra a[4]'ün değeri nedir?",
     ["Belirsiz (çöp değer)", "2", "0", "1"], 2),

    (CAT_PTR, "int *p; tanımında p nedir?",
     ["Bir tam sayı", "Bir tam sayının adresini tutan işaretçi", "Bir dizi", "Bir fonksiyon"], 1),
    (CAT_PTR, "int x = 10; int *p = &x; *p = 20; satırlarından sonra x'in değeri nedir?",
     ["10", "20", "x'in adresi", "Derleme hatası"], 1),
    (CAT_PTR, "Çalışma anında (dinamik) bellek ayırmak için kullanılan fonksiyon hangisidir?",
     ["free", "malloc", "sizeof", "printf"], 1),
    (CAT_PTR, "malloc ile ayrılan bellek işi bitince hangi fonksiyonla geri verilmelidir?",
     ["delete", "release", "free", "clear"], 2),
    (CAT_PTR, "malloc istenen belleği ayıramadığında ne döndürür?",
     ["0 baytlık bir blok", "NULL", "-1", "Program kendiliğinden durur"], 1),
    (CAT_PTR, "int a[5]; int *p = a; tanımlarından sonra *(p + 2) ifadesi hangisine eşittir?",
     ["a[2]", "a[0] + 2", "&a[2]", "a[3]"], 0),
    (CAT_PTR, "calloc ile malloc arasındaki temel fark nedir?",
     ["calloc ayırdığı belleği sıfırlar", "calloc belleği serbest bırakır",
      "malloc yalnızca diziler için kullanılır", "Hiçbir fark yoktur"], 0),
    (CAT_PTR, "Gösterdiği bellek serbest bırakıldıktan sonra hâlâ kullanılmaya çalışılan işaretçiye ne ad verilir?",
     ["NULL işaretçi", "Boşta kalan (dangling) işaretçi", "void işaretçi", "Fonksiyon işaretçisi"], 1),
    (CAT_PTR, "Ayrılan belleğin hiç free edilmemesi sonucu oluşan duruma ne denir?",
     ["Yığın taşması", "Bellek sızıntısı (memory leak)", "Segmentation fault", "Tampon taşması"], 1),

    (CAT_ALGO, "Her biri 1'den n'e kadar dönen iç içe iki for döngüsünün zaman karmaşıklığı nedir?",
     ["O(n)", "O(n log n)", "O(n²)", "O(2n)"], 2),
    (CAT_ALGO, "Bir dizinin ilk elemanına indisle erişmenin zaman karmaşıklığı nedir?",
     ["O(1)", "O(log n)", "O(n)", "O(n²)"], 0),
    (CAT_ALGO, "Her adımda problemi yarıya indiren bir algoritmanın zaman karmaşıklığı genellikle nedir?",
     ["O(n)", "O(log n)", "O(n²)", "O(1)"], 1),
    (CAT_ALGO, "Aşağıdakilerden hangisi n büyüdükçe en hızlı artar?",
     ["O(n log n)", "O(n²)", "O(n)", "O(log n)"], 1),
    (CAT_ALGO, "for (i = 1; i < n; i *= 2) döngüsü yaklaşık kaç kez döner?",
     ["n", "n / 2", "log₂ n", "n²"], 2),
    (CAT_ALGO, "n elemanlı bir diziyi ek bir diziye kopyalayan algoritmanın yer karmaşıklığı nedir?",
     ["O(1)", "O(log n)", "O(n)", "O(n²)"], 2),
    (CAT_ALGO, "Big-O gösterimi genellikle algoritmanın hangi durumunu ifade eder?",
     ["En iyi durum", "Ortalama durum", "En kötü durum için üst sınır", "Bellek adresini"], 2),
    (CAT_ALGO, "T(n) = 3n² + 5n + 20 fonksiyonunun Big-O karşılığı nedir?",
     ["O(n)", "O(n²)", "O(3n²)", "O(20)"], 1),
    (CAT_ALGO, "Özyinelemeli (recursive) naif Fibonacci hesabının zaman karmaşıklığı yaklaşık nedir?",
     ["O(n)", "O(log n)", "O(2ⁿ)", "O(n²)"], 2),
    (CAT_ALGO, "Kullandığı değişken sayısı girdi boyutundan bağımsız olan bir algoritmanın yer karmaşıklığı nedir?",
     ["O(1)", "O(n)", "O(log n)", "O(n²)"], 0),

    (CAT_SORT, "İkili arama (binary search) uygulayabilmek için dizinin hangi özelliği olmalıdır?",
     ["Elemanları pozitif olmalı", "Sıralı olmalı", "Uzunluğu 2'nin kuvveti olmalı",
      "Elemanları tekrarsız olmalı"], 1),
    (CAT_SORT, "Merge sort algoritmasının en kötü durum zaman karmaşıklığı nedir?",
     ["O(n²)", "O(n log n)", "O(n)", "O(log n)"], 1),
    (CAT_SORT, "Quick sort algoritmasının en kötü durum zaman karmaşıklığı nedir?",
     ["O(n log n)", "O(n)", "O(n²)", "O(log n)"], 2),
    (CAT_SORT, "Bubble sort'ta her geçişin sonunda ne olur?",
     ["En küçük eleman başa gelir", "Henüz yerleşmemiş en büyük eleman sona yerleşir",
      "Dizi ikiye bölünür", "Bir pivot seçilir"], 1),
    (CAT_SORT, "Sıralı olmayan n elemanlı bir dizide doğrusal aramanın en kötü durum zaman karmaşıklığı nedir?",
     ["O(1)", "O(log n)", "O(n)", "O(n log n)"], 2),
    (CAT_SORT, "Aşağıdaki sıralama algoritmalarından hangisi kararlı (stable) değildir?",
     ["Merge sort", "Insertion sort", "Bubble sort", "Selection sort"], 3),
    (CAT_SORT, "Neredeyse sıralı küçük dizilerde genellikle en iyi performansı hangisi gösterir?",
     ["Insertion sort", "Selection sort", "Heap sort", "İlk elemanı pivot alan quick sort"], 0),
    (CAT_SORT, "C standart kütüphanesindeki hazır sıralama fonksiyonu hangisidir?",
     ["sort", "qsort", "msort", "arraysort"], 1),

    (CAT_DS, "Yığın (stack) veri yapısı hangi prensiple çalışır?",
     ["FIFO", "LIFO", "Rastgele erişim", "Öncelik sırası"], 1),
    (CAT_DS, "Kuyruk (queue) veri yapısı hangi prensiple çalışır?",
     ["LIFO", "FIFO", "Rastgele erişim", "Öncelik sırası"], 1),
    (CAT_DS, "Tek yönlü bağlı listede bir düğüm genellikle neleri içerir?",
     ["Yalnızca veri", "Veri ve sonraki düğümün adresi", "Yalnızca adres",
      "Veri ve listenin uzunluğu"], 1),
    (CAT_DS, "Dengeli bir ikili arama ağacında arama işleminin zaman karmaşıklığı nedir?",
     ["O(1)", "O(log n)", "O(n)", "O(n²)"], 1),
    (CAT_DS, "Bağlı listenin dizilere göre avantajı hangisidir?",
     ["İndeksle O(1) erişim", "Başa eleman eklemenin O(1) olması", "Daha az bellek kullanması",
      "Önbellek dostu olması"], 1),
    (CAT_DS, "C'de var olan bir veri tipine yeni bir ad vermek için hangi anahtar kelime kullanılır?",
     ["struct", "typedef", "define", "union"], 1),
    (CAT_DS, "İkili ağaçta önce sol alt ağaç, sonra kök, sonra sağ alt ağacın gezildiği dolaşma hangisidir?",
     ["Preorder", "Inorder", "Postorder", "Level-order"], 1),
]

# (kategori, soru, beklenen cevap). Cevap birebir aynıysa (büyük/küçük harf ve boşluk
# önemsiz) otomatik tam puan verilir, farklıysa eğitmen elle puanlar.
CLASSIC = [
    (CAT_C, "C'de standart giriş/çıkış kütüphanesinin başlık dosyasının adı nedir? (ör. dosya.h)", "stdio.h"),
    (CAT_C, "Ekrana biçimli çıktı yazdıran standart C fonksiyonunun adı nedir?", "printf"),
    (CAT_C, "Klavyeden biçimli girdi okuyan standart C fonksiyonunun adı nedir?", "scanf"),
    (CAT_C, "İki operandı da int olan 10 / 4 ifadesinin C'deki sonucu nedir?", "2"),
    (CAT_C, "17 % 5 ifadesinin sonucu nedir?", "2"),
    (CAT_C, "Ondalıklı sayıları çift duyarlıkta tutan C veri tipinin adı nedir?", "double"),
    (CAT_C, "Değeri sonradan değiştirilemeyen değişken tanımlamak için kullanılan anahtar kelime nedir?", "const"),
    (CAT_STR, "Bir stringi başka bir stringin sonuna ekleyen standart C fonksiyonunun adı nedir?", "strcat"),
    (CAT_STR, "Bir stringin uzunluğunu veren standart C fonksiyonunun adı nedir?", "strlen"),
    (CAT_STR, "int a[8]; dizisinde ilk elemanın indisi kaçtır?", "0"),
    (CAT_STR, "char s[20] = \"KOU\"; tanımından sonra strlen(s) kaç döndürür?", "3"),
    (CAT_PTR, "Bir değişkenin bellekteki adresini veren tekli operatör hangisidir? (tek karakter)", "&"),
    (CAT_PTR, "Bir işaretçinin gösterdiği adresteki değere erişmek için kullanılan tekli operatör hangisidir? (tek karakter)", "*"),
    (CAT_PTR, "malloc, calloc, realloc ve free fonksiyonlarının bildirildiği başlık dosyasının adı nedir?", "stdlib.h"),
    (CAT_PTR, "Hiçbir geçerli adresi göstermeyen işaretçi için kullanılan sabitin adı nedir?", "NULL"),
    (CAT_PTR, "64 bitlik bir sistemde sizeof(char *) genellikle kaç bayttır?", "8"),
    (CAT_ALGO, "İkili aramanın en kötü durum zaman karmaşıklığı nedir? (Big-O ile, ör. O(n))", "O(log n)"),
    (CAT_ALGO, "Bubble sort'un en kötü durum zaman karmaşıklığı nedir? (Big-O ile, üs için ^ kullanın, ör. O(n^3))", "O(n^2)"),
    (CAT_ALGO, "Bir dizinin tüm elemanlarını tek döngüyle toplayan algoritmanın zaman karmaşıklığı nedir? (Big-O ile)", "O(n)"),
    (CAT_ALGO, "Girdi boyutundan bağımsız, sabit sürede çalışan bir algoritmanın zaman karmaşıklığı nedir? (Big-O ile)", "O(1)"),
    (CAT_ALGO, "Merge sort algoritmasının ek bellek (yer) karmaşıklığı nedir? (Big-O ile)", "O(n)"),
    (CAT_ALGO, "log₂(1024) değeri kaçtır?", "10"),
    (CAT_SORT, "Diziyi sürekli ikiye bölüp sıralı parçaları birleştiren sıralama algoritmasının İngilizce adı nedir?", "merge sort"),
    (CAT_SORT, "Bir pivot eleman seçip diziyi bu elemana göre bölen sıralama algoritmasının İngilizce adı nedir?", "quick sort"),
    (CAT_SORT, "16 elemanlı sıralı bir dizide ikili arama en kötü durumda en fazla kaç karşılaştırma yapar?", "5"),
    (CAT_DS, "Son giren elemanın ilk çıktığı veri yapısının Türkçe adı nedir?", "yığın"),
    (CAT_DS, "İlk giren elemanın ilk çıktığı veri yapısının Türkçe adı nedir?", "kuyruk"),
    (CAT_DS, "Yığına (stack) eleman ekleme işleminin İngilizce adı nedir?", "push"),
    (CAT_DS, "C'de farklı tipteki alanları tek bir yapıda toplamak için kullanılan anahtar kelime nedir?", "struct"),
]


# ---------------------------------------------------------------------------
# C kodlama soruları
# ---------------------------------------------------------------------------

STARTER = "#include <stdio.h>\n\nint main(void) {\n    \n    return 0;\n}\n"


def _nums(text):
    parts = text.split()
    n = int(parts[0])
    return [int(x) for x in parts[1:1 + n]]


def _word(text):
    parts = text.split()
    return parts[1] if len(parts) > 1 else ""


def _o_fib(text):
    n = int(text.split()[0])
    a, b = 0, 1
    for _ in range(n):
        a, b = b, (a + b) % 1000000007
    return a


def _o_primes(text):
    n = int(text.split()[0])
    if n < 2:
        return 0
    sieve = bytearray([1]) * (n + 1)
    sieve[0] = sieve[1] = 0
    i = 2
    while i * i <= n:
        if sieve[i]:
            sieve[i * i::i] = bytearray(len(sieve[i * i::i]))
        i += 1
    return sum(sieve)


def _o_kadane(text):
    a = _nums(text)
    best = cur = a[0]
    for x in a[1:]:
        cur = max(x, cur + x)
        best = max(best, cur)
    return best


def _o_longest_inc(text):
    a = _nums(text)
    best = cur = 1
    for i in range(1, len(a)):
        cur = cur + 1 if a[i] > a[i - 1] else 1
        best = max(best, cur)
    return best


def _o_second(text):
    distinct = sorted(set(_nums(text)), reverse=True)
    return distinct[1] if len(distinct) > 1 else -1


def _o_most_common(text):
    w = _word(text)
    counts = {}
    for ch in w:
        counts[ch] = counts.get(ch, 0) + 1
    return min(counts, key=lambda c: (-counts[c], c))


# Her soru: (soru metni, analiz girdi türü, beklenen zaman, beklenen yer, girdiler (ilk 2 örnek),
#            oracle(girdi) -> çıktı, referans C çözümü)
CODE = [
    ("İlk satırda N (1 <= N <= 1000000), ikinci satırda N tam sayı verilir. Sayıların toplamını yazdırın.",
     "array", "O(n)", "O(1)",
     ["5\n1 2 3 4 5\n", "3\n-4 10 -6\n", "1\n42\n", "4\n1000000 1000000 1000000 1000000\n",
      "6\n-1 -2 -3 -4 -5 -6\n"],
     lambda t: sum(_nums(t)), r"""
#include <stdio.h>
int main(void) {
    int n; long long s = 0, x;
    if (scanf("%d", &n) != 1) return 0;
    for (int i = 0; i < n; i++) { scanf("%lld", &x); s += x; }
    printf("%lld\n", s);
    return 0;
}
"""),
    ("İlk satırda N (1 <= N <= 1000000), ikinci satırda N tam sayı verilir. En büyük elemanı yazdırın.",
     "array", "O(n)", "O(1)",
     ["5\n3 9 1 7 4\n", "4\n-5 -1 -9 -2\n", "1\n0\n", "6\n8 8 8 8 8 8\n", "5\n-100 50 999999 3 -7\n"],
     lambda t: max(_nums(t)), r"""
#include <stdio.h>
int main(void) {
    int n; long long x, best;
    if (scanf("%d", &n) != 1) return 0;
    scanf("%lld", &best);
    for (int i = 1; i < n; i++) { scanf("%lld", &x); if (x > best) best = x; }
    printf("%lld\n", best);
    return 0;
}
"""),
    ("İlk satırda N (1 <= N <= 1000000), ikinci satırda N tam sayı verilir. Dizide kaç tane çift sayı olduğunu yazdırın.",
     "array", "O(n)", "O(1)",
     ["6\n1 2 3 4 5 6\n", "3\n1 3 5\n", "1\n0\n", "5\n-2 -4 7 8 11\n", "4\n10 20 30 40\n"],
     lambda t: sum(1 for x in _nums(t) if x % 2 == 0), r"""
#include <stdio.h>
int main(void) {
    int n; long long x; int c = 0;
    if (scanf("%d", &n) != 1) return 0;
    for (int i = 0; i < n; i++) { scanf("%lld", &x); if (x % 2 == 0) c++; }
    printf("%d\n", c);
    return 0;
}
"""),
    ("Bir N (1 <= N <= 1000000000) tam sayısı verilir. 1'den N'e kadar olan sayıların toplamını yazdırın. "
     "(Döngü kullanmadan, formülle çözmeniz beklenir.)",
     "n", "O(1)", "O(1)",
     ["10\n", "1\n", "100\n", "1000000000\n", "7\n"],
     lambda t: int(t.split()[0]) * (int(t.split()[0]) + 1) // 2, r"""
#include <stdio.h>
int main(void) {
    long long n;
    if (scanf("%lld", &n) != 1) return 0;
    printf("%lld\n", n * (n + 1) / 2);
    return 0;
}
"""),
    ("Bir N (0 <= N <= 100000000) verilir. F(0) = 0, F(1) = 1, F(k) = F(k-1) + F(k-2) olmak üzere "
     "F(N) mod 1000000007 değerini yazdırın. (Özyineleme yerine döngü kullanın.)",
     "n", "O(n)", "O(1)",
     ["10\n", "0\n", "1\n", "50\n", "1000\n"],
     _o_fib, r"""
#include <stdio.h>
int main(void) {
    long long n, a = 0, b = 1, t;
    if (scanf("%lld", &n) != 1) return 0;
    for (long long i = 0; i < n; i++) { t = (a + b) % 1000000007LL; a = b; b = t; }
    printf("%lld\n", a);
    return 0;
}
"""),
    ("Bir N (1 <= N <= 10000000) verilir. N'e eşit veya N'den küçük asal sayıların adedini yazdırın. "
     "(Eratosthenes kalburu önerilir.)",
     "n", "O(n log n)", "O(n)",
     ["10\n", "1\n", "2\n", "100\n", "30\n"],
     _o_primes, r"""
#include <stdio.h>
#include <stdlib.h>
int main(void) {
    long long n;
    if (scanf("%lld", &n) != 1) return 0;
    if (n < 2) { printf("0\n"); return 0; }
    char *s = malloc((size_t)n + 1);
    if (!s) return 1;
    for (long long i = 0; i <= n; i++) s[i] = 1;
    s[0] = s[1] = 0;
    for (long long i = 2; i * i <= n; i++)
        if (s[i]) for (long long j = i * i; j <= n; j += i) s[j] = 0;
    long long c = 0;
    for (long long i = 2; i <= n; i++) c += s[i];
    printf("%lld\n", c);
    free(s);
    return 0;
}
"""),
    ("İlk satırda N (1 <= N <= 1000000), ikinci satırda N tam sayı verilir. Dizinin medyanını yazdırın: "
     "dizi küçükten büyüğe sıralandığında (N-1)/2 indisindeki (tam sayı bölmesi) eleman.",
     "array", "O(n log n)", "O(n)",
     ["5\n3 1 4 1 5\n", "4\n10 2 8 4\n", "1\n7\n", "6\n-3 -1 -2 -6 -5 -4\n", "3\n5 5 5\n"],
     lambda t: sorted(_nums(t))[(len(_nums(t)) - 1) // 2], r"""
#include <stdio.h>
#include <stdlib.h>
static int cmp(const void *a, const void *b) {
    long long x = *(const long long *)a, y = *(const long long *)b;
    return (x > y) - (x < y);
}
int main(void) {
    int n;
    if (scanf("%d", &n) != 1) return 0;
    long long *a = malloc((size_t)n * sizeof(long long));
    if (!a) return 1;
    for (int i = 0; i < n; i++) scanf("%lld", &a[i]);
    qsort(a, n, sizeof(long long), cmp);
    printf("%lld\n", a[(n - 1) / 2]);
    free(a);
    return 0;
}
"""),
    ("İlk satırda N (1 <= N <= 1000000), ikinci satırda N tam sayı verilir. Dizide birbirinden farklı "
     "kaç değer olduğunu yazdırın.",
     "array", "O(n log n)", "O(n)",
     ["6\n1 2 2 3 3 3\n", "4\n7 7 7 7\n", "1\n5\n", "5\n-1 1 -1 1 0\n", "5\n10 20 30 40 50\n"],
     lambda t: len(set(_nums(t))), r"""
#include <stdio.h>
#include <stdlib.h>
static int cmp(const void *a, const void *b) {
    long long x = *(const long long *)a, y = *(const long long *)b;
    return (x > y) - (x < y);
}
int main(void) {
    int n;
    if (scanf("%d", &n) != 1) return 0;
    long long *a = malloc((size_t)n * sizeof(long long));
    if (!a) return 1;
    for (int i = 0; i < n; i++) scanf("%lld", &a[i]);
    qsort(a, n, sizeof(long long), cmp);
    int c = n > 0 ? 1 : 0;
    for (int i = 1; i < n; i++) if (a[i] != a[i - 1]) c++;
    printf("%d\n", c);
    free(a);
    return 0;
}
"""),
    ("İlk satırda N (1 <= N <= 1000000), ikinci satırda N küçük harften (a-z) oluşan bir kelime verilir. "
     "Kelimedeki sesli harflerin (a, e, i, o, u) sayısını yazdırın.",
     "string", "O(n)", "O(1)",
     ["7\nmerhaba\n", "3\nxyz\n", "1\na\n", "10\nprogramlar\n", "5\naeiou\n"],
     lambda t: sum(1 for ch in _word(t) if ch in "aeiou"), r"""
#include <stdio.h>
int main(void) {
    int n, c = 0; char ch;
    if (scanf("%d", &n) != 1) return 0;
    for (int i = 0; i < n; i++) {
        scanf(" %c", &ch);
        if (ch == 'a' || ch == 'e' || ch == 'i' || ch == 'o' || ch == 'u') c++;
    }
    printf("%d\n", c);
    return 0;
}
"""),
    ("İlk satırda N (1 <= N <= 1000000), ikinci satırda N küçük harften oluşan bir kelime verilir. "
     "Kelime palindrom ise EVET, değilse HAYIR yazdırın.",
     "string", "O(n)", "O(n)",
     ["5\nkayak\n", "5\nkitap\n", "1\nx\n", "4\nabba\n", "6\nabcdba\n"],
     lambda t: "EVET" if _word(t) == _word(t)[::-1] else "HAYIR", r"""
#include <stdio.h>
#include <stdlib.h>
int main(void) {
    int n;
    if (scanf("%d", &n) != 1) return 0;
    char *s = malloc((size_t)n + 1);
    if (!s) return 1;
    scanf("%s", s);
    int ok = 1;
    for (int i = 0, j = n - 1; i < j; i++, j--) if (s[i] != s[j]) { ok = 0; break; }
    printf(ok ? "EVET\n" : "HAYIR\n");
    free(s);
    return 0;
}
"""),
    ("İlk satırda N (1 <= N <= 1000000), ikinci satırda N küçük harften oluşan bir kelime verilir. "
     "En çok geçen harfi yazdırın; eşitlik varsa alfabede önce geleni yazdırın.",
     "string", "O(n)", "O(1)",
     ["7\nmerhaba\n", "3\nabc\n", "1\nz\n", "6\nbbbaaa\n", "9\nprogramla\n"],
     _o_most_common, r"""
#include <stdio.h>
int main(void) {
    int n, cnt[26] = {0}; char ch;
    if (scanf("%d", &n) != 1) return 0;
    for (int i = 0; i < n; i++) { scanf(" %c", &ch); cnt[ch - 'a']++; }
    int best = 0;
    for (int k = 1; k < 26; k++) if (cnt[k] > cnt[best]) best = k;
    printf("%c\n", 'a' + best);
    return 0;
}
"""),
    ("İlk satırda N (1 <= N <= 1000000), ikinci satırda N tam sayı verilir. Ardışık elemanlardan oluşan "
     "boş olmayan bir alt dizinin elde edilebilecek en büyük toplamını yazdırın.",
     "array", "O(n)", "O(1)",
     ["9\n-2 1 -3 4 -1 2 1 -5 4\n", "3\n-5 -2 -9\n", "1\n8\n", "5\n1 2 3 4 5\n", "6\n5 -10 6 -1 3 -20\n"],
     _o_kadane, r"""
#include <stdio.h>
int main(void) {
    int n; long long x, best, cur;
    if (scanf("%d", &n) != 1) return 0;
    scanf("%lld", &x); best = cur = x;
    for (int i = 1; i < n; i++) {
        scanf("%lld", &x);
        cur = (cur + x > x) ? cur + x : x;
        if (cur > best) best = cur;
    }
    printf("%lld\n", best);
    return 0;
}
"""),
    ("Bir N (0 <= N <= 1000000000) verilir. N'nin ikili (binary) gösterimindeki 1 bitlerinin sayısını yazdırın.",
     "n", "O(log n)", "O(1)",
     ["5\n", "0\n", "1\n", "1023\n", "1000000000\n"],
     lambda t: bin(int(t.split()[0])).count("1"), r"""
#include <stdio.h>
int main(void) {
    long long n; int c = 0;
    if (scanf("%lld", &n) != 1) return 0;
    while (n > 0) { c += (int)(n & 1); n >>= 1; }
    printf("%d\n", c);
    return 0;
}
"""),
    ("İlk satırda N (1 <= N <= 1000000), ikinci satırda N tam sayı verilir. Kesintisiz (ardışık indisli) ve "
     "kesin artan en uzun alt dizinin uzunluğunu yazdırın.",
     "array", "O(n)", "O(1)",
     ["6\n1 2 3 2 3 4\n", "4\n5 4 3 2\n", "1\n9\n", "5\n1 1 1 1 1\n", "7\n-3 -2 -1 0 5 1 2\n"],
     _o_longest_inc, r"""
#include <stdio.h>
int main(void) {
    int n, best = 1, cur = 1; long long prev, x;
    if (scanf("%d", &n) != 1) return 0;
    scanf("%lld", &prev);
    for (int i = 1; i < n; i++) {
        scanf("%lld", &x);
        cur = (x > prev) ? cur + 1 : 1;
        if (cur > best) best = cur;
        prev = x;
    }
    printf("%d\n", best);
    return 0;
}
"""),
    ("İlk satırda N (1 <= N <= 1000000), ikinci satırda N tam sayı verilir. Dizideki ikinci en büyük FARKLI "
     "değeri yazdırın; böyle bir değer yoksa -1 yazdırın.",
     "array", "O(n)", "O(1)",
     ["5\n3 9 1 7 4\n", "3\n5 5 5\n", "1\n8\n", "4\n10 10 9 9\n", "5\n-1 -5 -3 -1 -2\n"],
     _o_second, r"""
#include <stdio.h>
int main(void) {
    int n, has2 = 0; long long x, first, second = 0;
    if (scanf("%d", &n) != 1) return 0;
    scanf("%lld", &first);
    for (int i = 1; i < n; i++) {
        scanf("%lld", &x);
        if (x > first) { second = first; has2 = 1; first = x; }
        else if (x < first && (!has2 || x > second)) { second = x; has2 = 1; }
    }
    if (has2) printf("%lld\n", second); else printf("-1\n");
    return 0;
}
"""),
]


def code_question_specs():
    """Kod sorularını soru bankası biçimine çevirir: test çıktıları oracle ile hesaplanır,
    ilk iki test öğrenciye gösterilen örnektir."""
    specs = []
    for text, kind, exp_t, exp_s, inputs, oracle, reference in CODE:
        tests = [{"input": inp, "expected_output": f"{oracle(inp)}\n", "is_sample": i < 2}
                 for i, inp in enumerate(inputs)]
        specs.append({
            "text": text, "reference": reference.lstrip("\n"),
            "code_spec": {"tests": tests, "expected_time": exp_t, "expected_space": exp_s,
                          "size_kind": kind, "w_correct": 70, "w_time": 15, "w_space": 15,
                          "starter_code": STARTER},
        })
    return specs


TOTAL = len(MULTIPLE_CHOICE) + len(CLASSIC) + len(CODE)
