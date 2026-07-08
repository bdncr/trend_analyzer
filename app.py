"""Бизнес тренд шинжилгээний веб апп.

Ажиллуулах:  python app.py   →  http://127.0.0.1:8000
"""
import csv
import io
import json
import time
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Query
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import alerts
import analyzer
import config
import digest as digest_mod
import ecommerce
import forecast as forecast_mod
import history
import llm
import scheduler
import semantic
import sentiment as sentiment_mod
import social
import sources
import topic_model


@asynccontextmanager
async def lifespan(_app: FastAPI):
    scheduler.start()   # background worker: цуглуулалт, сонордуулга, digest
    yield


app = FastAPI(title="Бизнес тренд шинжилгээ", version="2.0", lifespan=lifespan)

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


# ---------------- Үндсэн тренд endpoint-ууд ----------------

def _mn_snapshot() -> dict:
    """Монголын трендийн нэгдсэн төлөв — олон endpoint дундаа ашиглана."""
    news = sources.fetch_mn_news()
    history.save_articles(news["articles"])

    recent = history.get_articles(hours_from=24)
    baseline = history.get_articles(hours_from=24 * 8, hours_to=24)
    span_days = history.history_span_days()
    baseline_days = min(max(span_days - 1, 1.0), 7.0)

    if not recent:  # бааз хоосон онцгой тохиолдолд шууд татсанаа ашиглана
        recent = news["articles"]

    return {
        "news": news, "recent": recent, "baseline": baseline,
        "span_days": span_days, "baseline_days": baseline_days,
    }


@app.get("/api/global-trends")
def global_trends(geo: str = Query("US", max_length=5)):
    """Олон улсын Google Trends (өдөр тутмын). MN дэмжигдэхгүй."""
    if geo.upper() == "MN":
        return {"geo": "MN", "trends": [], "note": "Google Trends өдөр тутмын тренд Монголыг дэмждэггүй. Монголын трендийг /api/mn-trends-ээс авна уу."}
    return {"geo": geo.upper(), "trends": sources.fetch_google_trends(geo.upper())}


@app.get("/api/mn-trends")
def mn_trends():
    """Монголын мэдээний сайтуудаас тренд сэдэв, салбарын шинжилгээ."""
    s = _mn_snapshot()
    return {
        "article_count": len(s["recent"]),
        "active_sources": s["news"]["active_sources"],
        "failed_sources": s["news"]["failed_sources"],
        "history_days": round(s["span_days"], 1),
        "has_baseline": bool(s["baseline"]),
        "topics": topic_model.extract_topics(s["recent"], s["baseline"], s["baseline_days"]),
        "trending_keywords": analyzer.trending_keywords(s["recent"], s["baseline"], s["baseline_days"]),
        "categories": analyzer.categorize(s["recent"]),
    }


@app.get("/api/youtube-trends")
def youtube_trends(region: str = Query("MN", max_length=2)):
    return sources.fetch_youtube_trending(region.upper())


@app.get("/api/facebook")
def facebook():
    return sources.fetch_facebook_pages()


@app.get("/api/compare")
def compare(keywords: str = Query(..., description="Таслалаар тусгаарласан 1-5 үг"),
            geo: str = Query("", description="Хоосон=дэлхий, MN=Монгол"),
            timeframe: str = Query("today 3-m")):
    """Google Trends keyword харьцуулалт (pytrends)."""
    kw = [k.strip() for k in keywords.split(",") if k.strip()][:5]
    if not kw:
        return {"error": "Түлхүүр үг оруулна уу."}
    return sources.compare_keywords(kw, geo=geo.upper(), timeframe=timeframe)


@app.get("/api/insights")
def insights(geo: str = Query("US", max_length=5)):
    """Нэгдсэн бизнес insight: МН мэдээ + олон улсын тренд (дүрэмд суурилсан)."""
    news = sources.fetch_mn_news()
    cats = analyzer.categorize(news["articles"])
    gt = sources.fetch_google_trends(geo.upper()) if geo.upper() != "MN" else []
    return {"insights": analyzer.business_insights(cats, gt)}


# ---------------- Тойм (KPI) ----------------

@app.get("/api/overview")
def overview():
    """Дашбордын дээд KPI мөр — нэг дуудлагаар бүх гол тоо."""
    s = _mn_snapshot()
    senti = sentiment_mod.analyze_articles(s["recent"])
    cats = analyzer.categorize(s["recent"])
    yesterday = history.get_articles(hours_from=48, hours_to=24)
    return {
        "article_count_24h": len(s["recent"]),
        "article_count_prev24h": len(yesterday),
        "history_days": round(s["span_days"], 1),
        "top_category": cats[0]["category"] if cats else "—",
        "mood_index": senti["mood_index"],
        "sentiment": {k: senti[k] for k in
                      ("positive_pct", "negative_pct", "neutral_pct", "total")},
        "daily_flow": history.daily_total_counts(days=14),
        "active_sources": s["news"]["active_sources"],
        "failed_sources": [f["name"] for f in s["news"]["failed_sources"]],
        "llm_available": llm.available(),
        "llm_provider": llm.provider(),
        "channels": alerts.channels_status(),
        "semantic": semantic.status(),
        "scheduler": scheduler.status(),
    }


