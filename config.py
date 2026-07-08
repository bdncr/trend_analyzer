"""Тохиргоо — эх сурвалжууд болон API түлхүүрүүд.

Бүх түлхүүр environment variable-аар тохируулагдана. Түлхүүргүй модулиуд
автоматаар унтарч аппыг эвддэггүй (available=False буцаана).
"""
import os


def _load_dotenv(filename: str = ".env") -> None:
    """.env файлыг уншиж os.environ-д нэмнэ (аль хэдийн байгаа хувьсагчийг дарахгүй).

    Нууц түлхүүрүүдийг код дотор бус .env файлд хадгална — .env нь
    .gitignore-д орсон тул Git/GitHub руу хэзээ ч орохгүй.
    """
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

# --- API түлхүүрүүд (заавал биш) ---
# YouTube Data API v3 түлхүүр: https://console.cloud.google.com/apis/credentials
YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", "")
# Facebook Graph API токен (өөрийн удирддаг хуудсын хувьд л ажиллана)
FACEBOOK_ACCESS_TOKEN = os.environ.get("FACEBOOK_ACCESS_TOKEN", "")
FACEBOOK_PAGE_IDS = [p for p in os.environ.get("FACEBOOK_PAGE_IDS", "").split(",") if p]

# --- LLM (AI бизнес боломжийн тайлан) ---
# Аль нэг түлхүүрийг тохируулахад автоматаар идэвхжинэ.
# LLM_PROVIDER-оор хүчээр сонгож болно: "gemini" | "openai" | "anthropic"
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "")          # хоосон = авто-илрүүлэлт
LLM_MODEL = os.environ.get("LLM_MODEL", "")                # хоосон = provider-ийн default
LLM_CACHE_TTL = int(os.environ.get("LLM_CACHE_TTL", "1800"))  # 30 мин

# --- Telegram сонордуулга ---
# Bot үүсгэх: Telegram дээр @BotFather → /newbot → токен авна.
# Chat ID: бот руугаа мессеж бичээд https://api.telegram.org/bot<TOKEN>/getUpdates
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

# --- Email (SMTP) сонордуулга + 7 хоногийн digest ---
SMTP_HOST = os.environ.get("SMTP_HOST", "")                # ж: smtp.gmail.com
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")        # Gmail бол App Password
EMAIL_TO = [e.strip() for e in os.environ.get("EMAIL_TO", "").split(",") if e.strip()]

# --- Instagram Graph API (business account шаардлагатай, заавал биш) ---
IG_ACCESS_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "")
IG_USER_ID = os.environ.get("IG_USER_ID", "")
IG_HASHTAGS = [h.strip().lstrip("#") for h in
               os.environ.get("IG_HASHTAGS", "mongolia,улаанбаатар").split(",") if h.strip()]

# --- TikTok hashtag хяналт (албан бус, best-effort) ---
TIKTOK_HASHTAGS = [h.strip().lstrip("#") for h in
                   os.environ.get("TIKTOK_HASHTAGS", "mongolia,mongolian,улаанбаатар").split(",") if h.strip()]
TIKTOK_COUNTRY = os.environ.get("TIKTOK_COUNTRY", "MN")

# --- Монголын мэдээний RSS эх сурвалжууд ---
# Ажиллахгүй feed автоматаар алгасагдана.
MN_NEWS_FEEDS = [
    {"name": "ikon.mn", "url": "https://ikon.mn/rss"},
    {"name": "eguur.mn", "url": "https://eguur.mn/feed/"},
    # Доорх сайтууд одоогоор нийтэд нээлттэй RSS гаргадаггүй (хоосон хариу буцаадаг).
    # Хэрэв ирээдүйд RSS нээвэл comment-ыг нь авч идэвхжүүлээрэй:
    # {"name": "gogo.mn", "url": "https://gogo.mn/rss"},
    # {"name": "news.mn", "url": "https://news.mn/feed/"},
    # {"name": "montsame.mn", "url": "https://montsame.mn/mn/rss"},
    # {"name": "itoim.mn", "url": "https://itoim.mn/rss"},
]

# --- E-commerce / зарын сайтууд (scraping, best-effort) ---
# Сайтын бүтэц өөрчлөгдвөл тухайн эх сурвалж available=False болно, апп эвдрэхгүй.
ECOMMERCE_SOURCES = [
    {"name": "unegui.mn", "kind": "unegui", "url": "https://www.unegui.mn/"},
    {"name": "shoppy.mn", "kind": "generic", "url": "https://shoppy.mn/"},
]

# --- Google Trends ---
# Анхаар: Google Trends-ийн өдөр тутмын тренд MN-г ДЭМЖДЭГГҮЙ.
# Олон улсын трендэд ашиглана. MN-ийн хувьд keyword харьцуулалт (pytrends) л боломжтой.
GTRENDS_RSS = "https://trends.google.com/trending/rss?geo={geo}"
DEFAULT_GLOBAL_GEOS = ["US", "JP", "KR", "CN", "RU"]

# --- Background worker (APScheduler) ---
SCHEDULER_ENABLED = os.environ.get("SCHEDULER_ENABLED", "1") != "0"
COLLECT_INTERVAL_MIN = int(os.environ.get("COLLECT_INTERVAL_MIN", "30"))   # мэдээ цуглуулах
ALERT_INTERVAL_MIN = int(os.environ.get("ALERT_INTERVAL_MIN", "60"))       # сонордуулга шалгах
DIGEST_WEEKDAY = int(os.environ.get("DIGEST_WEEKDAY", "0"))                # 0=Даваа
DIGEST_HOUR = int(os.environ.get("DIGEST_HOUR", "9"))                      # 09:00

# --- Сонордуулгын үндсэн босго (%). Watchlist дээр үг тус бүрд өөрчилж болно ---
ALERT_DEFAULT_THRESHOLD_PCT = float(os.environ.get("ALERT_DEFAULT_THRESHOLD_PCT", "100"))
ALERT_COOLDOWN_HOURS = float(os.environ.get("ALERT_COOLDOWN_HOURS", "24"))

# --- Кэш (секундээр) ---
CACHE_TTL = 600
SCRAPE_CACHE_TTL = 3600  # scraping эх сурвалжийг цагт 1-ээс олонгүй татна (эелдэг байдал)

# --- Сервер ---
HOST = "127.0.0.1"
PORT = 8000
