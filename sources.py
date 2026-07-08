"""Өгөгдлийн эх сурвалжуудаас татах модуль (кэштэй)."""
import time
import xml.etree.ElementTree as ET

import requests

import config

HEADERS = {"User-Agent": "Mozilla/5.0 (BusinessTrendAnalyzer/1.0)"}
_cache: dict[str, tuple[float, object]] = {}


def _cached(key: str, fn):
    now = time.time()
    if key in _cache and now - _cache[key][0] < config.CACHE_TTL:
        return _cache[key][1]
    val = fn()
    _cache[key] = (now, val)
    return val


# ---------------- Google Trends (олон улс) ----------------

_HT = "{https://trends.google.com/trending/rss}"


def fetch_google_trends(geo: str) -> list[dict]:
    """Google Trends өдөр тутмын тренд RSS. MN дэмжигдэхгүй!"""
    def _fetch():
        url = config.GTRENDS_RSS.format(geo=geo)
        r = requests.get(url, headers=HEADERS, timeout=15)
        r.raise_for_status()
        if not r.text.strip():
            return []
        root = ET.fromstring(r.content)
        items = []
        for item in root.iter("item"):
            title = item.findtext("title", "")
            traffic = item.findtext(f"{_HT}approx_traffic", "")
            news = []
            for ni in item.iter(f"{_HT}news_item"):
                news.append({
                    "title": ni.findtext(f"{_HT}news_item_title", ""),
                    "url": ni.findtext(f"{_HT}news_item_url", ""),
                    "source": ni.findtext(f"{_HT}news_item_source", ""),
                })
            items.append({
                "title": title,
                "traffic": traffic,
                "pub_date": item.findtext("pubDate", ""),
                "news": news[:3],
            })
        return items
    try:
        return _cached(f"gtrends:{geo}", _fetch)
    except Exception as e:
        return [{"error": str(e)}]


# ---------------- Монголын мэдээний RSS ----------------

def _parse_rss(content: bytes, source_name: str) -> list[dict]:
    root = ET.fromstring(content)
    articles = []
    # RSS 2.0
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        if not title:
            continue
        articles.append({
            "title": title,
            "link": (item.findtext("link") or "").strip(),
            "published": (item.findtext("pubDate") or "").strip(),
            "source": source_name,
        })
    # Atom fallback
    if not articles:
        ns = "{http://www.w3.org/2005/Atom}"
        for entry in root.iter(f"{ns}entry"):
            title = (entry.findtext(f"{ns}title") or "").strip()
            if not title:
                continue
            link_el = entry.find(f"{ns}link")
            articles.append({
                "title": title,
                "link": link_el.get("href", "") if link_el is not None else "",
                "published": (entry.findtext(f"{ns}updated") or "").strip(),
                "source": source_name,
            })
    return articles


def fetch_mn_news() -> dict:
    """Бүх Монголын мэдээний feed-ээс татаж нэгтгэнэ. Ажиллахгүйг алгасна."""
    def _fetch():
        all_articles, active, failed = [], [], []
        for feed in config.MN_NEWS_FEEDS:
            try:
                r = requests.get(feed["url"], headers=HEADERS, timeout=15)
                r.raise_for_status()
                if not r.content.strip():
                    raise ValueError("хоосон хариу")
                articles = _parse_rss(r.content, feed["name"])
                if not articles:
                    raise ValueError("мэдээ олдсонгүй")
                all_articles.extend(articles)
                active.append(feed["name"])
            except Exception as e:
                failed.append({"name": feed["name"], "reason": str(e)[:120]})
        return {"articles": all_articles, "active_sources": active, "failed_sources": failed}
    return _cached("mn_news", _fetch)


# ---------------- YouTube Trending (MN) ----------------

