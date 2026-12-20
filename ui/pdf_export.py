"""
ui/pdf_export.py
PDF dışa aktarma (yalnızca eğitmen uygulaması).

  parse_log_line(line)          -> gönderim log satırını alanlarına ayırır
  log_report_html(lines, ...)   -> log satırlarından yazdırılabilir HTML (tablo + özet)
  html_to_pdf(html, path)       -> HTML'i A4 PDF dosyasına yazar (Qt'nin kendi PDF yazıcısı,
                                   ek paket gerekmez)

Log satırı biçimi (server/server.py _write_submission_log):
  2026-12-19 20:45:31 | GONDERIM | sinav=#1 "Vize 1" | ogrenci=ogr1 (Ali Veli) | ip=127.0.0.1 | ...
"""

import html
from datetime import datetime

EVENT_LABELS = {
    "GONDERIM": "Gönderim",
    "REDDEDILDI": "Reddedildi",
    "KOD_DENEME": "Kod denemesi",
    "KOD_PUANLANDI": "Kod puanlandı",
    "KOD_HATA": "Kod değerlendirme hatası",
}
_EVENT_COLORS = {
    "GONDERIM": "#15803d", "REDDEDILDI": "#b91c1c", "KOD_DENEME": "#1d4ed8",
    "KOD_PUANLANDI": "#7c3aed", "KOD_HATA": "#b45309",
}


def parse_log_line(line):
    """Satırı {time, event, exam, student, details} sözlüğüne çevirir. Biçim tanınmazsa
    tüm satır 'details' alanına konur (hiçbir satır kaybolmaz)."""
    parts = [p.strip() for p in line.rstrip("\n").split(" | ")]
    if len(parts) < 4:
        return {"time": "", "event": "", "exam": "", "student": "", "details": line.strip()}
    exam = parts[2][len("sinav="):] if parts[2].startswith("sinav=") else parts[2]
    student = parts[3]
    if student.startswith("ogrenci_id="):
        student = "öğrenci #" + student[len("ogrenci_id="):]
    elif student.startswith("ogrenci="):
        student = student[len("ogrenci="):]
    return {"time": parts[0], "event": parts[1], "exam": exam, "student": student,
            "details": " | ".join(parts[4:])}


def log_report_html(lines, source_path="", title="Sınav Gönderim Logları"):
    """Log satırlarından PDF'e uygun HTML üretir: olay sayıları özeti ve tüm satırların tablosu."""
    rows = [parse_log_line(line) for line in lines if line.strip()]
    counts = {}
    for r in rows:
        if r["event"]:
            counts[r["event"]] = counts.get(r["event"], 0) + 1
    e = lambda x: html.escape(str(x))

    summary = "".join(
        f"<td style='padding:4px 14px 4px 0'><b>{e(EVENT_LABELS.get(k, k))}:</b> {v}</td>"
        for k, v in sorted(counts.items()))
    body = []
    for i, r in enumerate(rows, 1):
        color = _EVENT_COLORS.get(r["event"], "#111827")
        bg = "#f9fafb" if i % 2 == 0 else "#ffffff"
        body.append(
            f"<tr style='background:{bg}'>"
            f"<td>{i}</td><td style='white-space:nowrap'>{e(r['time'])}</td>"
            f"<td style='color:{color}; font-weight:bold'>{e(EVENT_LABELS.get(r['event'], r['event']))}</td>"
            f"<td>{e(r['exam'])}</td><td>{e(r['student'])}</td><td>{e(r['details'])}</td></tr>")
    if not body:
        body.append("<tr><td colspan='6'>Henüz log kaydı yok.</td></tr>")

    return f"""<html><head><meta charset="utf-8"></head>
<body style="font-family:'Segoe UI', Arial, sans-serif; font-size:10pt; color:#111827">
<h2 style="margin:0">{e(title)}</h2>
<p style="color:#4b5563; margin:4px 0 10px 0">
Oluşturulma: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} &nbsp;·&nbsp; Toplam kayıt: {len(rows)}
{('&nbsp;·&nbsp; Kaynak: ' + e(source_path)) if source_path else ''}</p>
<table><tr>{summary}</tr></table>
<table width="100%" cellspacing="0" cellpadding="4" border="1"
       style="border-collapse:collapse; border-color:#d1d5db; margin-top:8px">
<thead><tr style="background:#e5e7eb">
<th align="left" width="3%">#</th><th align="left" width="13%">Tarih / saat</th>
<th align="left" width="10%">Olay</th><th align="left" width="15%">Sınav</th>
<th align="left" width="17%">Öğrenci</th><th align="left" width="42%">Ayrıntı</th>
</tr></thead>
<tbody>{''.join(body)}</tbody></table>
</body></html>"""


def html_to_pdf(html_text, path, landscape=True):
    """HTML'i A4 PDF'e yazar. Hata olursa OSError fırlatır."""
    from PySide6.QtCore import QMarginsF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

    writer = QPdfWriter(str(path))
    writer.setResolution(150)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageOrientation(QPageLayout.Landscape if landscape else QPageLayout.Portrait)
    writer.setPageMargins(QMarginsF(12, 12, 12, 12), QPageLayout.Millimeter)
    writer.setTitle("Sınav Sistemi")
    writer.setCreator("Sınav Sistemi")

    doc = QTextDocument()
    doc.setHtml(html_text)
    rect = writer.pageLayout().paintRectPixels(writer.resolution())
    doc.setPageSize(QSizeF(rect.width(), rect.height()))
    doc.print_(writer)
    del writer   # dosyanın diske yazılıp kapanması için
    try:
        import os
        if os.path.getsize(path) == 0:
            raise OSError("PDF dosyası boş oluştu.")
    except FileNotFoundError:
        raise OSError("PDF dosyası oluşturulamadı (klasöre yazma izni var mı?).")
