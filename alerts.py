"""Сэдвийн сонордуулга — watchlist дэх үгсийн өсөлтийг хянаж Telegram/Email илгээнэ.

Өсөлтийн тооцоо: сүүлийн 24 цагийн дурдагдал vs өмнөх 7 хоногийн өдрийн дундаж.
growth% = (recent / base_daily - 1) × 100. Босго давбал (үг бүрд тохируулсан)
мэдэгдэл илгээж, ALERT_COOLDOWN_HOURS дотор давтахгүй.
"""
import smtplib
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import requests

import config
import history


# ---------------- Илгээх сувгууд ----------------

def telegram_available() -> bool:
    return bool(config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID)


def email_available() -> bool:
    return bool(config.SMTP_HOST and config.SMTP_USER and config.EMAIL_TO)


def send_telegram(text: str) -> bool:
    if not telegram_available():
        return False
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": config.TELEGRAM_CHAT_ID, "text": text, "parse_mode": "HTML"},
            timeout=15)
        return r.ok
    except Exception:
        return False


def send_email(subject: str, html_body: str, text_body: str = "") -> bool:
    if not email_available():
        return False
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = config.SMTP_USER
        msg["To"] = ", ".join(config.EMAIL_TO)
        if text_body:
            msg.attach(MIMEText(text_body, "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=30) as s:
            s.starttls()
            s.login(config.SMTP_USER, config.SMTP_PASSWORD)
            s.sendmail(config.SMTP_USER, config.EMAIL_TO, msg.as_string())
        return True
    except Exception:
        return False


def channels_status() -> dict:
    return {
        "telegram": telegram_available(),
        "email": email_available(),
        "note": ("" if telegram_available() or email_available() else
                 "Мэдэгдэл илгээх суваг тохируулаагүй — TELEGRAM_BOT_TOKEN+TELEGRAM_CHAT_ID "
                 "эсвэл SMTP_HOST/SMTP_USER/SMTP_PASSWORD/EMAIL_TO тохируулна уу. "
                 "Суваггүй үед сонордуулга зөвхөн дашбордын түүхэнд бүртгэгдэнэ."),
    }


# ---------------- Watchlist шалгалт ----------------

def keyword_growth(keyword: str) -> dict:
    """Түлхүүр үгийн сүүлийн 24ц өсөлтийг өмнөх 7 хоногийн суурьтай харьцуулна."""
    kw = keyword.lower()
    recent = [a for a in history.get_articles(hours_from=24)
              if kw in a["title"].lower()]
    baseline = [a for a in history.get_articles(hours_from=24 * 8, hours_to=24)
                if kw in a["title"].lower()]
    span = history.history_span_days()
    baseline_days = min(max(span - 1, 1.0), 7.0)
    base_daily = len(baseline) / baseline_days
    growth_pct = round(100 * (len(recent) / max(base_daily, 0.25) - 1))
    return {
        "keyword": keyword,
        "recent_count": len(recent),
        "baseline_daily_avg": round(base_daily, 2),
        "growth_pct": growth_pct,
        "samples": [{"title": a["title"], "link": a["link"]} for a in recent[:3]],
    }


def check_watchlist(force_notify: bool = False) -> list[dict]:
    """Watchlist-ийн бүх үгийг шалгаж, босго давсанд мэдэгдэл илгээнэ.

    Буцаана: шалгасан үг бүрийн төлөв (triggered эсэх, илгээсэн суваг).
    """
    results = []
    now = time.time()
    for w in history.watchlist_all():
        g = keyword_growth(w["keyword"])
        triggered = (g["growth_pct"] >= w["threshold_pct"] and g["recent_count"] >= 2)
        entry = {**g, "threshold_pct": w["threshold_pct"], "triggered": triggered, "sent_via": ""}

        if triggered or force_notify:
            in_cooldown = (now - history.last_alert_time(w["keyword"])
                           < config.ALERT_COOLDOWN_HOURS * 3600)
            if not in_cooldown or force_notify:
                links = "\n".join(f"• {s['title']}" for s in g["samples"])
                msg = (f"📈 Трендийн сонордуулга: «{w['keyword']}»\n"
                       f"Сүүлийн 24ц: {g['recent_count']} дурдагдал "
                       f"(өсөлт {g['growth_pct']:+d}%, босго {w['threshold_pct']:.0f}%)\n{links}")
                sent = []
                if send_telegram(msg):
                    sent.append("telegram")
                if send_email(f"Трендийн сонордуулга: {w['keyword']}",
                              msg.replace("\n", "<br>"), msg):
                    sent.append("email")
                entry["sent_via"] = ",".join(sent) or "none"
                if triggered:
                    history.alert_log_add(w["keyword"], g["growth_pct"], msg, entry["sent_via"])
            else:
                entry["sent_via"] = "cooldown"
        results.append(entry)
    return results


def send_test() -> dict:
    """Сувгуудын тохиргоог шалгах туршилтын мэдэгдэл."""
    msg = "✅ Business Trend Analyzer: мэдэгдлийн суваг амжилттай холбогдлоо."
    sent = []
    if send_telegram(msg):
        sent.append("telegram")
    if send_email("Business Trend Analyzer — туршилт", msg, msg):
        sent.append("email")
    return {"sent_via": sent, **channels_status()}