# ---------------- AI: тайлан, сэнтимент, таамаглал ----------------

@app.get("/api/ai-report")
def ai_report(geo: str = Query("US", max_length=5)):
    """LLM-д суурилсан бизнес боломжийн тайлан (кэштэй, ~30 мин)."""
    s = _mn_snapshot()
    topics_res = topic_model.extract_topics(s["recent"], s["baseline"], s["baseline_days"])
    topics = topics_res.get("topics", []) if topics_res.get("available") else \
        analyzer.trending_keywords(s["recent"], s["baseline"], s["baseline_days"], top_n=10)
    cats = analyzer.categorize(s["recent"])
    senti = sentiment_mod.analyze_articles(s["recent"])
    gt = sources.fetch_google_trends(geo.upper()) if geo.upper() != "MN" else []
    return llm.business_report(topics, cats, senti, gt)


@app.get("/api/sentiment")
def sentiment_api():
    """Сүүлийн 24 цагийн мэдээний өнгө аяс + жишээнүүд."""
    s = _mn_snapshot()
    result = sentiment_mod.analyze_articles(s["recent"])
    labeled = sentiment_mod.label_items(s["recent"])
    result["negative_articles"] = [
        {"title": a["title"], "link": a["link"], "source": a["source"]}
        for a in labeled if a["sentiment"] == "negative"][:8]
    result["positive_articles"] = [
        {"title": a["title"], "link": a["link"], "source": a["source"]}
        for a in labeled if a["sentiment"] == "positive"][:8]
    return result


@app.get("/api/forecast")
def forecast_api(keyword: str = Query(..., min_length=2),
                 days: int = Query(14, ge=3, le=30)):
    """Түлхүүр үгийн ирэх 7-30 хоногийн таамаглал (Holt-Winters/шугаман)."""
    return forecast_mod.forecast_keyword(keyword, horizon=days)


# ---------------- Шинэ эх сурвалжууд ----------------

@app.get("/api/youtube-comments")
def youtube_comments():
    """Тренд видеонуудын сэтгэгдлийн түлхүүр үг + сэнтимент."""
    yt = sources.fetch_youtube_trending("MN")
    if not yt.get("available"):
        return {"available": False, "note": yt.get("note", "YouTube идэвхгүй.")}
    return social.youtube_comment_analysis(yt["videos"])


@app.get("/api/tiktok")
def tiktok():
    return social.fetch_tiktok()


@app.get("/api/instagram")
def instagram():
    return social.fetch_instagram()


@app.get("/api/ecommerce")
def ecommerce_api():
    return ecommerce.fetch_ecommerce()


# ---------------- Семантик хайлт ----------------

@app.get("/api/semantic-search")
def semantic_search(q: str = Query(..., min_length=2), n: int = Query(20, ge=1, le=50)):
    """Түүхэн мэдээн дундаас утгаар ижил төстэйг хайна."""
    return semantic.search(q, top_n=n)


# ---------------- Харьцуулалт (benchmark) ----------------

@app.get("/api/benchmark")
def benchmark(names: str = Query(..., description="Таслалаар тусгаарласан 2-5 нэр"),
              days: int = Query(30, ge=7, le=90)):
    """Брэнд/өрсөлдөгчдийн мэдээн дэх дурдагдлыг өдрөөр харьцуулна."""
    items = [n.strip() for n in names.split(",") if n.strip()][:5]
    if len(items) < 1:
        return {"error": "Нэр оруулна уу."}
    span = history.history_span_days()
    days = min(days, max(int(span) + 1, 7))
    out = {}
    totals = {}
    for name in items:
        series = history.daily_keyword_counts(name, days=days)
        out[name] = series
        totals[name] = sum(p["count"] for p in series)
    recent = history.get_articles(hours_from=24 * 7)
    samples = {}
    for name in items:
        low = name.lower()
        samples[name] = [{"title": a["title"], "link": a["link"], "source": a["source"]}
                         for a in recent if low in a["title"].lower()][:5]
    return {"names": items, "days": days, "series": out, "totals": totals,
            "samples": samples, "history_days": round(span, 1)}


# ---------------- Сэдвийн сүлжээ (network graph) ----------------

@app.get("/api/topic-graph")
def topic_graph():
    """Түлхүүр үгсийн хамаарлын сүлжээ — нэг гарчигт хамт гарсан үгс холбогдоно."""
    s = _mn_snapshot()
    kws = analyzer.trending_keywords(s["recent"], s["baseline"], s["baseline_days"], top_n=25)
    words = [k["keyword"] for k in kws]
    nodes = [{"id": k["keyword"], "count": k["count"], "burst": k["burst"],
              "is_new": k["is_new"]} for k in kws]
    edges = []
    for i in range(len(words)):
        for j in range(i + 1, len(words)):
            co = sum(1 for a in s["recent"]
                     if words[i] in a["title"].lower() and words[j] in a["title"].lower())
            if co >= 1:
                edges.append({"source": words[i], "target": words[j], "weight": co})
    edges.sort(key=lambda e: -e["weight"])
    return {"nodes": nodes, "edges": edges[:60]}


