"""
common/complexity_labels.py
Karmaşıklık sınıfı etiketleri ve karşılaştırma kuralları. Hem eğitmen/sunucu hem öğrenci
arayüzü kullanır (ağır bir bağımlılığı yoktur).
"""

# Sıralı sınıflar: indeks büyüdükçe algoritma kötüleşir
CLASSES = ["O(1)", "O(log n)", "O(n)", "O(n log n)", "O(n²)", "O(n³)"]

# Girdi türleri: eğitmen, soruya "analiz girdi türü" olarak birini seçer
KIND_NONE = "none"        # karmaşıklık analizi yok
KIND_N = "n"              # girdi: tek sayı N
KIND_ARRAY = "array"      # girdi: N, ardından N tam sayı
KIND_STRING = "string"    # girdi: N, ardından N harflik metin
SIZE_KINDS = (KIND_NONE, KIND_N, KIND_ARRAY, KIND_STRING)
KIND_LABELS = {
    KIND_NONE: "Analiz yok",
    KIND_N: "Tek sayı: N",
    KIND_ARRAY: "Dizi: N sonra N sayı",
    KIND_STRING: "Metin: N sonra N harf",
}


def normalize_label(label):
    """'o(n^2)', 'O(N2)', 'O(n log n)' gibi yazımları standart etikete çevirir. Bilinmiyorsa None."""
    if label is None:
        return None
    s = str(label).strip().lower().replace(" ", "").replace("²", "^2").replace("³", "^3")
    if s.startswith("o("):
        s = s[2:]
    s = s.rstrip(")")
    table = {
        "1": "O(1)", "logn": "O(log n)", "n": "O(n)", "nlogn": "O(n log n)",
        "n^2": "O(n²)", "n2": "O(n²)", "n^3": "O(n³)", "n3": "O(n³)",
    }
    return table.get(s)


def rank(label):
    return CLASSES.index(label)


def match_score(measured, expected):
    """Ölçülen karmaşıklık beklenenden iyi ya da eşitse 1, bir sınıf kötüyse 0.5, daha kötüyse 0.
    Biri bilinmiyorsa None."""
    if measured is None or expected is None:
        return None
    diff = rank(measured) - rank(expected)
    if diff <= 0:
        return 1.0
    return 0.5 if diff == 1 else 0.0
