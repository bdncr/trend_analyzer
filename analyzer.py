"""Монгол хэлний текстээс тренд сэдэв, бизнесийн ангилал гаргах модуль."""
import re
from collections import Counter, defaultdict

# Монгол хэлний stopwords (түгээмэл үг, нөхцөл)
MN_STOPWORDS = {
    "нь", "юм", "байна", "байгаа", "болон", "буй", "гэж", "гэсэн", "гэдэг",
    "энэ", "тэр", "уу", "үү", "вэ", "бэ", "ч", "л", "аа", "ээ", "оо", "өө",
    "та", "би", "бид", "тэд", "манай", "миний", "таны", "өөрийн", "бүх",
    "болно", "болсон", "болж", "хийж", "хийсэн", "байсан", "байх", "байж",
    "дээр", "доор", "дотор", "гадна", "хойш", "өмнө", "дараа", "үед", "үеэр",
    "тухай", "талаар", "хамт", "хүртэл", "гэхдээ", "харин", "мөн", "бас",
    "буюу", "эсвэл", "хэрэв", "тул", "учир", "тиймээс", "ингэснээр",
    "нэг", "хоёр", "гурав", "дөрөв", "тав", "зургаа", "долоо", "найм", "ес", "арав",
    "оны", "сарын", "өдөр", "өдрийн", "жил", "жилийн", "сар", "он", "цаг", "цагийн",
    "минутын", "өмнөх", "өнөөдөр", "маргааш", "өчигдөр", "энэхүү", "уг",
    "юу", "хэн", "хаана", "хэзээ", "яагаад", "хэрхэн", "ямар", "аль",
    "байгааг", "байгааа", "гэв", "гэлээ", "хэмээн", "аж", "ажээ", "гэнэ",
    "нар", "нарын", "хүн", "хүний", "хүмүүс", "иргэд", "иргэдийн", "улс", "улсын",
    "монгол", "монголын", "улаанбаатар", "мэдээ", "мэдээлэл", "шинэ", "их", "бага",
    "болов", "хийх", "өгөх", "авах", "very", "the", "and",
}

# Бизнесийн салбарын түлхүүр үгс — ангилал ба insight гаргахад ашиглана
BUSINESS_CATEGORIES = {
    "Уул уурхай, эрчим хүч": [
        "уурхай", "нүүрс", "зэс", "алт", "оюу толгой", "тавантолгой", "эрдэнэс",
        "газрын тос", "шатахуун", "бензин", "эрчим хүч", "цахилгаан", "дулаан",
        "нөөц", "ашигт малтмал", "лиценз", "экспорт",
    ],
    "Санхүү, хөрөнгө оруулалт": [
        "банк", "зээл", "хүү", "ханш", "доллар", "төгрөг", "инфляц", "хөрөнгө",
        "хувьцаа", "бирж", "бонд", "крипто", "биткойн", "даатгал", "татвар",
        "төсөв", "санхүү", "ipo", "хадгаламж", "мөнгө",
    ],
    "Үл хөдлөх, барилга": [
        "орон сууц", "байр", "барилга", "ипотек", "түрээс", "хотхон",
        "үл хөдлөх", "газар", "бүтээн байгуулалт", "зам", "гүүр", "инженер",
    ],
    "Худалдаа, хэрэглээ": [
        "худалдаа", "дэлгүүр", "үнэ", "хэрэглээ", "импорт", "зах зээл",
        "бүтээгдэхүүн", "борлуулалт", "хямдрал", "брэнд", "онлайн худалдаа",
        "хүнс", "мах", "гурил", "сүү",
    ],
    "Технологи, стартап": [
        "технологи", "аппликейшн", "апп", "хиймэл оюун", "ai", "стартап",
        "дижитал", "цахим", "интернэт", "программ", "кибер", "робот",
        "финтек", "e-mongolia", "блокчэйн",
    ],
    "Аялал жуулчлал, үйлчилгээ": [
        "аялал", "жуулчлал", "жуулчин", "зочид буудал", "нислэг", "миат",
        "виз", "ресторан", "кафе", "наадам", "амралт", "тур",
    ],
    "Хөдөө аж ахуй": [
        "мал", "малчин", "ноолуур", "ноос", "арьс", "тариалан", "ургац",
        "хөдөө аж ахуй", "газар тариалан", "махны үнэ", "өвс", "тэжээл",
    ],
    "Боловсрол, эрүүл мэнд": [
        "сургууль", "их сургууль", "боловсрол", "эмнэлэг", "эрүүл мэнд",
        "эм", "вакцин", "багш", "оюутан", "сургалт", "курс",
    ],
    "Тээвэр, логистик": [
        "тээвэр", "логистик", "ачаа", "төмөр зам", "боомт", "гааль",
        "автобус", "такси", "нисэх", "хилийн боомт", "экспедиц",
    ],
}


def tokenize_mn(text: str) -> list[str]:
    """Монгол кирилл + латин үгсийг салгана."""
    text = text.lower()
    words = re.findall(r"[а-яөүёa-z][а-яөүёa-z\-]{2,}", text)
    return [w for w in words if w not in MN_STOPWORDS]


def extract_ngrams(titles: list[str], n_range=(1, 2)) -> Counter:
    """Гарчгуудаас 1-2 үгийн хослолын давтамж тоолно."""
    counter: Counter = Counter()
    for title in titles:
        tokens = tokenize_mn(title)
        for n in range(n_range[0], n_range[1] + 1):
            for i in range(len(tokens) - n + 1):
                gram = " ".join(tokens[i:i + n])
                counter[gram] += 1
    return counter


