"""7 хоног тутмын "Trend Digest" тайлан.

Долоо хоногийн шилдэг салбар, сэдвүүдийг нэгтгэж HTML тайлан бэлдэнэ.
Даваа гариг бүр scheduler-ээс автоматаар имэйлдэнэ (SMTP тохируулсан бол),
дашбордоос хүссэн үедээ үзэж/хэвлэж (PDF болгож) болно.
"""
import time

import alerts
import analyzer
import history
import sentiment as senti_mod


def build_digest() -> dict:
    """Сүүлийн 7 хоногийн нэгдсэн тайлангийн өгөгдөл."""
    week = history.get_articles(hours_from=24 * 7)
    prev_week = history.get_articles(hours_from=24 * 14, hours_to=24 * 7)

    categories = analyzer.categorize(week)
    prev_cats = {c["category"]: c["article_count"] for c in analyzer.categorize(prev_week)}
    for c in categories:
        prev = prev_cats.get(c["category"], 0)
        c["change_pct"] = round(100 * (c["article_count"] - prev) / prev) if prev else None

    keywords = analyzer.trending_keywords(week, prev_week, baseline_days=7.0, top_n=10)
    senti = senti_mod.analyze_articles(week)

    return {
        "generated_at": time.time(),
        "period": {"days": 7,
                   "from": time.strftime("%Y-%m-%d", time.localtime(time.time() - 7 * 86400)),
                   "to": time.strftime("%Y-%m-%d")},
        "article_count": len(week),
        "prev_article_count": len(prev_week),
        "top_categories": categories[:5],
        "top_keywords": keywords,
        "sentiment": senti,
    }


def render_html(d: dict) -> str:
    """Хэвлэхэд (PDF) тохирсон цэвэр HTML тайлан."""
    def esc(s):
        return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    cats = "".join(
        f"<tr><td>{esc(c['category'])}</td><td style='text-align:right'>{c['article_count']}</td>"
        f"<td style='text-align:right'>{c['share_pct']}%</td>"
        f"<td style='text-align:right'>{'+' if (c.get('change_pct') or 0) > 0 else ''}"
        f"{c['change_pct'] if c.get('change_pct') is not None else '—'}%</td></tr>"
        for c in d["top_categories"])

    kws = "".join(
        f"<tr><td>{esc(k['keyword'])}{' 🆕' if k.get('is_new') else ''}</td>"
        f"<td style='text-align:right'>{k['count']}</td>"
        f"<td style='text-align:right'>x{k['burst']}</td>"
        f"<td>{esc(', '.join(k['sources'][:3]))}</td></tr>"
        for k in d["top_keywords"])

    s = d["sentiment"]
    diff = d["article_count"] - d["prev_article_count"]
    return f"""<!DOCTYPE html><html lang="mn"><head><meta charset="utf-8">
<title>Trend Digest {d['period']['to']}</title>
<style>
  body{{font-family:'Segoe UI',system-ui,sans-serif;color:#1a2132;max-width:760px;
       margin:32px auto;padding:0 20px;line-height:1.55}}
  h1{{font-size:22px;border-bottom:3px solid #4f8ef7;padding-bottom:8px}}
  h2{{font-size:16px;margin-top:28px}}
  table{{width:100%;border-collapse:collapse;font-size:14px}}
  th,td{{padding:7px 10px;border-bottom:1px solid #dde3ee;text-align:left}}
  th{{background:#f2f5fb;font-weight:600}}
  .kpi{{display:inline-block;margin-right:28px}}
  .kpi b{{font-size:22px;display:block}}
  .muted{{color:#68738c;font-size:12px}}
  @media print{{body{{margin:0}}}}
</style></head><body>
<h1>📊 Долоо хоногийн Trend Digest</h1>
<p class="muted">{d['period']['from']} — {d['period']['to']} · Business Trend Analyzer</p>
<p>
  <span class="kpi"><b>{d['article_count']}</b>нийт мэдээ ({'+' if diff >= 0 else ''}{diff} өмнөх 7 хоногоос)</span>
  <span class="kpi"><b>{s['positive_pct']}%</b>эерэг өнгө аяс</span>
  <span class="kpi"><b>{s['negative_pct']}%</b>сөрөг өнгө аяс</span>
</p>
<h2>🏭 Хамгийн идэвхтэй 5 салбар</h2>
<table><tr><th>Салбар</th><th>Мэдээ</th><th>Хувь</th><th>Өөрчлөлт</th></tr>{cats}</table>
<h2>🔥 Хамгийн тренд болсон 10 сэдэв</h2>
<table><tr><th>Сэдэв</th><th>Давтамж</th><th>Өсөлт</th><th>Эх сурвалж</th></tr>{kws}</table>
<p class="muted">Өсөлт x = сүүлийн 7 хоног vs өмнөх 7 хоногийн өдрийн дундаж.
Автоматаар үүсгэсэн тайлан — {time.strftime('%Y-%m-%d %H:%M')}</p>
</body></html>"""


def send_weekly_digest() -> dict:
    """Digest бэлдэж имэйлээр илгээнэ (SMTP тохируулсан үед)."""
    d = build_digest()
    html = render_html(d)
    if not alerts.email_available():
        return {"sent": False, "note": "SMTP тохируулаагүй тул имэйл илгээгдсэнгүй.", "digest": d}
    ok = alerts.send_email(
        f"Долоо хоногийн Trend Digest — {d['period']['to']}", html,
        f"Trend Digest {d['period']['to']}: {d['article_count']} мэдээ, "
        f"шилдэг салбар: {d['top_categories'][0]['category'] if d['top_categories'] else '—'}")
    return {"sent": ok, "digest": d}
