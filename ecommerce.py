"""E-commerce / зарын сайтуудын эрэлтийн дохио (web scraping, best-effort).

Unegui.mn, Shoppy.mn зэрэг сайтуудын нүүр хуудасны зар/бүтээгдэхүүний
гарчгуудаас иргэд юу зарж, юу хайж байгааг харуулна. Сайтын бүтэц
өөрчлөгдвөл тухайн эх сурвалж алгасагдана — апп эвдрэхгүй.

Эелдэг байдал: цагт нэг удаа л татна (SCRAPE_CACHE_TTL), нэг хуудас л уншина.
"""
import re
import time
from collections import Counter

import requests

import analyzer
import config

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept-Language": "mn,en;q=0.8",
}
_cache: dict[str, tuple[float, dict]] = {}


def _soup(html: str):
    try:
        from bs4 import BeautifulSoup
        return BeautifulSoup(html, "html.parser")
    except ImportError:
        return None


def _anchors_regex(html: str) -> list[tuple[str, str]]:
    """bs4 байхгүй үеийн fallback — <a href>текст</a> хосуудыг regex-ээр авна."""
    out = []
    for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html, re.DOTALL):
        text = re.sub(r"<[^>]+>", " ", m.group(2))
        text = re.sub(r"\s+", " ", text).strip()
        out.append((m.group(1), text))
    return out


def _extract_items(html: str, base_url: str, kind: str) -> list[dict]:
    """Зар/бүтээгдэхүүний гарчгуудыг илрүүлнэ."""
    soup = _soup(html)
    if soup is not None:
        pairs = [(a.get("href", ""), a.get_text(" ", strip=True)) for a in soup.find_all("a")]
    else:
        pairs = _anchors_regex(html)

    items, seen = [], set()
    for href, text in pairs:
        if not text or len(text) < 10 or len(text) > 120:
            continue
        # unegui.mn зарын холбоос: /adv/<id>_<slug>/
        if kind == "unegui" and "/adv/" not in href:
            continue
        # generic: гүн замтай, текст нь агуулгын шинжтэй холбоос
        if kind == "generic" and href.count("/") < 2:
            continue
        if text in seen:
            continue
        seen.add(text)
        link = href if href.startswith("http") else base_url.rstrip("/") + "/" + href.lstrip("/")
        items.append({"title": text, "link": link})
        if len(items) >= 80:
            break
    return items


def fetch_ecommerce() -> dict:
    """Бүх тохируулсан e-commerce эх сурвалжаас эрэлтийн дохио цуглуулна."""
    def _fetch():
        sources, all_titles = [], []
        for src in config.ECOMMERCE_SOURCES:
            try:
                r = requests.get(src["url"], headers=HEADERS, timeout=20)
                r.raise_for_status()
                items = _extract_items(r.text, src["url"], src.get("kind", "generic"))
                if not items:
                    raise ValueError("зар/бүтээгдэхүүн олдсонгүй (сайтын бүтэц өөрчлөгдсөн байж болно)")
                all_titles.extend(i["title"] for i in items)
                sources.append({"name": src["name"], "available": True,
                                "item_count": len(items), "items": items[:30]})
            except Exception as e:
                sources.append({"name": src["name"], "available": False,
                                "item_count": 0, "items": [], "note": str(e)[:150]})

        # Нэгдсэн түлхүүр үгс — иргэд юу зарж/хайж байна
        counter: Counter = Counter()
        for t in all_titles:
            for tok in analyzer.tokenize_mn(t):
                if len(tok) >= 3:
                    counter[tok] += 1
        keywords = [{"word": w, "count": n} for w, n in counter.most_common(40) if n >= 2]

        # Салбарын ангилалд оруулж эрэлтийн бүтэц харуулна
        pseudo_articles = [{"title": t, "link": "", "source": "ecommerce"} for t in all_titles]
        categories = analyzer.categorize(pseudo_articles)

        return {
            "available": any(s["available"] for s in sources),
            "sources": sources,
            "keywords": keywords,
            "categories": [{"category": c["category"], "count": c["article_count"],
                            "share_pct": c["share_pct"]} for c in categories[:8]],
            "fetched_at": time.time(),
            "note": ("Зарын гарчгаас гаргасан эрэлтийн дохио. Scraping тул сайтын бүтэц "
                     "өөрчлөгдөхөд түр тасалдаж болно."),
        }
    return _cached_fetch("ecommerce", _fetch)


def _cached_fetch(key: str, fn):
    now = time.time()
    if key in _cache and now - _cache[key][0] < config.SCRAPE_CACHE_TTL:
        return _cache[key][1]
    val = fn()
    _cache[key] = (now, val)
    return val