def trending_keywords(articles: list[dict], baseline_articles: list[dict] | None = None,
                      baseline_days: float = 7.0, top_n: int = 30) -> list[dict]:
    """Мэдээний гарчгуудаас ЖИНХЭНЭ тренд (өсөж буй) сэдвүүдийг гаргана.

    Оноо = давтамж × өсөлтийн эрч (burst) × эх сурвалжийн өргөн цар хүрээ.
    burst = сүүлийн 24 цагийн давтамж / өмнөх өдрүүдийн өдөр тутмын дундаж.
    baseline байхгүй бол (анхны ажиллуулалт) зөвхөн давтамжаар эрэмбэлнэ.

    articles: [{"title": str, "source": str, "link": str, "published": str}]
    """
    lowered = [(a, a["title"].lower()) for a in articles]
    counts = extract_ngrams([a["title"] for a in articles])
    base_counts = extract_ngrams([a["title"] for a in (baseline_articles or [])])
    has_baseline = bool(baseline_articles)

    # 1-р шат: эх сурвалжийн цар хүрээг тооцохгүйгээр урьдчилан оноожуулна.
    # (том багц дээр gram бүрд бүх мэдээг сканнердвал O(n²) болж гацдаг)
    prelim = []
    for gram, cnt in counts.items():
        if cnt < 2:
            continue
        # Өсөлтийн эрч: өмнө нь өдөрт дунджаар хэд гарч байсантай харьцуулна
        base_daily = base_counts.get(gram, 0) / max(baseline_days, 1.0)
        burst = (cnt + 1.0) / (base_daily + 1.0)
        weight = cnt * (1.5 if " " in gram else 1.0)
        if has_baseline:
            weight *= burst
        prelim.append((gram, cnt, weight, burst))
    prelim.sort(key=lambda x: -x[2])
    prelim = prelim[:max(top_n * 6, 150)]

    # 2-р шат: зөвхөн шилдэг нэр дэвшигчдэд эх сурвалжийн өргөнийг тооцно
    scored = []
    for gram, cnt, weight, burst in prelim:
        # Хэдэн өөр эх сурвалжид гарсан бэ (олон сурвалж = бодит тренд)
        n_sources = len({a["source"] for a, t in lowered if gram in t})
        weight *= (1 + 0.3 * (n_sources - 1))
        is_new = has_baseline and gram not in base_counts
        scored.append((gram, cnt, weight, burst, is_new))
    scored.sort(key=lambda x: -x[2])

    # Дэд-үг давхардлыг цэвэрлэнэ ("оюу толгой" байвал "оюу"-г хасна)
    result, seen_words = [], set()
    for gram, cnt, weight, burst, is_new in scored:
        parts = set(gram.split())
        if " " not in gram and gram in seen_words:
            continue
        related = [a for a, t in lowered if gram in t]
        result.append({
            "keyword": gram,
            "count": cnt,
            "score": round(weight, 1),
            "burst": round(burst, 2),      # >1 = өсөж байна, 1 орчим = хэвийн
            "is_new": is_new,              # өмнөх өдрүүдэд огт гараагүй шинэ сэдэв
            "sources": sorted({a["source"] for a in related}),
            "sample_links": [{"title": a["title"], "link": a["link"]} for a in related[:3]],
        })
        seen_words |= parts
        if len(result) >= top_n:
            break
    return result


def categorize(articles: list[dict]) -> list[dict]:
    """Мэдээг бизнесийн салбараар ангилж, салбар тус бүрийн идэвхийг тооцно."""
    cat_hits: dict[str, list[dict]] = defaultdict(list)
    for a in articles:
        title_lower = a["title"].lower()
        for cat, keywords in BUSINESS_CATEGORIES.items():
            if any(kw in title_lower for kw in keywords):
                cat_hits[cat].append(a)

    total = max(len(articles), 1)
    out = []
    for cat, hits in cat_hits.items():
        out.append({
            "category": cat,
            "article_count": len(hits),
            "share_pct": round(100 * len(hits) / total, 1),
            "articles": [{"title": h["title"], "link": h["link"], "source": h["source"]} for h in hits[:5]],
        })
    out.sort(key=lambda x: -x["article_count"])
    return out


def business_insights(mn_categories: list[dict], global_trends: list[dict]) -> list[str]:
    """Энгийн дүрэмд суурилсан бизнес insight-ууд (монголоор)."""
    insights = []
    if mn_categories:
        top = mn_categories[0]
        insights.append(
            f"Монголын мэдээллийн орон зайд '{top['category']}' салбар хамгийн идэвхтэй "
            f"({top['article_count']} мэдээ, нийт урсгалын {top['share_pct']}%). "
            f"Энэ салбарт эрэлт/анхаарал өндөр байна."
        )
        if len(mn_categories) >= 3:
            rising = ", ".join(c["category"] for c in mn_categories[1:3])
            insights.append(f"Дараагийн идэвхтэй салбарууд: {rising}.")

    # Олон улсын трендээс бизнест хамаатай түлхүүр үгс шүүх
    biz_signals = ["stock", "price", "earnings", "ipo", "crypto", "bitcoin", "ai",
                   "startup", "market", "economy", "inflation", "oil", "gold"]
    global_biz = [t for t in global_trends
                  if any(s in t.get("title", "").lower() for s in biz_signals)]
    if global_biz:
        names = ", ".join(t["title"] for t in global_biz[:5])
        insights.append(
            f"Олон улсад бизнес чиглэлийн хайлт өсөж буй сэдвүүд: {names}. "
            f"Эдгээрийн Монголд нөлөөлөх магадлалтай салбарыг ажиглаарай."
        )
    if not insights:
        insights.append("Одоогоор хангалттай өгөгдөл цугласангүй. Хэсэг хугацааны дараа дахин шалгана уу.")
    return insights
