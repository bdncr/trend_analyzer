"""Background worker — өгөгдлийг ард талд тогтмол цуглуулж бэлэн байлгана.

Хэрэглэгч хуудас нээхэд шинэ татаж хүлээлгэдэг байсныг халж, APScheduler-ээр:
  - COLLECT_INTERVAL_MIN тутам: мэдээ татаж SQLite-д хадгална, кэш дулаацуулна,
    семантик индексжүүлэлт хийнэ → дашборд агшин зуур ачаалагдана.
  - ALERT_INTERVAL_MIN тутам: watchlist шалгаж Telegram/Email сонордуулга явуулна.
  - Даваа гараг бүр (DIGEST_WEEKDAY/DIGEST_HOUR): 7 хоногийн digest имэйлдэнэ.

APScheduler суулгаагүй бол threading.Timer fallback-аар ижил ажиллана.
"""
import threading
import time
import traceback

import config

_status = {
    "running": False,
    "backend": "",
    "jobs": {},   # name -> {"last_run": ts, "last_ok": bool, "last_info": str}
}


def _record(name: str, ok: bool, info: str = ""):
    _status["jobs"][name] = {"last_run": time.time(), "last_ok": ok, "last_info": info[:200]}


def _job_collect():
    """Мэдээ цуглуулах + кэш дулаацуулах + семантик индекс."""
    try:
        import history
        import sources
        news = sources.fetch_mn_news()
        added = history.save_articles(news["articles"])
        sources.fetch_youtube_trending("MN")      # кэш дулаацуулна
        for geo in config.DEFAULT_GLOBAL_GEOS[:2]:
            sources.fetch_google_trends(geo)
        indexed = 0
        try:
            import semantic
            indexed = semantic.index_pending()
        except Exception:
            pass
        _record("collect", True, f"шинэ мэдээ: {added}, индексжүүлсэн: {indexed}")
    except Exception as e:
        _record("collect", False, str(e))
        traceback.print_exc()


def _job_alerts():
    try:
        import alerts
        results = alerts.check_watchlist()
        fired = sum(1 for r in results if r["triggered"])
        _record("alerts", True, f"шалгасан: {len(results)}, идэвхжсэн: {fired}")
    except Exception as e:
        _record("alerts", False, str(e))


def _job_digest():
    try:
        import digest
        r = digest.send_weekly_digest()
        _record("digest", True, "имэйл илгээв" if r["sent"] else r.get("note", ""))
    except Exception as e:
        _record("digest", False, str(e))


def start():
    """Аппын startup дээр дуудагдана. SCHEDULER_ENABLED=0 бол юу ч хийхгүй."""
    if not config.SCHEDULER_ENABLED or _status["running"]:
        return
    _status["running"] = True

    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        sched = BackgroundScheduler(timezone="Asia/Ulaanbaatar", daemon=True)
        sched.add_job(_job_collect, "interval", minutes=config.COLLECT_INTERVAL_MIN,
                      id="collect", max_instances=1, coalesce=True)
        sched.add_job(_job_alerts, "interval", minutes=config.ALERT_INTERVAL_MIN,
                      id="alerts", max_instances=1, coalesce=True)
        sched.add_job(_job_digest, "cron", day_of_week=config.DIGEST_WEEKDAY,
                      hour=config.DIGEST_HOUR, minute=0, id="digest")
        sched.start()
        _status["backend"] = "apscheduler"
    except ImportError:
        _start_fallback()
        _status["backend"] = "threading"

    # Эхний цуглуулалтыг шууд ард талд эхлүүлнэ (startup-ыг блоклохгүй)
    threading.Thread(target=_job_collect, daemon=True).start()


def _start_fallback():
    """APScheduler байхгүй үеийн энгийн давталт."""
    def loop(fn, interval_sec):
        def run():
            while True:
                time.sleep(interval_sec)
                fn()
        threading.Thread(target=run, daemon=True).start()

    loop(_job_collect, config.COLLECT_INTERVAL_MIN * 60)
    loop(_job_alerts, config.ALERT_INTERVAL_MIN * 60)

    def digest_loop():
        while True:
            time.sleep(1800)
            lt = time.localtime()
            if lt.tm_wday == config.DIGEST_WEEKDAY and lt.tm_hour == config.DIGEST_HOUR:
                last = _status["jobs"].get("digest", {}).get("last_run", 0)
                if time.time() - last > 23 * 3600:
                    _job_digest()
    threading.Thread(target=digest_loop, daemon=True).start()


def status() -> dict:
    return {
        **_status,
        "enabled": config.SCHEDULER_ENABLED,
        "intervals": {"collect_min": config.COLLECT_INTERVAL_MIN,
                      "alerts_min": config.ALERT_INTERVAL_MIN,
                      "digest": f"{config.DIGEST_WEEKDAY} гараг {config.DIGEST_HOUR}:00"},
    }


def run_job_now(name: str) -> dict:
    """Дашбордоос гараар ажиллуулах (ж: 'Одоо цуглуул' товч)."""
    jobs = {"collect": _job_collect, "alerts": _job_alerts, "digest": _job_digest}
    if name not in jobs:
        return {"ok": False, "note": f"Тодорхойгүй ажил: {name}"}
    threading.Thread(target=jobs[name], daemon=True).start()
    return {"ok": True, "note": f"'{name}' ард талд эхэллээ."}
