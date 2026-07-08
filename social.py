"""Сошиал эх сурвалжууд: TikTok hashtag, Instagram hashtag, YouTube сэтгэгдэл.

TikTok/Instagram нээлттэй тренд API олгодоггүй тул:
  - TikTok: Creative Center-ийн нээлттэй endpoint + tag хуудасны embedded JSON
    (албан бус, best-effort — ажиллахгүй бол available=False, апп эвдрэхгүй).
  - Instagram: зөвхөн Graph API (business account + токен шаардлагатай).
  - YouTube: албан ёсны Data API-аар тренд видеоны сэтгэгдлийг татна.
"""
import json
import re
import time

import requests

import analyzer
import config
import sentiment

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept-Language": "en-US,en;q=0.9",
}
_cache: dict[str, tuple[float, dict]] = {}


def _cached(key: str, ttl: float, fn):
    now = time.time()
    if key in _cache and now - _cache[key][0] < ttl:
        return _cache[key][1]
    val = fn()
    _cache[key] = (now, val)
    return val


# ---------------- TikTok ----------------

def _tiktok_creative_center() -> list[dict]:
    """TikTok Creative Center-ийн тренд hashtag жагсаалт (албан бус endpoint)."""
    r = requests.get(
        "https://ads.tiktok.com/creative_radar_api/v1/popular_trend/hashtag/list",
        params={"page": 1, "limit": 20, "period": 7, "country_code": config.TIKTOK_COUNTRY,
                "sort_by": "popular"},
        headers={**HEADERS, "Referer": "https://ads.tiktok.com/business/creativecenter/"},
        timeout=15,
    )
    r.raise_for_status()
    data = r.json()
    items = (data.get("data") or {}).get("list") or []
    out = []
    for it in items:
        out.append({
            "hashtag": it.get("hashtag_name", ""),
            "rank": it.get("rank"),
            "posts": it.get("publish_cnt"),
            "views": it.get("video_views"),
            "url": f"https://www.tiktok.com/tag/{it.get('hashtag_name', '')}",
            "origin": "creative_center",
        })
    return [o for o in out if o["hashtag"]]


def _tiktok_tag_page(tag: str) -> dict | None:
    """tiktok.com/tag/{tag} хуудасны embedded JSON-оос үзэлт/бичлэгийн тоо."""
    r = requests.get(f"https://www.tiktok.com/tag/{tag}", headers=HEADERS, timeout=15)
    if r.status_code != 200:
        return None
    m = re.search(
        r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>',
        r.text, re.DOTALL)
    if not m:
        return None
    try:
        data = json.loads(m.group(1))
        info = (data.get("__DEFAULT_SCOPE__", {})
                    .get("webapp.challenge-detail", {})
                    .get("challengeInfo", {}))
        stats = info.get("statsV2") or info.get("stats") or {}
        return {
            "hashtag": tag,
            "views": int(stats.get("viewCount", 0)),
            "posts": int(stats.get("videoCount", 0)),
            "url": f"https://www.tiktok.com/tag/{tag}",
            "origin": "tag_page",
        }
    except Exception:
        return None


def fetch_tiktok() -> dict:
    """TikTok тренд hashtag-ууд. Хоёр аргыг дараалан оролдоно."""
    def _fetch():
        # 1) Улсын хэмжээний тренд жагсаалт
        try:
            items = _tiktok_creative_center()
            if items:
                return {"available": True, "method": "Creative Center (7 хоног)",
                        "hashtags": items,
                        "note": "TikTok Creative Center-ийн тренд hashtag (албан бус endpoint)."}
        except Exception:
            pass
        # 2) Тохируулсан hashtag-уудын статистик
        items = []
        for tag in config.TIKTOK_HASHTAGS[:8]:
            try:
                info = _tiktok_tag_page(tag)
                if info:
                    items.append(info)
                time.sleep(0.5)  # эелдэг завсарлага
            except Exception:
                continue
        if items:
            items.sort(key=lambda x: -(x.get("views") or 0))
            return {"available": True, "method": "Hashtag хяналт",
                    "hashtags": items,
                    "note": "TIKTOK_HASHTAGS-д тохируулсан hashtag-уудын үзэлт/бичлэгийн тоо."}
        return {"available": False, "hashtags": [],
                "note": ("TikTok өгөгдөл авч чадсангүй. TikTok нээлттэй API олгодоггүй тул "
                         "энэ модуль албан бус аргаар ажилладаг — TikTok хааж болзошгүй. "
                         "TIKTOK_HASHTAGS env-ээр хянах hashtag-аа тохируулна уу.")}
    return _cached("tiktok", config.SCRAPE_CACHE_TTL, _fetch)


# ---------------- Instagram (Graph API) ----------------