def fetch_youtube_trending(region: str = "MN") -> dict:
    if not config.YOUTUBE_API_KEY:
        return {
            "available": False,
            "note": "YOUTUBE_API_KEY тохируулаагүй байна. README-г үзнэ үү (үнэгүй авах боломжтой).",
            "videos": [],
        }

    def _fetch():
        r = requests.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={
                "part": "snippet,statistics",
                "chart": "mostPopular",
                "regionCode": region,
                "maxResults": 25,
                "key": config.YOUTUBE_API_KEY,
            },
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
        videos = []
        for v in data.get("items", []):
            sn, st = v.get("snippet", {}), v.get("statistics", {})
            videos.append({
                "title": sn.get("title", ""),
                "channel": sn.get("channelTitle", ""),
                "views": int(st.get("viewCount", 0)),
                "likes": int(st.get("likeCount", 0)),
                "url": f"https://www.youtube.com/watch?v={v.get('id', '')}",
                "published": sn.get("publishedAt", ""),
            })
        return {"available": True, "videos": videos}
    try:
        return _cached(f"yt:{region}", _fetch)
    except Exception as e:
        return {"available": False, "note": f"Алдаа: {e}", "videos": []}


# ---------------- Facebook (заавал биш) ----------------

def fetch_facebook_pages() -> dict:
    if not config.FACEBOOK_ACCESS_TOKEN or not config.FACEBOOK_PAGE_IDS:
        return {
            "available": False,
            "note": ("Facebook Graph API токен тохируулаагүй. Facebook нь нээлттэй тренд API "
                     "олгодоггүй тул зөвхөн өөрийн удирддаг хуудсын статистик авах боломжтой. "
                     "README-г үзнэ үү."),
            "posts": [],
        }

    def _fetch():
        posts = []
        for page_id in config.FACEBOOK_PAGE_IDS:
            r = requests.get(
                f"https://graph.facebook.com/v19.0/{page_id}/posts",
                params={
                    "fields": "message,created_time,shares,reactions.summary(true),comments.summary(true)",
                    "limit": 20,
                    "access_token": config.FACEBOOK_ACCESS_TOKEN,
                },
                timeout=15,
            )
            r.raise_for_status()
            for p in r.json().get("data", []):
                posts.append({
                    "page": page_id,
                    "message": (p.get("message") or "")[:200],
                    "created": p.get("created_time", ""),
                    "reactions": p.get("reactions", {}).get("summary", {}).get("total_count", 0),
                    "comments": p.get("comments", {}).get("summary", {}).get("total_count", 0),
                    "shares": p.get("shares", {}).get("count", 0),
                })
        posts.sort(key=lambda x: -(x["reactions"] + x["comments"] * 2 + x["shares"] * 3))
        return {"available": True, "posts": posts}
    try:
        return _cached("fb", _fetch)
    except Exception as e:
        return {"available": False, "note": f"Алдаа: {e}", "posts": []}


# ---------------- Google Trends keyword харьцуулалт (pytrends) ----------------

def compare_keywords(keywords: list[str], geo: str = "", timeframe: str = "today 3-m") -> dict:
    """pytrends ашиглан түлхүүр үгсийн сонирхлын хандлагыг харьцуулна.

    geo="MN" гэвэл Монголын хайлтын өгөгдөл (сийрэг байж болно), geo="" гэвэл дэлхий.
    """
    try:
        from pytrends.request import TrendReq
    except ImportError:
        return {"error": "pytrends суулгаагүй байна: pip install pytrends"}

    def _fetch():
        pt = TrendReq(hl="en-US", tz=480)
        pt.build_payload(keywords[:5], timeframe=timeframe, geo=geo)
        df = pt.interest_over_time()
        if df.empty:
            return {"error": "Өгөгдөл олдсонгүй. Түлхүүр үг эсвэл geo-г өөрчилж үзнэ үү.",
                    "dates": [], "series": {}}
        if "isPartial" in df.columns:
            df = df.drop(columns=["isPartial"])
        return {
            "dates": [d.strftime("%Y-%m-%d") for d in df.index],
            "series": {col: [int(v) for v in df[col]] for col in df.columns},
        }
    try:
        key = f"cmp:{geo}:{timeframe}:{','.join(sorted(keywords))}"
        return _cached(key, _fetch)
    except Exception as e:
        return {"error": f"Google Trends алдаа (түр хориглосон байж болно, дахин оролдоно уу): {e}"}
