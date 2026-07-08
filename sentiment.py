"""Монгол текстийн сэнтимент (мэдрэмжийн) шинжилгээ.

Үгийн язгуурт суурилсан (lexicon-based) арга: монгол хэл залгамал тул үгийн
эхлэлээр (stem) тааруулна — "өссөн", "өсөлт", "өсч" бүгд "өс" язгуурт таарна.
Гадны сан шаардахгүй, оффлайн ажиллана. Гарчиг богино тул дүн ойролцоо
боловч тренд эерэг пиар уу, хямрал уу гэдгийг ялгахад хангалттай.
"""
import re

# Язгуур (stem) хэлбэрээр — токен эдгээрийн аль нэгээр ЭХЭЛБЭЛ оноо өгнө.
POSITIVE_STEMS = [
    # өсөлт, амжилт
    "өсөлт", "өсч", "өссөн", "өслөө", "нэмэгд", "дээшил", "сайжир", "ахиц",
    "амжилт", "ялалт", "түрүүл", "тэргүүл", "шагнал", "медаль", "алт хүрт",
    "дэвш", "хөгж", "шинэчлэгд", "сэргэ", "өндөр амжилт",
    # эдийн засаг эерэг
    "ашигтай", "хямдар", "хямдрал", "буурсан хүү", "татаас", "дэмжлэг",
    "хөрөнгө оруул", "нээлт", "нээгд", "ашиглалтад ор", "бүтээн байгуул",
    "экспорт өс", "рекорд", "дээд амжилт", "урамшуул", "чөлөөл",
    # нийгэм эерэг
    "баяр", "тусла", "хандив", "аварсан", "эдгэр", "амжилттай", "сайхан",
    "шинэ боломж", "боломж олг", "хамтын ажиллагаа", "гэрээ байгуул",
    "батлагд", "зөвшөөр", "сайшаа", "талархал", "хүндэт", "инээд",
]

NEGATIVE_STEMS = [
    # осол, гамшиг
    "осол", "сүйр", "гамшиг", "үер", "гал түймэр", "түймэр", "дэлбэр",
    "нас бар", "амиа алд", "хохир", "хохирол", "шарх", "гэмт", "аюул",
    "мөргөлд", "унасан", "нурсан", "живсэн", "осолд",
    # эдийн засаг сөрөг
    "инфляц", "үнэ өс", "ханш өс", "өр", "алдагдал", "дампуур", "хаагд",
    "буур", "унал", "хямрал", "ажилгүйд", "татвар нэмэгд", "хомсдол",
    "тасалда", "зогссон", "зогсон", "шатахууны үнэ",
    # хууль, маргаан
    "авлига", "хээл хахууль", "шүүх", "ял", "баривчл", "хорих", "сэжигт",
    "мөрдөн", "зөрчил", "луйвар", "залилан", "хулгай", "маргаан", "гомдол",
    "эсэргүүц", "жагсаал", "шүүмжл", "буруутг", "огцор", "огцруул",
    # нийгэм сөрөг
    "халдвар", "тахал", "өвчлөл", "хордлог", "цар тахал", "дайн", "халдлага",
    "заналхийл", "хүчирхийл", "донтол", "мансуур", "архидал", "бохирдол",
]

_NEGATION = ["гүй", "хгүй", "биш"]  # "өсөөгүй", "нэмэгдээгүй" г.м. урвуулна

# Хурдны төлөө язгууруудыг нэг regex болгож урьдчилан compile хийнэ
# (том багц дээр токен × язгуур давхар давталт хэт удаан болдог)
_POS_PHRASES = [s for s in POSITIVE_STEMS if " " in s]
_NEG_PHRASES = [s for s in NEGATIVE_STEMS if " " in s]


def _prefix_re(stems: list[str]) -> re.Pattern:
    alts = sorted((s for s in stems if " " not in s), key=len, reverse=True)
    return re.compile(r"^(?:" + "|".join(map(re.escape, alts)) + r")")


_POS_RE = _prefix_re(POSITIVE_STEMS)
_NEG_RE = _prefix_re(NEGATIVE_STEMS)


def _tokens(text: str) -> list[str]:
    return re.findall(r"[а-яөүёa-z][а-яөүёa-z\-]*", text.lower())


def score_text(text: str) -> float:
    """Нэг текстийн оноо: >0 эерэг, <0 сөрөг, 0 саармаг."""
    low = text.lower()
    toks = _tokens(text)
    score = 0.0

    # Олон үгт хэллэгүүдийг бүтэн текстээс шалгана
    for stem in _POS_PHRASES:
        if stem in low:
            score += 1.5
    for stem in _NEG_PHRASES:
        if stem in low:
            score -= 1.5

    # Нэг үгт язгуурыг токен бүрийн эхлэлээр тааруулна
    for i, tok in enumerate(toks):
        pos_hit = _POS_RE.match(tok)
        neg_hit = None if pos_hit else _NEG_RE.match(tok)
        if not pos_hit and not neg_hit:
            continue
        negated = any(tok.endswith(n) for n in _NEGATION) or \
            (i + 1 < len(toks) and toks[i + 1] in ("үгүй", "биш"))
        if pos_hit:
            score += -1.0 if negated else 1.0
        else:
            score += 1.0 if negated else -1.0
    return score


def label(text: str) -> str:
    s = score_text(text)
    if s > 0.5:
        return "positive"
    if s < -0.5:
        return "negative"
    return "neutral"


def analyze_texts(texts: list[str]) -> dict:
    """Олон текстийг нэгтгэн эерэг/сөрөг/саармаг хуваарилалт гаргана."""
    pos = neg = neu = 0
    pos_samples, neg_samples = [], []
    for t in texts:
        lb = label(t)
        if lb == "positive":
            pos += 1
            if len(pos_samples) < 5:
                pos_samples.append(t)
        elif lb == "negative":
            neg += 1
            if len(neg_samples) < 5:
                neg_samples.append(t)
        else:
            neu += 1
    total = max(pos + neg + neu, 1)
    # -100..+100: нийт өнгө аясын индекс
    mood = round(100 * (pos - neg) / total)
    return {
        "total": pos + neg + neu,
        "positive": pos, "negative": neg, "neutral": neu,
        "positive_pct": round(100 * pos / total, 1),
        "negative_pct": round(100 * neg / total, 1),
        "neutral_pct": round(100 * neu / total, 1),
        "mood_index": mood,
        "positive_samples": pos_samples,
        "negative_samples": neg_samples,
        "method": "lexicon",
        "note": "Дүрэмд суурилсан шинжилгээ — ерөнхий чиг хандлагыг харуулна.",
    }


def analyze_articles(articles: list[dict]) -> dict:
    """Мэдээний гарчгуудын нэгдсэн сэнтимент + мэдээ бүрийн шошго."""
    result = analyze_texts([a["title"] for a in articles])
    return result


def label_items(items: list[dict], text_key: str = "title") -> list[dict]:
    """Жагсаалтын элемент бүрд sentiment талбар нэмнэ (шинэ list буцаана)."""
    out = []
    for it in items:
        it = dict(it)
        it["sentiment"] = label(it.get(text_key, ""))
        out.append(it)
    return out