def fetch_instagram() -> dict:
    """Instagram hashtag-ийн шилдэг постууд (Graph API, business account хэрэгтэй)."""
    if not config.IG_ACCESS_TOKEN or not config.IG_USER_ID:
        return {
            "available": False, "hashtags": [],
            "note": ("Instagram Graph API токен тохируулаагүй. Instagram нээлттэй тренд API "
                     "олгодоггүй — business account + IG_ACCESS_TOKEN, IG_USER_ID тохируулбал "
                     "сонгосон hashtag-уудын шилдэг постуудыг татна."),
        }

    def _fetch():
        out = []
        for tag in config.IG_HASHTAGS[:5]:
            try:
                r = requests.get(
                    "https://graph.facebook.com/v19.0/ig_hashtag_search",
                    params={"user_id": config.IG_USER_ID, "q": tag,
                            "access_token": config.IG_ACCESS_TOKEN},
                    timeout=15)
                r.raise_for_status()
                data = r.json().get("data") or []
                if not data:
                    continue
                hid = data[0]["id"]
                r2 = requests.get(
                    f"https://graph.facebook.com/v19.0/{hid}/top_media",
                    params={"user_id": config.IG_USER_ID,
                            "fields": "caption,like_count,comments_count,permalink,media_type",
                            "limit": 10, "access_token": config.IG_ACCESS_TOKEN},
                    timeout=15)
                r2.raise_for_status()
                posts = [{
                    "caption": (p.get("caption") or "")[:150],
                    "likes": p.get("like_count", 0),
                    "comments": p.get("comments_count", 0),
                    "url": p.get("permalink", ""),
                } for p in r2.json().get("data", [])]
                out.append({"hashtag": tag, "posts": posts})
            except Exception:
                continue
        if not out:
            return {"available": False, "hashtags": [],
                    "note": "Instagram API-с өгөгдөл ирсэнгүй — токен/эрхээ шалгана уу."}
        return {"available": True, "hashtags": out, "note": ""}
    return _cached("instagram", config.SCRAPE_CACHE_TTL, _fetch)


# ---------------- YouTube сэтгэгдэл ----------------

def fetch_youtube_comments(video_ids: list[str], per_video: int = 40) -> list[dict]:
    """Видеонуудын шилдэг сэтгэгдлүүд (YouTube Data API commentThreads)."""
    comments = []
    for vid in video_ids:
        try:
            r = requests.get(
                "https://www.googleapis.com/youtube/v3/commentThreads",
                params={"part": "snippet", "videoId": vid, "maxResults": per_video,
                        "order": "relevance", "textFormat": "plainText",
                        "key": config.YOUTUBE_API_KEY},
                timeout=15)
            if r.status_code == 403:  # сэтгэгдэл хаалттай видео
                continue
            r.raise_for_status()
            for it in r.json().get("items", []):
                sn = it["snippet"]["topLevelComment"]["snippet"]
                comments.append({
                    "video_id": vid,
                    "text": sn.get("textDisplay", "")[:300],
                    "likes": sn.get("likeCount", 0),
                    "author": sn.get("authorDisplayName", ""),
                })
        except Exception:
            continue
    return comments


def youtube_comment_analysis(videos: list[dict], max_videos: int = 8) -> dict:
    """Тренд видеонуудын сэтгэгдлээс түлхүүр үг + сэнтимент гаргана."""
    if not config.YOUTUBE_API_KEY:
        return {"available": False,
                "note": "YOUTUBE_API_KEY тохируулаагүй тул сэтгэгдэл татах боломжгүй."}

    def _fetch():
        ids = []
        for v in videos[:max_videos]:
            m = re.search(r"v=([\w-]+)", v.get("url", ""))
            if m:
                ids.append(m.group(1))
        comments = fetch_youtube_comments(ids)
        if not comments:
            return {"available": False,
                    "note": "Сэтгэгдэл татагдсангүй (хаалттай эсвэл API квот дууссан байж болно)."}

        texts = [c["text"] for c in comments]
        counts = analyzer.extract_ngrams(texts)
        top_words = [{"word": w, "count": n} for w, n in counts.most_common(40) if n >= 2]
        senti = sentiment.analyze_texts(texts)
        top_comments = sorted(comments, key=lambda c: -c["likes"])[:10]
        return {
            "available": True,
            "comment_count": len(comments),
            "video_count": len(ids),
            "keywords": top_words,
            "sentiment": senti,
            "top_comments": [{"text": c["text"], "likes": c["likes"], "author": c["author"],
                              "sentiment": sentiment.label(c["text"])} for c in top_comments],
        }
    key = "yt_comments:" + ",".join(sorted(v.get("url", "") for v in videos[:max_videos]))
    return _cached(key, config.CACHE_TTL, _fetch)