# ---------------- Watchlist + сонордуулга ----------------

class WatchItem(BaseModel):
    keyword: str
    threshold_pct: float | None = None


@app.get("/api/watchlist")
def watchlist_get():
    items = history.watchlist_all()
    for it in items:
        it.update(alerts.keyword_growth(it["keyword"]))
    return {"items": items, "channels": alerts.channels_status(),
            "default_threshold": config.ALERT_DEFAULT_THRESHOLD_PCT}


@app.post("/api/watchlist")
def watchlist_add(item: WatchItem):
    kw = item.keyword.strip().lower()
    if len(kw) < 2:
        return {"ok": False, "note": "Түлхүүр үг хэт богино байна."}
    history.watchlist_add(kw, item.threshold_pct or config.ALERT_DEFAULT_THRESHOLD_PCT)
    return {"ok": True, "items": history.watchlist_all()}


@app.delete("/api/watchlist/{keyword}")
def watchlist_delete(keyword: str):
    history.watchlist_remove(keyword)
    return {"ok": True, "items": history.watchlist_all()}


@app.post("/api/alerts/check")
def alerts_check():
    """Watchlist-ийг одоо шалгаж, босго давсанд мэдэгдэл илгээнэ."""
    return {"results": alerts.check_watchlist()}


@app.post("/api/alerts/test")
def alerts_test():
    return alerts.send_test()


@app.get("/api/alerts/log")
def alerts_log():
    return {"alerts": history.alert_log_recent(50)}


# ---------------- Digest тайлан ----------------

@app.get("/api/digest")
def digest_api():
    return digest_mod.build_digest()


@app.get("/digest.html")
def digest_html():
    """Хэвлэхэд бэлэн тайлан — хөтчөөс Ctrl+P хийж PDF болгоно."""
    return HTMLResponse(digest_mod.render_html(digest_mod.build_digest()))


@app.post("/api/digest/send")
def digest_send():
    return digest_mod.send_weekly_digest()


# ---------------- Export ----------------

def _csv_response(rows: list[dict], filename: str) -> Response:
    buf = io.StringIO()
    if rows:
        writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()), extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: (json.dumps(v, ensure_ascii=False)
                                 if isinstance(v, (list, dict)) else v) for k, v in r.items()})
    # BOM — Excel-д кирилл зөв харагдана
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/export/{what}")
def export(what: str, fmt: str = Query("csv", pattern="^(csv|json)$")):
    """Өгөгдөл татах: what = keywords | categories | articles | youtube | digest."""
    stamp = time.strftime("%Y%m%d")
    if what == "keywords":
        s = _mn_snapshot()
        rows = analyzer.trending_keywords(s["recent"], s["baseline"], s["baseline_days"])
        rows = [{k: v for k, v in r.items() if k != "sample_links"} for r in rows]
    elif what == "categories":
        s = _mn_snapshot()
        rows = [{"category": c["category"], "article_count": c["article_count"],
                 "share_pct": c["share_pct"]} for c in analyzer.categorize(s["recent"])]
    elif what == "articles":
        rows = [{"title": a["title"], "link": a["link"], "source": a["source"],
                 "date": time.strftime("%Y-%m-%d %H:%M", time.localtime(a["first_seen"]))}
                for a in history.get_all_articles(limit=5000)]
    elif what == "youtube":
        yt = sources.fetch_youtube_trending("MN")
        rows = yt.get("videos", [])
    elif what == "digest":
        d = digest_mod.build_digest()
        if fmt == "json":
            return Response(json.dumps(d, ensure_ascii=False, indent=2),
                            media_type="application/json; charset=utf-8",
                            headers={"Content-Disposition":
                                     f'attachment; filename="digest_{stamp}.json"'})
        rows = [{"keyword": k["keyword"], "count": k["count"], "burst": k["burst"]}
                for k in d["top_keywords"]]
    else:
        return {"error": "what = keywords | categories | articles | youtube | digest"}

    if fmt == "json":
        return Response(json.dumps(rows, ensure_ascii=False, indent=2),
                        media_type="application/json; charset=utf-8",
                        headers={"Content-Disposition":
                                 f'attachment; filename="{what}_{stamp}.json"'})
    return _csv_response(rows, f"{what}_{stamp}.csv")


# ---------------- Scheduler удирдлага ----------------

@app.get("/api/scheduler/status")
def scheduler_status():
    return scheduler.status()


@app.post("/api/scheduler/run/{job}")
def scheduler_run(job: str):
    return scheduler.run_job_now(job)


if __name__ == "__main__":
    print(f"\n  Business Trend Analyzer: http://{config.HOST}:{config.PORT}\n")
    uvicorn.run(app, host=config.HOST, port=config.PORT)
